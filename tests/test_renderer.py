"""Unit tests for deterministic profile conversion and DOCX rendering."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from docx import Document

from resume_forge.renderer import (
    RenderError,
    build_render_context,
    find_unrendered_markers,
    format_skill_category,
    load_resume_input,
    master_profile_to_tailored,
    render_resume,
)
from resume_forge.schema import MasterProfile, TailoredResume


def _sample_master_payload() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Alex Rivera",
            "years_of_experience": 6,
            "primary_focus": "Backend Engineering",
            "primary_domain": "Cloud Platforms",
            "career_interests": ["Distributed Systems"],
            "secondary_strengths": ["CI/CD & Observability"],
            "description": "Synthetic profile for renderer tests.",
            "tailoring_rules": ["Keep facts grounded."],
            "status": "ready",
        },
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
            "languages_spoken": ["English", "Spanish"],
            "target_titles": ["Senior Backend Engineer", "Platform Engineer"],
            "google_play_dev": None,
        },
        "summary_pool": {
            "general": "Backend engineer building reliable Python & Go platforms.",
            "platform": "Platform engineer focused on Kubernetes.",
        },
        "skills_pool": {
            "languages": ["Python", "Go"],
            "frameworks_and_libraries": ["FastAPI", "Pydantic"],
        },
        "experience_pool": [
            {
                "id": "exp-1",
                "role": "Senior Engineer",
                "company": "Acme Cloud & Co",
                "company_context": "B2B observability SaaS",
                "location": "Remote",
                "dates": "2022 - Present",
                "bullets": [
                    {
                        "id": "b-1",
                        "tags": ["python"],
                        "text": "Cut latency by 38% via async workers.",
                    }
                ],
            }
        ],
        "projects_pool": [
            {
                "id": "proj-1",
                "name": "Structured Log CLI",
                "type": "Open Source",
                "include_by_default": True,
                "link": "https://github.com/alex-rivera-example/log-cli",
                "tech_stack": ["Python", "Typer"],
                "tags": ["cli"],
                "summary": "Filters NDJSON logs locally.",
            },
            {
                "id": "proj-2",
                "name": "Excluded Side Project",
                "type": "Internal",
                "include_by_default": False,
                "link": None,
                "tech_stack": ["Go"],
                "tags": ["infra"],
                "summary": "Should be omitted when include_by_default is false.",
            },
        ],
        "education": [
            {
                "degree": "B.S. in Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2015 - 2019",
                "include_by_default": True,
            },
            {
                "degree": "Certificate in Robotics",
                "institution": "Online Institute",
                "location": "Remote",
                "dates": "2014",
                "include_by_default": False,
            },
        ],
        "certifications": ["CKA"],
    }


def _sample_tailored_payload() -> dict[str, Any]:
    return {
        "basics": {
            "name": "Jordan Lee",
            "location": "Seattle, WA",
            "email": "jordan.lee@example.com",
            "phone": "+1-555-019-9999",
            "linkedin": "https://www.linkedin.com/in/jordan-lee-example",
            "github": "https://github.com/jordan-lee-example",
            "languages_spoken": [],
            "target_titles": ["Staff Engineer"],
            "google_play_dev": "https://play.google.com/store/apps/dev?id=12345",
        },
        "target_role": "Staff Platform Engineer",
        "summary_angle": "platform",
        "summary": "Staff engineer specializing in distributed infrastructure.",
        "skills": {
            "Core Languages": ["Python", "Rust"],
        },
        "experience": [
            {
                "id": "exp-1",
                "role": "Staff Engineer",
                "company": "Northstar Systems",
                "company_context": None,
                "location": "Seattle, WA",
                "dates": "2021 - Present",
                "bullets": ["Scaled ingestion to 50k events/sec."],
            }
        ],
        "projects": [],
        "education": [
            {
                "degree": "M.S. Computer Science",
                "institution": "Pacific Tech",
                "location": "Seattle, WA",
                "dates": "2014 - 2016",
                "include_by_default": True,
            }
        ],
        "certifications": [],
        "notes": ["Tailored for platform role."],
    }


def _build_minimal_template(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("{{ basics.name }}")
    doc.add_paragraph("{%p if target_role %}")
    doc.add_paragraph("{{ target_role }}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{{ basics.email }} | {{ basics.linkedin }}")
    doc.add_paragraph("{%p if basics.languages_spoken %}")
    doc.add_paragraph("Languages: {{ basics.languages_spoken | join(', ') }}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{{ summary }}")
    doc.add_paragraph("{%p for category, items in skills.items() %}")
    doc.add_paragraph("{{ category }}: {{ items | join(', ') }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p for exp in experience %}")
    doc.add_paragraph("{{ exp.role }} - {{ exp.company }}")
    doc.add_paragraph("{%p for bullet in exp.bullets %}")
    doc.add_paragraph("{{ bullet }}", style="List Bullet")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p if projects %}")
    doc.add_paragraph("PROJECTS")
    doc.add_paragraph("{%p for proj in projects %}")
    doc.add_paragraph("{{ proj.name }}: {{ proj.summary }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p endif %}")
    doc.add_paragraph("{%p for edu in education %}")
    doc.add_paragraph("{{ edu.degree }} - {{ edu.institution }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p if certifications %}")
    doc.add_paragraph("CERTIFICATIONS: {{ certifications | join(', ') }}")
    doc.add_paragraph("{%p endif %}")
    doc.save(str(path))
    return path


def _extract_body_xml_and_text(docx_path: Path) -> tuple[str, str]:
    doc = Document(str(docx_path))
    text = "\n".join(p.text for p in doc.paragraphs if p.text)
    with zipfile.ZipFile(docx_path) as archive:
        xml_bytes = archive.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    canonical_xml = ET.tostring(root, encoding="unicode")
    return text, canonical_xml


def test_format_skill_category_is_domain_agnostic_and_preserves_precased_labels() -> None:
    # Universal snake_case -> Title Case (and -> &)
    assert format_skill_category("frameworks_and_libraries") == "Frameworks & Libraries"
    assert format_skill_category("patient_care_and_triage") == "Patient Care & Triage"
    assert format_skill_category("electrical_systems") == "Electrical Systems"
    assert format_skill_category("sql_and_apis") == "Sql & Apis"
    assert format_skill_category("core__competencies_") == "Core Competencies"
    assert format_skill_category("and_safety") == "Safety"
    assert format_skill_category("languages") == "Languages"
    assert format_skill_category("ci/cd") == "Ci/Cd"
    assert format_skill_category("ci_cd_and_devops") == "Ci Cd & Devops"
    assert format_skill_category("") == ""
    assert format_skill_category("   ") == ""

    # Pre-cased labels pass through verbatim
    assert format_skill_category("Core Languages") == "Core Languages"
    assert format_skill_category("HVAC") == "HVAC"
    assert format_skill_category("iOS") == "iOS"
    assert format_skill_category("OSHA Compliance") == "OSHA Compliance"
    assert format_skill_category("CI/CD") == "CI/CD"
    assert format_skill_category("AC/DC") == "AC/DC"
    assert format_skill_category("SQL & APIs") == "SQL & APIs"


def test_master_profile_to_tailored_deterministic_selection() -> None:
    profile = MasterProfile.model_validate(_sample_master_payload())
    tailored = master_profile_to_tailored(profile)

    assert tailored.target_role == "Senior Backend Engineer"
    assert tailored.summary_angle == "general"
    assert tailored.summary == "Backend engineer building reliable Python & Go platforms."
    assert list(tailored.skills.keys()) == ["Languages", "Frameworks & Libraries"]
    assert len(tailored.experience) == 1
    assert tailored.experience[0].bullets == ["Cut latency by 38% via async workers."]
    assert [p.name for p in tailored.projects] == ["Structured Log CLI"]
    assert [e.degree for e in tailored.education] == ["B.S. in Computer Science"]
    assert tailored.certifications == ["CKA"]


def test_load_resume_input_supports_master_and_tailored_json(tmp_path: Path) -> None:
    master_file = tmp_path / "master.json"
    master_file.write_text(json.dumps(_sample_master_payload()), encoding="utf-8")
    tailored_file = tmp_path / "tailored.json"
    tailored_file.write_text(json.dumps(_sample_tailored_payload()), encoding="utf-8")

    master_resume, master_kind = load_resume_input(master_file)
    tailored_resume, tailored_kind = load_resume_input(tailored_file)

    assert master_kind == "master_profile"
    assert master_resume.basics.name == "Alex Rivera"
    assert tailored_kind == "tailored_resume"
    assert tailored_resume.basics.name == "Jordan Lee"
    assert tailored_resume.target_role == "Staff Platform Engineer"


def test_build_render_context_serializes_urls_and_verbatim_skills() -> None:
    resume = TailoredResume.model_validate(_sample_tailored_payload())
    context = build_render_context(resume)

    assert isinstance(context["basics"]["linkedin"], str)
    assert isinstance(context["basics"]["google_play_dev"], str)
    assert context["basics"]["languages_display"] == ""
    assert list(context["skills"].keys()) == ["Core Languages"]


def test_render_resume_from_master_and_tailored_and_deterministic(tmp_path: Path) -> None:
    template = _build_minimal_template(tmp_path / "tpl.docx")
    profile = MasterProfile.model_validate(_sample_master_payload())
    tailored_from_master = master_profile_to_tailored(profile)

    out_1 = tmp_path / "nested" / "resume1.docx"
    out_2 = tmp_path / "nested" / "resume2.docx"
    render_resume(tailored_from_master, template, out_1)
    render_resume(tailored_from_master, template, out_2)

    assert out_1.exists()
    text_1, xml_1 = _extract_body_xml_and_text(out_1)
    text_2, xml_2 = _extract_body_xml_and_text(out_2)

    assert text_1 == text_2
    assert xml_1 == xml_2
    assert "Alex Rivera" in text_1
    assert "Senior Backend Engineer" in text_1
    assert "Languages: English, Spanish" in text_1
    assert "Frameworks & Libraries: FastAPI, Pydantic" in text_1
    assert "Acme Cloud & Co" in text_1
    assert "Structured Log CLI" in text_1
    assert "Excluded Side Project" not in text_1
    assert "Certificate in Robotics" not in text_1

    # TailoredResume with empty optional projects/certifications/languages omits them cleanly
    tailored_direct = TailoredResume.model_validate(_sample_tailored_payload())
    out_3 = tmp_path / "tailored.docx"
    render_resume(tailored_direct, template, out_3)
    text_3, _ = _extract_body_xml_and_text(out_3)

    assert "Jordan Lee" in text_3
    assert "Staff Platform Engineer" in text_3
    assert "Core Languages: Python, Rust" in text_3
    assert not any(line.startswith("Languages:") for line in text_3.splitlines())
    assert "PROJECTS" not in text_3
    assert "CERTIFICATIONS:" not in text_3


def test_find_unrendered_markers_detects_body_table_header_footer() -> None:
    doc = Document()
    doc.add_paragraph("Clean paragraph")
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Leftover {{ table_var }}"
    doc.sections[0].header.paragraphs[0].text = "Header {% if x %}"
    doc.sections[0].footer.paragraphs[0].text = "Footer {{ footer_var }}"

    buf = BytesIO()
    doc.save(buf)

    markers = find_unrendered_markers(buf.getvalue())
    assert any("{{ table_var }}" in m for m in markers)
    assert any("{% if x %}" in m for m in markers)
    assert any("{{ footer_var }}" in m for m in markers)


def test_render_resume_rejects_unrendered_markers_without_overwriting_output(
    tmp_path: Path,
) -> None:
    # A literal Jinja-like marker emitted from a string value (or malformed split tag)
    # must fail pre-write verification without overwriting existing output.
    template = tmp_path / "broken_tpl.docx"
    doc = Document()
    doc.add_paragraph("{{ basics.name }}")
    # Put literal '{{' via Jinja raw block so docxtpl emits '{{ unrendered }}' in output text
    doc.add_paragraph("{% raw %}{{ unrendered_tag }}{% endraw %}")
    doc.save(str(template))

    existing_output = tmp_path / "existing.docx"
    existing_output.write_bytes(b"ORIGINAL_VALID_DOCX")

    resume = TailoredResume.model_validate(_sample_tailored_payload())
    with pytest.raises(RenderError, match="unrendered"):
        render_resume(resume, template, existing_output)

    assert existing_output.read_bytes() == b"ORIGINAL_VALID_DOCX"


def test_render_resume_missing_and_corrupt_template_errors(tmp_path: Path) -> None:
    resume = TailoredResume.model_validate(_sample_tailored_payload())
    out = tmp_path / "out.docx"

    with pytest.raises(RenderError, match="not found"):
        render_resume(resume, tmp_path / "missing.docx", out)

    corrupt = tmp_path / "not_a_docx.docx"
    corrupt.write_text("not a zip archive", encoding="utf-8")
    with pytest.raises(RenderError, match="valid .docx"):
        render_resume(resume, corrupt, out)

    assert not out.exists()


def test_load_resume_input_errors_on_empty_summary_pool_and_bad_json(tmp_path: Path) -> None:
    empty_summary_payload = _sample_master_payload()
    empty_summary_payload["summary_pool"] = {}
    empty_summary_file = tmp_path / "empty_summary.json"
    empty_summary_file.write_text(json.dumps(empty_summary_payload), encoding="utf-8")

    with pytest.raises(RenderError, match="summary_pool"):
        load_resume_input(empty_summary_file)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{invalid", encoding="utf-8")
    with pytest.raises(RenderError, match="Invalid JSON"):
        load_resume_input(bad_json)

    with pytest.raises(RenderError, match="not found"):
        load_resume_input(tmp_path / "does_not_exist.json")
