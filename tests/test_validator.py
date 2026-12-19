"""Unit tests for resume_forge.validator."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from resume_forge.validator import validate_profile_data, validate_profile_file


def _valid_profile_payload() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Alex Rivera",
            "years_of_experience": 6,
            "primary_focus": "Backend Engineering",
            "primary_domain": "Cloud Platforms",
            "career_interests": ["Distributed Systems"],
            "secondary_strengths": ["CI/CD"],
            "description": "Synthetic profile for unit tests.",
            "tailoring_rules": ["Only select grounded facts from master_profile.json."],
            "status": "ready",
        },
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
            "languages_spoken": ["English"],
            "target_titles": ["Senior Backend Engineer"],
            "google_play_dev": None,
        },
        "summary_pool": {
            "general": "Backend engineer with 6 years building resilient APIs.",
        },
        "skills_pool": {
            "languages": ["Python", "Go"],
        },
        "experience_pool": [
            {
                "id": "exp-acme-2022",
                "role": "Senior Software Engineer",
                "company": "Acme Cloud",
                "company_context": "Observability SaaS",
                "location": "Remote",
                "dates": "2022-03 - Present",
                "bullets": [
                    {
                        "id": "exp-acme-b1",
                        "tags": ["python"],
                        "text": "Reduced ingestion latency by 38% across 12 services.",
                    }
                ],
            }
        ],
        "projects_pool": [
            {
                "id": "proj-log-cli",
                "name": "Structured Log CLI",
                "type": "Open Source",
                "include_by_default": True,
                "link": "https://github.com/alex-rivera-example/log-cli",
                "tech_stack": ["Python", "Typer"],
                "tags": ["cli"],
                "summary": "Fast local CLI analyzer for structured JSON logs.",
            }
        ],
        "education": [
            {
                "degree": "B.S. in Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2015 - 2019",
                "include_by_default": True,
            }
        ],
        "certifications": ["CKA"],
    }


def test_validate_profile_file_missing(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    result = validate_profile_file(missing)

    assert not result.is_valid
    assert result.profile is None
    assert any("File not found" in err for err in result.errors)


def test_validate_profile_file_invalid_utf8(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad_utf8.json"
    bad_file.write_bytes(b"\xff\xfe\x00\x00")

    result = validate_profile_file(bad_file)

    assert not result.is_valid
    assert any("UTF-8" in err for err in result.errors)


def test_validate_profile_file_malformed_json(tmp_path: Path) -> None:
    bad_json = tmp_path / "malformed.json"
    bad_json.write_text('{"meta": ', encoding="utf-8")

    result = validate_profile_file(bad_json)

    assert not result.is_valid
    assert any("Invalid JSON" in err for err in result.errors)


def test_validate_profile_data_missing_required_field() -> None:
    payload = _valid_profile_payload()
    del payload["basics"]["name"]

    result = validate_profile_data(payload)

    assert not result.is_valid
    assert any("basics.name" in err for err in result.errors)


def test_validate_profile_data_invalid_email_and_url() -> None:
    payload = _valid_profile_payload()
    payload["basics"]["email"] = "[Your Email]"
    payload["basics"]["linkedin"] = "not-a-url"

    result = validate_profile_data(payload)

    assert not result.is_valid
    assert any("basics.email" in err for err in result.errors)
    assert any("basics.linkedin" in err for err in result.errors)


def test_validate_profile_data_malformed_bullets() -> None:
    payload = _valid_profile_payload()
    payload["experience_pool"][0]["bullets"] = ["plain string bullet"]

    result = validate_profile_data(payload)

    assert not result.is_valid
    assert any("experience_pool[0].bullets[0]" in err for err in result.errors)


def test_placeholder_detection_reports_exact_paths() -> None:
    payload = _valid_profile_payload()
    payload["meta"]["description"] = "[Ignore me in meta]"
    payload["basics"]["name"] = "[Your Name]"
    payload["summary_pool"]["general"] = "Delivered [XX]% faster pipelines."
    payload["skills_pool"]["languages"].append("[Add Language]")
    payload["experience_pool"][0]["bullets"].append(
        {"id": "exp-acme-b2", "tags": ["impact"], "text": "Saved $[XX]K annually."}
    )
    payload["projects_pool"][0]["summary"] = "Built for [Target Users]."
    payload["education"][0]["dates"] = "[YYYY - YYYY]"
    payload["certifications"].append("[Cert Name]")

    result = validate_profile_data(payload)

    assert result.is_valid
    warning_paths = {w.path for w in result.placeholder_warnings}
    assert "basics.name" in warning_paths
    assert "summary_pool.general" in warning_paths
    assert "skills_pool.languages[2]" in warning_paths
    assert "experience_pool[0].bullets[1].text" in warning_paths
    assert "projects_pool[0].summary" in warning_paths
    assert "education[0].dates" in warning_paths
    assert "certifications[1]" in warning_paths
    assert all(not p.startswith("meta") for p in warning_paths)


def test_unknown_keys_warn_outside_meta_but_meta_is_silent() -> None:
    payload = copy.deepcopy(_valid_profile_payload())
    payload["meta"]["custom_evolution_note"] = "Added in v1.1"
    payload["experiance_pool"] = []
    payload["basics"]["twitter_handle"] = "@alex"
    payload["experience_pool"][0]["bullets"][0]["extra_flag"] = True

    result = validate_profile_data(payload)

    assert result.is_valid
    unknown_paths = {w.path for w in result.unknown_key_warnings}
    assert unknown_paths == {
        "experiance_pool",
        "basics.twitter_handle",
        "experience_pool[0].bullets[0].extra_flag",
    }


def test_validate_profile_file_valid_roundtrip(tmp_path: Path) -> None:
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(json.dumps(_valid_profile_payload()), encoding="utf-8")

    result = validate_profile_file(profile_path)

    assert result.is_valid
    assert result.errors == []
    assert result.placeholder_warnings == []
    assert result.unknown_key_warnings == []


def test_example_master_profile_is_valid_without_warnings() -> None:
    example_path = Path(__file__).resolve().parents[1] / "data" / "master_profile.example.json"
    result = validate_profile_file(example_path)

    assert result.is_valid
    assert result.errors == []
    assert result.placeholder_warnings == []
    assert result.unknown_key_warnings == []


def test_validate_profile_data_minimal_imported_profile_is_valid() -> None:
    result = validate_profile_data(
        {
            "basics": {"name": "Alex Rivera"},
            "experience_pool": [],
            "education": [],
        }
    )

    assert result.is_valid
    assert result.profile is not None
    assert result.profile.meta is None
    assert result.profile.summary_pool == {}
    assert result.errors == []
