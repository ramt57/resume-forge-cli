"""Unit tests for pure-Python ReportLab PDF generation and pypdf page counting."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader

from resume_forge.pdf import PDFExportError, count_pdf_pages, render_resume_pdf
from resume_forge.schema import TailoredResume
from resume_forge.verifier import verify_artifacts


def _sample_resume_dict(*, bullet_count: int = 3) -> dict[str, Any]:
    return {
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
            "google_play_dev": "https://play.google.com/store/apps/dev?id=123456",
            "languages_spoken": ["English", "Spanish"],
            "target_titles": ["Senior Backend Engineer"],
        },
        "summary": "Backend engineer shipping reliable APIs with <20ms p95 latency at AT&T scale.",
        "summary_angle": "backend",
        "target_role": "Senior Backend Engineer",
        "skills": {
            "ai_llm_and_pipelines": ["Structured Outputs", "Prompt Evaluation"],
            "ci_cd_and_devops": ["GitHub Actions", "Docker"],
        },
        "experience": [
            {
                "id": "exp-1",
                "role": "Senior Engineer",
                "company": "AT&T Cloud",
                "company_context": "Core platform team serving 10M+ requests/day.",
                "location": "Remote",
                "dates": "2022 - Present",
                "bullets": [
                    f"Delivered service improvement #{i + 1} reducing p95 latency <20ms & errors."
                    for i in range(bullet_count)
                ],
            }
        ],
        "projects": [
            {
                "id": "proj-1",
                "name": "LogForge & Trace",
                "type": "Open Source",
                "link": "https://github.com/alex-rivera-example/logforge",
                "tech_stack": ["Python", "FastAPI"],
                "summary": "Fast structured log parser handling XML <tags> & JSON.",
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2015 - 2019",
                "include_by_default": True,
            }
        ],
        "certifications": ["AWS Certified Solutions Architect"],
    }


def test_render_resume_pdf_single_page_layout_and_xml_escaping(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_resume_dict(bullet_count=3))
    out_pdf = tmp_path / "nested" / "resume.pdf"

    result = render_resume_pdf(resume, out_pdf)

    assert result.output_path == out_pdf
    assert result.page_count == 1
    assert out_pdf.exists()
    assert count_pdf_pages(out_pdf) == 1

    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) == 1
    text = reader.pages[0].extract_text() or ""

    assert "Alex Rivera" in text
    assert "Senior Backend Engineer" in text
    assert "AI, LLM & Pipelines:" in text
    assert "CI/CD & DevOps:" in text
    assert "AT&T Cloud" in text
    assert "2022 - Present" in text
    assert "<20ms" in text
    assert "LogForge & Trace" in text
    assert "AWS Certified Solutions Architect" in text


def test_render_resume_pdf_is_deterministic(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_resume_dict(bullet_count=2))
    first = render_resume_pdf(resume, tmp_path / "first.pdf")
    second = render_resume_pdf(resume, tmp_path / "second.pdf")

    assert first.output_path.read_bytes() == second.output_path.read_bytes()


def test_render_resume_pdf_multipage_detection_and_strict_semantics(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_resume_dict(bullet_count=75))
    out_pdf = tmp_path / "long_resume.pdf"

    result = render_resume_pdf(resume, out_pdf)

    assert result.page_count > 1
    assert count_pdf_pages(out_pdf) == result.page_count

    warn_report = verify_artifacts(
        target_path=out_pdf,
        pdf_path=out_pdf,
        pdf_page_count=result.page_count,
        strict=False,
    )
    assert warn_report.pdf_status == "WARN"
    assert warn_report.exit_code == 0
    assert any("pages" in warning for warning in warn_report.warnings)

    strict_report = verify_artifacts(
        target_path=out_pdf,
        pdf_path=out_pdf,
        pdf_page_count=result.page_count,
        strict=True,
    )
    assert strict_report.pdf_status == "FAIL"
    assert strict_report.exit_code == 1


def test_pdf_error_handling_for_invalid_paths_and_corrupt_files(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_resume_dict(bullet_count=1))

    with pytest.raises(PDFExportError, match="directory"):
        render_resume_pdf(resume, tmp_path)

    with pytest.raises(PDFExportError, match="not found"):
        count_pdf_pages(tmp_path / "missing.pdf")

    with pytest.raises(PDFExportError, match="directory"):
        count_pdf_pages(tmp_path)

    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"NOT_A_PDF")
    with pytest.raises(PDFExportError, match="Could not read PDF"):
        count_pdf_pages(corrupt)


def test_render_resume_pdf_modern_style_left_aligned_deterministic_and_validated(
    tmp_path: Path,
) -> None:
    resume = TailoredResume.model_validate(_sample_resume_dict(bullet_count=3))
    classic_pdf = tmp_path / "classic.pdf"
    modern_pdf_a = tmp_path / "modern_a.pdf"
    modern_pdf_b = tmp_path / "modern_b.pdf"

    classic_res = render_resume_pdf(resume, classic_pdf, style="classic")
    modern_res_a = render_resume_pdf(resume, modern_pdf_a, style="modern")
    render_resume_pdf(resume, modern_pdf_b, style="  MODERN  ")  # type: ignore[arg-type]

    assert classic_res.page_count == 1
    assert modern_res_a.page_count == 1
    assert modern_pdf_a.read_bytes() == modern_pdf_b.read_bytes()
    assert modern_pdf_a.read_bytes() != classic_pdf.read_bytes()

    modern_reader = PdfReader(str(modern_pdf_a))
    text = modern_reader.pages[0].extract_text() or ""
    assert "Alex Rivera" in text
    assert "AT&T Cloud" in text
    assert "<20ms" in text
    assert "LogForge & Trace" in text

    # Compare horizontal anchor of name text: modern is left-aligned (~36 pt), classic is centered.
    def _name_x(pdf_path: Path) -> float:
        captured: list[float] = []

        def visitor(text_chunk: str, _cm: object, tm: list[float], _fd: object, _fs: float) -> None:
            if "Alex Rivera" in text_chunk:
                captured.append(float(tm[4]))

        PdfReader(str(pdf_path)).pages[0].extract_text(visitor_text=visitor)
        assert captured, f"Could not locate name coordinates in {pdf_path}"
        return captured[0]

    assert _name_x(modern_pdf_a) < 60.0
    assert _name_x(classic_pdf) > 200.0

    with pytest.raises(PDFExportError, match="classic, modern"):
        render_resume_pdf(resume, tmp_path / "invalid.pdf", style="fancy")  # type: ignore[arg-type]
