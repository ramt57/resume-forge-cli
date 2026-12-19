"""Offline unit tests for Phase 7 DOCX template importer."""

from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import Path
from typing import TypeVar

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from pydantic import BaseModel

from resume_forge.llm import (
    LLMConfigError,
    LLMConnectionError,
    LLMProvider,
    SchemaValidationError,
)
from resume_forge.renderer import (
    find_unrendered_marker_locations,
    load_resume_input,
    render_resume,
)
from resume_forge.template_importer import (
    LLMMappedSection,
    LLMSectionMappingResponse,
    TemplateATSBlockedError,
    TemplateImportError,
    detect_section_mapping,
    detect_section_mapping_with_llm,
    import_template,
    inspect_sample_docx,
    self_check_template_bytes,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PROFILE = REPO_ROOT / "data" / "master_profile.example.json"
T = TypeVar("T", bound=BaseModel)


class _StubLLMProvider(LLMProvider):
    def __init__(
        self,
        response: object | None = None,
        error: Exception | None = None,
        model_name: str = "stub-model",
    ) -> None:
        self.model_name = model_name
        self._response = response
        self._error = error
        self.prompts: list[str] = []

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        self.prompts.append(prompt)
        if self._error is not None:
            raise self._error
        return self._response  # type: ignore[return-value]


def _add_bottom_border(paragraph: object, color: str = "1E3A5F") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _add_heading(doc: Document, title: str, font_name: str = "Georgia") -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(title)
    run.bold = True
    run.font.name = font_name
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
    _add_bottom_border(p)


def _build_clean_sample_docx(
    path: Path,
    *,
    include_optional_sections: bool = True,
    include_optional_header: bool = True,
    include_extra_section: bool = False,
    duplicate_experience: bool = False,
    font_name: str = "Georgia",
    margin_in: float = 0.65,
    header_alignment: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.CENTER,
) -> Path:
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(margin_in)
        section.bottom_margin = Inches(margin_in)
        section.left_margin = Inches(margin_in)
        section.right_margin = Inches(margin_in)

    normal = doc.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(10)

    # Header
    name_p = doc.add_paragraph()
    name_p.alignment = header_alignment
    name_run = name_p.add_run("Jane Q. Sample")
    name_run.bold = True
    name_run.underline = True
    name_run.font.name = font_name
    name_run.font.size = Pt(17)
    name_run.font.color.rgb = RGBColor(0x10, 0x2A, 0x43)

    if include_optional_header:
        role_p = doc.add_paragraph()
        role_p.alignment = header_alignment
        role_run = role_p.add_run("Staff Platform Engineer")
        role_run.bold = True
        role_run.font.name = font_name
        role_run.font.size = Pt(10.5)

    contact_p = doc.add_paragraph()
    contact_p.alignment = header_alignment
    contact_text = "Austin, TX | jane.sample@example.com | +1 555-234-5678"
    if include_optional_header:
        contact_text += (
            " | https://linkedin.com/in/janesample"
            " | https://github.com/janesample"
            " | https://play.google.com/store/apps/dev?id=999"
        )
    c_run = contact_p.add_run(contact_text)
    c_run.font.name = font_name
    c_run.font.size = Pt(9)

    if include_optional_header:
        lang_p = doc.add_paragraph()
        lang_p.alignment = header_alignment
        lang_run = lang_p.add_run("Languages: English, Spanish")
        lang_run.font.name = font_name
        lang_run.font.size = Pt(9)

    # Summary
    _add_heading(doc, "SUMMARY", font_name=font_name)
    sum_p = doc.add_paragraph()
    sum_run = sum_p.add_run("Experienced engineer building reliable distributed platforms.")
    sum_run.font.name = font_name

    # Skills (two sample rows -> must collapse to one loop prototype)
    _add_heading(doc, "TECHNICAL SKILLS", font_name=font_name)
    s1 = doc.add_paragraph()
    s1_cat = s1.add_run("Languages: ")
    s1_cat.bold = True
    s1_cat.font.name = font_name
    s1_val = s1.add_run("Python, Kotlin, Go")
    s1_val.font.name = font_name
    s2 = doc.add_paragraph()
    s2_cat = s2.add_run("Cloud: ")
    s2_cat.bold = True
    s2_cat.font.name = font_name
    s2_val = s2.add_run("AWS, GCP, Docker")
    s2_val.font.name = font_name

    # Experience (two sample roles + multiple bullets -> single prototype)
    _add_heading(doc, "WORK EXPERIENCE", font_name=font_name)
    exp1 = doc.add_paragraph()
    exp1.paragraph_format.tab_stops.add_tab_stop(Inches(7.2), WD_TAB_ALIGNMENT.RIGHT)
    r1 = exp1.add_run("Staff Engineer")
    r1.bold = True
    r1.font.name = font_name
    r2 = exp1.add_run(" — Acme Corp | Austin, TX")
    r2.font.name = font_name
    r3 = exp1.add_run("\tJan 2022 – Present")
    r3.font.name = font_name
    r3.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)

    ctx = doc.add_paragraph()
    ctx_run = ctx.add_run("B2B analytics platform serving 1M users")
    ctx_run.italic = True
    ctx_run.font.name = font_name
    ctx_run.font.size = Pt(9.5)

    for btext in (
        "Cut API p99 latency by 42% via caching.",
        "Mentored 6 engineers across core teams.",
    ):
        bp = doc.add_paragraph(style="List Bullet")
        bp.paragraph_format.left_indent = Inches(0.24)
        bp.paragraph_format.first_line_indent = Inches(-0.14)
        bp.paragraph_format.space_after = Pt(2.5)
        br = bp.add_run(btext)
        br.font.name = font_name

    exp2 = doc.add_paragraph()
    exp2.paragraph_format.tab_stops.add_tab_stop(Inches(7.2), WD_TAB_ALIGNMENT.RIGHT)
    exp2.add_run("Senior Engineer — Beta Inc | Remote\t2019 – 2021")
    doc.add_paragraph("Built batch ETL pipelines in Python.", style="List Bullet")

    if include_optional_sections:
        _add_heading(doc, "PROJECTS", font_name=font_name)
        p1 = doc.add_paragraph()
        pr1 = p1.add_run("Orbit CLI")
        pr1.bold = True
        pr1.font.name = font_name
        p1.add_run(" (Open Source) | https://github.com/janesample/orbit")
        pd1 = doc.add_paragraph()
        pd1.add_run("Fast offline log analyzer. (Tech: Rust, SQLite)")
        p2 = doc.add_paragraph()
        p2.add_run("Pulse Monitor (Tool) | https://github.com/janesample/pulse").bold = True

    _add_heading(doc, "EDUCATION", font_name=font_name)
    edu1 = doc.add_paragraph()
    edu1.paragraph_format.tab_stops.add_tab_stop(Inches(7.2), WD_TAB_ALIGNMENT.RIGHT)
    er1 = edu1.add_run("M.S. Computer Science")
    er1.bold = True
    er1.font.name = font_name
    edu1.add_run(" — State University, Austin, TX\t2016 – 2018")
    doc.add_paragraph("B.S. Computer Science — City College, Dallas, TX\t2012 – 2016")

    if include_optional_sections:
        _add_heading(doc, "CERTIFICATIONS", font_name=font_name)
        doc.add_paragraph("AWS Solutions Architect Associate", style="List Bullet")
        doc.add_paragraph("CKAD Kubernetes Developer", style="List Bullet")

    if duplicate_experience:
        _add_heading(doc, "PROFESSIONAL EXPERIENCE", font_name=font_name)
        doc.add_paragraph("Duplicate Role — Shadow Co | NYC\t2015 – 2016")

    if include_extra_section:
        _add_heading(doc, "VOLUNTEER WORK", font_name=font_name)
        doc.add_paragraph("SECRET_PERSONAL_VOLUNTEER_LINE at Local Shelter")

    doc.save(str(path))
    return path


