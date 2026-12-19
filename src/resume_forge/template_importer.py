"""Convert sample DOCX resumes into reusable, ATS-validated docxtpl templates."""

from __future__ import annotations

import os
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from dataclasses import dataclass, replace
from importlib import resources
from io import BytesIO
from pathlib import Path
from typing import Any, Literal

import jinja2
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docxtpl import DocxTemplate
from pydantic import BaseModel, ConfigDict, ValidationError

from resume_forge.llm import SUPPORTED_PROVIDERS, LLMProvider, LLMProviderError, create_provider
from resume_forge.renderer import (
    RenderError,
    build_render_context,
    find_unrendered_marker_locations,
    master_profile_to_tailored,
)
from resume_forge.schema import (
    MasterProfile,
    TailoredExperienceEntry,
    TailoredProjectEntry,
    TailoredResume,
)
from resume_forge.validator import format_pydantic_errors

SectionType = Literal[
    "summary",
    "skills",
    "experience",
    "projects",
    "education",
    "certifications",
]
LLMSectionType = Literal[
    "summary",
    "skills",
    "experience",
    "projects",
    "education",
    "certifications",
    "unknown",
]
ContainerKind = Literal["body", "table", "textbox"]
MappingMode = Literal["heuristic", "llm", "heuristic_fallback"]
ATSWarningCode = Literal[
    "table",
    "multi_column_table",
    "textbox",
    "sidebar",
    "multi_column_layout",
]

CANONICAL_PLACEHOLDERS: tuple[str, ...] = (
    "basics",
    "target_role",
    "summary",
    "skills",
    "experience",
    "projects",
    "education",
    "certifications",
)
DEFAULT_TEMPLATES_DIR = Path("templates")
DEFAULT_EXAMPLE_PROFILE_PATH = Path("data/master_profile.example.json")

_CANONICAL_SECTION_TYPES: frozenset[str] = frozenset(
    {"summary", "skills", "experience", "projects", "education", "certifications"}
)
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
_W_TAG = f"{{{_W_NS}}}"
_WP_TAG = f"{{{_WP_NS}}}"
_PART_SCAN_PATTERN = re.compile(r"^word/(document\d*|header\d*|footer\d*)\.xml$")

_SECTION_ALIASES: dict[SectionType, frozenset[str]] = {
    "summary": frozenset(
        {
            "summary",
            "professional summary",
            "executive summary",
            "profile",
            "about",
            "about me",
            "objective",
            "career summary",
            "career objective",
            "overview",
        }
    ),
    "skills": frozenset(
        {
            "skills",
            "technical skills",
            "core competencies",
            "competencies",
            "technologies",
            "tech stack",
            "tools & technologies",
            "tools and technologies",
            "areas of expertise",
            "key skills",
            "skill set",
        }
    ),
    "experience": frozenset(
        {
            "experience",
            "work experience",
            "professional experience",
            "employment",
            "employment history",
            "work history",
            "career history",
            "relevant experience",
        }
    ),
    "projects": frozenset(
        {
            "projects",
            "selected projects",
            "key projects",
            "open source",
            "open-source",
            "personal projects",
            "technical projects",
            "side projects",
            "portfolio",
        }
    ),
    "education": frozenset(
        {
            "education",
            "academic background",
            "academics",
            "qualifications",
            "education & training",
            "education and training",
        }
    ),
    "certifications": frozenset(
        {
            "certifications",
            "licenses & certifications",
            "licenses and certifications",
            "licenses",
            "certificates",
            "credentials",
            "certifications & licenses",
            "certifications and licenses",
            "awards & certifications",
            "awards and certifications",
        }
    ),
}

_KNOWN_EXTRA_HEADINGS: frozenset[str] = frozenset(
    {
        "volunteer",
        "volunteer work",
        "volunteering",
        "publications",
        "interests",
        "hobbies",
        "references",
        "awards",
        "honors",
        "honors & awards",
        "honors and awards",
        "patents",
        "speaking",
        "talks",
        "presentations",
        "affiliations",
        "extracurricular",
        "coursework",
        "relevant coursework",
        "community",
        "additional info",
        "additional information",
        "other",
    }
)

_ALIAS_TO_SECTION: dict[str, SectionType] = {
    alias: section_type
    for section_type, aliases in _SECTION_ALIASES.items()
    for alias in aliases
}

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_URL_RE = re.compile(
    r"(?:https?://[^\s|•·,]+|www\.[^\s|•·,]+|"
    r"(?:linkedin\.com|github\.com|play\.google\.com)/[^\s|•·,]+)",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.\-]?)?(?:\(\d{2,4}\)[\s.\-]?|\d{2,4}[\s.\-])"
    r"\d{3,4}[\s.\-]\d{3,4}(?!\d)"
)
_DATE_RANGE_RE = re.compile(
    r"(?:\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}\b|"
    r"\b\d{1,2}/\d{4}\b|\b(?:19|20)\d{2}\b)"
    r"(?:\s*(?:[-–—]|to)\s*(?:present|current|now|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|"
    r"\d{1,2}/\d{4}|(?:19|20)\d{2}))?",
    re.IGNORECASE,
)
_LANGUAGES_PREFIX_RE = re.compile(
    r"^((?:spoken\s+)?languages(?:\s+spoken)?\s*[:\-]\s*)(.+)$",
    re.IGNORECASE,
)
_BULLET_PREFIX_RE = re.compile(r"^([\u2022\u2023\u25e6\u2043\u2219\u25aa\u25cf\-*]\s+)")
_SEPARATOR_SPLIT_RE = re.compile(r"(\s*[|•·]\s*|\s+/\s+)")
_TABLE_CONTAINER_RE = re.compile(r"^table:(\d+):r(\d+):c(\d+)$")
_ALIGNMENT_MAP = {
    "left": "left",
    "start": "left",
    "center": "center",
    "right": "right",
    "end": "right",
    "both": "justify",
    "distribute": "justify",
}
_SECRET_REDACT_RE = re.compile(r"(AIza[A-Za-z0-9_\-]{10,}|sk-[A-Za-z0-9_\-]{10,})")


class TemplateImportError(Exception):
    """Raised when sample validation, mapping, self-check, or template writing fails."""


class TemplateATSBlockedError(TemplateImportError):
    """Raised when ATS-safety warnings block writing without `--force`."""

    def __init__(self, message: str, *, result: TemplateImportResult) -> None:
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class BlockStyle:
    """Extracted visual formatting metadata for a single paragraph."""

    style_name: str | None
    alignment: str | None
    font_name: str | None
    font_size_pt: float | None
    font_color_hex: str | None
    is_bold: bool
    is_italic: bool
    is_list_item: bool
    has_bottom_border: bool
    has_right_tab_stop: bool
    space_before_pt: float | None
    space_after_pt: float | None
    line_spacing: float | None
    left_indent_pt: float | None
    first_line_indent_pt: float | None


@dataclass(frozen=True)
class BlockSnapshot:
    """Immutable indexed view of one paragraph in the sample DOCX."""

    index: int
    container_id: str
    container_kind: ContainerKind
    text: str
    is_empty: bool
    style: BlockStyle


@dataclass(frozen=True)
class DetectedHeaderFields:
    """Exact subset of contact fields detected in the sample header."""

    name_block_index: int | None
    target_role_block_index: int | None
    languages_block_index: int | None
    inline_contact_block_indices: tuple[int, ...]
    mapped_tags: tuple[str, ...]


@dataclass(frozen=True)
class MappedSection:
    """Resolved mapping for one canonical body section."""

    section_type: SectionType
    heading_label: str
    heading_block_index: int | None
    body_block_indices: tuple[int, ...]
    body_container_id: str


@dataclass(frozen=True)
class SectionMapping:
    """Validated structural mapping consumed by the template mutator."""

    header: DetectedHeaderFields
    sections: tuple[MappedSection, ...]
    skipped_sections: tuple[str, ...]
    stripped_unmapped_blocks: int
    mapping_mode: MappingMode
    warnings: tuple[str, ...]


class LLMMappedSection(BaseModel):
    """Strict structured section entry returned by optional LLM-assisted mapping."""

    model_config = ConfigDict(extra="forbid")

    section_type: LLMSectionType
    heading_label: str
    heading_block_index: int | None
    body_block_indices: list[int]


class LLMSectionMappingResponse(BaseModel):
    """Strict structured response returned by optional LLM-assisted mapping."""

    model_config = ConfigDict(extra="forbid")

    header_block_indices: list[int]
    name_block_index: int | None
    target_role_block_index: int | None
    languages_block_index: int | None
    sections: list[LLMMappedSection]


@dataclass(frozen=True)
class ATSWarning:
    """Actionable ATS-safety warning discovered during sample inspection."""

    code: ATSWarningCode
    location: str
    message: str


@dataclass(frozen=True)
class DocumentInspection:
    """Read-only inspection outcome for a sample DOCX document."""

    sample_path: Path
    blocks: tuple[BlockSnapshot, ...]
    ats_warnings: tuple[ATSWarning, ...]
    info_notices: tuple[str, ...]
    page_margins_inches: dict[str, float]
    dominant_font: str | None


@dataclass(frozen=True)
class TemplateImportResult:
    """Summary metadata produced by importing a sample DOCX template."""

    sample_path: Path
    output_path: Path
    mapping_mode: MappingMode
    detected_sections: tuple[str, ...]
    mapped_tags: tuple[str, ...]
    skipped_sections: tuple[str, ...]
    ats_warnings: tuple[ATSWarning, ...]
    warnings: tuple[str, ...]
    self_check_passed: bool
    wrote_output: bool
    test_command: str


@dataclass(frozen=True)
class _LiveParagraph:
    """In-memory handle linking a block index to its live OOXML paragraph element."""

    index: int
    container_id: str
    container_kind: ContainerKind
    parent: Any
    element: Any


def _part_location(part_name: str) -> str:
    if part_name.startswith("word/header"):
        return "header"
    if part_name.startswith("word/footer"):
        return "footer"
    return "body"


