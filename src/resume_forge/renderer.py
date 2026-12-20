"""Deterministic profile-to-resume conversion, input loading, and DOCX rendering."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from copy import deepcopy
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Literal

import jinja2
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.parts.hdrftr import FooterPart, HeaderPart
from docxtpl import DocxTemplate
from pydantic import ValidationError

from resume_forge.schema import (
    EducationEntry,
    MasterProfile,
    TailoredBasics,
    TailoredExperienceEntry,
    TailoredProjectEntry,
    TailoredResume,
)
from resume_forge.validator import format_pydantic_errors

SourceKind = Literal["master_profile", "tailored_resume"]

_MASTER_PROFILE_DISCRIMINATOR_KEYS = frozenset(
    {"meta", "summary_pool", "skills_pool", "experience_pool"}
)
_WORD_XML_PART_PATTERN = re.compile(
    r"^word/(document\d*|header\d*|footer\d*|footnotes\d*|endnotes\d*)\.xml$"
)
_UNRENDERED_MARKER_PATTERN = re.compile(r"\{\{.*?\}\}|\{%.*?%\}|\{\{|\}\}|\{%|%\}")
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_XML_SPACE_ATTR = "{http://www.w3.org/XML/1998/namespace}space"
_URL_PATTERN = re.compile(r"(?<![A-Za-z0-9+@.-])https?://[^\s<>\"'{}|\\^\[\]`]+")
_TRAILING_URL_PUNCT = frozenset(".,;:!?")
_TAG_P = qn("w:p")
_TAG_R = qn("w:r")
_TAG_RPR = qn("w:rPr")
_TAG_T = qn("w:t")
_TAG_HYPERLINK = qn("w:hyperlink")
_ATTR_R_ID = qn("r:id")

def format_skill_category(key: str) -> str:
    """Convert a snake_case skill category key into Title Case, passing pre-cased keys verbatim."""
    stripped = key.strip()
    if not stripped:
        return stripped
    if "_" not in stripped and (
        any(ch.isupper() for ch in stripped) or " " in stripped or "&" in stripped
    ):
        return stripped

    raw_tokens = [part for part in stripped.split("_") if part]
    if not raw_tokens:
        return stripped

    formatted: list[str] = []
    for token in raw_tokens:
        if token.lower() == "and":
            formatted.append("&")
        elif "/" in token:
            formatted.append("/".join(part.capitalize() for part in token.split("/")))
        else:
            formatted.append(token.lower().capitalize())

    cleaned: list[str] = []
    for item in formatted:
        if item == "&" and (not cleaned or cleaned[-1] == "&"):
            continue
        cleaned.append(item)
    if cleaned and cleaned[-1] == "&":
        cleaned.pop()

    return " ".join(cleaned) if cleaned else stripped


class RenderError(Exception):
    """Raised when resume conversion, input loading, or DOCX rendering fails."""


@dataclass(frozen=True)
class RenderResult:
    """Outcome metadata produced by a successful resume rendering operation."""

    output_path: Path
    source_kind: SourceKind
    resume: TailoredResume


def master_profile_to_tailored(profile: MasterProfile) -> TailoredResume:
    """Deterministically convert a MasterProfile into a render-ready TailoredResume."""
    if not profile.summary_pool:
        raise RenderError(
            "Cannot render MasterProfile: summary_pool is empty; at least one summary is required."
        )

    summary_angle, summary_text = next(iter(profile.summary_pool.items()))
    target_role = next(
        (title.strip() for title in profile.basics.target_titles if title.strip()),
        None,
    )

    basics_payload = {
        field_name: getattr(profile.basics, field_name)
        for field_name in TailoredBasics.model_fields
    }

    experience = [
        TailoredExperienceEntry(
            id=entry.id,
            role=entry.role,
            company=entry.company,
            company_context=entry.company_context,
            location=entry.location,
            dates=entry.dates,
            bullets=[bullet.text for bullet in entry.bullets],
        )
        for entry in profile.experience_pool
    ]

    projects = [
        TailoredProjectEntry(
            id=project.id,
            name=project.name,
            type=project.type,
            link=project.link,
            tech_stack=list(project.tech_stack),
            summary=project.summary,
        )
        for project in profile.projects_pool
        if project.include_by_default
    ]

    education = [
        EducationEntry.model_validate(edu.model_dump())
        for edu in profile.education
        if edu.include_by_default
    ]

    skills: dict[str, list[str]] = {}
    for category, items in profile.skills_pool.items():
        label = format_skill_category(category)
        skills.setdefault(label, []).extend(items)

    try:
        return TailoredResume(
            basics=TailoredBasics.model_validate(basics_payload),
            summary=summary_text,
            skills=skills,
            experience=experience,
            projects=projects,
            education=education,
            certifications=list(profile.certifications),
            target_role=target_role,
            summary_angle=summary_angle,
            notes=[],
        )
    except ValidationError as exc:
        details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
        raise RenderError(f"Failed to convert MasterProfile to TailoredResume:\n{details}") from exc


def build_render_context(resume: TailoredResume) -> dict[str, Any]:
    """Serialize a TailoredResume into a plain template context dictionary."""
    context = resume.model_dump(mode="json")
    formatted_skills: dict[str, list[str]] = {}
    for category, items in context["skills"].items():
        label = format_skill_category(category)
        formatted_skills.setdefault(label, []).extend(items)
    context["skills"] = formatted_skills
    languages = context["basics"].get("languages_spoken", [])
    context["basics"]["languages_display"] = ", ".join(languages)
    return context


def load_resume_input(path: Path) -> tuple[TailoredResume, SourceKind]:
    """Load, validate, and normalize a MasterProfile or TailoredResume JSON file."""
    if not path.exists():
        raise RenderError(f"Input file not found: {path}")
    if path.is_dir():
        raise RenderError(f"Input path is a directory, expected a JSON file: {path}")

    try:
        raw_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise RenderError(f"Input file is not valid UTF-8 ({path}): {exc}") from exc
    except OSError as exc:
        raise RenderError(f"Unable to read input file ({path}): {exc}") from exc

    if not raw_text.strip():
        raise RenderError(f"Input file is empty: {path}")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise RenderError(
            f"Invalid JSON in {path} (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc

    if not isinstance(payload, dict):
        raise RenderError(
            f"Invalid input in {path}: Expected a JSON object matching "
            "MasterProfile or TailoredResume."
        )

    is_master = any(key in payload for key in _MASTER_PROFILE_DISCRIMINATOR_KEYS)
    if is_master:
        try:
            profile = MasterProfile.model_validate(payload)
        except ValidationError as exc:
            details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
            raise RenderError(f"Invalid MasterProfile in {path}:\n{details}") from exc
        return master_profile_to_tailored(profile), "master_profile"

    try:
        resume = TailoredResume.model_validate(payload)
    except ValidationError as exc:
        details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
        raise RenderError(f"Invalid TailoredResume in {path}:\n{details}") from exc
    return resume, "tailored_resume"


def find_unrendered_marker_locations(doc_bytes: bytes) -> list[tuple[str, str]]:
    """Scan rendered DOCX XML parts and return unique (part_name, marker_token) pairs."""
    occurrences: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    try:
        archive_ctx = zipfile.ZipFile(BytesIO(doc_bytes))
    except zipfile.BadZipFile as exc:
        raise RenderError(f"Rendered output is not a valid .docx archive: {exc}") from exc

    with archive_ctx as archive:
        for name in archive.namelist():
            if not _WORD_XML_PART_PATTERN.match(name):
                continue
            try:
                root = ET.fromstring(archive.read(name))
            except ET.ParseError as exc:
                raise RenderError(f"Rendered DOCX XML part '{name}' is malformed: {exc}") from exc

            for paragraph in root.iter(f"{_W_NS}p"):
                text = "".join(node.text or "" for node in paragraph.iter(f"{_W_NS}t"))
                if not text:
                    continue
                for match in _UNRENDERED_MARKER_PATTERN.finditer(text):
                    token = match.group(0)
                    key = (name, token)
                    if key not in seen:
                        seen.add(key)
                        occurrences.append(key)

    return occurrences


def find_unrendered_markers(doc_bytes: bytes) -> list[str]:
    """Scan rendered DOCX XML parts for any leftover Jinja2 template markers."""
    markers: list[str] = []
    seen: set[str] = set()
    for _, token in find_unrendered_marker_locations(doc_bytes):
        if token not in seen:
            seen.add(token)
            markers.append(token)
    return markers


def _trim_url_end(raw_url: str) -> str:
    """Strip trailing sentence punctuation and unmatched closing brackets/parens from a URL."""
    url = raw_url
    while url:
        last = url[-1]
        if (
            last in _TRAILING_URL_PUNCT
            or (last == ")" and url.count(")") > url.count("("))
            or (last == "]" and url.count("]") > url.count("["))
        ):
            url = url[:-1]
        else:
            break
    if url in {"http://", "https://"}:
        return ""
    return url


def _find_url_spans(text: str) -> list[tuple[int, int, str]]:
    """Return non-overlapping (start, end, url) spans for plain-text HTTP/HTTPS URLs."""
    spans: list[tuple[int, int, str]] = []
    for match in _URL_PATTERN.finditer(text):
        cleaned = _trim_url_end(match.group(0))
        if cleaned:
            start = match.start()
            spans.append((start, start + len(cleaned), cleaned))
    return spans


def _is_plain_text_run(elm: Any) -> bool:
    """Return True when a `<w:r>` element contains only optional `<w:rPr>` and `<w:t>` nodes."""
    if elm.tag != _TAG_R:
        return False
    return all(child.tag in (_TAG_RPR, _TAG_T) for child in elm)


def _make_text_run(text: str, rpr_template: Any | None) -> Any:
    """Build a `<w:r>` node with a deep copy of `rpr_template` and `text`."""
    run = OxmlElement("w:r")
    if rpr_template is not None:
        run.append(deepcopy(rpr_template))
    t_elm = OxmlElement("w:t")
    t_elm.text = text
    if text != text.strip():
        t_elm.set(_XML_SPACE_ATTR, "preserve")
    run.append(t_elm)
    return run


def _build_segment_runs(
    run_entries: list[tuple[int, int, str, Any | None]],
    seg_start: int,
    seg_end: int,
) -> list[Any]:
    """Materialize `<w:r>` nodes for `[seg_start, seg_end)` preserving original `<w:rPr>`."""
    built: list[Any] = []
    for r_start, r_end, r_text, rpr in run_entries:
        ov_start = max(seg_start, r_start)
        ov_end = min(seg_end, r_end)
        if ov_start >= ov_end:
            continue
        piece = r_text[ov_start - r_start : ov_end - r_start]
        if piece:
            built.append(_make_text_run(piece, rpr))
    return built


def _hyperlink_run_group(p_elm: Any, group: list[Any], part: Any) -> None:
    """Replace URL spans inside a contiguous plain-text `<w:r>` group with `<w:hyperlink>`."""
    run_entries: list[tuple[int, int, str, Any | None]] = []
    cursor = 0
    for r_elm in group:
        r_text = "".join(t.text or "" for t in r_elm.findall(_TAG_T))
        rpr = r_elm.find(_TAG_RPR)
        run_entries.append((cursor, cursor + len(r_text), r_text, rpr))
        cursor += len(r_text)

    combined = "".join(entry[2] for entry in run_entries)
    spans = _find_url_spans(combined)
    if not spans:
        return

    replacements: list[Any] = []
    pos = 0
    for url_start, url_end, url in spans:
        if pos < url_start:
            replacements.extend(_build_segment_runs(run_entries, pos, url_start))
        hl_runs = _build_segment_runs(run_entries, url_start, url_end)
        if hl_runs:
            rid = part.relate_to(url, RT.HYPERLINK, is_external=True)
            hl_elm = OxmlElement("w:hyperlink")
            hl_elm.set(_ATTR_R_ID, rid)
            for hl_run in hl_runs:
                hl_elm.append(hl_run)
            replacements.append(hl_elm)
        pos = url_end

    if pos < len(combined):
        replacements.extend(_build_segment_runs(run_entries, pos, len(combined)))

    insert_idx = p_elm.index(group[0])
    for r_elm in group:
        p_elm.remove(r_elm)
    for offset, node in enumerate(replacements):
        p_elm.insert(insert_idx + offset, node)


def _hyperlink_paragraph(p_elm: Any, part: Any) -> None:
    """Convert plain-text HTTP/HTTPS URLs inside direct `<w:r>` children of `p_elm`."""
    groups: list[list[Any]] = []
    current: list[Any] = []
    for child in list(p_elm):
        if child.tag == _TAG_HYPERLINK:
            if current:
                groups.append(current)
                current = []
            continue
        if _is_plain_text_run(child):
            current.append(child)
        else:
            if current:
                groups.append(current)
                current = []
    if current:
        groups.append(current)

    for group in groups:
        _hyperlink_run_group(p_elm, group, part)


def add_hyperlinks_to_docx_bytes(doc_bytes: bytes) -> bytes:
    """Convert plain-text HTTP/HTTPS URLs in a DOCX archive into clickable OOXML hyperlinks.

    Scans body paragraphs, table cells (including nested tables), and all attached header/footer
    parts while leaving email addresses and non-HTTP(S) schemes as plain text, preserving each
    run's exact `<w:rPr>` formatting unchanged, and skipping existing `<w:hyperlink>` nodes.
    """
    try:
        doc = Document(BytesIO(doc_bytes))
    except (PackageNotFoundError, zipfile.BadZipFile, ValueError, OSError) as exc:
        raise RenderError(f"Rendered output is not a valid .docx archive: {exc}") from exc

    parts_to_scan: list[Any] = [doc.part]
    seen_partnames: set[str] = {str(doc.part.partname)}
    for rel_part in doc.part.related_parts.values():
        if isinstance(rel_part, (HeaderPart, FooterPart)):
            partname = str(rel_part.partname)
            if partname not in seen_partnames:
                seen_partnames.add(partname)
                parts_to_scan.append(rel_part)

    # Keep element references (not bare `id()`) so lxml proxy GC cannot alias memory addresses.
    seen_p_elms: set[Any] = set()
    for part in parts_to_scan:
        for p_elm in part.element.iter(_TAG_P):
            if p_elm in seen_p_elms:
                continue
            seen_p_elms.add(p_elm)
            _hyperlink_paragraph(p_elm, part)

    out_buffer = BytesIO()
    doc.save(out_buffer)
    return out_buffer.getvalue()


def render_resume(resume: TailoredResume, template_path: Path, output_path: Path) -> Path:
    """Render a TailoredResume into a DOCX file after verifying zero unrendered markers."""
    if not template_path.exists():
        raise RenderError(f"Template file not found: {template_path}")
    if template_path.is_dir():
        raise RenderError(f"Template path is a directory, expected a .docx file: {template_path}")
    if not zipfile.is_zipfile(template_path):
        raise RenderError(f"Invalid template file (not a valid .docx archive): {template_path}")

    context = build_render_context(resume)
    jinja_env = jinja2.Environment(autoescape=True, undefined=jinja2.StrictUndefined)

    try:
        doc = DocxTemplate(str(template_path))
        doc.render(context, jinja_env=jinja_env)
        buffer = BytesIO()
        doc.save(buffer)
    except (
        jinja2.TemplateError,
        PackageNotFoundError,
        zipfile.BadZipFile,
        ET.ParseError,
        KeyError,
        ValueError,
        OSError,
    ) as exc:
        raise RenderError(f"Failed to render template '{template_path}': {exc}") from exc

    rendered_bytes = buffer.getvalue()
    unrendered = find_unrendered_markers(rendered_bytes)
    if unrendered:
        joined = ", ".join(unrendered)
        raise RenderError(
            f"Unrendered template markers detected after rendering '{template_path}': {joined}"
        )

    linked_bytes = add_hyperlinks_to_docx_bytes(rendered_bytes)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(linked_bytes)
    return output_path
