"""Unit and integration tests for programmatic ATS-safe template generation."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn

from resume_forge.renderer import load_resume_input, render_resume

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_SCRIPT = REPO_ROOT / "templates" / "build_templates.py"
EXAMPLE_PROFILE = REPO_ROOT / "data" / "master_profile.example.json"


def test_build_templates_script_generates_ats_safe_docx(tmp_path: Path) -> None:
    out_template = tmp_path / "ats_classic.docx"
    proc = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--output", str(out_template)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_template.exists()

    doc = Document(str(out_template))

    # Single-column ATS-safe checks: no tables, no floating text boxes
    assert len(doc.tables) == 0
    with zipfile.ZipFile(out_template) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
    assert "txbxContent" not in document_xml
    assert "<w:cols" not in document_xml or 'w:num="2"' not in document_xml

    # 0.5-inch page margins on all sides (720 twips == 0.5 inches)
    for section in doc.sections:
        assert round(section.top_margin.inches, 2) == 0.5
        assert round(section.bottom_margin.inches, 2) == 0.5
        assert round(section.left_margin.inches, 2) == 0.5
        assert round(section.right_margin.inches, 2) == 0.5

    # Body font is Calibri 10-10.5 pt
    normal_style = doc.styles["Normal"]
    assert normal_style.font.name == "Calibri"
    assert normal_style.font.size is not None
    assert 10.0 <= normal_style.font.size.pt <= 10.5

    # Centered header formatting checks
    name_para = next(p for p in doc.paragraphs if "{{ basics.name }}" in p.text)
    assert name_para.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert name_para.runs[0].bold is True
    assert 16.0 <= name_para.runs[0].font.size.pt <= 18.0

    role_para = next(p for p in doc.paragraphs if "{{ target_role }}" in p.text)
    assert role_para.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert role_para.runs[0].font.size.pt == 10.5

    contact_para = next(p for p in doc.paragraphs if "{{ basics.email }}" in p.text)
    assert contact_para.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert contact_para.runs[0].font.size.pt == 9.0

    # Experience role header uses right-aligned tab stop for dates, and context is italic
    exp_para = next(p for p in doc.paragraphs if "{{ exp.role }}" in p.text)
    assert any(
        ts.alignment == WD_TAB_ALIGNMENT.RIGHT and round(ts.position.inches, 2) == 7.5
        for ts in exp_para.paragraph_format.tab_stops
    )
    assert "\t{{ exp.dates }}" in exp_para.text

    ctx_para = next(p for p in doc.paragraphs if "{{ exp.company_context }}" in p.text)
    assert ctx_para.runs[0].italic is True

    # Bullet hanging indent & tight spacing (2-3pt between bullets, 6-8pt before headings)
    bullet_para = next(p for p in doc.paragraphs if p.text == "{{ bullet }}")
    assert bullet_para.paragraph_format.left_indent.inches > 0
    assert bullet_para.paragraph_format.first_line_indent.inches < 0
    assert 2.0 <= bullet_para.paragraph_format.space_after.pt <= 3.0

    # Bold skill category labels
    skill_para = next(p for p in doc.paragraphs if "{{ category }}" in p.text)
    assert skill_para.runs[0].bold is True

    # Bold section headers have bottom borders and 6-8pt top spacing
    bordered_headings = []
    for paragraph in doc.paragraphs:
        p_pr = paragraph._p.pPr
        if p_pr is None:
            continue
        p_bdr = p_pr.find(qn("w:pBdr"))
        if p_bdr is not None and p_bdr.find(qn("w:bottom")) is not None:
            assert any(run.bold for run in paragraph.runs)
            assert 6.0 <= paragraph.paragraph_format.space_before.pt <= 8.0
            bordered_headings.append(paragraph.text.strip())

    assert bordered_headings == [
        "SUMMARY",
        "SKILLS",
        "EXPERIENCE",
        "PROJECTS",
        "EDUCATION",
        "CERTIFICATIONS",
    ]


def test_ats_classic_renders_example_profile_cleanly(tmp_path: Path) -> None:
    out_template = tmp_path / "ats_classic.docx"
    subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--output", str(out_template)],
        check=True,
    )

    resume, source_kind = load_resume_input(EXAMPLE_PROFILE)
    assert source_kind == "master_profile"

    rendered_docx = tmp_path / "example.docx"
    render_resume(resume, out_template, rendered_docx)
    assert rendered_docx.exists()

    doc = Document(str(rendered_docx))
    full_text = "\n".join(p.text for p in doc.paragraphs if p.text)

    # Zero unrendered template markers
    assert "{{" not in full_text
    assert "}}" not in full_text
    assert "{%" not in full_text
    assert "%}" not in full_text
    assert "None" not in full_text

    # Expected content from data/master_profile.example.json
    assert "Alex Rivera" in full_text
    assert "Senior Backend Engineer" in full_text
    assert "Languages: English, Spanish" in full_text
    assert "Backend engineer with 6 years of experience" in full_text
    assert "Languages: Python, Go, SQL, Bash" in full_text
    assert "Frameworks & Libraries: FastAPI, Pydantic, Typer, pytest" in full_text
    assert "Cloud & Infrastructure: Kubernetes, Terraform, Docker, PostgreSQL, Redis" in full_text
    assert "Observability & CI: Prometheus, Grafana, OpenTelemetry, GitHub Actions" in full_text
    assert (
        "Senior Software Engineer — Acme Cloud Systems | Austin, TX (Remote)\t2022-03 - Present"
        in full_text
    )
    assert "B2B observability and log-analytics SaaS platform" in full_text
    assert "Reduced event ingestion p95 latency by 38%" in full_text
    assert (
        "Software Engineer — Northstar Data Labs | Dallas, TX\t2019-06 - 2022-02"
        in full_text
    )
    assert "Expanded automated pytest integration coverage from 45% to 88%" in full_text
    assert "Structured Log CLI" in full_text
    assert "Terraform Drift Notifier" not in full_text
    assert "B.S. in Computer Science" in full_text
    assert "Certified Kubernetes Administrator (CKA)" in full_text
