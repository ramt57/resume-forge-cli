"""Programmatic generator for ATS-safe single-column DOCX resume templates."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

DEFAULT_TEMPLATES_DIR = Path(__file__).resolve().parent
DEFAULT_CLASSIC_OUTPUT = DEFAULT_TEMPLATES_DIR / "ats_classic.docx"
DEFAULT_MODERN_OUTPUT = DEFAULT_TEMPLATES_DIR / "ats_modern.docx"
# Backward-compatible alias retained for existing callers/tests.
DEFAULT_TEMPLATE_OUTPUT = DEFAULT_CLASSIC_OUTPUT

_CONTENT_WIDTH_INCHES = 7.5  # 8.5 in US Letter minus 0.5 in left & right margins


@dataclass(frozen=True)
class _TemplateTheme:
    """Visual styling configuration for a single-column ATS-safe DOCX template."""

    name: str
    font_name: str
    header_alignment: WD_ALIGN_PARAGRAPH
    name_size_pt: float
    name_color: RGBColor
    accent_color: RGBColor
    accent_hex: str
    subtle_text_color: RGBColor
    body_text_color: RGBColor
    header_bottom_border_hex: str | None
    header_bottom_border_sz: str
    heading_size_pt: float
    heading_border_sz: str


CLASSIC_THEME = _TemplateTheme(
    name="classic",
    font_name="Calibri",
    header_alignment=WD_ALIGN_PARAGRAPH.CENTER,
    name_size_pt=17.0,
    name_color=RGBColor(0x11, 0x11, 0x11),
    accent_color=RGBColor(0x33, 0x41, 0x55),
    accent_hex="CBD5E1",
    subtle_text_color=RGBColor(0x55, 0x55, 0x55),
    body_text_color=RGBColor(0x11, 0x11, 0x11),
    header_bottom_border_hex=None,
    header_bottom_border_sz="0",
    heading_size_pt=10.5,
    heading_border_sz="4",
)

MODERN_THEME = _TemplateTheme(
    name="modern",
    font_name="Arial",
    header_alignment=WD_ALIGN_PARAGRAPH.LEFT,
    name_size_pt=18.0,
    name_color=RGBColor(0x0F, 0x17, 0x2A),
    accent_color=RGBColor(0x1E, 0x3A, 0x5F),
    accent_hex="1E3A5F",
    subtle_text_color=RGBColor(0x47, 0x55, 0x69),
    body_text_color=RGBColor(0x11, 0x18, 0x27),
    header_bottom_border_hex="1E3A5F",
    header_bottom_border_sz="12",
    heading_size_pt=10.0,
    heading_border_sz="6",
)

_THEMES: dict[str, _TemplateTheme] = {
    CLASSIC_THEME.name: CLASSIC_THEME,
    MODERN_THEME.name: MODERN_THEME,
}


def _set_bottom_border(
    paragraph: object,
    color: str,
    *,
    sz: str = "4",
    space: str = "2",
) -> None:
    """Attach a single-line bottom border to a paragraph."""
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), sz)
    bottom.set(qn("w:space"), space)
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _configure_styles(doc: Document, theme: _TemplateTheme) -> None:
    """Configure page geometry, body font defaults, and bullet hanging indents."""
    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)

    normal = doc.styles["Normal"]
    normal.font.name = theme.font_name
    normal.font.size = Pt(10)
    normal.font.color.rgb = theme.body_text_color
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.line_spacing = 1.08

    if "List Bullet" in doc.styles:
        bullet_style = doc.styles["List Bullet"]
        bullet_style.font.name = theme.font_name
        bullet_style.font.size = Pt(10)
        bullet_style.font.color.rgb = theme.body_text_color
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


def _add_section_heading(doc: Document, title: str, theme: _TemplateTheme) -> None:
    """Add a bold uppercase section heading with 7 pt top spacing and a bottom rule."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(title)
    run.bold = True
    run.font.name = theme.font_name
    run.font.size = Pt(theme.heading_size_pt)
    run.font.color.rgb = theme.accent_color
    _set_bottom_border(p, theme.accent_hex, sz=theme.heading_border_sz)


def _add_bullet_paragraph(doc: Document, text: str) -> None:
    """Add a bullet paragraph with consistent hanging indent and 2.5 pt bottom spacing."""
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Inches(0.22)
    p.paragraph_format.first_line_indent = Inches(-0.14)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.08
    p.add_run(text)


