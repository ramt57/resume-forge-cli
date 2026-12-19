"""Unit and integration tests for programmatic ATS-safe template generation."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml.ns import qn

from resume_forge.renderer import load_resume_input, render_resume
from resume_forge.schema import TailoredResume

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_SCRIPT = REPO_ROOT / "templates" / "build_templates.py"
EXAMPLE_PROFILE = REPO_ROOT / "data" / "master_profile.example.json"
CLASSIC_TEMPLATE = REPO_ROOT / "templates" / "ats_classic.docx"
MODERN_TEMPLATE = REPO_ROOT / "templates" / "ats_modern.docx"
README_PATH = REPO_ROOT / "README.md"
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"


def _assert_ats_safe_docx(template_path: Path) -> Document:
    doc = Document(str(template_path))
    assert len(doc.tables) == 0
    with zipfile.ZipFile(template_path) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
    assert "txbxContent" not in document_xml
    assert "<w:cols" not in document_xml or 'w:num="2"' not in document_xml
    for section in doc.sections:
        assert round(section.top_margin.inches, 2) == 0.5
        assert round(section.bottom_margin.inches, 2) == 0.5
        assert round(section.left_margin.inches, 2) == 0.5
        assert round(section.right_margin.inches, 2) == 0.5
    return doc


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
    assert "Observability & Ci: Prometheus, Grafana, OpenTelemetry, GitHub Actions" in full_text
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


def test_build_templates_default_generates_both_committed_variants() -> None:
    proc = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert CLASSIC_TEMPLATE.is_file()
    assert MODERN_TEMPLATE.is_file()
    assert "ats_classic.docx" in proc.stdout
    assert "ats_modern.docx" in proc.stdout


def test_ats_modern_template_is_ats_safe_with_modern_styling(tmp_path: Path) -> None:
    out_template = tmp_path / "ats_modern.docx"
    proc = subprocess.run(
        [
            sys.executable,
            str(BUILD_SCRIPT),
            "--variant",
            "modern",
            "--output",
            str(out_template),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert out_template.exists()

    doc = _assert_ats_safe_docx(out_template)

    normal_style = doc.styles["Normal"]
    assert normal_style.font.name == "Arial"
    assert normal_style.font.size is not None
    assert 10.0 <= normal_style.font.size.pt <= 10.5

    # Left-aligned header checks
    name_para = next(p for p in doc.paragraphs if "{{ basics.name }}" in p.text)
    assert name_para.alignment == WD_ALIGN_PARAGRAPH.LEFT
    assert name_para.runs[0].bold is True
    assert name_para.runs[0].font.size.pt == 18.0

    role_para = next(p for p in doc.paragraphs if "{{ target_role }}" in p.text)
    assert role_para.alignment == WD_ALIGN_PARAGRAPH.LEFT
    assert role_para.runs[0].font.size.pt == 10.5

    contact_para = next(p for p in doc.paragraphs if "{{ basics.email }}" in p.text)
    assert contact_para.alignment == WD_ALIGN_PARAGRAPH.LEFT
    assert contact_para.runs[0].font.size.pt == 9.0

    # Experience right-aligned tab stop and hanging bullet indent
    exp_para = next(p for p in doc.paragraphs if "{{ exp.role }}" in p.text)
    assert any(
        ts.alignment == WD_TAB_ALIGNMENT.RIGHT and round(ts.position.inches, 2) == 7.5
        for ts in exp_para.paragraph_format.tab_stops
    )
    assert "\t{{ exp.dates }}" in exp_para.text

    bullet_para = next(p for p in doc.paragraphs if p.text == "{{ bullet }}")
    assert bullet_para.paragraph_format.left_indent.inches > 0
    assert bullet_para.paragraph_format.first_line_indent.inches < 0
    assert 2.0 <= bullet_para.paragraph_format.space_after.pt <= 3.0

    skill_para = next(p for p in doc.paragraphs if "{{ category }}" in p.text)
    assert skill_para.runs[0].bold is True

    # Accent header rule (empty bordered paragraph) + navy bordered section headings
    accent_rules = 0
    bordered_headings = []
    for paragraph in doc.paragraphs:
        p_pr = paragraph._p.pPr
        if p_pr is None:
            continue
        p_bdr = p_pr.find(qn("w:pBdr"))
        if p_bdr is None:
            continue
        bottom = p_bdr.find(qn("w:bottom"))
        if bottom is None:
            continue
        assert bottom.get(qn("w:color")) == "1E3A5F"
        if not paragraph.text.strip():
            accent_rules += 1
        else:
            assert any(run.bold for run in paragraph.runs)
            assert 6.0 <= paragraph.paragraph_format.space_before.pt <= 8.0
            bordered_headings.append(paragraph.text.strip())

    assert accent_rules == 1
    assert bordered_headings == [
        "SUMMARY",
        "SKILLS",
        "EXPERIENCE",
        "PROJECTS",
        "EDUCATION",
        "CERTIFICATIONS",
    ]


def test_ats_modern_renders_example_profile_cleanly(tmp_path: Path) -> None:
    out_template = tmp_path / "ats_modern.docx"
    subprocess.run(
        [
            sys.executable,
            str(BUILD_SCRIPT),
            "--variant",
            "modern",
            "--output",
            str(out_template),
        ],
        check=True,
    )

    resume, source_kind = load_resume_input(EXAMPLE_PROFILE)
    assert source_kind == "master_profile"

    rendered_docx = tmp_path / "example_modern.docx"
    render_resume(resume, out_template, rendered_docx)
    assert rendered_docx.exists()

    doc = _assert_ats_safe_docx(rendered_docx)
    full_text = "\n".join(p.text for p in doc.paragraphs if p.text)

    for marker in ("{{", "}}", "{%", "%}", "None"):
        assert marker not in full_text

    assert "Alex Rivera" in full_text
    assert "Senior Backend Engineer" in full_text
    assert "Languages: English, Spanish" in full_text
    assert "Backend engineer with 6 years of experience" in full_text
    assert "Languages: Python, Go, SQL, Bash" in full_text
    assert (
        "Senior Software Engineer — Acme Cloud Systems | Austin, TX (Remote)\t2022-03 - Present"
        in full_text
    )
    assert "Structured Log CLI" in full_text
    assert "B.S. in Computer Science" in full_text
    assert "Certified Kubernetes Administrator (CKA)" in full_text


def test_ats_modern_renders_minimal_profile_without_orphaned_sections(tmp_path: Path) -> None:
    minimal = TailoredResume.model_validate(
        {
            "basics": {
                "name": "Jordan Lee",
                "location": "Seattle, WA",
                "email": "jordan.lee@example.com",
                "phone": "+1-555-010-0100",
                "linkedin": "https://www.linkedin.com/in/jordan-lee",
                "github": "https://github.com/jordan-lee",
                "google_play_dev": None,
                "languages_spoken": [],
                "target_titles": [],
            },
            "summary": "Backend engineer focused on reliable distributed systems.",
            "summary_angle": "general",
            "target_role": None,
            "skills": {"languages": ["Python"]},
            "experience": [
                {
                    "id": "exp-1",
                    "role": "Software Engineer",
                    "company": "Example Corp",
                    "company_context": None,
                    "location": "Seattle, WA",
                    "dates": "2023 - Present",
                    "bullets": ["Built reliable API services in Python."],
                }
            ],
            "projects": [],
            "education": [],
            "certifications": [],
        }
    )

    rendered_docx = tmp_path / "minimal_modern.docx"
    render_resume(minimal, MODERN_TEMPLATE, rendered_docx)
    doc = Document(str(rendered_docx))
    full_text = "\n".join(p.text for p in doc.paragraphs if p.text)

    for marker in ("{{", "}}", "{%", "%}", "None"):
        assert marker not in full_text

    assert "Jordan Lee" in full_text
    assert "SUMMARY" in full_text
    assert "SKILLS" in full_text
    assert "EXPERIENCE" in full_text
    assert "PROJECTS" not in full_text
    assert "EDUCATION" not in full_text
    assert "CERTIFICATIONS" not in full_text
    header_text = full_text.split("SUMMARY", maxsplit=1)[0]
    assert "Languages:" not in header_text
    assert "Languages: Python" in full_text


def test_readme_documents_principles_cli_privacy_and_tests() -> None:
    assert README_PATH.is_file()
    content = README_PATH.read_text(encoding="utf-8")
    assert content.strip()
    lower = content.lower()

    # Concise layout and collapsible install blocks
    assert len(content.splitlines()) < 140
    assert content.count("<details>") == 5

    # Excluded flags must not appear anywhere in README.md
    assert "--pdf" not in lower
    assert "--style" not in lower

    # `import-profile` appears immediately after `init` in Quickstart & Commands
    init_idx = lower.index("# 1. init")
    import_profile_idx = lower.index("# 2. import-profile")
    validate_idx = lower.index("# 3. validate")
    assert init_idx < import_profile_idx < validate_idx

    for expected in (
        "local-first",
        "offline-capable",
        "master_profile.json",
        "docxtpl",
        "uv tool install git+",
        "resume-forge-linux",
        "resume-forge-macos",
        "Intel Macs",
        "resume-forge-windows.exe",
        "pkg install",
        "pip install git+",
        "init",
        "import-profile",
        "path/to/resume.docx -o data/master_profile.json",
        "data/master_profile.example.json",
        "any llm of your choice",
        "resume-forge validate",
        "validate",
        "import-template",
        "--provider local|gemini|openai|anthropic",
        "render",
        "--input",
        "--template",
        "--output",
        "tailor",
        "Ollama",
        "LM Studio",
        "Gemini",
        "OpenAI",
        "Anthropic",
        "OpenAI-compatible API",
        "batch",
        "SHA-256",
        "verify",
        "Content vs. Layout",
        "Getting a PDF",
        "soffice --headless --convert-to pdf",
        "Custom templates",
        ".get()",
        "{%p",
        "data/master_profile.json",
        "jds/",
        "output/",
        ".env",
        "Contributing",
        "uv run ruff check .",
        "uv run pytest",
    ):
        assert expected.lower() in lower, f"Missing '{expected}' in README.md"


def test_github_actions_ci_workflow_is_valid_yaml_and_offline() -> None:
    assert CI_WORKFLOW_PATH.is_file()
    raw = CI_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "secrets." not in raw
    assert "GEMINI_API_KEY" not in raw

    parsed = yaml.safe_load(raw)
    assert isinstance(parsed, dict)

    # PyYAML parses bare `on:` as boolean True (YAML 1.1).
    triggers = parsed.get("on", parsed.get(True))
    assert isinstance(triggers, dict)
    assert triggers["push"]["branches"] == ["main"]
    assert triggers["pull_request"]["branches"] == ["main"]

    job = parsed["jobs"]["verify"]
    matrix = job["strategy"]["matrix"]
    assert set(matrix["os"]) == {"ubuntu-latest", "macos-latest"}
    assert set(str(v) for v in matrix["python-version"]) == {"3.11", "3.12"}

    steps = job["steps"]
    assert any(str(s.get("uses", "")).startswith("astral-sh/setup-uv") for s in steps)
    commands = "\n".join(str(s.get("run", "")) for s in steps)
    assert "uv sync --dev --frozen" in commands
    assert "uv run ruff check ." in commands
    assert "uv run pytest" in commands
    assert "templates/build_templates.py" in commands
    assert "data/master_profile.example.json" in commands
    assert "/tmp/" in commands


@pytest.mark.parametrize("variant", ["classic", "modern"])
def test_build_templates_rejects_invalid_variant(tmp_path: Path, variant: str) -> None:
    out_template = tmp_path / f"{variant}.docx"
    ok = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--variant", variant, "--output", str(out_template)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0
    bad = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--variant", "fancy", "--output", str(out_template)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode != 0