def _read_and_validate_sample_bytes(sample_path: Path) -> bytes:
    """Validate that `sample_path` exists and is a readable, unencrypted DOCX archive."""
    if not sample_path.exists():
        raise TemplateImportError(f"Sample file not found: {sample_path}")
    if sample_path.is_dir():
        raise TemplateImportError(
            f"Sample path is a directory, expected a .docx file: {sample_path}"
        )
    if sample_path.suffix.lower() != ".docx":
        ext = sample_path.suffix or "<none>"
        raise TemplateImportError(
            f"Unsupported file extension '{ext}' for {sample_path}. Expected a .docx file."
        )

    try:
        raw_bytes = sample_path.read_bytes()
    except OSError as exc:
        raise TemplateImportError(f"Unable to read sample file '{sample_path}': {exc}") from exc

    if not raw_bytes:
        raise TemplateImportError(f"Sample file is empty: {sample_path}")
    if raw_bytes.startswith(_OLE2_MAGIC):
        raise TemplateImportError(
            f"Sample file '{sample_path}' appears to be password-protected/encrypted "
            "or a legacy binary .doc file."
        )

    try:
        archive_ctx = zipfile.ZipFile(BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise TemplateImportError(
            f"Sample file is not a valid .docx archive: {sample_path}"
        ) from exc

    with archive_ctx as archive:
        names = set(archive.namelist())
        if "[Content_Types].xml" not in names or "word/document.xml" not in names:
            raise TemplateImportError(
                f"Sample file is missing required Word XML parts: {sample_path}"
            )
        for info in archive.infolist():
            if info.flag_bits & 0x1:
                raise TemplateImportError(
                    f"Sample file is encrypted/password-protected: {sample_path}"
                )
        try:
            ET.fromstring(archive.read("word/document.xml"))
        except (ET.ParseError, KeyError, zipfile.BadZipFile, RuntimeError) as exc:
            raise TemplateImportError(
                f"Sample DOCX XML is malformed ({sample_path}): {exc}"
            ) from exc

    try:
        Document(BytesIO(raw_bytes))
    except Exception as exc:
        raise TemplateImportError(
            f"Unable to parse sample DOCX '{sample_path}': {exc}"
        ) from exc

    return raw_bytes


def _direct_paragraph_text(p_el: Any) -> str:
    """Extract paragraph text excluding text nested inside embedded `<w:txbxContent>` boxes."""
    parts: list[str] = []

    def _walk(node: Any) -> None:
        for child in node:
            tag = child.tag
            if tag == f"{_W_TAG}txbxContent":
                continue
            if tag == f"{_W_TAG}t":
                if child.text:
                    parts.append(child.text)
            elif tag == f"{_W_TAG}tab":
                parts.append("\t")
            elif tag == f"{_W_TAG}br":
                parts.append("\n")
            else:
                _walk(child)

    _walk(p_el)
    return "".join(parts)


def _direct_runs(p_el: Any) -> list[Any]:
    """Return `<w:r>` children belonging directly to `p_el` (skipping embedded text boxes)."""
    runs: list[Any] = []

    def _walk(node: Any) -> None:
        for child in node:
            tag = child.tag
            if tag == f"{_W_TAG}txbxContent":
                continue
            if tag == f"{_W_TAG}r":
                runs.append(child)
            else:
                _walk(child)

    _walk(p_el)
    return runs


def _run_has_embedded_object(r_el: Any) -> bool:
    """Return True if a run hosts DrawingML/VML/object content that must be preserved."""
    return any(
        child.tag in {f"{_W_TAG}drawing", f"{_W_TAG}pict", f"{_W_TAG}object"}
        or child.tag.endswith("}AlternateContent")
        for child in r_el
    )


def _run_text(r_el: Any) -> str:
    parts: list[str] = []
    for child in r_el:
        if child.tag == f"{_W_TAG}t" and child.text:
            parts.append(child.text)
        elif child.tag == f"{_W_TAG}tab":
            parts.append("\t")
    return "".join(parts)


def _parse_int_attr(el: Any | None, attr: str) -> int | None:
    if el is None:
        return None
    raw = el.get(qn(attr))
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _extract_run_font_info(
    r_pr: Any | None,
) -> tuple[str | None, float | None, str | None, bool, bool]:
    if r_pr is None:
        return None, None, None, False, False

    font_name: str | None = None
    r_fonts = r_pr.find(f"{_W_TAG}rFonts")
    if r_fonts is not None:
        font_name = (
            r_fonts.get(qn("w:ascii"))
            or r_fonts.get(qn("w:hAnsi"))
            or r_fonts.get(qn("w:cs"))
            or None
        )

    sz = _parse_int_attr(r_pr.find(f"{_W_TAG}sz"), "w:val")
    font_size_pt = round(sz / 2.0, 2) if sz is not None else None

    font_color_hex: str | None = None
    color_el = r_pr.find(f"{_W_TAG}color")
    if color_el is not None:
        val = (color_el.get(qn("w:val")) or "").strip()
        if val and val.lower() != "auto":
            font_color_hex = val.upper()

    is_bold = False
    b_el = r_pr.find(f"{_W_TAG}b")
    if b_el is not None:
        val = (b_el.get(qn("w:val")) or "").lower()
        is_bold = val not in {"0", "false", "off"}

    is_italic = False
    i_el = r_pr.find(f"{_W_TAG}i")
    if i_el is not None:
        val = (i_el.get(qn("w:val")) or "").lower()
        is_italic = val not in {"0", "false", "off"}

    return font_name, font_size_pt, font_color_hex, is_bold, is_italic


def _style_lookup(doc: Any, style_id: str | None) -> Any | None:
    if not style_id:
        return None
    for style in doc.styles:
        if getattr(style, "style_id", None) == style_id or getattr(style, "name", None) == style_id:
            return style
    return None


def _extract_block_style(p_el: Any, doc: Any, text: str) -> BlockStyle:
    p_pr = p_el.find(f"{_W_TAG}pPr")
    style_id: str | None = None
    alignment: str | None = None
    has_bottom_border = False
    has_right_tab_stop = False
    has_num_pr = False
    space_before_pt: float | None = None
    space_after_pt: float | None = None
    line_spacing: float | None = None
    left_indent_pt: float | None = None
    first_line_indent_pt: float | None = None

    if p_pr is not None:
        p_style = p_pr.find(f"{_W_TAG}pStyle")
        if p_style is not None:
            style_id = p_style.get(qn("w:val")) or None
        jc = p_pr.find(f"{_W_TAG}jc")
        if jc is not None:
            raw_align = (jc.get(qn("w:val")) or "").lower()
            alignment = _ALIGNMENT_MAP.get(raw_align)
        p_bdr = p_pr.find(f"{_W_TAG}pBdr")
        if p_bdr is not None:
            bottom = p_bdr.find(f"{_W_TAG}bottom")
            if bottom is not None:
                bval = (bottom.get(qn("w:val")) or "").lower()
                has_bottom_border = bval not in {"", "none", "nil"}
        tabs = p_pr.find(f"{_W_TAG}tabs")
        if tabs is not None:
            for tab in tabs.findall(f"{_W_TAG}tab"):
                if (tab.get(qn("w:val")) or "").lower() in {"right", "end"}:
                    has_right_tab_stop = True
                    break
        has_num_pr = p_pr.find(f"{_W_TAG}numPr") is not None

        spacing = p_pr.find(f"{_W_TAG}spacing")
        if spacing is not None:
            before = _parse_int_attr(spacing, "w:before")
            after = _parse_int_attr(spacing, "w:after")
            line = _parse_int_attr(spacing, "w:line")
            line_rule = (spacing.get(qn("w:lineRule")) or "auto").lower()
            if before is not None:
                space_before_pt = round(before / 20.0, 2)
            if after is not None:
                space_after_pt = round(after / 20.0, 2)
            if line is not None:
                line_spacing = (
                    round(line / 20.0, 2)
                    if line_rule in {"exact", "atleast"}
                    else round(line / 240.0, 3)
                )

        ind = p_pr.find(f"{_W_TAG}ind")
        if ind is not None:
            left = _parse_int_attr(ind, "w:left")
            if left is None:
                left = _parse_int_attr(ind, "w:start")
            hanging = _parse_int_attr(ind, "w:hanging")
            first_line = _parse_int_attr(ind, "w:firstLine")
            if left is not None:
                left_indent_pt = round(left / 20.0, 2)
            if hanging is not None:
                first_line_indent_pt = round(-hanging / 20.0, 2)
            elif first_line is not None:
                first_line_indent_pt = round(first_line / 20.0, 2)

    style_obj = _style_lookup(doc, style_id)
    style_name = getattr(style_obj, "name", None) if style_obj is not None else style_id
    normal_style = _style_lookup(doc, "Normal")

    if alignment is None and style_obj is not None:
        style_align = getattr(style_obj.paragraph_format, "alignment", None)
        if style_align is not None:
            alignment = _ALIGNMENT_MAP.get(str(style_align).split(".")[-1].lower())

    font_counts: Counter[str] = Counter()
    size_counts: Counter[float] = Counter()
    color_counts: Counter[str] = Counter()
    total_chars = 0
    bold_chars = 0
    italic_chars = 0

    for r_el in _direct_runs(p_el):
        if _run_has_embedded_object(r_el):
            continue
        r_text = _run_text(r_el)
        if not r_text.strip():
            continue
        weight = len(r_text.strip())
        total_chars += weight
        fname, fsize, fcolor, rbold, ritalic = _extract_run_font_info(r_el.find(f"{_W_TAG}rPr"))
        if fname:
            font_counts[fname] += weight
        if fsize is not None:
            size_counts[fsize] += weight
        if fcolor:
            color_counts[fcolor] += weight
        if rbold:
            bold_chars += weight
        if ritalic:
            italic_chars += weight

    fallback_font = None
    fallback_size = None
    fallback_color = None
    for candidate in (style_obj, normal_style):
        if candidate is None or not hasattr(candidate, "font"):
            continue
        cfont = candidate.font
        if fallback_font is None and cfont.name:
            fallback_font = cfont.name
        if fallback_size is None and cfont.size is not None:
            fallback_size = round(cfont.size.pt, 2)
        if fallback_color is None and cfont.color is not None and cfont.color.rgb is not None:
            fallback_color = str(cfont.color.rgb).upper()

    font_name = font_counts.most_common(1)[0][0] if font_counts else fallback_font
    font_size_pt = size_counts.most_common(1)[0][0] if size_counts else fallback_size
    font_color_hex = color_counts.most_common(1)[0][0] if color_counts else fallback_color
    is_bold = total_chars > 0 and bold_chars >= total_chars * 0.5
    is_italic = total_chars > 0 and italic_chars >= total_chars * 0.5

    style_lower = (style_name or "").lower()
    is_list_item = (
        has_num_pr
        or "list" in style_lower
        or "bullet" in style_lower
        or bool(_BULLET_PREFIX_RE.match(text.lstrip()))
    )

    return BlockStyle(
        style_name=style_name,
        alignment=alignment,
        font_name=font_name,
        font_size_pt=font_size_pt,
        font_color_hex=font_color_hex,
        is_bold=is_bold,
        is_italic=is_italic,
        is_list_item=is_list_item,
        has_bottom_border=has_bottom_border,
        has_right_tab_stop=has_right_tab_stop,
        space_before_pt=space_before_pt,
        space_after_pt=space_after_pt,
        line_spacing=line_spacing,
        left_indent_pt=left_indent_pt,
        first_line_indent_pt=first_line_indent_pt,
    )


def _iter_live_paragraphs(body_el: Any) -> list[_LiveParagraph]:
    """Walk `<w:body>` in reading order across body, table cells, and text boxes."""
    result: list[_LiveParagraph] = []
    seen_tcs: set[int] = set()
    seen_tb: set[int] = set()
    table_counter = 0
    tb_counter = 0

    def _emit_embedded_textboxes(container_el: Any) -> None:
        nonlocal tb_counter
        for descendant in container_el.iter():
            if descendant.tag != f"{_W_TAG}txbxContent":
                continue
            tb_id = id(descendant)
            if tb_id in seen_tb:
                continue
            seen_tb.add(tb_id)
            cid = f"textbox:{tb_counter}"
            tb_counter += 1
            for child in descendant:
                if child.tag == f"{_W_TAG}p":
                    result.append(
                        _LiveParagraph(
                            index=len(result),
                            container_id=cid,
                            container_kind="textbox",
                            parent=descendant,
                            element=child,
                        )
                    )

    def _visit_table(tbl_el: Any) -> None:
        nonlocal table_counter
        t_idx = table_counter
        table_counter += 1
        row_idx = 0
        for row in tbl_el:
            if row.tag != f"{_W_TAG}tr":
                continue
            col_idx = 0
            for cell in row:
                if cell.tag != f"{_W_TAG}tc":
                    continue
                tc_id = id(cell)
                if tc_id in seen_tcs:
                    col_idx += 1
                    continue
                seen_tcs.add(tc_id)
                cid = f"table:{t_idx}:r{row_idx}:c{col_idx}"
                for child in cell:
                    if child.tag == f"{_W_TAG}p":
                        result.append(
                            _LiveParagraph(
                                index=len(result),
                                container_id=cid,
                                container_kind="table",
                                parent=cell,
                                element=child,
                            )
                        )
                        _emit_embedded_textboxes(child)
                    elif child.tag == f"{_W_TAG}tbl":
                        _visit_table(child)
                col_idx += 1
            row_idx += 1

    for child in body_el:
        if child.tag == f"{_W_TAG}p":
            result.append(
                _LiveParagraph(
                    index=len(result),
                    container_id="body",
                    container_kind="body",
                    parent=body_el,
                    element=child,
                )
            )
            _emit_embedded_textboxes(child)
        elif child.tag == f"{_W_TAG}tbl":
            _visit_table(child)

    return result


def _table_column_profile(tbl_el: ET.Element) -> tuple[int, bool]:
    """Return `(max_cols, looks_like_sidebar)` for an ElementTree `<w:tbl>` node."""
    grid_widths: list[int] = []
    tbl_grid = tbl_el.find(f"{_W_TAG}tblGrid")
    if tbl_grid is not None:
        for col in tbl_grid.findall(f"{_W_TAG}gridCol"):
            raw = col.get(f"{_W_TAG}w")
            if raw and raw.isdigit():
                grid_widths.append(int(raw))

    max_cols = len(grid_widths)
    for tr in tbl_el.findall(f"{_W_TAG}tr"):
        row_cols = 0
        for tc in tr.findall(f"{_W_TAG}tc"):
            span = 1
            tc_pr = tc.find(f"{_W_TAG}tcPr")
            if tc_pr is not None:
                gs = tc_pr.find(f"{_W_TAG}gridSpan")
                if gs is not None:
                    raw_span = gs.get(f"{_W_TAG}val")
                    if raw_span and raw_span.isdigit():
                        span = max(1, int(raw_span))
            row_cols += span
        max_cols = max(max_cols, row_cols)

    looks_like_sidebar = False
    if len(grid_widths) == 2 and sum(grid_widths) > 0:
        narrow_ratio = min(grid_widths) / sum(grid_widths)
        if narrow_ratio <= 0.42:
            looks_like_sidebar = True

    return max_cols, looks_like_sidebar


def _scan_ats_issues(raw_bytes: bytes) -> tuple[tuple[ATSWarning, ...], tuple[str, ...]]:
    """Inspect document/header/footer XML for ATS-hostile structures and static notes."""
    warnings: list[ATSWarning] = []
    notices: list[str] = []
    seen_warnings: set[tuple[str, str, str]] = set()

    def _add_warning(code: ATSWarningCode, location: str, message: str) -> None:
        key = (code, location, message)
        if key not in seen_warnings:
            seen_warnings.add(key)
            warnings.append(ATSWarning(code=code, location=location, message=message))

    with zipfile.ZipFile(BytesIO(raw_bytes)) as archive:
        for name in sorted(archive.namelist()):
            if not _PART_SCAN_PATTERN.match(name):
                continue
            location = _part_location(name)
            try:
                root = ET.fromstring(archive.read(name))
            except ET.ParseError:
                continue

            tables = list(root.iter(f"{_W_TAG}tbl"))
            multi_col_count = 0
            single_col_count = 0
            sidebar_table_count = 0
            max_cols_seen = 0
            for tbl in tables:
                cols, is_sidebar = _table_column_profile(tbl)
                max_cols_seen = max(max_cols_seen, cols)
                if cols >= 2:
                    multi_col_count += 1
                    if is_sidebar:
                        sidebar_table_count += 1
                else:
                    single_col_count += 1

            if multi_col_count:
                _add_warning(
                    "multi_column_table",
                    location,
                    f"Detected {multi_col_count} multi-column table(s) (up to {max_cols_seen} "
                    f"columns) in {location}. Multi-column tables can scramble ATS reading order.",
                )
            if single_col_count:
                _add_warning(
                    "table",
                    location,
                    f"Detected {single_col_count} single-column table(s) in {location}. "
                    "Replace layout tables with standard paragraphs for safest ATS parsing.",
                )

            tb_count = sum(1 for _ in root.iter(f"{_W_TAG}txbxContent"))
            if tb_count:
                _add_warning(
                    "textbox",
                    location,
                    f"Detected {tb_count} text box container(s) in {location}. "
                    "Text boxes are frequently skipped or misordered by ATS parsers.",
                )

            frame_count = sum(1 for _ in root.iter(f"{_W_TAG}framePr"))
            anchor_count = sum(1 for _ in root.iter(f"{_WP_TAG}anchor"))
            if sidebar_table_count or frame_count or anchor_count:
                parts: list[str] = []
                if sidebar_table_count:
                    parts.append(f"{sidebar_table_count} narrow-column sidebar table(s)")
                if frame_count:
                    parts.append(f"{frame_count} framed paragraph(s)")
                if anchor_count:
                    parts.append(f"{anchor_count} floating anchored object(s)")
                _add_warning(
                    "sidebar",
                    location,
                    f"Detected potential sidebar/floating layout ({', '.join(parts)}) in "
                    f"{location}. Use single-column flow instead.",
                )

            multi_col_layout_nums: list[int] = []
            for cols_el in root.iter(f"{_W_TAG}cols"):
                raw_num = cols_el.get(f"{_W_TAG}num")
                if raw_num and raw_num.isdigit() and int(raw_num) > 1:
                    multi_col_layout_nums.append(int(raw_num))
            if multi_col_layout_nums:
                _add_warning(
                    "multi_column_layout",
                    location,
                    f"Detected multi-column page layout ({max(multi_col_layout_nums)} columns) "
                    f"in {location}. Single-column layout is recommended for ATS compatibility.",
                )

            if location in {"header", "footer"}:
                has_text = any((node.text or "").strip() for node in root.iter(f"{_W_TAG}t"))
                if has_text:
                    notices.append(
                        f"Static text detected in Word {location} (preserved as-is; inspect it "
                        "if it contains personal contact details)."
                    )

    return tuple(warnings), tuple(dict.fromkeys(notices))


def inspect_sample_docx(sample_path: Path) -> DocumentInspection:
    """Validate and inspect a sample DOCX read-only, extracting blocks and ATS warnings."""
    raw_bytes = _read_and_validate_sample_bytes(sample_path)
    doc = Document(BytesIO(raw_bytes))
    live_paragraphs = _iter_live_paragraphs(doc.element.body)

    snapshots: list[BlockSnapshot] = []
    font_counter: Counter[str] = Counter()
    for lp in live_paragraphs:
        text = _direct_paragraph_text(lp.element)
        style = _extract_block_style(lp.element, doc, text)
        is_empty = not text.strip()
        if not is_empty and style.font_name:
            font_counter[style.font_name] += len(text.strip())
        snapshots.append(
            BlockSnapshot(
                index=lp.index,
                container_id=lp.container_id,
                container_kind=lp.container_kind,
                text=text,
                is_empty=is_empty,
                style=style,
            )
        )

    margins: dict[str, float] = {}
    if doc.sections:
        primary = doc.sections[0]
        margins = {
            "top": round(primary.top_margin.inches, 2),
            "bottom": round(primary.bottom_margin.inches, 2),
            "left": round(primary.left_margin.inches, 2),
            "right": round(primary.right_margin.inches, 2),
        }

    ats_warnings, info_notices = _scan_ats_issues(raw_bytes)
    dominant_font = font_counter.most_common(1)[0][0] if font_counter else None

    return DocumentInspection(
        sample_path=sample_path,
        blocks=tuple(snapshots),
        ats_warnings=ats_warnings,
        info_notices=info_notices,
        page_margins_inches=margins,
        dominant_font=dominant_font,
    )


def _normalize_heading(text: str) -> str:
    cleaned = _BULLET_PREFIX_RE.sub("", text.strip())
    cleaned = cleaned.rstrip(":").strip().lower()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _classify_canonical_heading(block: BlockSnapshot) -> SectionType | None:
    if block.is_empty:
        return None
    norm = _normalize_heading(block.text)
    if not norm or len(norm) > 48 or len(norm.split()) > 6:
        return None
    if "@" in norm or "http" in norm:
        return None
    return _ALIAS_TO_SECTION.get(norm)


def _is_unrecognized_heading(block: BlockSnapshot, *, after_first_section: bool) -> bool:
    if block.is_empty or _classify_canonical_heading(block) is not None:
        return False
    stripped = block.text.strip()
    norm = _normalize_heading(stripped)
    if not norm or len(norm) > 40 or len(norm.split()) > 5:
        return False
    if "@" in stripped or _URL_RE.search(stripped) or _PHONE_RE.search(stripped):
        return False
    if "\t" in stripped or "|" in stripped or "—" in stripped:
        return False
    if _DATE_RANGE_RE.search(stripped):
        return False
    if stripped.endswith("."):
        return False

    if norm in _KNOWN_EXTRA_HEADINGS:
        return True
    style_name = (block.style.style_name or "").lower()
    if style_name.startswith("heading") or block.style.has_bottom_border:
        return True

    if after_first_section:
        alpha = [ch for ch in stripped if ch.isalpha()]
        if len(alpha) >= 4 and all(ch.isupper() for ch in alpha):
            return True
    return False


def _detect_inline_contact_tags(text: str) -> list[str]:
    """Identify which `basics.*` contact fields appear in a header line."""
    tags: list[str] = []
    if _EMAIL_RE.search(text):
        tags.append("basics.email")
    if _PHONE_RE.search(text):
        tags.append("basics.phone")
    for match in _URL_RE.finditer(text):
        url_lower = match.group(0).lower()
        if "linkedin.com" in url_lower and "basics.linkedin" not in tags:
            tags.append("basics.linkedin")
        elif "github.com" in url_lower and "basics.github" not in tags:
            tags.append("basics.github")
        elif "play.google.com" in url_lower and "basics.google_play_dev" not in tags:
            tags.append("basics.google_play_dev")

    parts = [p.strip() for p in _SEPARATOR_SPLIT_RE.split(text) if p.strip()]
    for part in parts:
        if _SEPARATOR_SPLIT_RE.fullmatch(part) or part in {"|", "•", "·", "/"}:
            continue
        if _EMAIL_RE.search(part) or _URL_RE.search(part) or _PHONE_RE.search(part):
            continue
        if _looks_like_location(part) and "basics.location" not in tags:
            tags.insert(0, "basics.location")
    return tags


def _looks_like_location(segment: str) -> bool:
    cleaned = segment.strip()
    if not cleaned or len(cleaned) > 45 or len(cleaned.split()) > 6:
        return False
    if "@" in cleaned or _URL_RE.search(cleaned) or _PHONE_RE.search(cleaned):
        return False
    if "," in cleaned and re.fullmatch(
        r"[A-Za-z .'\-]+,\s*[A-Za-z .'\-]+(?:,\s*[A-Za-z .'\-]+)?", cleaned
    ):
        return True
    return cleaned.lower() in {"remote", "hybrid"}


def _detect_header_fields(
    header_blocks: list[BlockSnapshot],
    *,
    name_idx: int | None = None,
    role_idx: int | None = None,
    languages_idx: int | None = None,
) -> DetectedHeaderFields:
    """Resolve header block slots and exact detected `basics.*`/`target_role` tags."""
    non_empty = [b for b in header_blocks if not b.is_empty]
    if not non_empty:
        return DetectedHeaderFields(
            name_block_index=None,
            target_role_block_index=None,
            languages_block_index=None,
            inline_contact_block_indices=(),
            mapped_tags=(),
        )

    by_idx = {b.index: b for b in non_empty}
    resolved_name = name_idx if name_idx in by_idx else None
    resolved_role = role_idx if role_idx in by_idx else None
    resolved_langs = languages_idx if languages_idx in by_idx else None

    inline_indices: list[int] = []
    tags: list[str] = []

    def _add_tag(tag: str) -> None:
        if tag not in tags:
            tags.append(tag)

    for block in non_empty:
        text = block.text.strip()
        if resolved_langs is None and _LANGUAGES_PREFIX_RE.match(text):
            resolved_langs = block.index

    if resolved_name is None:
        non_contact_candidates = [
            b
            for b in non_empty
            if b.index != resolved_langs
            and not _EMAIL_RE.search(b.text)
            and not _URL_RE.search(b.text)
            and not _PHONE_RE.search(b.text)
            and not _looks_like_location(b.text)
        ]
        if non_contact_candidates:
            prominent = max(
                non_contact_candidates,
                key=lambda b: (b.style.font_size_pt or 0.0, int(b.style.is_bold), -b.index),
            )
            resolved_name = prominent.index

    if resolved_name is not None:
        _add_tag("basics.name")

    for block in non_empty:
        if block.index in {resolved_name, resolved_langs}:
            continue
        text = block.text.strip()
        contact_tags = _detect_inline_contact_tags(text)
        if contact_tags:
            inline_indices.append(block.index)
            for tag in contact_tags:
                _add_tag(tag)
        elif (
            resolved_role is None
            and resolved_name is not None
            and len(text.split()) <= 8
            and not text.endswith(".")
            and _normalize_heading(text) not in _KNOWN_EXTRA_HEADINGS
        ):
            resolved_role = block.index
        elif _looks_like_location(text):
            inline_indices.append(block.index)
            _add_tag("basics.location")

    if resolved_role is not None:
        _add_tag("target_role")
    if resolved_langs is not None:
        _add_tag("basics.languages_spoken")

    return DetectedHeaderFields(
        name_block_index=resolved_name,
        target_role_block_index=resolved_role,
        languages_block_index=resolved_langs,
        inline_contact_block_indices=tuple(inline_indices),
        mapped_tags=tuple(tags),
    )


def _find_table_sibling_body(
    heading_block: BlockSnapshot,
    blocks_by_container: dict[str, list[BlockSnapshot]],
) -> tuple[str, list[BlockSnapshot]] | None:
    match = _TABLE_CONTAINER_RE.match(heading_block.container_id)
    if not match:
        return None
    tbl_idx, row_idx, col_idx = match.groups()
    sibling_id = f"table:{tbl_idx}:r{row_idx}:c{int(col_idx) + 1}"
    sibling_blocks = [b for b in blocks_by_container.get(sibling_id, []) if not b.is_empty]
    if not sibling_blocks:
        return None
    if _classify_canonical_heading(sibling_blocks[0]) is not None:
        return None
    return sibling_id, sibling_blocks


def _group_blocks_by_container(
    blocks: tuple[BlockSnapshot, ...],
) -> dict[str, list[BlockSnapshot]]:
    grouped: dict[str, list[BlockSnapshot]] = {}
    for block in blocks:
        grouped.setdefault(block.container_id, []).append(block)
    return grouped


def detect_section_mapping(inspection: DocumentInspection) -> SectionMapping:
    """Deterministically detect header fields and canonical sections offline."""
    blocks = inspection.blocks
    blocks_by_container = _group_blocks_by_container(blocks)
    consumed_containers: set[str] = set()

    sections: list[MappedSection] = []
    seen_section_types: set[SectionType] = set()
    skipped_sections: list[str] = []
    warnings: list[str] = []
    header_candidates: list[BlockSnapshot] = []
    claimed_indices: set[int] = set()

    for container_id, container_blocks in blocks_by_container.items():
        if container_id in consumed_containers:
            continue

        # Identify section heading boundaries inside this container.
        heading_positions: list[tuple[int, SectionType | None, str]] = []
        seen_first_section = bool(sections)
        for pos, block in enumerate(container_blocks):
            canon = _classify_canonical_heading(block)
            if canon is not None:
                heading_positions.append((pos, canon, block.text.strip()))
                seen_first_section = True
            elif _is_unrecognized_heading(block, after_first_section=seen_first_section):
                heading_positions.append((pos, None, block.text.strip()))

        if not heading_positions:
            # Treat top-level pre-section content or contact-bearing top cells as header candidates.
            if not sections and (
                container_id == "body"
                or any(
                    _EMAIL_RE.search(b.text) or _PHONE_RE.search(b.text) or _URL_RE.search(b.text)
                    for b in container_blocks
                    if not b.is_empty
                )
            ):
                header_candidates.extend(b for b in container_blocks if not b.is_empty)
            continue

        first_heading_pos = heading_positions[0][0]
        if first_heading_pos > 0 and not sections:
            header_candidates.extend(
                b for b in container_blocks[:first_heading_pos] if not b.is_empty
            )

        for idx_in_headings, (start_pos, sec_type, raw_label) in enumerate(heading_positions):
            end_pos = (
                heading_positions[idx_in_headings + 1][0]
                if idx_in_headings + 1 < len(heading_positions)
                else len(container_blocks)
            )
            heading_block = container_blocks[start_pos]
            body_blocks = [b for b in container_blocks[start_pos + 1 : end_pos] if not b.is_empty]
            label = raw_label.rstrip(":").strip()

            if sec_type is None:
                if label not in skipped_sections:
                    skipped_sections.append(label)
                continue

            if sec_type in seen_section_types:
                if label not in skipped_sections:
                    skipped_sections.append(label)
                warnings.append(
                    f"Duplicate section '{label}' ({sec_type}) skipped; only the first "
                    "occurrence is mapped."
                )
                continue

            body_container_id = container_id
            if not body_blocks:
                sibling = _find_table_sibling_body(heading_block, blocks_by_container)
                if sibling is not None:
                    body_container_id, body_blocks = sibling
                    consumed_containers.add(body_container_id)

            if not body_blocks:
                if label not in skipped_sections:
                    skipped_sections.append(label)
                warnings.append(
                    f"Section '{label}' ({sec_type}) had no body content and was skipped."
                )
                continue

            body_indices = tuple(b.index for b in body_blocks)
            sections.append(
                MappedSection(
                    section_type=sec_type,
                    heading_label=label,
                    heading_block_index=heading_block.index,
                    body_block_indices=body_indices,
                    body_container_id=body_container_id,
                )
            )
            seen_section_types.add(sec_type)
            claimed_indices.add(heading_block.index)
            claimed_indices.update(body_indices)

    if not sections:
        raise TemplateImportError(
            "No recognizable resume sections found in sample document "
            f"('{inspection.sample_path}'). Expected headings such as Summary, Skills, "
            "Experience, Projects, Education, or Certifications."
        )

    filtered_header = [b for b in header_candidates if b.index not in claimed_indices]
    header = _detect_header_fields(filtered_header)

    return SectionMapping(
        header=header,
        sections=tuple(sections),
        skipped_sections=tuple(skipped_sections),
        stripped_unmapped_blocks=0,
        mapping_mode="heuristic",
        warnings=tuple(warnings),
    )


def _sanitize_error_message(message: str) -> str:
    cleaned = _SECRET_REDACT_RE.sub("***", message)
    cleaned = cleaned.replace("\n", " ").strip()
    if len(cleaned) > 180:
        cleaned = cleaned[:177] + "..."
    return cleaned


def _build_llm_mapping_prompt(inspection: DocumentInspection) -> str:
    """Build full unredacted structural classification prompt for optional LLM mapping."""
    lines = [
        "You are classifying paragraphs from a sample DOCX resume into canonical template slots.",
        "Return ONLY JSON matching the provided schema. Do NOT invent block indices or content.",
        "Allowed section_type values: summary, skills, experience, projects, education, "
        "certifications, unknown.",
        "Rules:",
        "- Put candidate name, target role, contact info, and spoken languages in header fields "
        "(header_block_indices, name_block_index, target_role_block_index, languages_block_index).",
        "- Assign each block index at most once across all header/section slots.",
        "- All body_block_indices for a single section MUST share the same container_id.",
        "- Mark extra/unrecognized sections (e.g., Volunteer, Publications, Interests) "
        "as 'unknown'.",
        "- Exclude blank spacer lines from body_block_indices.",
        "",
        "Document blocks:",
    ]
    for block in inspection.blocks:
        if block.is_empty:
            continue
        cues: list[str] = []
        if block.style.is_bold:
            cues.append("bold")
        if block.style.is_italic:
            cues.append("italic")
        if block.style.is_list_item:
            cues.append("list")
        if block.style.has_bottom_border:
            cues.append("border")
        if block.style.font_size_pt is not None:
            cues.append(f"{block.style.font_size_pt}pt")
        if block.style.alignment:
            cues.append(block.style.alignment)
        cue_str = ",".join(cues) if cues else "plain"
        lines.append(
            f"[{block.index}] container={block.container_id} ({block.container_kind}) "
            f"style={cue_str} text={block.text!r}"
        )
    return "\n".join(lines)


def _validate_llm_mapping_response(
    response: LLMSectionMappingResponse,
    inspection: DocumentInspection,
) -> SectionMapping:
    """Validate LLM index/container invariants and convert into a `SectionMapping`."""
    blocks = inspection.blocks
    max_index = len(blocks) - 1
    used_indices: set[int] = set()

    def _require_valid_index(idx: int, slot: str) -> BlockSnapshot:
        if idx < 0 or idx > max_index:
            raise ValueError(f"LLM returned out-of-bounds block index {idx} for {slot}.")
        return blocks[idx]

    def _claim_unique(idx: int, slot: str) -> None:
        if idx in used_indices:
            raise ValueError(f"LLM assigned block index {idx} to conflicting slots ({slot}).")
        used_indices.add(idx)

    name_idx = response.name_block_index
    role_idx = response.target_role_block_index
    langs_idx = response.languages_block_index
    for slot_name, idx in (
        ("name_block_index", name_idx),
        ("target_role_block_index", role_idx),
        ("languages_block_index", langs_idx),
    ):
        if idx is not None:
            _require_valid_index(idx, slot_name)
            _claim_unique(idx, slot_name)

    header_block_indices = list(response.header_block_indices)
    for idx in header_block_indices:
        _require_valid_index(idx, "header_block_indices")
        if idx not in {name_idx, role_idx, langs_idx}:
            _claim_unique(idx, "header_block_indices")

    all_header_ids = list(
        dict.fromkeys(
            [
                idx
                for idx in (name_idx, role_idx, langs_idx, *header_block_indices)
                if idx is not None
            ]
        )
    )
    header_blocks = [blocks[idx] for idx in all_header_ids]
    header = _detect_header_fields(
        header_blocks,
        name_idx=name_idx,
        role_idx=role_idx,
        languages_idx=langs_idx,
    )

    mapped_sections: list[MappedSection] = []
    seen_types: set[SectionType] = set()
    skipped_sections: list[str] = []
    warnings: list[str] = []

    for sec in response.sections:
        label = sec.heading_label.strip().rstrip(":").strip() or sec.section_type
        if sec.section_type == "unknown":
            if sec.heading_block_index is not None:
                _require_valid_index(sec.heading_block_index, "unknown.heading_block_index")
                _claim_unique(sec.heading_block_index, "unknown.heading_block_index")
            for idx in sec.body_block_indices:
                _require_valid_index(idx, "unknown.body_block_indices")
                _claim_unique(idx, "unknown.body_block_indices")
            if label not in skipped_sections:
                skipped_sections.append(label)
            continue

        if sec.section_type not in _CANONICAL_SECTION_TYPES:
            raise ValueError(f"Unsupported section_type '{sec.section_type}' returned by LLM.")

        heading_idx = sec.heading_block_index
        if heading_idx is not None:
            _require_valid_index(heading_idx, f"{sec.section_type}.heading_block_index")
            _claim_unique(heading_idx, f"{sec.section_type}.heading_block_index")

        valid_body: list[BlockSnapshot] = []
        for idx in sec.body_block_indices:
            block = _require_valid_index(idx, f"{sec.section_type}.body_block_indices")
            _claim_unique(idx, f"{sec.section_type}.body_block_indices")
            if not block.is_empty:
                valid_body.append(block)

        if sec.section_type in seen_types:
            if label not in skipped_sections:
                skipped_sections.append(label)
            warnings.append(
                f"Duplicate section '{label}' ({sec.section_type}) skipped; only the first "
                "occurrence is mapped."
            )
            continue

        if not valid_body:
            if label not in skipped_sections:
                skipped_sections.append(label)
            continue

        containers = {b.container_id for b in valid_body}
        if len(containers) != 1:
            raise ValueError(
                f"LLM section '{sec.section_type}' spans multiple containers: {sorted(containers)}."
            )
        body_container_id = next(iter(containers))
        mapped_sections.append(
            MappedSection(
                section_type=sec.section_type,
                heading_label=label,
                heading_block_index=heading_idx,
                body_block_indices=tuple(b.index for b in valid_body),
                body_container_id=body_container_id,
            )
        )
        seen_types.add(sec.section_type)

    if not mapped_sections:
        raise ValueError("LLM mapping returned zero recognizable canonical resume sections.")

    return SectionMapping(
        header=header,
        sections=tuple(mapped_sections),
        skipped_sections=tuple(skipped_sections),
        stripped_unmapped_blocks=0,
        mapping_mode="llm",
        warnings=tuple(warnings),
    )


def detect_section_mapping_with_llm(
    inspection: DocumentInspection,
    provider: LLMProvider,
) -> tuple[SectionMapping, str | None]:
    """Classify the full document using `provider`; return fallback warning on failure."""
    prompt = _build_llm_mapping_prompt(inspection)
    try:
        response = provider.generate_structured(prompt, LLMSectionMappingResponse)
        if not isinstance(response, LLMSectionMappingResponse):
            response = LLMSectionMappingResponse.model_validate(response)
        mapping = _validate_llm_mapping_response(response, inspection)
        return mapping, None
    except (LLMProviderError, ValidationError, ValueError, OSError) as exc:
        safe_reason = _sanitize_error_message(str(exc))
        warning = (
            f"LLM-assisted mapping failed ({safe_reason}); fell back to offline heuristic mapping."
        )
        fallback = detect_section_mapping(inspection)
        return (
            replace(
                fallback,
                mapping_mode="heuristic_fallback",
                warnings=(warning, *fallback.warnings),
            ),
            warning,
        )


def _clone_rpr(r_el: Any | None) -> Any | None:
    if r_el is None:
        return None
    r_pr = r_el.find(f"{_W_TAG}rPr")
    if r_pr is None:
        return None
    return ET.fromstring(ET.tostring(r_pr)) if not hasattr(r_pr, "makeelement") else _deepcopy(r_pr)


def _deepcopy(el: Any) -> Any:
    import copy

    return copy.deepcopy(el)


def _make_run_element(text: str, r_pr: Any | None = None) -> Any:
    r = OxmlElement("w:r")
    if r_pr is not None:
        r.append(_deepcopy(r_pr))
    parts = text.split("\t")
    for idx, part in enumerate(parts):
        if idx > 0:
            r.append(OxmlElement("w:tab"))
        if part:
            t = OxmlElement("w:t")
            if part.startswith(" ") or part.endswith(" ") or "  " in part:
                t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            t.text = part
            r.append(t)
    return r


def _replace_paragraph_runs(p_el: Any, segments: list[tuple[str, Any | None]]) -> None:
    """Replace text runs on `p_el` while preserving `<w:pPr>` and embedded DrawingML/VML runs."""
    preserved: list[Any] = []
    to_remove: list[Any] = []
    for child in list(p_el):
        if child.tag == f"{_W_TAG}pPr":
            continue
        if child.tag == f"{_W_TAG}r" and _run_has_embedded_object(child):
            preserved.append(child)
            continue
        to_remove.append(child)

    for child in to_remove:
        p_el.remove(child)

    for text, r_pr in segments:
        if text:
            p_el.append(_make_run_element(text, r_pr))

    # Re-ensure embedded object runs stay intact at end if any existed.
    for obj_r in preserved:
        if obj_r.getparent() is None:
            p_el.append(obj_r)


def _get_text_runs(p_el: Any) -> list[Any]:
    return [
        r
        for r in _direct_runs(p_el)
        if not _run_has_embedded_object(r) and _run_text(r) != ""
    ]


def _get_primary_rpr(p_el: Any) -> Any | None:
    runs = _get_text_runs(p_el)
    non_ws = [r for r in runs if _run_text(r).strip()]
    target = non_ws[0] if non_ws else (runs[0] if runs else None)
    return _clone_rpr(target)


def _make_control_tag_paragraph(tag: str) -> Any:
    p = OxmlElement("w:p")
    p_pr = OxmlElement("w:pPr")
    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    p_pr.append(spacing)
    p.append(p_pr)
    p.append(_make_run_element(tag))
    return p


def _insert_before(target_el: Any, new_el: Any) -> None:
    target_el.addprevious(new_el)


def _insert_after(target_el: Any, new_el: Any) -> None:
    target_el.addnext(new_el)


def _clear_paragraph_content(p_el: Any) -> None:
    """Empty text runs while preserving `<w:pPr>` and any embedded drawing/object runs."""
    _replace_paragraph_runs(p_el, [])


def _extract_leading_bullet_prefix(p_el: Any, text: str) -> str:
    """Return literal bullet glyph prefix only when paragraph is NOT a Word numbered/list item."""
    p_pr = p_el.find(f"{_W_TAG}pPr")
    has_num = p_pr is not None and p_pr.find(f"{_W_TAG}numPr") is not None
    if has_num:
        return ""
    match = _BULLET_PREFIX_RE.match(text.lstrip())
    if match:
        return match.group(1)
    return ""


def _rewrite_inline_contact_line(p_el: Any, text: str) -> list[str]:
    """Rewrite detected contact tokens in a header line preserving order and separator style."""
    primary_rpr = _get_primary_rpr(p_el)
    raw_tokens = _SEPARATOR_SPLIT_RE.split(text.strip())
    emitted_tags: list[str] = []
    out_parts: list[str] = []
    pending_sep = ""

    for token in raw_tokens:
        if not token:
            continue
        if _SEPARATOR_SPLIT_RE.fullmatch(token):
            pending_sep = token
            continue

        stripped = token.strip()
        replacement: str | None = None
        is_optional_gplay = False
        if _EMAIL_RE.fullmatch(stripped):
            replacement = "{{ basics.email }}"
            emitted_tags.append("basics.email")
        elif _PHONE_RE.fullmatch(stripped):
            replacement = "{{ basics.phone }}"
            emitted_tags.append("basics.phone")
        elif _URL_RE.fullmatch(stripped):
            lower = stripped.lower()
            if "linkedin.com" in lower:
                replacement = "{{ basics.linkedin }}"
                emitted_tags.append("basics.linkedin")
            elif "github.com" in lower:
                replacement = "{{ basics.github }}"
                emitted_tags.append("basics.github")
            elif "play.google.com" in lower:
                replacement = "{{ basics.google_play_dev }}"
                emitted_tags.append("basics.google_play_dev")
                is_optional_gplay = True
        elif _looks_like_location(stripped):
            replacement = "{{ basics.location }}"
            emitted_tags.append("basics.location")
        else:
            # Handle mixed tokens containing embedded email/URL/phone inside plain text.
            sub = stripped
            found_any = False
            if _EMAIL_RE.search(sub):
                sub = _EMAIL_RE.sub("{{ basics.email }}", sub)
                emitted_tags.append("basics.email")
                found_any = True
            if _PHONE_RE.search(sub):
                sub = _PHONE_RE.sub("{{ basics.phone }}", sub)
                emitted_tags.append("basics.phone")
                found_any = True
            for url_match in _URL_RE.finditer(stripped):
                url = url_match.group(0)
                lower = url.lower()
                if "linkedin.com" in lower:
                    sub = sub.replace(url, "{{ basics.linkedin }}")
                    emitted_tags.append("basics.linkedin")
                    found_any = True
                elif "github.com" in lower:
                    sub = sub.replace(url, "{{ basics.github }}")
                    emitted_tags.append("basics.github")
                    found_any = True
                elif "play.google.com" in lower:
                    sub = sub.replace(
                        url,
                        "{% if basics.google_play_dev %}{{ basics.google_play_dev }}{% endif %}",
                    )
                    emitted_tags.append("basics.google_play_dev")
                    found_any = True
            if found_any:
                replacement = sub

        if replacement is None:
            pending_sep = ""
            continue

        if is_optional_gplay:
            if out_parts:
                sep_to_guard = pending_sep or " | "
                out_parts.append(
                    f"{{% if basics.google_play_dev %}}{sep_to_guard}{replacement}{{% endif %}}"
                )
            else:
                out_parts.append(
                    f"{{% if basics.google_play_dev %}}{replacement}{{% endif %}}"
                )
        else:
            if out_parts:
                out_parts.append(pending_sep or " | ")
            out_parts.append(replacement)
        pending_sep = ""

    final_text = "".join(out_parts)
    if final_text:
        _replace_paragraph_runs(p_el, [(final_text, primary_rpr)])
        if emitted_tags == ["basics.google_play_dev"]:
            _insert_before(p_el, _make_control_tag_paragraph("{%p if basics.google_play_dev %}"))
            _insert_after(p_el, _make_control_tag_paragraph("{%p endif %}"))
    return list(dict.fromkeys(emitted_tags))


def _looks_like_role_header(block: BlockSnapshot) -> bool:
    if block.style.is_list_item:
        return False
    text = block.text.strip()
    if _DATE_RANGE_RE.search(text) or "\t" in text or block.style.has_right_tab_stop:
        return True
    if " — " in text or " - " in text or " | " in text:
        return True
    return block.style.is_bold and len(text.split()) <= 14


def _looks_like_company_context(block: BlockSnapshot) -> bool:
    if block.style.is_list_item:
        return False
    text = block.text.strip()
    if _DATE_RANGE_RE.search(text) or "\t" in text:
        return False
    return block.style.is_italic or (
        block.style.font_size_pt is not None and block.style.font_size_pt <= 9.5
    )


def _date_and_lead_rprs(p_el: Any) -> tuple[Any | None, Any | None, Any | None]:
    """Extract `(lead_bold_rpr, middle_rpr, date_rpr)` from a header-like entry paragraph."""
    runs = _get_text_runs(p_el)
    if not runs:
        return None, None, None
    lead_rpr = _clone_rpr(runs[0])
    middle_rpr = _clone_rpr(runs[1]) if len(runs) >= 2 else lead_rpr
    date_rpr = _clone_rpr(runs[-1]) if len(runs) >= 2 else middle_rpr
    for r_el in runs:
        txt = _run_text(r_el)
        if _DATE_RANGE_RE.search(txt):
            date_rpr = _clone_rpr(r_el)
            break
    return lead_rpr, middle_rpr, date_rpr


def _make_styled_bullet_clone(source_p_el: Any, text: str) -> Any:
    """Create a sibling bullet `<w:p>` cloned from `source_p_el`'s formatting."""
    cloned = _deepcopy(source_p_el)
    p_pr = cloned.find(f"{_W_TAG}pPr")
    if p_pr is None:
        p_pr = OxmlElement("w:pPr")
        cloned.insert(0, p_pr)
    ind = p_pr.find(f"{_W_TAG}ind")
    if ind is None:
        ind = OxmlElement("w:ind")
        p_pr.append(ind)
        ind.set(qn("w:left"), "317")
        ind.set(qn("w:hanging"), "202")
    _replace_paragraph_runs(cloned, [(text, _get_primary_rpr(source_p_el))])
    return cloned


def build_template_bytes(
    sample_path: Path,
    mapping: SectionMapping,
    inspection: DocumentInspection,
) -> tuple[bytes, tuple[str, ...], tuple[str, ...], int]:
    """Mutate an in-memory clone of `sample_path` into a docxtpl template.

    Returns `(template_bytes, detected_sections, mapped_tags, stripped_unmapped_blocks)`.
    """
    raw_bytes = _read_and_validate_sample_bytes(sample_path)
    doc = Document(BytesIO(raw_bytes))
    live_list = _iter_live_paragraphs(doc.element.body)
    blocks = inspection.blocks
    if len(live_list) != len(blocks):
        raise TemplateImportError(
            "Sample DOCX structure changed unexpectedly between inspection and template generation."
        )

    keep_indices: set[int] = set()
    detected_sections: list[str] = []
    mapped_tags: list[str] = []

    def _add_tag(tag: str) -> None:
        if tag not in mapped_tags:
            mapped_tags.append(tag)

    # 1. Header rewriting (strictly detected fields only).
    hdr = mapping.header
    header_used = False
    if hdr.name_block_index is not None:
        lp = live_list[hdr.name_block_index]
        _replace_paragraph_runs(lp.element, [("{{ basics.name }}", _get_primary_rpr(lp.element))])
        keep_indices.add(lp.index)
        _add_tag("basics.name")
        header_used = True

    if hdr.target_role_block_index is not None:
        lp = live_list[hdr.target_role_block_index]
        _replace_paragraph_runs(lp.element, [("{{ target_role }}", _get_primary_rpr(lp.element))])
        _insert_before(lp.element, _make_control_tag_paragraph("{%p if target_role %}"))
        _insert_after(lp.element, _make_control_tag_paragraph("{%p endif %}"))
        keep_indices.add(lp.index)
        _add_tag("target_role")
        header_used = True

    for idx in hdr.inline_contact_block_indices:
        lp = live_list[idx]
        emitted = _rewrite_inline_contact_line(lp.element, blocks[idx].text)
        if emitted:
            keep_indices.add(lp.index)
            for tag in emitted:
                _add_tag(tag)
            header_used = True

    if hdr.languages_block_index is not None:
        lp = live_list[hdr.languages_block_index]
        lang_match = _LANGUAGES_PREFIX_RE.match(blocks[hdr.languages_block_index].text.strip())
        prefix = lang_match.group(1) if lang_match else "Languages: "
        _replace_paragraph_runs(
            lp.element,
            [
                (
                    f"{prefix}{{{{ basics.languages_spoken | join(', ') }}}}",
                    _get_primary_rpr(lp.element),
                )
            ],
        )
        _insert_before(lp.element, _make_control_tag_paragraph("{%p if basics.languages_spoken %}"))
        _insert_after(lp.element, _make_control_tag_paragraph("{%p endif %}"))
        keep_indices.add(lp.index)
        _add_tag("basics.languages_spoken")
        header_used = True

    if header_used:
        detected_sections.append("header")

    # 2. Body sections rewriting (1 styled prototype per repeating section).
    for sec in mapping.sections:
        detected_sections.append(sec.section_type)
        heading_lp = (
            live_list[sec.heading_block_index] if sec.heading_block_index is not None else None
        )
        same_container = (
            heading_lp is not None and heading_lp.container_id == sec.body_container_id
        )
        if heading_lp is not None:
            keep_indices.add(heading_lp.index)

        body_blocks = [blocks[i] for i in sec.body_block_indices]
        first_block = body_blocks[0]
        first_lp = live_list[first_block.index]

        if sec.section_type == "summary":
            keep_indices.add(first_lp.index)
            _replace_paragraph_runs(
                first_lp.element,
                [("{{ summary }}", _get_primary_rpr(first_lp.element))],
            )
            _add_tag("summary")

        elif sec.section_type == "skills":
            keep_indices.add(first_lp.index)
            runs = _get_text_runs(first_lp.element)
            if ":" in first_block.text:
                cat_rpr = _clone_rpr(runs[0]) if runs else _get_primary_rpr(first_lp.element)
                val_rpr = (
                    _clone_rpr(runs[1])
                    if len(runs) >= 2
                    else _get_primary_rpr(first_lp.element)
                )
                _replace_paragraph_runs(
                    first_lp.element,
                    [("{{ category }}: ", cat_rpr), ("{{ items | join(', ') }}", val_rpr)],
                )
            else:
                _replace_paragraph_runs(
                    first_lp.element,
                    [
                        (
                            "{{ category }}: {{ items | join(', ') }}",
                            _get_primary_rpr(first_lp.element),
                        )
                    ],
                )
            for_open = _make_control_tag_paragraph("{%p for category, items in skills.items() %}")
            for_close = _make_control_tag_paragraph("{%p endfor %}")
            _insert_before(first_lp.element, for_open)
            _insert_after(first_lp.element, for_close)
            if same_container and heading_lp is not None:
                _insert_before(heading_lp.element, _make_control_tag_paragraph("{%p if skills %}"))
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            else:
                _insert_before(for_open, _make_control_tag_paragraph("{%p if skills %}"))
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            _add_tag("skills")

        elif sec.section_type == "experience":
            keep_indices.add(first_lp.index)
            lead_rpr, mid_rpr, date_rpr = _date_and_lead_rprs(first_lp.element)
            use_tab = "\t" in first_block.text or first_block.style.has_right_tab_stop
            date_sep = "\t" if use_tab else " | "
            _replace_paragraph_runs(
                first_lp.element,
                [
                    ("{{ exp.role }}", lead_rpr),
                    (" — {{ exp.company }} | {{ exp.location }}", mid_rpr),
                    (f"{date_sep}{{{{ exp.dates }}}}", date_rpr),
                ],
            )

            ctx_lp: _LiveParagraph | None = None
            bullet_lp: _LiveParagraph | None = None
            bullet_block: BlockSnapshot | None = None
            for candidate in body_blocks[1:]:
                if candidate.style.is_list_item:
                    bullet_block = candidate
                    bullet_lp = live_list[candidate.index]
                    break
                if ctx_lp is None and _looks_like_company_context(candidate):
                    ctx_lp = live_list[candidate.index]
                    continue
                if _looks_like_role_header(candidate):
                    break

            for_open = _make_control_tag_paragraph("{%p for exp in experience %}")
            _insert_before(first_lp.element, for_open)
            anchor_end = first_lp.element

            if ctx_lp is not None:
                keep_indices.add(ctx_lp.index)
                _replace_paragraph_runs(
                    ctx_lp.element,
                    [("{{ exp.company_context }}", _get_primary_rpr(ctx_lp.element))],
                )
                ctx_open = _make_control_tag_paragraph("{%p if exp.company_context %}")
                ctx_close = _make_control_tag_paragraph("{%p endif %}")
                _insert_before(ctx_lp.element, ctx_open)
                _insert_after(ctx_lp.element, ctx_close)
                anchor_end = ctx_close

            if bullet_lp is not None and bullet_block is not None:
                keep_indices.add(bullet_lp.index)
                prefix = _extract_leading_bullet_prefix(bullet_lp.element, bullet_block.text)
                _replace_paragraph_runs(
                    bullet_lp.element,
                    [(f"{prefix}{{{{ bullet }}}}", _get_primary_rpr(bullet_lp.element))],
                )
                b_open = _make_control_tag_paragraph("{%p for bullet in exp.bullets %}")
                b_close = _make_control_tag_paragraph("{%p endfor %}")
                _insert_before(bullet_lp.element, b_open)
                _insert_after(bullet_lp.element, b_close)
                anchor_end = b_close
            else:
                synth_bullet = _make_styled_bullet_clone(first_lp.element, "{{ bullet }}")
                b_open = _make_control_tag_paragraph("{%p for bullet in exp.bullets %}")
                b_close = _make_control_tag_paragraph("{%p endfor %}")
                _insert_after(anchor_end, b_open)
                _insert_after(b_open, synth_bullet)
                _insert_after(synth_bullet, b_close)
                anchor_end = b_close

            for_close = _make_control_tag_paragraph("{%p endfor %}")
            _insert_after(anchor_end, for_close)
            if same_container and heading_lp is not None:
                _insert_before(
                    heading_lp.element, _make_control_tag_paragraph("{%p if experience %}")
                )
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            else:
                _insert_before(for_open, _make_control_tag_paragraph("{%p if experience %}"))
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            _add_tag("experience")

        elif sec.section_type == "projects":
            keep_indices.add(first_lp.index)
            runs = _get_text_runs(first_lp.element)
            name_rpr = _clone_rpr(runs[0]) if runs else _get_primary_rpr(first_lp.element)
            rest_rpr = (
                _clone_rpr(runs[1]) if len(runs) >= 2 else _get_primary_rpr(first_lp.element)
            )
            desc_lp: _LiveParagraph | None = None
            if len(body_blocks) >= 2:
                second = body_blocks[1]
                # Treat the second paragraph as project description when it doesn't look like
                # a separate bold project title line matching block 1.
                if not (
                    second.style.is_bold
                    and not first_block.style.is_italic
                    and "(" in second.text
                ):
                    desc_lp = live_list[second.index]

            for_open = _make_control_tag_paragraph("{%p for proj in projects %}")
            _insert_before(first_lp.element, for_open)
            if desc_lp is not None:
                keep_indices.add(desc_lp.index)
                _replace_paragraph_runs(
                    first_lp.element,
                    [
                        ("{{ proj.name }}", name_rpr),
                        (
                            " ({{ proj.type }}){% if proj.link %} | {{ proj.link }}{% endif %}",
                            rest_rpr,
                        ),
                    ],
                )
                _replace_paragraph_runs(
                    desc_lp.element,
                    [
                        (
                            "{{ proj.summary }}"
                            "{% if proj.tech_stack %} (Tech: {{ proj.tech_stack | join(', ') }})"
                            "{% endif %}",
                            _get_primary_rpr(desc_lp.element),
                        )
                    ],
                )
                anchor_end = desc_lp.element
            else:
                _replace_paragraph_runs(
                    first_lp.element,
                    [
                        ("{{ proj.name }}", name_rpr),
                        (
                            " ({{ proj.type }}){% if proj.link %} | {{ proj.link }}{% endif %}"
                            ": {{ proj.summary }}"
                            "{% if proj.tech_stack %} (Tech: {{ proj.tech_stack | join(', ') }})"
                            "{% endif %}",
                            rest_rpr,
                        ),
                    ],
                )
                anchor_end = first_lp.element

            for_close = _make_control_tag_paragraph("{%p endfor %}")
            _insert_after(anchor_end, for_close)
            if same_container and heading_lp is not None:
                _insert_before(
                    heading_lp.element, _make_control_tag_paragraph("{%p if projects %}")
                )
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            else:
                _insert_before(for_open, _make_control_tag_paragraph("{%p if projects %}"))
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            _add_tag("projects")

        elif sec.section_type == "education":
            keep_indices.add(first_lp.index)
            lead_rpr, mid_rpr, date_rpr = _date_and_lead_rprs(first_lp.element)
            use_tab = "\t" in first_block.text or first_block.style.has_right_tab_stop
            date_sep = "\t" if use_tab else " | "
            _replace_paragraph_runs(
                first_lp.element,
                [
                    ("{{ edu.degree }}", lead_rpr),
                    (" — {{ edu.institution }}, {{ edu.location }}", mid_rpr),
                    (f"{date_sep}{{{{ edu.dates }}}}", date_rpr),
                ],
            )
            for_open = _make_control_tag_paragraph("{%p for edu in education %}")
            for_close = _make_control_tag_paragraph("{%p endfor %}")
            _insert_before(first_lp.element, for_open)
            _insert_after(first_lp.element, for_close)
            if same_container and heading_lp is not None:
                _insert_before(
                    heading_lp.element, _make_control_tag_paragraph("{%p if education %}")
                )
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            else:
                _insert_before(for_open, _make_control_tag_paragraph("{%p if education %}"))
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            _add_tag("education")

        elif sec.section_type == "certifications":
            keep_indices.add(first_lp.index)
            prefix = _extract_leading_bullet_prefix(first_lp.element, first_block.text)
            _replace_paragraph_runs(
                first_lp.element,
                [(f"{prefix}{{{{ cert }}}}", _get_primary_rpr(first_lp.element))],
            )
            for_open = _make_control_tag_paragraph("{%p for cert in certifications %}")
            for_close = _make_control_tag_paragraph("{%p endfor %}")
            _insert_before(first_lp.element, for_open)
            _insert_after(first_lp.element, for_close)
            if same_container and heading_lp is not None:
                _insert_before(
                    heading_lp.element, _make_control_tag_paragraph("{%p if certifications %}")
                )
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            else:
                _insert_before(for_open, _make_control_tag_paragraph("{%p if certifications %}"))
                _insert_after(for_close, _make_control_tag_paragraph("{%p endif %}"))
            _add_tag("certifications")

    # 3. Strip unmapped/duplicate paragraphs while keeping at least one <w:p> inside every
    # <w:tc> table cell and <w:txbxContent> text box (OOXML non-empty container invariant).
    stripped_unmapped_blocks = 0
    for lp in live_list:
        if lp.index in keep_indices:
            continue
        is_non_empty = not blocks[lp.index].is_empty
        parent = lp.parent
        p_el = lp.element
        if lp.container_kind in {"table", "textbox"}:
            p_siblings = [child for child in parent if child.tag == f"{_W_TAG}p"]
            if len(p_siblings) <= 1:
                _clear_paragraph_content(p_el)
                if is_non_empty:
                    stripped_unmapped_blocks += 1
                continue
        if p_el.getparent() is parent:
            parent.remove(p_el)
            if is_non_empty:
                stripped_unmapped_blocks += 1

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue(), tuple(detected_sections), tuple(mapped_tags), stripped_unmapped_blocks


def _load_example_profile(example_profile_path: Path | None = None) -> MasterProfile:
    """Resolve `data/master_profile.example.json` locally first, then bundled starter copy."""
    raw_text: str | None = None
    source_desc = ""
    if example_profile_path is not None:
        if not example_profile_path.is_file():
            raise TemplateImportError(f"Example profile not found: {example_profile_path}")
        raw_text = example_profile_path.read_text(encoding="utf-8")
        source_desc = str(example_profile_path)
    elif DEFAULT_EXAMPLE_PROFILE_PATH.is_file():
        raw_text = DEFAULT_EXAMPLE_PROFILE_PATH.read_text(encoding="utf-8")
        source_desc = str(DEFAULT_EXAMPLE_PROFILE_PATH)
    else:
        bundled = resources.files("resume_forge.starter").joinpath("master_profile.example.json")
        if bundled.is_file():
            raw_text = bundled.read_text(encoding="utf-8")
            source_desc = "bundled resume_forge.starter/master_profile.example.json"

    if raw_text is None:
        raise TemplateImportError(
            "Example profile not found locally (data/master_profile.example.json) or in bundled "
            "package resources."
        )

    try:
        return MasterProfile.model_validate_json(raw_text)
    except ValidationError as exc:
        details = "\n".join(f"  - {line}" for line in format_pydantic_errors(exc))
        raise TemplateImportError(f"Invalid example profile ({source_desc}):\n{details}") from exc


def _build_minimal_optional_resume(base: TailoredResume) -> TailoredResume:
    """Construct a minimal-optional `TailoredResume` variant to verify conditional guards."""
    basics = base.basics.model_copy(
        update={"google_play_dev": None, "languages_spoken": []}
    )
    experience = [
        TailoredExperienceEntry(
            id=entry.id,
            role=entry.role,
            company=entry.company,
            company_context=None,
            location=entry.location,
            dates=entry.dates,
            bullets=list(entry.bullets),
        )
        for entry in base.experience[:1]
    ]
    projects: list[TailoredProjectEntry] = []
    return TailoredResume(
        basics=basics,
        summary=base.summary,
        skills=dict(base.skills),
        experience=experience,
        projects=projects,
        education=list(base.education[:1]),
        certifications=[],
        target_role=None,
        summary_angle=None,
        notes=[],
    )


def _context_contains_literal_none(value: Any) -> bool:
    if isinstance(value, str):
        return bool(re.search(r"\bNone\b", value))
    if isinstance(value, dict):
        return any(_context_contains_literal_none(v) for v in value.values())
    if isinstance(value, list):
        return any(_context_contains_literal_none(v) for v in value)
    return False


def _has_rendered_literal_none(doc_bytes: bytes) -> bool:
    with zipfile.ZipFile(BytesIO(doc_bytes)) as archive:
        for name in archive.namelist():
            if not _PART_SCAN_PATTERN.match(name):
                continue
            root = ET.fromstring(archive.read(name))
            for paragraph in root.iter(f"{_W_TAG}p"):
                text = "".join(node.text or "" for node in paragraph.iter(f"{_W_TAG}t"))
                if re.search(r"\bNone\b", text):
                    return True
    return False


def self_check_template_bytes(
    template_bytes: bytes,
    example_profile: MasterProfile | None = None,
) -> None:
    """Verify template renders cleanly in memory with zero unrendered markers or literal `None`."""
    profile = example_profile if example_profile is not None else _load_example_profile()
    try:
        full_resume = master_profile_to_tailored(profile)
    except RenderError as exc:
        raise TemplateImportError(f"Self-check could not prepare example profile: {exc}") from exc

    minimal_resume = _build_minimal_optional_resume(full_resume)
    checks = (
        ("example profile", build_render_context(full_resume)),
        ("minimal optional profile", build_render_context(minimal_resume)),
    )
    jinja_env = jinja2.Environment(autoescape=True, undefined=jinja2.StrictUndefined)

    for label, context in checks:
        try:
            doc = DocxTemplate(BytesIO(template_bytes))
            doc.render(context, jinja_env=jinja_env)
            buffer = BytesIO()
            doc.save(buffer)
        except Exception as exc:
            raise TemplateImportError(
                f"Template self-check render failed ({label}): {exc}"
            ) from exc

        rendered_bytes = buffer.getvalue()
        try:
            marker_hits = find_unrendered_marker_locations(rendered_bytes)
        except RenderError as exc:
            raise TemplateImportError(
                f"Template self-check marker scan failed ({label}): {exc}"
            ) from exc

        if marker_hits:
            formatted = ", ".join(f"{part}: {token}" for part, token in marker_hits)
            raise TemplateImportError(
                f"Template self-check detected unrendered Jinja2 markers ({label}): {formatted}"
            )

        if not _context_contains_literal_none(context) and _has_rendered_literal_none(
            rendered_bytes
        ):
            raise TemplateImportError(
                f"Template self-check detected literal 'None' in rendered output ({label})."
            )


def _write_bytes_atomic(output_path: Path, data: bytes) -> None:
    """Write `data` atomically to `output_path` via sibling temp file and `os.replace`."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=output_path.parent,
            prefix=".import-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, output_path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def import_template(
    sample_path: Path,
    output_path: Path | None = None,
    *,
    provider: str | None = None,
    model: str | None = None,
    force: bool = False,
    llm_provider: LLMProvider | None = None,
    example_profile_path: Path | None = None,
) -> TemplateImportResult:
    """Import a sample DOCX resume into an ATS-validated docxtpl template atomically."""
    normalized_provider: str | None = None
    if provider is not None:
        normalized_provider = provider.strip().lower()
        if normalized_provider not in SUPPORTED_PROVIDERS:
            supported = ", ".join(SUPPORTED_PROVIDERS)
            raise TemplateImportError(
                f"Unsupported provider '{provider}'. Choose one of: {supported}."
            )
    if model is not None and normalized_provider is None and llm_provider is None:
        raise TemplateImportError(
            "Option --model requires --provider (local, gemini, openai, or anthropic)."
        )

    # Validate sample archive before resolving overwrite/LLM calls.
    _read_and_validate_sample_bytes(sample_path)

    resolved_output = (
        output_path
        if output_path is not None
        else DEFAULT_TEMPLATES_DIR / f"{sample_path.stem}.docx"
    )
    if resolved_output.exists():
        if resolved_output.is_dir():
            raise TemplateImportError(
                f"Output path is a directory, expected a .docx file: {resolved_output}"
            )
        if not force:
            raise TemplateImportError(
                f"Output template already exists: {resolved_output}. "
                "Pass --force to overwrite or choose another --output path."
            )

    inspection = inspect_sample_docx(sample_path)

    extra_warnings: list[str] = list(inspection.info_notices)
    if llm_provider is not None:
        mapping, _ = detect_section_mapping_with_llm(inspection, llm_provider)
    elif normalized_provider is not None:
        try:
            resolved_provider = create_provider(provider_name=normalized_provider, model=model)
        except LLMProviderError as exc:
            safe_reason = _sanitize_error_message(str(exc))
            warn_msg = (
                f"LLM provider '{normalized_provider}' unavailable ({safe_reason}); "
                "fell back to offline heuristic mapping."
            )
            fallback = detect_section_mapping(inspection)
            mapping = replace(
                fallback,
                mapping_mode="heuristic_fallback",
                warnings=(warn_msg, *fallback.warnings),
            )
        else:
            mapping, _ = detect_section_mapping_with_llm(inspection, resolved_provider)
    else:
        mapping = detect_section_mapping(inspection)

    template_bytes, detected_sections, mapped_tags, stripped_count = build_template_bytes(
        sample_path, mapping, inspection
    )
    mapping = replace(mapping, stripped_unmapped_blocks=stripped_count)

    combined_warnings = list(mapping.warnings) + extra_warnings
    if stripped_count > 0 and (inspection.ats_warnings or mapping.skipped_sections):
        combined_warnings.append(
            f"Stripped {stripped_count} unmapped or duplicate sample paragraph(s) so personal "
            "sample text is not carried into the template."
        )

    example_profile = _load_example_profile(example_profile_path)
    self_check_template_bytes(template_bytes, example_profile=example_profile)

    test_command = f"uv run resume-forge render --template {resolved_output}"

    if inspection.ats_warnings and not force:
        blocked_result = TemplateImportResult(
            sample_path=sample_path,
            output_path=resolved_output,
            mapping_mode=mapping.mapping_mode,
            detected_sections=detected_sections,
            mapped_tags=mapped_tags,
            skipped_sections=mapping.skipped_sections,
            ats_warnings=inspection.ats_warnings,
            warnings=tuple(combined_warnings),
            self_check_passed=True,
            wrote_output=False,
            test_command=test_command,
        )
        raise TemplateATSBlockedError(
            f"ATS-safety warnings detected in '{sample_path}'. Nothing was written. "
            "Re-run with --force to write despite ATS layout warnings.",
            result=blocked_result,
        )

    _write_bytes_atomic(resolved_output, template_bytes)
    return TemplateImportResult(
        sample_path=sample_path,
        output_path=resolved_output,
        mapping_mode=mapping.mapping_mode,
        detected_sections=detected_sections,
        mapped_tags=mapped_tags,
        skipped_sections=mapping.skipped_sections,
        ats_warnings=inspection.ats_warnings,
        warnings=tuple(combined_warnings),
        self_check_passed=True,
        wrote_output=True,
        test_command=test_command,
    )
