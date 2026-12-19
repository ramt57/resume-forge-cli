"""Pure-Python ATS-safe PDF rendering (ReportLab) and page counting (pypdf)."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable, HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from resume_forge.renderer import format_skill_category
from resume_forge.schema import TailoredResume

# Mirror visual constants from templates/build_templates.py (US Letter, 0.5 in margins).
_PAGE_SIZE = letter
_MARGIN = 0.5 * inch
_CONTENT_WIDTH = _PAGE_SIZE[0] - 2 * _MARGIN  # 7.5 in
_HEADING_BORDER_COLOR = colors.HexColor("#CBD5E1")
_DARK_TEXT_COLOR = colors.HexColor("#111111")
_NAVY_MUTED_COLOR = colors.HexColor("#334155")
_SUBTLE_GRAY_COLOR = colors.HexColor("#555555")

_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_FONT_ITALIC = "Helvetica-Oblique"

_BODY_FONT_SIZE = 9.5
_BODY_LEADING = 11.0
_BULLET_LEFT_INDENT = 0.22 * inch
_BULLET_INDENT = 0.08 * inch
_DATE_COLUMN_GAP = 10.0


class PDFExportError(Exception):
    """Raised when PDF generation or page-count inspection fails."""


@dataclass(frozen=True)
class PDFExportResult:
    """Outcome of rendering a TailoredResume directly to a PDF file."""

    output_path: Path
    page_count: int


class _RightAlignedRowFlowable(Flowable):
    """Single-baseline row mimicking a Word right tab stop with zero layout tables."""

    def __init__(
        self,
        left_markup: str,
        right_text: str,
        left_style: ParagraphStyle,
        *,
        right_color: colors.Color = _NAVY_MUTED_COLOR,
        right_font_size: float = _BODY_FONT_SIZE,
        space_before: float = 0.0,
        space_after: float = 1.0,
        keep_with_next: bool = True,
    ) -> None:
        super().__init__()
        self._left_markup = left_markup
        self._right_text = right_text
        self._left_style = left_style
        self._right_color = right_color
        self._right_font_size = right_font_size
        self.spaceBefore = space_before
        self.spaceAfter = space_after
        self.keepWithNext = keep_with_next
        self._paragraph: Paragraph | None = None
        self._right_width = stringWidth(right_text, _FONT_REGULAR, right_font_size)
        self._width = _CONTENT_WIDTH
        self._height = left_style.leading

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self._width = availWidth
        max_left = max(availWidth - self._right_width - _DATE_COLUMN_GAP, availWidth * 0.45)
        self._paragraph = Paragraph(self._left_markup, self._left_style)
        _, p_height = self._paragraph.wrap(max_left, availHeight)
        self._height = max(p_height, self._left_style.leading)
        return availWidth, self._height

    def draw(self) -> None:
        if self._paragraph is None:
            return
        self._paragraph.drawOn(self.canv, 0, 0)
        if self._right_text:
            baseline_y = self._height - self._right_font_size - 0.5
            self.canv.saveState()
            self.canv.setFillColor(self._right_color)
            self.canv.setFont(_FONT_REGULAR, self._right_font_size)
            self.canv.drawRightString(self._width, baseline_y, self._right_text)
            self.canv.restoreState()


def _esc(text: object) -> str:
    """Escape dynamic user text for safe inclusion in ReportLab Paragraph markup."""
    return escape(str(text))


def _build_styles() -> dict[str, ParagraphStyle]:
    return {
        "name": ParagraphStyle(
            "ResumeName",
            fontName=_FONT_BOLD,
            fontSize=17,
            leading=20,
            textColor=_DARK_TEXT_COLOR,
            alignment=TA_CENTER,
            spaceAfter=1.5,
        ),
        "role": ParagraphStyle(
            "ResumeRole",
            fontName=_FONT_BOLD,
            fontSize=10.5,
            leading=12.5,
            textColor=_NAVY_MUTED_COLOR,
            alignment=TA_CENTER,
            spaceAfter=2,
        ),
        "contact": ParagraphStyle(
            "ResumeContact",
            fontName=_FONT_REGULAR,
            fontSize=8.75,
            leading=10.5,
            textColor=_SUBTLE_GRAY_COLOR,
            alignment=TA_CENTER,
            spaceAfter=1,
        ),
        "heading": ParagraphStyle(
            "SectionHeading",
            fontName=_FONT_BOLD,
            fontSize=10.0,
            leading=12.0,
            textColor=_NAVY_MUTED_COLOR,
            alignment=TA_LEFT,
            spaceBefore=7,
            spaceAfter=1.5,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "ResumeBody",
            fontName=_FONT_REGULAR,
            fontSize=_BODY_FONT_SIZE,
            leading=_BODY_LEADING,
            textColor=_DARK_TEXT_COLOR,
            alignment=TA_LEFT,
            spaceAfter=2,
        ),
        "row_left": ParagraphStyle(
            "RowLeft",
            fontName=_FONT_REGULAR,
            fontSize=_BODY_FONT_SIZE,
            leading=_BODY_LEADING,
            textColor=_DARK_TEXT_COLOR,
            alignment=TA_LEFT,
            spaceAfter=0,
        ),
        "context": ParagraphStyle(
            "CompanyContext",
            fontName=_FONT_ITALIC,
            fontSize=8.75,
            leading=10.5,
            textColor=_SUBTLE_GRAY_COLOR,
            alignment=TA_LEFT,
            spaceAfter=1.5,
            keepWithNext=True,
        ),
        "bullet": ParagraphStyle(
            "ResumeBullet",
            fontName=_FONT_REGULAR,
            fontSize=_BODY_FONT_SIZE,
            leading=_BODY_LEADING,
            textColor=_DARK_TEXT_COLOR,
            alignment=TA_LEFT,
            leftIndent=_BULLET_LEFT_INDENT,
            bulletIndent=_BULLET_INDENT,
            spaceAfter=2.5,
        ),
        "proj_header": ParagraphStyle(
            "ProjectHeader",
            fontName=_FONT_REGULAR,
            fontSize=_BODY_FONT_SIZE,
            leading=_BODY_LEADING,
            textColor=_DARK_TEXT_COLOR,
            alignment=TA_LEFT,
            spaceBefore=3.5,
            spaceAfter=1,
            keepWithNext=True,
        ),
    }


def _add_section_heading(
    story: list[Flowable], title: str, styles: dict[str, ParagraphStyle]
) -> None:
    story.append(Paragraph(_esc(title), styles["heading"]))
    hr = HRFlowable(
        width="100%",
        thickness=0.6,
        color=_HEADING_BORDER_COLOR,
        spaceBefore=0,
        spaceAfter=3,
    )
    hr.keepWithNext = True
    story.append(hr)


def _build_story(resume: TailoredResume) -> list[Flowable]:
    styles = _build_styles()
    story: list[Flowable] = []

    # Centered Header
    story.append(Paragraph(_esc(resume.basics.name), styles["name"]))
    if resume.target_role:
        story.append(Paragraph(_esc(resume.target_role), styles["role"]))

    contact_parts = [
        _esc(resume.basics.location),
        _esc(resume.basics.email),
        _esc(resume.basics.phone),
    ]
    story.append(Paragraph(" | ".join(contact_parts), styles["contact"]))

    links_parts = [_esc(resume.basics.linkedin), _esc(resume.basics.github)]
    if resume.basics.google_play_dev:
        links_parts.append(_esc(resume.basics.google_play_dev))
    story.append(Paragraph(" | ".join(links_parts), styles["contact"]))

    if resume.basics.languages_spoken:
        langs = ", ".join(_esc(lang) for lang in resume.basics.languages_spoken)
        story.append(Paragraph(f"Languages: {langs}", styles["contact"]))

    story.append(Spacer(1, 2))

    # Summary
    _add_section_heading(story, "SUMMARY", styles)
    story.append(Paragraph(_esc(resume.summary), styles["body"]))

    # Skills (formatted labels mirroring renderer.format_skill_category)
    if resume.skills:
        _add_section_heading(story, "SKILLS", styles)
        formatted_skills: dict[str, list[str]] = {}
        for category, items in resume.skills.items():
            label = format_skill_category(category)
            formatted_skills.setdefault(label, []).extend(items)
        for label, items in formatted_skills.items():
            joined = ", ".join(_esc(item) for item in items)
            story.append(Paragraph(f"<b>{_esc(label)}:</b> {joined}", styles["body"]))

    # Experience (right-aligned dates via single-baseline Flowable, zero layout tables)
    if resume.experience:
        _add_section_heading(story, "EXPERIENCE", styles)
        for exp in resume.experience:
            left_markup = (
                f"<b>{_esc(exp.role)}</b> — {_esc(exp.company)} | {_esc(exp.location)}"
            )
            story.append(
                _RightAlignedRowFlowable(
                    left_markup=left_markup,
                    right_text=exp.dates,
                    left_style=styles["row_left"],
                    space_before=4,
                    space_after=1,
                    keep_with_next=True,
                )
            )
            if exp.company_context:
                story.append(Paragraph(_esc(exp.company_context), styles["context"]))
            for bullet in exp.bullets:
                story.append(Paragraph(_esc(bullet), styles["bullet"], bulletText="•"))

    # Projects
    if resume.projects:
        _add_section_heading(story, "PROJECTS", styles)
        for proj in resume.projects:
            link_part = f" | {_esc(proj.link)}" if proj.link else ""
            story.append(
                Paragraph(
                    f"<b>{_esc(proj.name)}</b> ({_esc(proj.type)}){link_part}",
                    styles["proj_header"],
                )
            )
            tech_part = (
                f" (Tech: {', '.join(_esc(t) for t in proj.tech_stack)})"
                if proj.tech_stack
                else ""
            )
            story.append(Paragraph(f"{_esc(proj.summary)}{tech_part}", styles["body"]))

    # Education (right-aligned dates via single-baseline Flowable)
    if resume.education:
        _add_section_heading(story, "EDUCATION", styles)
        for edu in resume.education:
            left_markup = (
                f"<b>{_esc(edu.degree)}</b> — {_esc(edu.institution)}, {_esc(edu.location)}"
            )
            story.append(
                _RightAlignedRowFlowable(
                    left_markup=left_markup,
                    right_text=edu.dates,
                    left_style=styles["row_left"],
                    space_before=1.5,
                    space_after=2,
                    keep_with_next=False,
                )
            )

    # Certifications
    if resume.certifications:
        _add_section_heading(story, "CERTIFICATIONS", styles)
        for cert in resume.certifications:
            story.append(Paragraph(_esc(cert), styles["bullet"], bulletText="•"))

    return story


def render_resume_pdf(resume: TailoredResume, output_path: Path) -> PDFExportResult:
    """Render a TailoredResume directly to an ATS-safe single-column PDF in pure Python.

    Renders into an in-memory BytesIO buffer first so failed renders never leave truncated files.
    """
    if output_path.exists() and output_path.is_dir():
        raise PDFExportError(
            f"PDF output path is a directory, expected a .pdf file: {output_path}"
        )

    buffer = BytesIO()
    page_counter = {"count": 0}

    def _track_page(canvas: object, doc: object) -> None:
        page_counter["count"] = max(page_counter["count"], int(canvas.getPageNumber()))

    try:
        doc = SimpleDocTemplate(
            buffer,
            pagesize=_PAGE_SIZE,
            leftMargin=_MARGIN,
            rightMargin=_MARGIN,
            topMargin=_MARGIN,
            bottomMargin=_MARGIN,
            title=f"{resume.basics.name} - Resume",
            author=resume.basics.name,
            invariant=1,
        )
        story = _build_story(resume)
        doc.build(story, onFirstPage=_track_page, onLaterPages=_track_page)
        pdf_bytes = buffer.getvalue()
        page_count = max(page_counter["count"], 1)
    except Exception as exc:
        raise PDFExportError(f"Failed to generate PDF '{output_path}': {exc}") from exc

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(pdf_bytes)
    except OSError as exc:
        raise PDFExportError(f"Could not write PDF file '{output_path}': {exc}") from exc

    return PDFExportResult(output_path=output_path, page_count=page_count)


def count_pdf_pages(pdf_path: Path) -> int:
    """Count pages in an existing PDF file using pure-Python pypdf."""
    if not pdf_path.exists():
        raise PDFExportError(f"PDF file not found: {pdf_path}")
    if pdf_path.is_dir():
        raise PDFExportError(f"PDF path is a directory, expected a .pdf file: {pdf_path}")

    try:
        reader = PdfReader(str(pdf_path))
        return len(reader.pages)
    except (PdfReadError, OSError, ValueError) as exc:
        raise PDFExportError(f"Could not read PDF file '{pdf_path}': {exc}") from exc