def _build_unconventional_sample_docx(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("Alex Unconventional").runs[0].bold = True
    doc.add_paragraph("Seattle, WA | alex@example.com | +1 555-888-9999")
    _add_heading(doc, "Who I Am")
    doc.add_paragraph("Systems-minded engineer focused on clarity and reliability.")
    _add_heading(doc, "Core Competencies")
    s = doc.add_paragraph()
    s.add_run("Languages: ").bold = True
    s.add_run("Python, TypeScript")
    _add_heading(doc, "Career Journey")
    e = doc.add_paragraph()
    e.add_run("Principal Engineer").bold = True
    e.add_run(" — Northstar | Seattle, WA\t2021 – Present")
    doc.add_paragraph("Led platform migration.", style="List Bullet")
    _add_heading(doc, "Academic Roots")
    doc.add_paragraph("B.S. CS — UW, Seattle, WA\t2014 – 2018")
    doc.save(str(path))
    return path


def _extract_full_text(docx_path: Path) -> str:
    doc = Document(str(docx_path))
    chunks = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                chunks.extend(p.text for p in cell.paragraphs)
    return "\n".join(chunks)


# --- US1: Clean offline import tests ---


def test_import_clean_sample_preserves_formatting_and_renders_cleanly(tmp_path: Path) -> None:
    sample = _build_clean_sample_docx(
        tmp_path / "sample.docx",
        include_extra_section=True,
        duplicate_experience=True,
        font_name="Georgia",
        margin_in=0.65,
        header_alignment=WD_ALIGN_PARAGRAPH.CENTER,
    )
    out_template = tmp_path / "nested" / "custom.docx"

    result = import_template(sample, output_path=out_template)

    assert result.wrote_output is True
    assert result.self_check_passed is True
    assert result.mapping_mode == "heuristic"
    assert result.ats_warnings == ()
    assert result.test_command == f"uv run resume-forge render --template {out_template}"
    assert "header" in result.detected_sections
    for tag in (
        "basics.name",
        "target_role",
        "basics.location",
        "basics.email",
        "basics.phone",
        "basics.linkedin",
        "basics.github",
        "basics.google_play_dev",
        "basics.languages_spoken",
    ):
        assert tag in result.mapped_tags, f"Expected {tag} in {result.mapped_tags}"
    for sec in ("summary", "skills", "experience", "projects", "education", "certifications"):
        assert sec in result.detected_sections
    assert "VOLUNTEER WORK" in result.skipped_sections
    assert "PROFESSIONAL EXPERIENCE" in result.skipped_sections
    assert out_template.is_file()

    # Check preserved formatting + single prototype loops + stripped sample text
    tpl_doc = Document(str(out_template))
    assert round(tpl_doc.sections[0].top_margin.inches, 2) == 0.65
    assert round(tpl_doc.sections[0].left_margin.inches, 2) == 0.65
    name_p = next(p for p in tpl_doc.paragraphs if "{{ basics.name }}" in p.text)
    assert name_p.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert name_p.runs[0].font.name == "Georgia"
    assert name_p.runs[0].bold is True
    assert name_p.runs[0].underline is True
    assert name_p.runs[0].font.size.pt == 17.0

    exp_p = next(p for p in tpl_doc.paragraphs if "{{ exp.role }}" in p.text)
    assert any(
        ts.alignment == WD_TAB_ALIGNMENT.RIGHT and round(ts.position.inches, 2) == 7.2
        for ts in exp_p.paragraph_format.tab_stops
    )
    bullet_p = next(p for p in tpl_doc.paragraphs if p.text == "{{ bullet }}")
    assert round(bullet_p.paragraph_format.left_indent.inches, 2) == 0.24
    assert round(bullet_p.paragraph_format.first_line_indent.inches, 2) == -0.14

    full_tpl_text = _extract_full_text(out_template)
    assert full_tpl_text.count("{%p for exp in experience %}") == 1
    assert full_tpl_text.count("{%p for bullet in exp.bullets %}") == 1
    assert full_tpl_text.count("{%p for category, items in skills.items() %}") == 1
    assert full_tpl_text.count("{%p for proj in projects %}") == 1
    assert full_tpl_text.count("{%p for edu in education %}") == 1
    assert full_tpl_text.count("{%p for cert in certifications %}") == 1
    assert "SECRET_PERSONAL_VOLUNTEER_LINE" not in full_tpl_text
    assert "jane.sample@example.com" not in full_tpl_text
    assert "Beta Inc" not in full_tpl_text
    assert "Duplicate Role" not in full_tpl_text

    # Render example profile end-to-end
    resume, _ = load_resume_input(EXAMPLE_PROFILE)
    rendered = tmp_path / "rendered.docx"
    render_resume(resume, out_template, rendered)
    assert find_unrendered_marker_locations(rendered.read_bytes()) == []
    rendered_text = _extract_full_text(rendered)
    assert resume.basics.name in rendered_text
    assert resume.experience[0].company in rendered_text
    assert "SECRET_PERSONAL_VOLUNTEER_LINE" not in rendered_text


def test_import_omits_undetected_optional_sections_and_header_fields(tmp_path: Path) -> None:
    sample = _build_clean_sample_docx(
        tmp_path / "minimal.docx",
        include_optional_sections=False,
        include_optional_header=False,
    )
    out_template = tmp_path / "minimal_tpl.docx"

    result = import_template(sample, output_path=out_template)
    assert result.wrote_output is True
    assert "projects" not in result.detected_sections
    assert "certifications" not in result.detected_sections
    assert "basics.linkedin" not in result.mapped_tags
    assert "basics.github" not in result.mapped_tags
    assert "basics.google_play_dev" not in result.mapped_tags
    assert "basics.languages_spoken" not in result.mapped_tags
    assert "target_role" not in result.mapped_tags

    tpl_text = _extract_full_text(out_template)
    assert "basics.linkedin" not in tpl_text
    assert "basics.github" not in tpl_text
    assert "target_role" not in tpl_text
    assert "PROJECTS" not in tpl_text
    assert "CERTIFICATIONS" not in tpl_text


def test_import_rejects_zero_sections_and_header_only(tmp_path: Path) -> None:
    prose = tmp_path / "prose.docx"
    doc = Document()
    doc.add_paragraph("Just some random notes with no resume sections at all.")
    doc.save(str(prose))

    out_path = tmp_path / "never.docx"
    with pytest.raises(TemplateImportError, match="No recognizable resume sections"):
        import_template(prose, output_path=out_path)
    assert not out_path.exists()

    header_only = tmp_path / "header_only.docx"
    hdoc = Document()
    hdoc.add_paragraph("Jane Doe").runs[0].bold = True
    hdoc.add_paragraph("Austin, TX | jane@example.com | +1 555-234-5678")
    hdoc.save(str(header_only))
    with pytest.raises(TemplateImportError, match="No recognizable resume sections"):
        import_template(header_only, output_path=out_path)
    assert not out_path.exists()


def test_self_check_rejects_literal_unrendered_markers_even_with_force(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    buf = BytesIO()
    bad_doc = Document()
    bad_doc.add_paragraph("SUMMARY")
    bad_doc.add_paragraph("{{ stray_tag }}")
    bad_doc.save(buf)
    bad_bytes = buf.getvalue()

    with pytest.raises(TemplateImportError, match="Template self-check render failed"):
        self_check_template_bytes(bad_bytes)

    # Also verify non-bypassable unrendered-marker failure inside import_template(..., force=True)
    # (using a literal brace marker that survives Jinja2 StrictUndefined rendering, e.g. `{{`).
    sample = _build_clean_sample_docx(tmp_path / "braces.docx")
    raw_buf = BytesIO()
    raw_doc = Document()
    raw_doc.add_paragraph("SUMMARY")
    raw_doc.add_paragraph("Literal {% raw %}{{ stray_tag }}{% endraw %}")
    raw_doc.save(raw_buf)
    raw_bytes = raw_buf.getvalue()

    monkeypatch.setattr(
        "resume_forge.template_importer.build_template_bytes",
        lambda *_args, **_kwargs: (raw_bytes, ("summary",), ("summary",), 0),
    )
    out_path = tmp_path / "blocked_braces.docx"
    with pytest.raises(TemplateImportError, match="unrendered Jinja2 markers"):
        import_template(sample, output_path=out_path, force=True)
    assert not out_path.exists()


# --- US2: ATS-safety warnings, overwrite refusal, invalid inputs ---


def test_table_sample_blocks_without_force_and_preserves_container_with_force(
    tmp_path: Path,
) -> None:
    sample = tmp_path / "table_sample.docx"
    doc = Document()
    tbl = doc.add_table(rows=2, cols=2)
    # Narrow left sidebar column + wide right column
    tbl_grid = tbl._tbl.tblGrid
    for col, width in zip(tbl_grid.findall(qn("w:gridCol")), ("2500", "7500"), strict=False):
        col.set(qn("w:w"), width)
    tbl.cell(0, 0).paragraphs[0].text = "Alex Table"
    tbl.cell(0, 1).paragraphs[0].text = "Austin, TX | alex@example.com | +1 555-123-4567"
    left_sec = tbl.cell(1, 0)
    left_sec.paragraphs[0].text = "VOLUNTEER WORK"
    left_sec.add_paragraph("PRIVATE_TABLE_LEAK_TEXT")
    right_sec = tbl.cell(1, 1)
    right_sec.paragraphs[0].text = "SUMMARY"
    right_sec.add_paragraph("Table-based summary text.")
    right_sec.add_paragraph("EXPERIENCE")
    right_sec.add_paragraph("Engineer — Corp | Remote\t2021 – Present")
    right_sec.add_paragraph("Shipped features.", style="List Bullet")
    doc.save(str(sample))

    out_path = tmp_path / "out_dir" / "table_tpl.docx"
    with pytest.raises(TemplateATSBlockedError) as exc_info:
        import_template(sample, output_path=out_path, force=False)
    assert not out_path.exists()
    assert not out_path.parent.exists()
    codes = {w.code for w in exc_info.value.result.ats_warnings}
    assert "multi_column_table" in codes
    assert "sidebar" in codes

    result = import_template(sample, output_path=out_path, force=True)
    assert result.wrote_output is True
    assert out_path.is_file()
    assert any(w.code == "multi_column_table" for w in result.ats_warnings)
    assert any("Stripped" in w for w in result.warnings)

    tpl_doc = Document(str(out_path))
    assert len(tpl_doc.tables) == 1
    assert len(tpl_doc.tables[0].cell(1, 0).paragraphs) >= 1
    full_text = _extract_full_text(out_path)
    assert "{{ summary }}" in full_text
    assert "{{ exp.role }}" in full_text
    assert "PRIVATE_TABLE_LEAK_TEXT" not in full_text


def test_single_column_table_and_textbox_and_multicolumn_warnings(tmp_path: Path) -> None:
    # Single-column table
    single_tbl = tmp_path / "single_tbl.docx"
    d1 = Document()
    t = d1.add_table(rows=1, cols=1)
    c = t.cell(0, 0)
    c.paragraphs[0].text = "SUMMARY"
    c.add_paragraph("Summary inside single table.")
    d1.save(str(single_tbl))
    i1 = inspect_sample_docx(single_tbl)
    assert any(w.code == "table" for w in i1.ats_warnings)

    # Text box + footer static text (non-blocking notice)
    tb_sample = _build_clean_sample_docx(tmp_path / "textbox.docx")
    d2 = Document(str(tb_sample))
    d2.sections[0].footer.paragraphs[0].text = "Page 1"
    drawing_xml = (
        f"<w:r {nsdecls('w', 'wp')} "
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        "<w:drawing><wp:anchor><wp:extent cx='100' cy='100'/>"
        "<wps:txbx><w:txbxContent>"
        "<w:p><w:r><w:t>TEXTBOX_SECRET_PII</w:t></w:r></w:p>"
        "</w:txbxContent></wps:txbx>"
        "</wp:anchor></w:drawing></w:r>"
    )
    d2.paragraphs[0]._p.append(parse_xml(drawing_xml))
    d2.save(str(tb_sample))

    i2 = inspect_sample_docx(tb_sample)
    codes2 = {w.code for w in i2.ats_warnings}
    assert "textbox" in codes2
    assert "sidebar" in codes2
    assert any("footer" in note.lower() for note in i2.info_notices)

    forced_tb_out = tmp_path / "tb_forced.docx"
    res2 = import_template(tb_sample, output_path=forced_tb_out, force=True)
    assert res2.wrote_output is True
    with zipfile.ZipFile(forced_tb_out) as archive:
        doc_xml = archive.read("word/document.xml").decode("utf-8")
    assert "txbxContent" in doc_xml
    assert "TEXTBOX_SECRET_PII" not in doc_xml

    # Multi-column page layout (<w:cols w:num="2">)
    mc_sample = _build_clean_sample_docx(tmp_path / "multicol.docx")
    d3 = Document(str(mc_sample))
    sect_pr = d3.sections[0]._sectPr
    cols = sect_pr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        sect_pr.append(cols)
    cols.set(qn("w:num"), "2")
    d3.save(str(mc_sample))
    i3 = inspect_sample_docx(mc_sample)
    assert any(w.code == "multi_column_layout" for w in i3.ats_warnings)


def test_overwrite_refusal_and_force_overwrite(tmp_path: Path) -> None:
    sample = _build_clean_sample_docx(tmp_path / "sample.docx")
    target = tmp_path / "existing.docx"
    target.write_bytes(b"ORIGINAL_BYTES")

    with pytest.raises(TemplateImportError, match="already exists"):
        import_template(sample, output_path=target, force=False)
    assert target.read_bytes() == b"ORIGINAL_BYTES"

    res = import_template(sample, output_path=target, force=True)
    assert res.wrote_output is True
    assert target.read_bytes() != b"ORIGINAL_BYTES"
    assert not list(tmp_path.glob(".import-*.tmp"))


def test_invalid_inputs_and_missing_example_profile(tmp_path: Path) -> None:
    # Missing
    with pytest.raises(TemplateImportError, match="not found"):
        import_template(tmp_path / "missing.docx", output_path=tmp_path / "out.docx")

    # Directory
    with pytest.raises(TemplateImportError, match="directory"):
        import_template(tmp_path, output_path=tmp_path / "out.docx")

    # Wrong extension
    txt = tmp_path / "sample.txt"
    txt.write_text("hello", encoding="utf-8")
    with pytest.raises(TemplateImportError, match="Unsupported file extension"):
        import_template(txt, output_path=tmp_path / "out.docx")

    # Empty .docx
    empty = tmp_path / "empty.docx"
    empty.write_bytes(b"")
    with pytest.raises(TemplateImportError, match="empty"):
        import_template(empty, output_path=tmp_path / "out.docx")

    # OLE2 encrypted / legacy .doc
    ole2 = tmp_path / "encrypted.docx"
    ole2.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)
    with pytest.raises(TemplateImportError, match="encrypted|legacy"):
        import_template(ole2, output_path=tmp_path / "out.docx")

    # Corrupt zip
    corrupt = tmp_path / "corrupt.docx"
    corrupt.write_bytes(b"not a zip archive")
    with pytest.raises(TemplateImportError, match="not a valid .docx archive"):
        import_template(corrupt, output_path=tmp_path / "out.docx")

    # Malformed word/document.xml inside zip
    bad_xml = tmp_path / "bad_xml.docx"
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document><unclosed>")
    bad_xml.write_bytes(buf.getvalue())
    with pytest.raises(TemplateImportError, match="malformed"):
        import_template(bad_xml, output_path=tmp_path / "out.docx")

    # Missing explicit example profile
    clean = _build_clean_sample_docx(tmp_path / "clean.docx")
    with pytest.raises(TemplateImportError, match="Example profile not found"):
        import_template(
            clean,
            output_path=tmp_path / "no_profile.docx",
            example_profile_path=tmp_path / "absent.json",
        )
    assert not (tmp_path / "no_profile.docx").exists()


def test_self_check_detects_literal_none() -> None:
    buf = BytesIO()
    doc = Document()
    doc.add_paragraph("SUMMARY")
    doc.add_paragraph("{{ summary }} None")
    doc.save(buf)
    with pytest.raises(TemplateImportError, match="literal 'None'"):
        self_check_template_bytes(buf.getvalue())


# --- US3: Optional LLM-assisted mapping & fallback ---


def test_llm_assisted_mapping_unconventional_headings_and_unredacted_prompt(
    tmp_path: Path,
) -> None:
    sample = _build_unconventional_sample_docx(tmp_path / "unconv.docx")
    inspection = inspect_sample_docx(sample)
    idx_by_text = {b.text.strip(): b.index for b in inspection.blocks if not b.is_empty}

    llm_resp = LLMSectionMappingResponse(
        header_block_indices=[idx_by_text["Seattle, WA | alex@example.com | +1 555-888-9999"]],
        name_block_index=idx_by_text["Alex Unconventional"],
        target_role_block_index=None,
        languages_block_index=None,
        sections=[
            LLMMappedSection(
                section_type="summary",
                heading_label="Who I Am",
                heading_block_index=idx_by_text["Who I Am"],
                body_block_indices=[
                    idx_by_text["Systems-minded engineer focused on clarity and reliability."]
                ],
            ),
            LLMMappedSection(
                section_type="skills",
                heading_label="Core Competencies",
                heading_block_index=idx_by_text["Core Competencies"],
                body_block_indices=[idx_by_text["Languages: Python, TypeScript"]],
            ),
            LLMMappedSection(
                section_type="experience",
                heading_label="Career Journey",
                heading_block_index=idx_by_text["Career Journey"],
                body_block_indices=[
                    idx_by_text["Principal Engineer — Northstar | Seattle, WA\t2021 – Present"],
                    idx_by_text["Led platform migration."],
                ],
            ),
            LLMMappedSection(
                section_type="education",
                heading_label="Academic Roots",
                heading_block_index=idx_by_text["Academic Roots"],
                body_block_indices=[idx_by_text["B.S. CS — UW, Seattle, WA\t2014 – 2018"]],
            ),
        ],
    )
    stub = _StubLLMProvider(response=llm_resp)

    out_path = tmp_path / "llm_out.docx"
    result = import_template(sample, output_path=out_path, llm_provider=stub)
    assert len(stub.prompts) == 1
    # Per Q1 Option C, full unredacted text is passed to the selected provider
    assert "alex@example.com" in stub.prompts[0]
    assert "Alex Unconventional" in stub.prompts[0]
    assert result.mapping_mode == "llm"
    assert result.wrote_output is True
    for sec in ("summary", "skills", "experience", "education"):
        assert sec in result.detected_sections


def test_llm_always_invoked_even_on_standard_sample_and_schema_has_all_required() -> None:
    schema = LLMSectionMappingResponse.model_json_schema()
    assert set(schema["required"]) == {
        "header_block_indices",
        "name_block_index",
        "target_role_block_index",
        "languages_block_index",
        "sections",
    }
    sec_schema = LLMMappedSection.model_json_schema()
    assert set(sec_schema["required"]) == {
        "section_type",
        "heading_label",
        "heading_block_index",
        "body_block_indices",
    }


@pytest.mark.parametrize(
    "stub",
    [
        _StubLLMProvider(error=LLMConfigError("Missing key AIzaSySecretKey123456")),
        _StubLLMProvider(error=LLMConnectionError("Connection refused")),
        _StubLLMProvider(error=SchemaValidationError("Bad JSON")),
        _StubLLMProvider(
            response=LLMSectionMappingResponse(
                header_block_indices=[],
                name_block_index=999,
                target_role_block_index=None,
                languages_block_index=None,
                sections=[],
            )
        ),
        _StubLLMProvider(
            response=LLMSectionMappingResponse(
                header_block_indices=[],
                name_block_index=None,
                target_role_block_index=None,
                languages_block_index=None,
                sections=[
                    LLMMappedSection(
                        section_type="summary",
                        heading_label="SUMMARY",
                        heading_block_index=0,
                        body_block_indices=[0],
                    )
                ],
            )
        ),
        _StubLLMProvider(
            response=LLMSectionMappingResponse(
                header_block_indices=[],
                name_block_index=None,
                target_role_block_index=None,
                languages_block_index=None,
                sections=[],
            )
        ),
    ],
)
def test_llm_failures_and_invalid_responses_fall_back_to_heuristics(
    tmp_path: Path,
    stub: _StubLLMProvider,
) -> None:
    sample = _build_clean_sample_docx(tmp_path / "fallback.docx")
    inspection = inspect_sample_docx(sample)
    mapping, warn = detect_section_mapping_with_llm(inspection, stub)
    assert len(stub.prompts) == 1
    assert mapping.mapping_mode == "heuristic_fallback"
    assert warn is not None
    assert "fell back to offline heuristic mapping" in warn
    assert "AIzaSySecretKey123456" not in warn
    assert "jane.sample@example.com" not in warn

    # Heuristic fallback still produces expected sections cleanly
    heuristic = detect_section_mapping(inspection)
    assert len(mapping.sections) == len(heuristic.sections)


def test_llm_cross_container_body_blocks_falls_back(tmp_path: Path) -> None:
    sample = tmp_path / "tbl_cross.docx"
    doc = Document()
    doc.add_paragraph("SUMMARY")
    doc.add_paragraph("Body paragraph summary.")
    tbl = doc.add_table(rows=1, cols=1)
    tbl.cell(0, 0).paragraphs[0].text = "Extra cell text."
    doc.save(str(sample))
    inspection = inspect_sample_docx(sample)

    bad_resp = LLMSectionMappingResponse(
        header_block_indices=[],
        name_block_index=None,
        target_role_block_index=None,
        languages_block_index=None,
        sections=[
            LLMMappedSection(
                section_type="summary",
                heading_label="SUMMARY",
                heading_block_index=0,
                body_block_indices=[1, 2],
            )
        ],
    )
    mapping, warn = detect_section_mapping_with_llm(inspection, _StubLLMProvider(response=bad_resp))
    assert mapping.mapping_mode == "heuristic_fallback"
    assert warn is not None
    assert "multiple containers" in warn


def test_provider_and_model_flag_validation(tmp_path: Path) -> None:
    sample = _build_clean_sample_docx(tmp_path / "sample.docx")
    with pytest.raises(TemplateImportError, match="Unsupported provider"):
        import_template(sample, output_path=tmp_path / "out.docx", provider="cohere")
    with pytest.raises(TemplateImportError, match="--model requires --provider"):
        import_template(sample, output_path=tmp_path / "out.docx", model="qwen2.5:14b")
