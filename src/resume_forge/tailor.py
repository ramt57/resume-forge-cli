"""Job description loading, grounded prompt construction, and tailored resume orchestration."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from resume_forge.llm.base import LLMProvider, SchemaValidationError
from resume_forge.schema import MasterProfile, TailoredBasics, TailoredResume
from resume_forge.validator import format_pydantic_errors

ALLOWED_JD_EXTENSIONS = frozenset({".txt", ".md"})


class TailoringError(Exception):
    """Raised when job description loading, prompt generation, or tailoring fails."""


def load_job_description(jd_path: Path) -> str:
    """Load and validate a .txt or .md job description file."""
    if not jd_path.exists():
        raise TailoringError(f"Job description file not found: {jd_path}")
    if not jd_path.is_file():
        raise TailoringError(f"Job description path is not a file: {jd_path}")
    if jd_path.suffix.lower() not in ALLOWED_JD_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_JD_EXTENSIONS))
        raise TailoringError(
            f"Unsupported job description extension '{jd_path.suffix or '<none>'}' "
            f"for {jd_path}. Expected one of: {allowed}."
        )

    try:
        content = jd_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise TailoringError(f"Could not read job description file {jd_path}: {exc}") from exc

    stripped = content.strip()
    if not stripped:
        raise TailoringError(f"Job description file is empty: {jd_path}")

    return stripped


def build_tailoring_prompt(profile: MasterProfile, jd_text: str) -> str:
    """Build a strictly grounded tailoring prompt embedding MasterProfile facts and rules."""
    profile_json = json.dumps(profile.model_dump(mode="json"), indent=2)
    tailoring_rules = (
        profile.meta.tailoring_rules
        if profile.meta is not None and profile.meta.tailoring_rules is not None
        else []
    )
    rules_json = json.dumps(tailoring_rules, indent=2)
    schema_json = json.dumps(TailoredResume.model_json_schema(), indent=2)

    return (
        "You are an expert ATS resume tailoring engine. Your task is to tailor the candidate's "
        "verified MasterProfile to the target Job Description and output ONLY valid JSON matching "
        "the TailoredResume schema.\n\n"
        "### STRICT ANTI-HALLUCINATION & GROUNDING RULES\n"
        "- Use ONLY verified facts explicitly present in the MasterProfile JSON below.\n"
        "- NEVER invent experience, job titles, employment dates, companies, degrees, links, "
        "or numeric metrics.\n"
        "- Preserve `basics` verbatim from MasterProfile.basics (do not alter name, location, "
        "email, phone, linkedin, github, languages_spoken, target_titles, or google_play_dev).\n"
        f"- Follow all candidate meta.tailoring_rules:\n{rules_json}\n\n"
        "### SELECTION & 1-PAGE TAILORING INSTRUCTIONS\n"
        "- Choose the best `summary_angle` key from `summary_pool` and write a concise `summary` "
        "grounded in that angle and verified facts.\n"
        "- Set `target_role` to the most relevant role subtitle (preferring `basics.target_titles` "
        "or a truthful JD-aligned title grounded in the profile).\n"
        "- Select the top 4-6 most relevant skill categories from `skills_pool`, preserving the "
        "exact original `snake_case` category keys so downstream formatting works cleanly.\n"
        "- From `experience_pool`, select the top 3-5 bullets per recent role and 1-2 bullets for "
        "older roles using bullet `tags` to prioritize JD alignment.\n"
        "- Keep every experience bullet concise (target <= 22 words) so the resume stays strictly "
        "1-page friendly.\n"
        "- Select only JD-relevant entries from `projects_pool`, `education`, and "
        "`certifications`.\n"
        "- Do NOT emit any extra or unknown keys (`extra=\"forbid\"` is strictly enforced).\n\n"
        "### MASTER PROFILE JSON (VERIFIED SOURCE OF TRUTH)\n"
        f"```json\n{profile_json}\n```\n\n"
        "### TARGET JOB DESCRIPTION\n"
        f"{jd_text}\n\n"
        "### REQUIRED OUTPUT JSON SCHEMA\n"
        f"```json\n{schema_json}\n```\n"
    )


def _format_validation_error(exc: SchemaValidationError | ValidationError) -> str:
    if isinstance(exc, ValidationError):
        lines = format_pydantic_errors(exc)
        return "\n".join(f"  - {line}" for line in lines)
    return str(exc)


def _restore_verified_basics(tailored: TailoredResume, profile: MasterProfile) -> TailoredResume:
    """Deterministically restore candidate basics verbatim from MasterProfile."""
    extra_keys = set(profile.basics.model_extra or {})
    basics_payload = profile.basics.model_dump(mode="python", exclude=extra_keys)
    verified_basics = TailoredBasics.model_validate(basics_payload)
    return tailored.model_copy(update={"basics": verified_basics})


def tailor_resume(
    profile: MasterProfile,
    jd_text: str,
    provider: LLMProvider,
    max_attempts: int = 2,
) -> TailoredResume:
    """Generate and strictly validate a TailoredResume with bounded retry on schema errors."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1.")

    base_prompt = build_tailoring_prompt(profile, jd_text)
    current_prompt = base_prompt
    last_error = ""

    for attempt in range(1, max_attempts + 1):
        try:
            raw_result = provider.generate_structured(current_prompt, TailoredResume)
            validated = TailoredResume.model_validate(raw_result)
            return _restore_verified_basics(validated, profile)
        except (SchemaValidationError, ValidationError) as exc:
            last_error = _format_validation_error(exc)
            if attempt < max_attempts:
                current_prompt = (
                    f"{base_prompt}\n\n"
                    "### CORRECTIVE FEEDBACK FROM PREVIOUS ATTEMPT\n"
                    "Your previous JSON output failed strict TailoredResume schema validation:\n"
                    f"{last_error}\n"
                    "Fix every reported issue, remove any extra/unrecognized keys, and return "
                    "ONLY valid JSON matching TailoredResume."
                )

    raise TailoringError(
        f"Tailoring failed strict TailoredResume validation after {max_attempts} attempts:\n"
        f"{last_error}"
    )
