"""Deterministic profile-to-resume conversion, input loading, and DOCX rendering."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Literal

import jinja2
from docx.opc.exceptions import PackageNotFoundError
from docxtpl import DocxTemplate
from pydantic import ValidationError

from resume_forge.schema import (
    EducationEntry,
    MasterProfile,
    TailoredBasics,
    TailoredExperienceEntry,
    TailoredProjectEntry,
    TailoredResume,
)
from resume_forge.validator import format_pydantic_errors

SourceKind = Literal["master_profile", "tailored_resume"]

_MASTER_PROFILE_DISCRIMINATOR_KEYS = frozenset(
    {"meta", "summary_pool", "skills_pool", "experience_pool"}
)
_WORD_XML_PART_PATTERN = re.compile(
    r"^word/(document\d*|header\d*|footer\d*|footnotes\d*|endnotes\d*)\.xml$"
)
_UNRENDERED_MARKER_PATTERN = re.compile(r"\{\{.*?\}\}|\{%.*?%\}|\{\{|\}\}|\{%|%\}")
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_SKILL_ACRONYMS = frozenset(
    {
        "aaos",
        "ai",
        "api",
        "apis",
        "aws",
        "bdd",
        "ble",
        "cd",
        "ci",
        "cli",
        "css",
        "db",
        "gcp",
        "grpc",
        "html",
        "http",
        "https",
        "ide",
        "ipc",
        "jni",
        "json",
        "jvm",
        "kmp",
        "llm",
        "llms",
        "mcp",
        "ml",
        "ndk",
        "nlp",
        "orm",
        "ota",
        "qa",
        "rest",
        "sdk",
        "sdks",
        "sql",
        "sse",
        "tdd",
        "ui",
        "ux",
        "xml",
    }
)
_SPECIAL_SKILL_TOKENS = {
    "devops": "DevOps",
    "fastapi": "FastAPI",
    "github": "GitHub",
    "graphql": "GraphQL",
    "ios": "iOS",
    "javascript": "JavaScript",
    "macos": "macOS",
    "postgresql": "PostgreSQL",
    "sqlite": "SQLite",
    "typescript": "TypeScript",
}


def _format_skill_token(token: str) -> str:
    """Format a single lowercase snake_case token into its display form."""
    lower = token.lower()
    if lower in _SPECIAL_SKILL_TOKENS:
        return _SPECIAL_SKILL_TOKENS[lower]
    if lower in _SKILL_ACRONYMS:
        if lower.endswith("s") and lower[:-1] in _SKILL_ACRONYMS:
            return lower[:-1].upper() + "s"
        return lower.upper()
    return lower.capitalize()


def _format_skill_segment(tokens: list[str], *, comma_join_acronyms: bool = False) -> str:
    """Format a sequence of tokens, collapsing `ci`+`cd` and handling acronym lists."""
    merged: list[str] = []
    idx = 0
    while idx < len(tokens):
        if (
            idx + 1 < len(tokens)
            and tokens[idx].lower() == "ci"
            and tokens[idx + 1].lower() == "cd"
        ):
            merged.append("CI/CD")
            idx += 2
            continue
        merged.append(_format_skill_token(tokens[idx]))
        idx += 1

    if (
        comma_join_acronyms
        and len(merged) >= 2
        and all(
            tok.lower() in _SKILL_ACRONYMS or tok == "CI/CD"
            for tok in tokens
            if tok.lower() not in {"ci", "cd"}
        )
    ):
        return ", ".join(merged)
    return " ".join(merged)


def format_skill_category(key: str) -> str:
    """Convert a snake_case skill category key into a human-readable display label."""
    stripped = key.strip()
    if not stripped:
        return stripped
    if "_" not in stripped and (
        any(ch.isupper() for ch in stripped) or " " in stripped or "&" in stripped
    ):
        return stripped

    raw_tokens = [part for part in stripped.split("_") if part]
    if not raw_tokens:
        return stripped

    and_indices = [i for i, tok in enumerate(raw_tokens) if tok.lower() == "and"]
    if not and_indices:
        return _format_skill_segment(raw_tokens)

    parts: list[str] = []
    start = 0
    for pos_idx, and_idx in enumerate(and_indices):
        segment = raw_tokens[start:and_idx]
        if segment:
            parts.append(
                _format_skill_segment(segment, comma_join_acronyms=(pos_idx == 0))
            )
        start = and_idx + 1
    tail = raw_tokens[start:]
    if tail:
        parts.append(_format_skill_segment(tail))

    return " & ".join(parts)


class RenderError(Exception):
    """Raised when resume conversion, input loading, or DOCX rendering fails."""


@dataclass(frozen=True)
class RenderResult:
    """Outcome metadata produced by a successful resume rendering operation."""

    output_path: Path
    source_kind: SourceKind
    resume: TailoredResume


def master_profile_to_tailored(profile: MasterProfile) -> TailoredResume:
    """Deterministically convert a MasterProfile into a render-ready TailoredResume."""
    if not profile.summary_pool:
        raise RenderError(
            "Cannot render MasterProfile: summary_pool is empty; at least one summary is required."
        )

    summary_angle, summary_text = next(iter(profile.summary_pool.items()))
    target_role = next(
        (title.strip() for title in profile.basics.target_titles if title.strip()),
        None,
    )

    basics_payload = {
        field_name: getattr(profile.basics, field_name)
        for field_name in TailoredBasics.model_fields
    }

    experience = [
        TailoredExperienceEntry(
            id=entry.id,
            role=entry.role,
            company=entry.company,
            company_context=entry.company_context,
            location=entry.location,
            dates=entry.dates,
            bullets=[bullet.text for bullet in entry.bullets],
        )
        for entry in profile.experience_pool
    ]

    projects = [
        TailoredProjectEntry(
            id=project.id,
            name=project.name,
            type=project.type,
            link=project.link,
            tech_stack=list(project.tech_stack),
            summary=project.summary,
        )
        for project in profile.projects_pool
        if project.include_by_default
    ]

    education = [
        EducationEntry.model_validate(edu.model_dump())
        for edu in profile.education
        if edu.include_by_default
    ]

    skills: dict[str, list[str]] = {}
    for category, items in profile.skills_pool.items():
        label = format_skill_category(category)
        skills.setdefault(label, []).extend(items)

    try:
        return TailoredResume(
            basics=TailoredBasics.model_validate(basics_payload),
            summary=summary_text,
            skills=skills,
            experience=experience,
            projects=projects,
            education=education,
            certifications=list(profile.certifications),
            target_role=target_role,
            summary_angle=summary_angle,
            notes=[],
        )
    except ValidationError as exc:
        details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
        raise RenderError(f"Failed to convert MasterProfile to TailoredResume:\n{details}") from exc


def build_render_context(resume: TailoredResume) -> dict[str, Any]:
    """Serialize a TailoredResume into a plain template context dictionary."""
    context = resume.model_dump(mode="json")
    formatted_skills: dict[str, list[str]] = {}
    for category, items in context["skills"].items():
        label = format_skill_category(category)
        formatted_skills.setdefault(label, []).extend(items)
    context["skills"] = formatted_skills
    languages = context["basics"].get("languages_spoken", [])
    context["basics"]["languages_display"] = ", ".join(languages)
    return context


def load_resume_input(path: Path) -> tuple[TailoredResume, SourceKind]:
    """Load, validate, and normalize a MasterProfile or TailoredResume JSON file."""
    if not path.exists():
        raise RenderError(f"Input file not found: {path}")
    if path.is_dir():
        raise RenderError(f"Input path is a directory, expected a JSON file: {path}")

    try:
        raw_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise RenderError(f"Input file is not valid UTF-8 ({path}): {exc}") from exc
    except OSError as exc:
        raise RenderError(f"Unable to read input file ({path}): {exc}") from exc

    if not raw_text.strip():
        raise RenderError(f"Input file is empty: {path}")

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise RenderError(
            f"Invalid JSON in {path} (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc

    if not isinstance(payload, dict):
        raise RenderError(
            f"Invalid input in {path}: Expected a JSON object matching "
            "MasterProfile or TailoredResume."
        )

    is_master = any(key in payload for key in _MASTER_PROFILE_DISCRIMINATOR_KEYS)
    if is_master:
        try:
            profile = MasterProfile.model_validate(payload)
        except ValidationError as exc:
            details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
            raise RenderError(f"Invalid MasterProfile in {path}:\n{details}") from exc
        return master_profile_to_tailored(profile), "master_profile"

    try:
        resume = TailoredResume.model_validate(payload)
    except ValidationError as exc:
        details = "\n".join(f"  - {err}" for err in format_pydantic_errors(exc))
        raise RenderError(f"Invalid TailoredResume in {path}:\n{details}") from exc
    return resume, "tailored_resume"


def find_unrendered_marker_locations(doc_bytes: bytes) -> list[tuple[str, str]]:
    """Scan rendered DOCX XML parts and return unique (part_name, marker_token) pairs."""
    occurrences: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    try:
        archive_ctx = zipfile.ZipFile(BytesIO(doc_bytes))
    except zipfile.BadZipFile as exc:
        raise RenderError(f"Rendered output is not a valid .docx archive: {exc}") from exc

    with archive_ctx as archive:
        for name in archive.namelist():
            if not _WORD_XML_PART_PATTERN.match(name):
                continue
            try:
                root = ET.fromstring(archive.read(name))
            except ET.ParseError as exc:
                raise RenderError(f"Rendered DOCX XML part '{name}' is malformed: {exc}") from exc

            for paragraph in root.iter(f"{_W_NS}p"):
                text = "".join(node.text or "" for node in paragraph.iter(f"{_W_NS}t"))
                if not text:
                    continue
                for match in _UNRENDERED_MARKER_PATTERN.finditer(text):
                    token = match.group(0)
                    key = (name, token)
                    if key not in seen:
                        seen.add(key)
                        occurrences.append(key)

    return occurrences


def find_unrendered_markers(doc_bytes: bytes) -> list[str]:
    """Scan rendered DOCX XML parts for any leftover Jinja2 template markers."""
    markers: list[str] = []
    seen: set[str] = set()
    for _, token in find_unrendered_marker_locations(doc_bytes):
        if token not in seen:
            seen.add(token)
            markers.append(token)
    return markers


def render_resume(resume: TailoredResume, template_path: Path, output_path: Path) -> Path:
    """Render a TailoredResume into a DOCX file after verifying zero unrendered markers."""
    if not template_path.exists():
        raise RenderError(f"Template file not found: {template_path}")
    if template_path.is_dir():
        raise RenderError(f"Template path is a directory, expected a .docx file: {template_path}")
    if not zipfile.is_zipfile(template_path):
        raise RenderError(f"Invalid template file (not a valid .docx archive): {template_path}")

    context = build_render_context(resume)
    jinja_env = jinja2.Environment(autoescape=True, undefined=jinja2.StrictUndefined)

    try:
        doc = DocxTemplate(str(template_path))
        doc.render(context, jinja_env=jinja_env)
        buffer = BytesIO()
        doc.save(buffer)
    except (
        jinja2.TemplateError,
        PackageNotFoundError,
        zipfile.BadZipFile,
        ET.ParseError,
        KeyError,
        ValueError,
        OSError,
    ) as exc:
        raise RenderError(f"Failed to render template '{template_path}': {exc}") from exc

    rendered_bytes = buffer.getvalue()
    unrendered = find_unrendered_markers(rendered_bytes)
    if unrendered:
        joined = ", ".join(unrendered)
        raise RenderError(
            f"Unrendered template markers detected after rendering '{template_path}': {joined}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(rendered_bytes)
    return output_path
