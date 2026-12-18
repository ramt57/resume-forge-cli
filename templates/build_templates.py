"""Programmatic generator for ATS-safe single-column DOCX resume templates."""

from __future__ import annotations

import argparse
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

DEFAULT_TEMPLATE_OUTPUT = Path(__file__).resolve().parent / "ats_classic.docx"
_CONTENT_WIDTH_INCHES = 7.5  # 8.5 in US Letter minus 0.5 in left & right margins
_HEADING_BORDER_COLOR = "CBD5E1"
_DARK_TEXT_COLOR = RGBColor(0x11, 0x11, 0x11)
_NAVY_MUTED_COLOR = RGBColor(0x33, 0x41, 0x55)
_SUBTLE_GRAY_COLOR = RGBColor(0x55, 0x55, 0x55)


def _set_bottom_border(paragraph: object, color: str = _HEADING_BORDER_COLOR) -> None:
    """Attach a subtle single-line bottom border to a section heading paragraph."""
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _configure_styles(doc: Document) -> None:
    """Configure clean Calibri 10 pt defaults, bullet hanging indents, and 0.5-inch margins."""
    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    normal.font.color.rgb = _DARK_TEXT_COLOR
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.line_spacing = 1.08

    if "List Bullet" in doc.styles:
        bullet_style = doc.styles["List Bullet"]
        bullet_style.font.name = "Calibri"
        bullet_style.font.size = Pt(10)
        bullet_style.font.color.rgb = _DARK_TEXT_COLOR
        bullet_style.paragraph_format.left_indent = Inches(0.22)
        bullet_style.paragraph_format.first_line_indent = Inches(-0.14)
        bullet_style.paragraph_format.space_before = Pt(0)
        bullet_style.paragraph_format.space_after = Pt(2.5)
        bullet_style.paragraph_format.line_spacing = 1.08


def _add_tag(doc: Document, tag: str) -> None:
    """Add a standalone docxtpl paragraph-control tag in an unsplit run."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.add_run(tag)


def _add_section_heading(doc: Document, title: str) -> None:
    """Add a bold uppercase section heading with 7 pt top spacing and a bottom border."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(title)
    run.bold = True
    run.font.name = "Calibri"
    run.font.size = Pt(10.5)
    run.font.color.rgb = _NAVY_MUTED_COLOR
    _set_bottom_border(p)


def _add_bullet_paragraph(doc: Document, text: str) -> None:
    """Add a bullet paragraph with consistent hanging indent and 2.5 pt bottom spacing."""
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Inches(0.22)
    p.paragraph_format.first_line_indent = Inches(-0.14)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.08
    p.add_run(text)