def _build_template(theme: _TemplateTheme, output_path: Path) -> Path:
    """Build a single-column ATS-safe docxtpl template for the given theme."""
    doc = Document()
    _configure_styles(doc, theme)

    # Header: Name, optional Target Role, Contact, Links, optional Spoken Languages
    name_p = doc.add_paragraph()
    name_p.alignment = theme.header_alignment
    name_p.paragraph_format.space_after = Pt(1)
    name_run = name_p.add_run("{{ basics.name }}")
    name_run.bold = True
    name_run.font.name = theme.font_name
    name_run.font.size = Pt(theme.name_size_pt)
    name_run.font.color.rgb = theme.name_color

    _add_tag(doc, "{%p if target_role %}")
    role_p = doc.add_paragraph()
    role_p.alignment = theme.header_alignment
    role_p.paragraph_format.space_before = Pt(0)
    role_p.paragraph_format.space_after = Pt(2)
    role_run = role_p.add_run("{{ target_role }}")
    role_run.bold = True
    role_run.font.name = theme.font_name
    role_run.font.size = Pt(10.5)
    role_run.font.color.rgb = theme.accent_color
    _add_tag(doc, "{%p endif %}")

    contact_p = doc.add_paragraph()
    contact_p.alignment = theme.header_alignment
    contact_p.paragraph_format.space_after = Pt(1)
    contact_run = contact_p.add_run(
        "{{ basics.location }} | {{ basics.email }} | {{ basics.phone }}"
    )
    contact_run.font.size = Pt(9)
    contact_run.font.color.rgb = theme.subtle_text_color

    links_p = doc.add_paragraph()
    links_p.alignment = theme.header_alignment
    links_p.paragraph_format.space_after = Pt(1)
    links_run = links_p.add_run(
        "{{ basics.linkedin }} | {{ basics.github }}"
        "{% if basics.google_play_dev %} | {{ basics.google_play_dev }}{% endif %}"
    )
    links_run.font.size = Pt(9)
    links_run.font.color.rgb = theme.subtle_text_color

    _add_tag(doc, "{%p if basics.languages_spoken %}")
    lang_p = doc.add_paragraph()
    lang_p.alignment = theme.header_alignment
    lang_p.paragraph_format.space_after = Pt(2)
    lang_run = lang_p.add_run("Languages: {{ basics.languages_spoken | join(', ') }}")
    lang_run.font.size = Pt(9)
    lang_run.font.color.rgb = theme.subtle_text_color
    _add_tag(doc, "{%p endif %}")

    if theme.header_bottom_border_hex:
        # Unconditional accent bar ensures consistent framing even when optional header lines omit.
        rule_p = doc.add_paragraph()
        rule_p.paragraph_format.space_before = Pt(0)
        rule_p.paragraph_format.space_after = Pt(2)
        rule_p.paragraph_format.line_spacing = Pt(2)
        _set_bottom_border(
            rule_p,
            theme.header_bottom_border_hex,
            sz=theme.header_bottom_border_sz,
            space="1",
        )

    # Summary
    _add_section_heading(doc, "SUMMARY", theme)
    summary_p = doc.add_paragraph()
    summary_p.paragraph_format.space_after = Pt(2)
    summary_p.add_run("{{ summary }}")

    # Skills (bold category labels)
    _add_tag(doc, "{%p if skills %}")
    _add_section_heading(doc, "SKILLS", theme)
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
    _add_section_heading(doc, "EXPERIENCE", theme)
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
    dates_run.font.color.rgb = theme.accent_color

    _add_tag(doc, "{%p if exp.company_context %}")
    ctx_p = doc.add_paragraph()
    ctx_p.paragraph_format.space_before = Pt(0)
    ctx_p.paragraph_format.space_after = Pt(1.5)
    ctx_p.paragraph_format.keep_with_next = True
    ctx_run = ctx_p.add_run("{{ exp.company_context }}")
    ctx_run.italic = True
    ctx_run.font.size = Pt(9.5)
    ctx_run.font.color.rgb = theme.subtle_text_color
    _add_tag(doc, "{%p endif %}")

    _add_tag(doc, "{%p for bullet in exp.bullets %}")
    _add_bullet_paragraph(doc, "{{ bullet }}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    # Projects
    _add_tag(doc, "{%p if projects %}")
    _add_section_heading(doc, "PROJECTS", theme)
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
    _add_section_heading(doc, "EDUCATION", theme)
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
    edu_dates.font.color.rgb = theme.accent_color
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    # Certifications
    _add_tag(doc, "{%p if certifications %}")
    _add_section_heading(doc, "CERTIFICATIONS", theme)
    _add_tag(doc, "{%p for cert in certifications %}")
    _add_bullet_paragraph(doc, "{{ cert }}")
    _add_tag(doc, "{%p endfor %}")
    _add_tag(doc, "{%p endif %}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return output_path


def build_ats_classic_template(output_path: Path = DEFAULT_CLASSIC_OUTPUT) -> Path:
    """Build the single-column ATS-safe `ats_classic.docx` docxtpl template."""
    return _build_template(CLASSIC_THEME, output_path)


def build_ats_modern_template(output_path: Path = DEFAULT_MODERN_OUTPUT) -> Path:
    """Build the single-column ATS-safe `ats_modern.docx` docxtpl template."""
    return _build_template(MODERN_THEME, output_path)


def build_all_templates(output_dir: Path = DEFAULT_TEMPLATES_DIR) -> list[Path]:
    """Generate both `ats_classic.docx` and `ats_modern.docx` in `output_dir`."""
    return [
        build_ats_classic_template(output_dir / "ats_classic.docx"),
        build_ats_modern_template(output_dir / "ats_modern.docx"),
    ]


def main() -> None:
    """CLI entrypoint for generating ATS-safe resume templates."""
    parser = argparse.ArgumentParser(description="Build ATS-safe DOCX templates for resume-forge.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional destination path for a single generated template.",
    )
    parser.add_argument(
        "--variant",
        choices=tuple(_THEMES.keys()),
        default=None,
        help="Template variant to build when generating a single template ('classic' or 'modern').",
    )
    args = parser.parse_args()

    if args.output is not None:
        variant = args.variant or "classic"
        generated = _build_template(_THEMES[variant], args.output)
        print(f"Generated {generated}")
        return

    if args.variant is not None:
        default_path = (
            DEFAULT_CLASSIC_OUTPUT if args.variant == "classic" else DEFAULT_MODERN_OUTPUT
        )
        generated = _build_template(_THEMES[args.variant], default_path)
        print(f"Generated {generated}")
        return

    for generated in build_all_templates():
        print(f"Generated {generated}")


if __name__ == "__main__":
    main()
