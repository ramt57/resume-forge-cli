"""Pydantic v2 data contracts for resume-forge input profiles and tailored outputs."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
)


def _require_non_empty(value: str) -> str:
    """Validate that a strict string is not empty or whitespace-only."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("Value must be a non-empty string.")
    return stripped


NonEmptyStr = Annotated[StrictStr, AfterValidator(_require_non_empty)]


class ProfileMeta(BaseModel):
    """Profile metadata section; extra keys are silently permitted to support evolution."""

    model_config = ConfigDict(extra="allow")

    schema_version: NonEmptyStr | None = None
    owner: NonEmptyStr | None = None
    years_of_experience: StrictInt | StrictFloat | None = Field(default=None, ge=0)
    primary_focus: NonEmptyStr | None = None
    primary_domain: NonEmptyStr | None = None
    career_interests: list[StrictStr] = Field(default_factory=list)
    secondary_strengths: list[StrictStr] = Field(default_factory=list)
    description: StrictStr | None = None
    tailoring_rules: list[StrictStr] | dict[StrictStr, Any] | None = None
    status: NonEmptyStr | None = None


class Basics(BaseModel):
    """Candidate contact details and target roles for input MasterProfile."""

    model_config = ConfigDict(extra="allow")

    name: NonEmptyStr
    location: NonEmptyStr | None = None
    email: EmailStr | None = None
    phone: NonEmptyStr | None = None
    linkedin: AnyHttpUrl | None = None
    github: AnyHttpUrl | None = None
    languages_spoken: list[StrictStr] = Field(default_factory=list)
    target_titles: list[StrictStr] = Field(default_factory=list)
    google_play_dev: AnyHttpUrl | None = None


class ExperienceBullet(BaseModel):
    """Single taggable achievement bullet within an experience entry."""

    model_config = ConfigDict(extra="allow")

    id: NonEmptyStr
    tags: list[StrictStr]
    text: NonEmptyStr


class ExperienceEntry(BaseModel):
    """Structured work experience role with ordered achievement bullets."""

    model_config = ConfigDict(extra="allow")

    id: NonEmptyStr
    role: NonEmptyStr
    company: NonEmptyStr
    company_context: StrictStr | None = None
    location: NonEmptyStr
    dates: NonEmptyStr
    bullets: list[ExperienceBullet]


class ProjectEntry(BaseModel):
    """Optional project or open-source work entry."""

    model_config = ConfigDict(extra="allow")

    id: NonEmptyStr
    name: NonEmptyStr
    type: NonEmptyStr
    include_by_default: StrictBool
    link: AnyHttpUrl | None = None
    tech_stack: list[StrictStr]
    tags: list[StrictStr]
    summary: NonEmptyStr


class EducationEntry(BaseModel):
    """Academic credential entry."""

    model_config = ConfigDict(extra="allow")

    degree: NonEmptyStr
    institution: NonEmptyStr
    location: NonEmptyStr
    dates: NonEmptyStr
    include_by_default: StrictBool


class MasterProfile(BaseModel):
    """Root input contract representing a candidate's master career profile."""

    model_config = ConfigDict(extra="allow")

    meta: ProfileMeta | None = None
    basics: Basics
    summary_pool: dict[StrictStr, StrictStr] = Field(default_factory=dict)
    skills_pool: dict[StrictStr, list[StrictStr]] = Field(default_factory=dict)
    experience_pool: list[ExperienceEntry] = Field(default_factory=list)
    projects_pool: list[ProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    certifications: list[StrictStr] = Field(default_factory=list)


class TailoredBasics(BaseModel):
    """Strict candidate contact details for a tailored resume output."""

    model_config = ConfigDict(extra="forbid")

    name: NonEmptyStr
    location: NonEmptyStr | None = None
    email: EmailStr | None = None
    phone: NonEmptyStr | None = None
    linkedin: AnyHttpUrl | None = None
    github: AnyHttpUrl | None = None
    languages_spoken: list[StrictStr] = Field(default_factory=list)
    target_titles: list[StrictStr] = Field(default_factory=list)
    google_play_dev: AnyHttpUrl | None = None


class TailoredExperienceEntry(BaseModel):
    """Selected and ordered work experience entry for downstream rendering."""

    model_config = ConfigDict(extra="forbid")

    id: NonEmptyStr
    role: NonEmptyStr
    company: NonEmptyStr
    company_context: StrictStr | None = None
    location: NonEmptyStr
    dates: NonEmptyStr
    bullets: list[StrictStr]


class TailoredProjectEntry(BaseModel):
    """Selected project entry for downstream rendering."""

    model_config = ConfigDict(extra="forbid")

    id: NonEmptyStr
    name: NonEmptyStr
    type: NonEmptyStr
    link: AnyHttpUrl | None = None
    tech_stack: list[StrictStr]
    summary: NonEmptyStr


class TailoredResume(BaseModel):
    """Downstream output contract produced by tailoring and consumed by renderers."""

    model_config = ConfigDict(extra="forbid")

    basics: TailoredBasics
    summary: NonEmptyStr
    skills: dict[StrictStr, list[StrictStr]]
    experience: list[TailoredExperienceEntry]
    projects: list[TailoredProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry]
    certifications: list[StrictStr] = Field(default_factory=list)
    target_role: StrictStr | None = None
    summary_angle: StrictStr | None = None
    notes: list[StrictStr] = Field(default_factory=list)