def build_ats_classic_template(output_path: Path = DEFAULT_TEMPLATE_OUTPUT) -> Path:
    """Build the single-column ATS-safe `ats_classic.docx` docxtpl template."""
    doc = Document()
    _configure_styles(doc)

    # Centered Header: Name (17pt bold), Target Role (10.5pt muted navy), Contact lines (9pt)
    name_p = doc.add_paragraph()
    name_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_p.paragraph_format.space_after = Pt(1)
    name_run = name_p.add_run("{{ basics.name }}")
    name_run.bold = True
    name_run.font.name = "Calibri"
    name_run.font.size = Pt(17)
    name_run.font.color.rgb = _DARK_TEXT_COLOR

    _add_tag(doc, "{%p if target_role %}")
    role_p = doc.add_paragraph()
    role_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    role_p.paragraph_format.space_before = Pt(0)
    role_p.paragraph_format.space_after = Pt(2)
    role_run = role_p.add_run("{{ target_role }}")
    role_run.bold = True
    role_run.font.name = "Calibri"
    role_run.font.size = Pt(10.5)
    role_run.font.color.rgb = _NAVY_MUTED_COLOR
    _add_tag(doc, "{%p endif %}")

    contact_p = doc.add_paragraph()
    contact_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    contact_p.paragraph_format.space_after = Pt(1)
    contact_run = contact_p.add_run(
        "{{ basics.location }} | {{ basics.email }} | {{ basics.phone }}"
    )
    contact_run.font.size = Pt(9)
    contact_run.font.color.rgb = _SUBTLE_GRAY_COLOR

    links_p = doc.add_paragraph()
    links_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    links_p.paragraph_format.space_after = Pt(1)
    links_run = links_p.add_run(
        "{{ basics.linkedin }} | {{ basics.github }}"
        "{% if basics.google_play_dev %} | {{ basics.google_play_dev }}{% endif %}"
    )
    links_run.font.size = Pt(9)
    links_run.font.color.rgb = _SUBTLE_GRAY_COLOR

    _add_tag(doc, "{%p if basics.languages_spoken %}")
    lang_p = doc.add_paragraph()
    lang_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    lang_p.paragraph_format.space_after = Pt(2)
    lang_run = lang_p.add_run("Languages: {{ basics.languages_spoken | join(', ') }}")
    lang_run.font.size = Pt(9)
    lang_run.font.color.rgb = _SUBTLE_GRAY_COLOR
    _add_tag(doc, "{%p endif %}")

    # Summary
    _add_section_heading(doc, "SUMMARY")
    summary_p = doc.add_paragraph()
    summary_p.paragraph_format.space_after = Pt(2)
    summary_p.add_run("{{ summary }}")

    # Skills (bold category labels)
    _add_tag(doc, "{%p if skills %}")
    _add_section_heading(doc, "SKILLS")
    _add_tag(doc, "{%p for category, items in skills.items() %}")
    skill_p = doc.add_paragraph()
    skill_p.paragraph_format.space_after = Pt(2)
    cat_run = skill_p.add_run("{{ category }}: ")
    cat_run.bold = True
    skill_p.add_run("{{ items | join(', ') }}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    # Experience (Role + Company left, Dates right-aligned via tab stop; subtle italic context)
    _add_tag(doc, "{%p if experience %}")
    _add_section_heading(doc, "EXPERIENCE")
    _add_tag(doc, "{%p for exp in experience %}")
    exp_header = doc.add_paragraph()
    exp_header.paragraph_format.space_before = Pt(4)
    exp_header.paragraph_format.space_after = Pt(1)
    exp_header.paragraph_format.keep_with_next = True
    exp_header.paragraph_format.tab_stops.add_tab_stop(
        Inches(_CONTENT_WIDTH_INCHES), WD_TAB_ALIGNMENT.RIGHT
    )
    role_hdr_run = exp_header.add_run("{{ exp.role }}")
    role_hdr_run.bold = True
    exp_header.add_run(" — {{ exp.company }} | {{ exp.location }}")
    dates_run = exp_header.add_run("\t{{ exp.dates }}")
    dates_run.font.color.rgb = _NAVY_MUTED_COLOR

    _add_tag(doc, "{%p if exp.company_context %}")
    ctx_p = doc.add_paragraph()
    ctx_p.paragraph_format.space_before = Pt(0)
    ctx_p.paragraph_format.space_after = Pt(1.5)
    ctx_p.paragraph_format.keep_with_next = True
    ctx_run = ctx_p.add_run("{{ exp.company_context }}")
    ctx_run.italic = True
    ctx_run.font.size = Pt(9.5)
    ctx_run.font.color.rgb = _SUBTLE_GRAY_COLOR
    _add_tag(doc, "{%p endif %}")

    _add_tag(doc, "{%p for bullet in exp.bullets %}")
    _add_bullet_paragraph(doc, "{{ bullet }}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    # Projects
    _add_tag(doc, "{%p if projects %}")
    _add_section_heading(doc, "PROJECTS")
    _add_tag(doc, "{%p for proj in projects %}")
    proj_hdr = doc.add_paragraph()
    proj_hdr.paragraph_format.space_before = Pt(3.5)
    proj_hdr.paragraph_format.space_after = Pt(1)
    proj_hdr.paragraph_format.keep_with_next = True
    proj_name_run = proj_hdr.add_run("{{ proj.name }}")
    proj_name_run.bold = True
    proj_hdr.add_run(" ({{ proj.type }}){% if proj.link %} | {{ proj.link }}{% endif %}")
    proj_desc = doc.add_paragraph()
    proj_desc.paragraph_format.space_after = Pt(2)
    proj_desc.add_run(
        "{{ proj.summary }}"
        "{% if proj.tech_stack %} (Tech: {{ proj.tech_stack | join(', ') }}){% endif %}"
    )
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    # Education (Degree + Institution left, Dates right-aligned via tab stop)
    _add_tag(doc, "{%p if education %}")
    _add_section_heading(doc, "EDUCATION")
    _add_tag(doc, "{%p for edu in education %}")
    edu_p = doc.add_paragraph()
    edu_p.paragraph_format.space_after = Pt(2)
    edu_p.paragraph_format.tab_stops.add_tab_stop(
        Inches(_CONTENT_WIDTH_INCHES), WD_TAB_ALIGNMENT.RIGHT
    )
    deg_run = edu_p.add_run("{{ edu.degree }}")
    deg_run.bold = True
    edu_p.add_run(" — {{ edu.institution }}, {{ edu.location }}")
    edu_dates = edu_p.add_run("\t{{ edu.dates }}")
    edu_dates.font.color.rgb = _NAVY_MUTED_COLOR
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    # Certifications
    _add_tag(doc, "{%p if certifications %}")
    _add_section_heading(doc, "CERTIFICATIONS")
    _add_tag(doc, "{%p for cert in certifications %}")
    _add_bullet_paragraph(doc, "{{ cert }}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return output_path


def main() -> None:
    """CLI entrypoint for generating ATS-safe resume templates."""
    parser = argparse.ArgumentParser(description="Build ATS-safe DOCX templates for resume-forge.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_TEMPLATE_OUTPUT,
        help="Destination path for ats_classic.docx.",
    )
    args = parser.parse_args()
    generated = build_ats_classic_template(args.output)
    print(f"Generated {generated}")


if __name__ == "__main__":
    main()
