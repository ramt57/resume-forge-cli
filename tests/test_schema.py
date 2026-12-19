"""Unit tests for MasterProfile and TailoredResume Pydantic v2 contracts."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from resume_forge.schema import MasterProfile, TailoredResume


def _base_master_profile() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "owner": "Alex Rivera",
            "years_of_experience": 5.5,
            "primary_focus": "Backend Engineering",
            "primary_domain": "Cloud Platforms",
            "career_interests": ["Distributed Systems"],
            "secondary_strengths": ["Observability"],
            "description": "Test master profile",
            "tailoring_rules": ["Keep to 1 page"],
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
            "target_titles": ["Backend Engineer"],
        },
        "summary_pool": {"general": "Backend engineer with 5.5 years of experience."},
        "skills_pool": {"languages": ["Python", "Go"]},
        "experience_pool": [
            {
                "id": "exp-1",
                "role": "Backend Engineer",
                "company": "Acme Cloud",
                "location": "Remote",
                "dates": "2021 - Present",
                "bullets": [
                    {
                        "id": "b-1",
                        "tags": ["python"],
                        "text": "Reduced API p95 latency by 30%.",
                    }
                ],
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2016 - 2020",
                "include_by_default": True,
            }
        ],
    }


def test_master_profile_defaults_optional_lists_and_allows_meta_extras() -> None:
    payload = _base_master_profile()
    payload["meta"]["tailoring_rules"] = {"max_pages": 1, "max_bullets_per_role": 4}
    payload["meta"]["custom_tag"] = "v2-ready"

    profile = MasterProfile.model_validate(payload)

    assert profile.projects_pool == []
    assert profile.certifications == []
    assert profile.meta is not None
    assert profile.meta.model_extra == {"custom_tag": "v2-ready"}


def test_master_profile_allows_omitted_meta_summary_and_optional_contact_fields() -> None:
    minimal = MasterProfile.model_validate(
        {
            "basics": {"name": "Alex Rivera"},
        }
    )
    assert minimal.meta is None
    assert minimal.basics.name == "Alex Rivera"
    assert minimal.basics.email is None
    assert minimal.basics.phone is None
    assert minimal.basics.linkedin is None
    assert minimal.basics.github is None
    assert minimal.basics.location is None
    assert minimal.basics.languages_spoken == []
    assert minimal.basics.target_titles == []
    assert minimal.summary_pool == {}
    assert minimal.skills_pool == {}
    assert minimal.experience_pool == []
    assert minimal.education == []


def test_tailored_resume_allows_omitted_optional_contact_fields() -> None:
    resume = TailoredResume.model_validate(
        {
            "basics": {"name": "Alex Rivera"},
            "summary": "Backend engineer focused on Python APIs.",
            "skills": {"languages": ["Python"]},
            "experience": [],
            "education": [],
        }
    )
    assert resume.basics.name == "Alex Rivera"
    assert resume.basics.email is None
    assert resume.basics.phone is None
    assert resume.basics.linkedin is None
    assert resume.basics.github is None
    assert resume.basics.location is None
    assert resume.basics.languages_spoken == []
    assert resume.basics.target_titles == []


def test_master_profile_still_validates_optional_email_and_url_when_provided() -> None:
    with pytest.raises(ValidationError):
        MasterProfile.model_validate({"basics": {"name": "Alex Rivera", "email": "bad-email"}})
    with pytest.raises(ValidationError):
        MasterProfile.model_validate({"basics": {"name": "Alex Rivera", "linkedin": "not-a-url"}})


def test_master_profile_enforces_strict_scalar_types() -> None:
    payload = _base_master_profile()
    payload["meta"]["years_of_experience"] = "5"

    with pytest.raises(ValidationError):
        MasterProfile.model_validate(payload)

    payload = _base_master_profile()
    payload["education"][0]["include_by_default"] = "true"

    with pytest.raises(ValidationError):
        MasterProfile.model_validate(payload)


def test_tailored_resume_valid_with_optional_metadata() -> None:
    resume = TailoredResume.model_validate(
        {
            "basics": {
                "name": "Alex Rivera",
                "location": "Austin, TX",
                "email": "alex.rivera@example.com",
                "phone": "+1-555-010-0199",
                "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
                "github": "https://github.com/alex-rivera-example",
                "languages_spoken": ["English"],
                "target_titles": ["Backend Engineer"],
            },
            "summary": "Backend engineer focused on Python microservices.",
            "skills": {"languages": ["Python"]},
            "experience": [
                {
                    "id": "exp-1",
                    "role": "Backend Engineer",
                    "company": "Acme Cloud",
                    "location": "Remote",
                    "dates": "2021 - Present",
                    "bullets": ["Reduced API p95 latency by 30%."],
                }
            ],
            "projects": [
                {
                    "id": "proj-1",
                    "name": "Structured Log CLI",
                    "type": "Open Source",
                    "link": "https://github.com/alex-rivera-example/log-cli",
                    "tech_stack": ["Python"],
                    "summary": "CLI utility for NDJSON logs.",
                }
            ],
            "education": [
                {
                    "degree": "B.S. Computer Science",
                    "institution": "State University",
                    "location": "Austin, TX",
                    "dates": "2016 - 2020",
                    "include_by_default": True,
                }
            ],
            "certifications": ["CKA"],
            "target_role": "Senior Backend Engineer",
            "summary_angle": "general",
            "notes": ["Selected top 1 bullet for backend focus."],
        }
    )

    assert resume.target_role == "Senior Backend Engineer"
    assert resume.summary_angle == "general"
    assert len(resume.experience) == 1


@pytest.mark.parametrize(
    "mutator",
    [
        lambda d: d.__setitem__("unexpected_root", "nope"),
        lambda d: d["basics"].__setitem__("twitter", "@alex"),
        lambda d: d["experience"][0].__setitem__("extra_exp_field", "nope"),
        lambda d: d["projects"][0].__setitem__("extra_proj_field", "nope"),
    ],
)
def test_tailored_resume_forbids_extra_keys_across_strict_models(mutator: Any) -> None:
    payload: dict[str, Any] = {
        "basics": {
            "name": "Alex Rivera",
            "location": "Austin, TX",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-010-0199",
            "linkedin": "https://www.linkedin.com/in/alex-rivera-example",
            "github": "https://github.com/alex-rivera-example",
            "languages_spoken": ["English"],
            "target_titles": ["Backend Engineer"],
        },
        "summary": "Backend engineer focused on Python microservices.",
        "skills": {"languages": ["Python"]},
        "experience": [
            {
                "id": "exp-1",
                "role": "Backend Engineer",
                "company": "Acme Cloud",
                "location": "Remote",
                "dates": "2021 - Present",
                "bullets": ["Reduced API p95 latency by 30%."],
            }
        ],
        "projects": [
            {
                "id": "proj-1",
                "name": "Structured Log CLI",
                "type": "Open Source",
                "link": None,
                "tech_stack": ["Python"],
                "summary": "CLI utility for NDJSON logs.",
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "State University",
                "location": "Austin, TX",
                "dates": "2016 - 2020",
                "include_by_default": True,
            }
        ],
    }
    mutator(payload)

    with pytest.raises(ValidationError):
        TailoredResume.model_validate(payload)
