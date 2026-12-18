"""Unit tests for JD loading, grounded prompt construction, and bounded retry tailoring."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from resume_forge.llm.base import (
    LLMConnectionError,
    LLMProvider,
    SchemaValidationError,
    T,
)
from resume_forge.schema import MasterProfile, TailoredResume
from resume_forge.tailor import (
    TailoringError,
    build_tailoring_prompt,
    load_job_description,
    tailor_resume,
)


def _sample_profile() -> MasterProfile:
    return MasterProfile.model_validate(
        {
            "meta": {
                "schema_version": "1.0",
                "owner": "Jordan Lee",
                "years_of_experience": 7,
                "primary_focus": "Backend & AI Platform Engineering",
                "primary_domain": "Distributed Systems",
                "career_interests": ["LLM Infrastructure"],
                "secondary_strengths": ["Observability"],
                "description": "Synthetic profile for unit tests.",
                "tailoring_rules": [
                    "Use only verified facts from MasterProfile.",
                    "Never invent numeric metrics or job titles.",
                ],
                "status": "ready",
            },
            "basics": {
                "name": "Jordan Lee",
                "location": "Seattle, WA",
                "email": "jordan.lee@example.com",
                "phone": "+1-555-019-9999",
                "linkedin": "https://www.linkedin.com/in/jordan-lee-example",
                "github": "https://github.com/jordan-lee-example",
                "languages_spoken": ["English"],
                "target_titles": ["Senior Backend Engineer", "AI Platform Engineer"],
            },
            "summary_pool": {
                "backend_platform": "Backend engineer with 7 years building resilient APIs.",
                "ai_infra": "Platform engineer specializing in low-latency LLM pipelines.",
            },
            "skills_pool": {
                "languages_and_runtimes": ["Python", "Go"],
                "ai_llm_and_pipelines": ["Structured Outputs", "Prompt Evaluation"],
                "cloud_and_devops": ["Docker", "Kubernetes"],
                "databases_and_storage": ["PostgreSQL", "Redis"],
            },
            "experience_pool": [
                {
                    "id": "exp-recent",
                    "role": "Senior Backend Engineer",
                    "company": "Northstar Systems",
                    "location": "Seattle, WA",
                    "dates": "2022 - Present",
                    "bullets": [
                        {
                            "id": "b1",
                            "tags": ["python", "llm"],
                            "text": "Built structured LLM gateway cutting p95 latency by 35%.",
                        },
                        {
                            "id": "b2",
                            "tags": ["distributed"],
                            "text": "Scaled event workers to 120k events/min across clusters.",
                        },
                    ],
                },
                {
                    "id": "exp-older",
                    "role": "Software Engineer",
                    "company": "Harbor Tech",
                    "location": "Portland, OR",
                    "dates": "2019 - 2022",
                    "bullets": [
                        {
                            "id": "b3",
                            "tags": ["python", "api"],
                            "text": "Designed internal billing REST services in Python.",
                        }
                    ],
                },
            ],
            "projects_pool": [
                {
                    "id": "proj-1",
                    "name": "ForgeEval",
                    "type": "open_source",
                    "include_by_default": True,
                    "link": "https://github.com/jordan-lee-example/forge-eval",
                    "tech_stack": ["Python", "Pydantic"],
                    "tags": ["llm", "evaluation"],
                    "summary": "CLI harness for structured LLM output regression checks.",
                }
            ],
            "education": [
                {
                    "degree": "B.S. Computer Science",
                    "institution": "Pacific State University",
                    "location": "Seattle, WA",
                    "dates": "2015 - 2019",
                    "include_by_default": True,
                }
            ],
            "certifications": ["AWS Certified Developer"],
        }
    )


def _valid_tailored_dict(*, altered_email: str | None = None) -> dict[str, Any]:
    return {
        "basics": {
            "name": "Jordan Lee",
            "location": "Seattle, WA",
            "email": altered_email or "jordan.lee@example.com",
            "phone": "+1-555-019-9999",
            "linkedin": "https://www.linkedin.com/in/jordan-lee-example",
            "github": "https://github.com/jordan-lee-example",
            "languages_spoken": ["English"],
            "target_titles": ["Senior Backend Engineer", "AI Platform Engineer"],
        },
        "summary": "Platform engineer specializing in low-latency LLM pipelines.",
        "summary_angle": "ai_infra",
        "target_role": "AI Platform Engineer",
        "skills": {
            "languages_and_runtimes": ["Python", "Go"],
            "ai_llm_and_pipelines": ["Structured Outputs", "Prompt Evaluation"],
            "cloud_and_devops": ["Docker", "Kubernetes"],
            "databases_and_storage": ["PostgreSQL", "Redis"],
        },
        "experience": [
            {
                "id": "exp-recent",
                "role": "Senior Backend Engineer",
                "company": "Northstar Systems",
                "location": "Seattle, WA",
                "dates": "2022 - Present",
                "bullets": [
                    "Built structured LLM gateway cutting p95 latency by 35%.",
                ],
            }
        ],
        "projects": [
            {
                "id": "proj-1",
                "name": "ForgeEval",
                "type": "open_source",
                "link": "https://github.com/jordan-lee-example/forge-eval",
                "tech_stack": ["Python", "Pydantic"],
                "summary": "CLI harness for structured LLM output regression checks.",
            }
        ],
        "education": [
            {
                "degree": "B.S. Computer Science",
                "institution": "Pacific State University",
                "location": "Seattle, WA",
                "dates": "2015 - 2019",
                "include_by_default": True,
            }
        ],
        "certifications": ["AWS Certified Developer"],
    }


class _ScriptedProvider(LLMProvider):
    model_name = "mock-model"

    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.prompts: list[str] = []

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        self.prompts.append(prompt)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        if isinstance(outcome, BaseModel):
            return outcome  # type: ignore[return-value]
        return response_model.model_validate(outcome)


def test_load_job_description_validates_txt_md_and_errors(tmp_path: Path) -> None:
    md_jd = tmp_path / "role.md"
    md_jd.write_text("# Senior Python Engineer\nBuild distributed systems.", encoding="utf-8")
    assert "Senior Python Engineer" in load_job_description(md_jd)

    with pytest.raises(TailoringError, match="not found"):
        load_job_description(tmp_path / "missing.txt")

    with pytest.raises(TailoringError, match="not a file"):
        load_job_description(tmp_path)

    bad_ext = tmp_path / "role.pdf"
    bad_ext.write_text("content", encoding="utf-8")
    with pytest.raises(TailoringError, match="Unsupported job description extension"):
        load_job_description(bad_ext)

    empty_jd = tmp_path / "empty.txt"
    empty_jd.write_text("   \n\t ", encoding="utf-8")
    with pytest.raises(TailoringError, match="empty"):
        load_job_description(empty_jd)


def test_build_tailoring_prompt_embeds_facts_rules_and_jd() -> None:
    profile = _sample_profile()
    jd_text = (
        "Seeking an AI Platform Engineer experienced with Python and structured LLM pipelines."
    )

    prompt = build_tailoring_prompt(profile, jd_text)

    assert "Jordan Lee" in prompt
    assert "Northstar Systems" in prompt
    assert "Use only verified facts from MasterProfile." in prompt
    assert "Never invent numeric metrics or job titles." in prompt
    assert jd_text in prompt
    assert "snake_case" in prompt
    assert "4-6" in prompt or "4–6" in prompt
    assert "3-5" in prompt or "3–5" in prompt
    assert "1-2" in prompt or "1–2" in prompt
    assert "22 words" in prompt
    assert "summary_angle" in prompt
    assert "projects_pool" in prompt


def test_tailor_resume_restores_basics_verbatim_even_if_model_drifts() -> None:
    profile = _sample_profile()
    drifted = _valid_tailored_dict(altered_email="hallucinated@other-domain.com")
    provider = _ScriptedProvider([TailoredResume.model_validate(drifted)])

    tailored = tailor_resume(profile, "AI Platform Engineer JD", provider)

    assert str(tailored.basics.email) == "jordan.lee@example.com"
    assert len(provider.prompts) == 1


def test_tailor_resume_retries_once_on_extra_keys_and_recovers() -> None:
    profile = _sample_profile()
    bad_payload = _valid_tailored_dict()
    bad_payload["hallucinated_section"] = ["invented"]
    good_payload = TailoredResume.model_validate(_valid_tailored_dict())

    provider = _ScriptedProvider([bad_payload, good_payload])

    tailored = tailor_resume(profile, "AI Platform Engineer JD", provider, max_attempts=2)

    assert tailored.target_role == "AI Platform Engineer"
    assert len(provider.prompts) == 2
    assert "hallucinated_section" in provider.prompts[1]


def test_tailor_resume_stops_after_max_attempts_on_repeated_schema_errors() -> None:
    profile = _sample_profile()
    provider = _ScriptedProvider(
        [
            SchemaValidationError("Extra inputs are not permitted: invented_field"),
            SchemaValidationError("Extra inputs are not permitted: invented_field"),
        ]
    )

    with pytest.raises(TailoringError, match="2 attempts"):
        tailor_resume(profile, "AI Platform Engineer JD", provider, max_attempts=2)

    assert len(provider.prompts) == 2


def test_tailor_resume_fails_fast_without_retry_on_connection_error() -> None:
    profile = _sample_profile()
    provider = _ScriptedProvider([LLMConnectionError("Endpoint unreachable")])

    with pytest.raises(LLMConnectionError, match="Endpoint unreachable"):
        tailor_resume(profile, "AI Platform Engineer JD", provider, max_attempts=2)

    assert len(provider.prompts) == 1
