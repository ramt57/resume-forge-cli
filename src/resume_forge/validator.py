"""Validation, placeholder scanning, and unknown-key detection for MasterProfile files."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from resume_forge.schema import MasterProfile, ProfileMeta

PLACEHOLDER_PATTERN = re.compile(r"\[[^\[\]]+\]")
CONTENT_SECTIONS = (
    "basics",
    "summary_pool",
    "skills_pool",
    "experience_pool",
    "projects_pool",
    "education",
    "certifications",
)


@dataclass(frozen=True)
class PlaceholderWarning:
    """Non-fatal diagnostic for an unfilled [bracket] placeholder in content sections."""

    path: str
    match: str
    value: str


@dataclass(frozen=True)
class UnknownKeyWarning:
    """Non-fatal diagnostic for an unexpected JSON key outside `meta`."""

    path: str


@dataclass
class ValidationResult:
    """Result of validating a MasterProfile file or parsed payload."""

    profile: MasterProfile | None = None
    errors: list[str] = field(default_factory=list)
    placeholder_warnings: list[PlaceholderWarning] = field(default_factory=list)
    unknown_key_warnings: list[UnknownKeyWarning] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """Return True when schema validation succeeded with zero errors."""
        return self.profile is not None and len(self.errors) == 0


def _format_loc(loc: tuple[int | str, ...]) -> str:
    """Format a Pydantic error location tuple into dot/index field path notation."""
    if not loc:
        return "<root>"
    parts: list[str] = []
    for segment in loc:
        if isinstance(segment, int):
            if parts:
                parts[-1] = f"{parts[-1]}[{segment}]"
            else:
                parts.append(f"[{segment}]")
        else:
            parts.append(str(segment))
    return ".".join(parts)


def format_pydantic_errors(exc: ValidationError) -> list[str]:
    """Convert a Pydantic ValidationError into readable field-path error lines."""
    return [f"{_format_loc(err['loc'])}: {err['msg']}" for err in exc.errors()]


def _scan_placeholders(value: Any, path: str, warnings: list[PlaceholderWarning]) -> None:
    if isinstance(value, str):
        for match in PLACEHOLDER_PATTERN.finditer(value):
            warnings.append(PlaceholderWarning(path=path, match=match.group(0), value=value))
        return

    if isinstance(value, BaseModel):
        for field_name in type(value).model_fields:
            _scan_placeholders(getattr(value, field_name), f"{path}.{field_name}", warnings)
        if value.model_extra:
            for extra_key, extra_val in value.model_extra.items():
                _scan_placeholders(extra_val, f"{path}.{extra_key}", warnings)
        return

    if isinstance(value, dict):
        for key, item in value.items():
            _scan_placeholders(item, f"{path}.{key}", warnings)
        return

    if isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_placeholders(item, f"{path}[{idx}]", warnings)


def find_placeholders(profile: MasterProfile) -> list[PlaceholderWarning]:
    """Scan user-facing content sections of a MasterProfile for [bracket] placeholders."""
    warnings: list[PlaceholderWarning] = []
    for section in CONTENT_SECTIONS:
        _scan_placeholders(getattr(profile, section), section, warnings)
    return warnings


def _scan_unknown_keys(value: Any, path: str, warnings: list[UnknownKeyWarning]) -> None:
    if isinstance(value, ProfileMeta):
        return

    if isinstance(value, BaseModel):
        if value.model_extra:
            for key in value.model_extra:
                unknown_path = f"{path}.{key}" if path else key
                warnings.append(UnknownKeyWarning(path=unknown_path))
        for field_name in type(value).model_fields:
            child_path = f"{path}.{field_name}" if path else field_name
            _scan_unknown_keys(getattr(value, field_name), child_path, warnings)
        return

    if isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_unknown_keys(item, f"{path}[{idx}]", warnings)
        return

    if isinstance(value, dict):
        for key, item in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _scan_unknown_keys(item, child_path, warnings)


def collect_unknown_keys(profile: MasterProfile) -> list[UnknownKeyWarning]:
    """Collect non-fatal warnings for unexpected keys outside `meta`."""
    warnings: list[UnknownKeyWarning] = []
    _scan_unknown_keys(profile, "", warnings)
    return warnings


def validate_profile_data(data: Any) -> ValidationResult:
    """Validate a parsed JSON payload against MasterProfile and scan for warnings."""
    if not isinstance(data, dict):
        return ValidationResult(
            errors=["<root>: Expected a JSON object matching the MasterProfile schema."]
        )

    try:
        profile = MasterProfile.model_validate(data)
    except ValidationError as exc:
        return ValidationResult(errors=format_pydantic_errors(exc))

    return ValidationResult(
        profile=profile,
        placeholder_warnings=find_placeholders(profile),
        unknown_key_warnings=collect_unknown_keys(profile),
    )


def validate_profile_file(path: Path) -> ValidationResult:
    """Load and validate a MasterProfile JSON file from disk."""
    if not path.exists():
        return ValidationResult(errors=[f"File not found: {path}"])
    if path.is_dir():
        return ValidationResult(errors=[f"Path is a directory, expected a JSON file: {path}"])

    try:
        raw_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return ValidationResult(errors=[f"File is not valid UTF-8 ({path}): {exc}"])
    except OSError as exc:
        return ValidationResult(errors=[f"Unable to read file ({path}): {exc}"])

    if not raw_text.strip():
        return ValidationResult(errors=[f"File is empty: {path}"])

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return ValidationResult(
            errors=[f"Invalid JSON in {path} (line {exc.lineno}, column {exc.colno}): {exc.msg}"]
        )

    return validate_profile_data(payload)
