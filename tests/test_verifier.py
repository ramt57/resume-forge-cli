"""Unit tests for grounding checks, DOCX tag verification, JD coverage, and reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from docx import Document

from resume_forge.schema import MasterProfile, TailoredResume
from resume_forge.verifier import (
    VerificationError,
    check_grounding,
    check_template_tags,
    compute_keyword_coverage,
    extract_jd_keywords,
    render_markdown_report,
    report_path_for,
    verify_artifacts,
    write_markdown_report,
)


def _master_profile_dict() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Jordan Lee",
            "years_of_experience": 8,
            "primary_focus": "Android Engineering",
            "primary_domain": "Mobile Platforms",
            "career_interests": ["Kotlin", "AI Tooling"],
            "secondary_strengths": ["CI/CD"],
            "description": "Synthetic profile for verifier tests.",
            "tailoring_rules": {"max_pages": 1},
            "status": "ready",
        },
        "basics": {
            "name": "Jordan Lee",
            "location": "Seattle, WA",
            "email": "jordan.lee@example.com",
            "phone": "+1-555-010-2222",
            "linkedin": "https://www.linkedin.com/in/jordan-lee-example",
            "github": "https://github.com/jordan-lee-example",
            "languages_spoken": ["English"],
            "target_titles": ["Staff Android Engineer"],
            "extra_custom_field": "ignored-in-grounding",
        },
        "summary_pool": {"android": "Android engineer building offline-first apps."},
        "skills_pool": {
            "languages": ["Kotlin", "Java", "Python"],
            "mobile": ["Jetpack Compose", "Coroutines", "Hilt"],
            "custom_domain": ["BLE Diagnostics"],
        },
        "experience_pool": [
            {
                "id": "exp-1",
                "role": "Staff Android Engineer",
                "company": "Acme Corp",
                "location": "Seattle, WA",
                "dates": "2022 - Present",
                "bullets": [
                    {
                        "id": "b-1",
                        "tags": ["kotlin", "compose"],
                        "text": "Migrated flagship app to Jetpack Compose.",
                    }
                ],
            },
            {
                "id": "exp-2",
                "role": "Senior Android Engineer",
                "company": "Acme Corp",
                "location": "Seattle, WA",
                "dates": "2019 - 2022",
                "bullets": [
                    {
                        "id": "b-2",
                        "tags": ["kotlin"],
                        "text": "Built modular Gradle build pipeline with CI/CD.",
                    }
                ],
            },
            {
                "id": "exp-3",
                "role": "Android Engineer",
                "company": "Beta Labs",
                "location": "Portland, OR",
                "dates": "2017 - 2019",
                "bullets": [
                    {
                        "id": "b-3",
                        "tags": ["java"],
                        "text": "Shipped Bluetooth sync service.",
                    }
                ],
            },
        ],
        "projects_pool": [
            {
                "id": "proj-1",
                "name": "Telemetry CLI",
                "type": "Open Source",
                "include_by_default": True,
                "link": "https://github.com/jordan-lee-example/telemetry-cli",
                "tech_stack": ["Python", "FastAPI", "SQLite"],
                "tags": ["cli"],
                "summary": "CLI tool for inspecting mobile telemetry logs.",
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "Pacific State University",
                "location": "Seattle, WA",
                "dates": "2013 - 2017",
                "include_by_default": True,
            }
        ],
        "certifications": ["Associate Android Developer", "AWS Cloud Practitioner"],
    }


def _tailored_dict() -> dict[str, Any]:
    basics = dict(_master_profile_dict()["basics"])
    basics.pop("extra_custom_field")
    return {
        "basics": basics,
        "summary": "Android engineer building Kotlin apps with Jetpack Compose and FastAPI tools.",
        "summary_angle": "android",
        "target_role": "Staff Android Engineer",
        "skills": {
            "languages": ["Kotlin", "Python"],
            "mobile": ["Jetpack Compose", "Coroutines"],
        },
        "experience": [
            {
                "id": "exp-1",
                "role": "Staff Android Engineer",
                "company": "Acme Corp",
                "location": "Seattle, WA",
                "dates": "2022 - Present",
                "bullets": ["Migrated core flows to Jetpack Compose and CI/CD pipelines."],
            },
            {
                "id": "exp-2",
                "role": "Senior Android Engineer",
                "company": "Acme Corp",
                "location": "Seattle, WA",
                "dates": "2019 - 2022",
                "bullets": ["Maintained modular Kotlin libraries."],
            },
        ],
        "projects": [
            {
                "id": "proj-1",
                "name": "Telemetry CLI",
                "type": "Open Source",
                "link": "https://github.com/jordan-lee-example/telemetry-cli",
                "tech_stack": ["Python", "FastAPI", "SQLite"],
                "summary": "CLI tool for mobile telemetry.",
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "Pacific State University",
                "location": "Seattle, WA",
                "dates": "2013 - 2017",
                "include_by_default": True,
            }
        ],
        "certifications": ["Associate Android Developer"],
    }


def test_check_grounding_passes_on_valid_tailored_resume() -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())
    tailored = TailoredResume.model_validate(_tailored_dict())

    assert check_grounding(tailored, profile) == []


def test_check_grounding_detects_altered_basics_and_ignores_extra_master_keys() -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())
    data = _tailored_dict()
    data["basics"]["phone"] = "+1-555-999-0000"
    data["basics"]["email"] = "fake@example.com"
    tailored = TailoredResume.model_validate(data)

    issues = check_grounding(tailored, profile)
    paths = {issue.field_path for issue in issues}
    assert paths == {"basics.phone", "basics.email"}
    phone_issue = next(issue for issue in issues if issue.field_path == "basics.phone")
    assert phone_issue.actual == "+1-555-999-0000"
    assert phone_issue.expected == "+1-555-010-2222"


def test_check_grounding_detects_altered_company_role_dates_and_cross_role_mixing() -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())

    # 1. Cross-role date mixing at the SAME company (Acme Corp exp-1 role + exp-2 dates)
    mixed = _tailored_dict()
    mixed["experience"][0]["dates"] = "2019 - 2022"
    issues_mixed = check_grounding(TailoredResume.model_validate(mixed), profile)
    assert any(issue.field_path == "experience[0].dates" for issue in issues_mixed)

    # 2. Altered role at same company matching valid dates from exp-2
    bad_role = _tailored_dict()
    bad_role["experience"][1]["role"] = "Principal Engineer"
    issues_role = check_grounding(TailoredResume.model_validate(bad_role), profile)
    assert len(issues_role) == 1
    assert issues_role[0].field_path == "experience[1].role"
    assert issues_role[0].actual == "Principal Engineer"

    # 3. Altered company
    bad_company = _tailored_dict()
    bad_company["experience"][0]["company"] = "Invented Inc"
    issues_company = check_grounding(TailoredResume.model_validate(bad_company), profile)
    assert len(issues_company) == 1
    assert issues_company[0].field_path == "experience[0].company"
    assert issues_company[0].actual == "Invented Inc"


def test_check_grounding_detects_altered_education_and_certifications() -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())
    data = _tailored_dict()
    data["education"][0]["degree"] = "M.S. Computer Science"
    data["certifications"].append("Google Cloud Architect")
    tailored = TailoredResume.model_validate(data)

    issues = check_grounding(tailored, profile)
    paths = {issue.field_path for issue in issues}
    assert "education[0].degree" in paths
    assert "certifications[1]" in paths


def test_check_template_tags_clean_docx_passes(tmp_path: Path) -> None:
    docx_path = tmp_path / "clean.docx"
    doc = Document()
    doc.add_paragraph("Jordan Lee")
    doc.sections[0].header.paragraphs[0].text = "Resume Header"
    doc.sections[0].footer.paragraphs[0].text = "Page 1"
    doc.save(str(docx_path))

    assert check_template_tags(docx_path) == []


def test_check_template_tags_detects_body_table_header_footer_and_split_runs(
    tmp_path: Path,
) -> None:
    docx_path = tmp_path / "broken.docx"
    doc = Document()

    # Split marker across runs in body paragraph
    p = doc.add_paragraph()
    p.add_run("Hello {")
    p.add_run("{ basics.name }}")

    # Table cell marker
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "{% if show %}"

    # Header and footer markers
    doc.sections[0].header.paragraphs[0].text = "Hdr {{ role }}"
    doc.sections[0].footer.paragraphs[0].text = "Ftr %}"
    doc.save(str(docx_path))

    issues = check_template_tags(docx_path)
    locations = {issue.location for issue in issues}
    markers = {issue.marker for issue in issues}

    assert {"body", "header", "footer"} <= locations
    assert "{{ basics.name }}" in markers
    assert "{% if show %}" in markers
    assert "{{ role }}" in markers
    assert "%}" in markers


def test_check_template_tags_raises_on_missing_or_corrupt_docx(tmp_path: Path) -> None:
    with pytest.raises(VerificationError, match="not found"):
        check_template_tags(tmp_path / "missing.docx")

    bad_file = tmp_path / "corrupt.docx"
    bad_file.write_text("not a zip", encoding="utf-8")
    with pytest.raises(VerificationError, match="not a valid .docx"):
        check_template_tags(bad_file)


def test_hybrid_jd_keyword_extraction_and_boundary_safety() -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())
    tailored = TailoredResume.model_validate(_tailored_dict())

    jd_text = (
        "We go fast and write good code! Seeking an engineer with Kotlin, Jetpack Compose, "
        "C++, .NET, Node.js, CI/CD, Java, SQL, BLE Diagnostics, GraphQL, and ZZZQ expertise."
    )
    keywords = extract_jd_keywords(jd_text, profile=profile)
    lower_kw = {kw.lower() for kw in keywords}

    # Curated + profile + special tokens + novel acronym
    assert "kotlin" in lower_kw
    assert "jetpack compose" in lower_kw
    assert "c++" in lower_kw
    assert ".net" in lower_kw
    assert "node.js" in lower_kw
    assert "ci/cd" in lower_kw
    assert "ble diagnostics" in lower_kw
    assert "zzzq" in lower_kw

    # Ambiguous English words and substrings must not falsely appear
    assert "go" not in lower_kw
    assert "java" in lower_kw  # explicitly listed in JD

    # Check coverage matching against tailored resume (contains Kotlin, Jetpack Compose, CI/CD;
    # does NOT contain Java, SQL, C++, .NET, Node.js, GraphQL, BLE Diagnostics, ZZZQ)
    cov = compute_keyword_coverage(tailored, jd_text, profile=profile)
    matched_lower = {kw.lower() for kw in cov.matched_keywords}
    missing_lower = {kw.lower() for kw in cov.missing_keywords}

    assert {"kotlin", "jetpack compose", "ci/cd"} <= matched_lower
    assert {"c++", ".net", "node.js", "java", "sql", "graphql", "ble diagnostics"} <= missing_lower
    assert cov.coverage_percent is not None
    expected_pct = round((len(cov.matched_keywords) / len(cov.jd_keywords)) * 100.0, 1)
    assert cov.coverage_percent == expected_pct


def test_keyword_coverage_empty_jd_returns_none_and_status_pass() -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())
    tailored = TailoredResume.model_validate(_tailored_dict())

    cov = compute_keyword_coverage(tailored, "!!!   ---  ", profile=profile)
    assert cov.jd_keywords == []
    assert cov.matched_keywords == []
    assert cov.missing_keywords == []
    assert cov.coverage_percent is None

    report = verify_artifacts(
        target_path=Path("out.json"),
        tailored=tailored,
        profile=profile,
        jd_text="!!!",
    )
    assert report.keyword_status == "PASS"
    assert "N/A (0 keywords)" in render_markdown_report(report)


def test_keyword_coverage_does_not_match_sql_inside_sqlite_or_java_inside_javascript() -> None:
    data = _tailored_dict()
    data["summary"] = "Built apps using JavaScript and SQLite."
    data["skills"] = {"web": ["JavaScript"], "db": ["SQLite"]}
    data["experience"][0]["bullets"] = ["Restarted services with good uptime."]
    data["projects"] = []
    tailored = TailoredResume.model_validate(data)

    cov = compute_keyword_coverage(tailored, "Required: Java, SQL, Go, REST.")
    matched_lower = {kw.lower() for kw in cov.matched_keywords}
    missing_lower = {kw.lower() for kw in cov.missing_keywords}

    assert matched_lower == set()
    assert {"java", "sql", "rest"} <= missing_lower


def test_report_path_for_preserves_multidot_stem() -> None:
    assert report_path_for(Path("output/acme.sr.android.resume.docx")) == Path(
        "output/acme.sr.android.resume_report.md"
    )
    assert report_path_for(Path("resume.json")) == Path("resume_report.md")


def test_write_markdown_report_summarizes_all_sections(tmp_path: Path) -> None:
    profile = MasterProfile.model_validate(_master_profile_dict())
    data = _tailored_dict()
    data["basics"]["phone"] = "+1-000-000-0000"
    tailored = TailoredResume.model_validate(data)

    report = verify_artifacts(
        target_path=tmp_path / "acme.v2.docx",
        tailored=tailored,
        profile=profile,
        docx_path=None,
        jd_text="Need Kotlin, FastAPI, Docker, and Kubernetes.",
        jd_path=tmp_path / "jd.txt",
        pdf_path=tmp_path / "acme.v2.pdf",
        pdf_page_count=2,
        strict=False,
    )
    out = report_path_for(tmp_path / "acme.v2.docx")
    saved = write_markdown_report(report, out)

    assert saved == tmp_path / "acme.v2_report.md"
    text = saved.read_text(encoding="utf-8")
    assert "## Summary" in text
    assert "basics.phone" in text
    assert "## PDF Page Count" in text
    assert "2 pages" in text
    assert "WARN" in text
    assert "## JD Keyword Coverage" in text
    assert "**Matched" in text
    assert "**Missing" in text
    assert "Kotlin" in text
    assert "Kubernetes" in text


def test_extract_jd_keywords_masks_compound_tokens_and_filters_stopword_slash_pairs() -> None:
    jd_text = (
        "Experience with CI/CD, .NET, ASP.NET, UI/UX, REST APIs, Node.js, AND/OR "
        "cloud platforms required."
    )
    keywords = extract_jd_keywords(jd_text)
    lower_kw = {kw.lower() for kw in keywords}

    assert {"ci/cd", ".net", "asp.net", "ui/ux", "rest apis", "node.js"} <= lower_kw
    # Sub-tokens from already-matched compound/special spans and stopword slash pairs must be absent
    for unwanted in ("ci", "cd", "net", "asp", "ui", "ux", "rest", "apis", "and/or"):
        assert unwanted not in lower_kw, f"Unexpected sub-token '{unwanted}' in {keywords}"
