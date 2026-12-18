# Data Model: Phase 1 Profile & Tailoring Contracts

**Feature**: `001-profile-schema-validate` | **Date**: 2026-12-18

## 1. Input Contract: `MasterProfile` (`src/resume_forge/schema.py`)

All models use Pydantic v2 `BaseModel`. Scalar strings use `StrictStr` (trimmed/non-empty where required), booleans use `StrictBool`, and numeric experience uses `StrictInt | StrictFloat` (`>= 0`).

### `ProfileMeta` (`meta`)
- `model_config = ConfigDict(extra="allow")` — permits additional user-defined metadata keys without warnings or errors so users can evolve their profile freely.
- Fields:
  - `schema_version`: `StrictStr` (non-empty)
  - `owner`: `StrictStr` (non-empty)
  - `years_of_experience`: `StrictInt | StrictFloat` (`>= 0`)
  - `primary_focus`: `StrictStr` (non-empty)
  - `primary_domain`: `StrictStr` (non-empty)
  - `career_interests`: `list[StrictStr]`
  - `secondary_strengths`: `list[StrictStr]`
  - `description`: `StrictStr`
  - `tailoring_rules`: `list[StrictStr] | dict[str, Any]`
  - `status`: `StrictStr` (non-empty)

### `Basics` (`basics`)
- `model_config = ConfigDict(extra="allow")` — unknown keys retained in `model_extra` for non-fatal warning reporting.
- Fields:
  - `name`: `StrictStr` (non-empty)
  - `location`: `StrictStr` (non-empty)
  - `email`: `EmailStr` (strict email format)
  - `phone`: `StrictStr` (non-empty)
  - `linkedin`: `AnyHttpUrl` (strict HTTP/HTTPS URL format)
  - `github`: `AnyHttpUrl` (strict HTTP/HTTPS URL format)
  - `languages_spoken`: `list[StrictStr]`
  - `target_titles`: `list[StrictStr]`
  - `google_play_dev`: `AnyHttpUrl | None = None` (optional; strict URL format when provided)

### `ExperienceBullet` (`experience_pool[*].bullets[*]`)
- `model_config = ConfigDict(extra="allow")` — unknown keys warn without failing.
- Fields:
  - `id`: `StrictStr` (non-empty)
  - `tags`: `list[StrictStr]`
  - `text`: `StrictStr` (non-empty)

### `ExperienceEntry` (`experience_pool[*]`)
- `model_config = ConfigDict(extra="allow")` — unknown keys warn without failing.
- Fields:
  - `id`: `StrictStr` (non-empty)
  - `role`: `StrictStr` (non-empty)
  - `company`: `StrictStr` (non-empty)
  - `company_context`: `StrictStr | None = None` (optional)
  - `location`: `StrictStr` (non-empty)
  - `dates`: `StrictStr` (non-empty)
  - `bullets`: `list[ExperienceBullet]` (must be a list of valid `ExperienceBullet` objects)

### `ProjectEntry` (`projects_pool[*]`)
- `model_config = ConfigDict(extra="allow")` — unknown keys warn without failing.
- Fields:
  - `id`: `StrictStr` (non-empty)
  - `name`: `StrictStr` (non-empty)
  - `type`: `StrictStr` (non-empty)
  - `include_by_default`: `StrictBool`
  - `link`: `AnyHttpUrl | None = None` (optional/nullable; strict URL format when provided)
  - `tech_stack`: `list[StrictStr]`
  - `tags`: `list[StrictStr]`
  - `summary`: `StrictStr` (non-empty)

### `EducationEntry` (`education[*]`)
- `model_config = ConfigDict(extra="allow")` — unknown keys warn without failing.
- Fields:
  - `degree`: `StrictStr` (non-empty)
  - `institution`: `StrictStr` (non-empty)
  - `location`: `StrictStr` (non-empty)
  - `dates`: `StrictStr` (non-empty)
  - `include_by_default`: `StrictBool`

### `MasterProfile` (Root)
- `model_config = ConfigDict(extra="allow")` — unknown top-level keys warn without failing.
- Fields:
  - `meta`: `ProfileMeta`
  - `basics`: `Basics`
  - `summary_pool`: `dict[StrictStr, StrictStr]`
  - `skills_pool`: `dict[StrictStr, list[StrictStr]]`
  - `experience_pool`: `list[ExperienceEntry]`
  - `projects_pool`: `list[ProjectEntry] = Field(default_factory=list)` (optional list, defaults to `[]`)
  - `education`: `list[EducationEntry]`
  - `certifications`: `list[StrictStr] = Field(default_factory=list)` (optional list, defaults to `[]`)

---

## 2. Output Contract: `TailoredResume` (`src/resume_forge/schema.py`)

Represents the structured resume payload emitted by tailoring (Phase 2) and consumed by rendering (Phase 3). Enforces strict structure without invoking LLMs or renderers in Phase 1.

### `TailoredBasics`
- `model_config = ConfigDict(extra="forbid")` — strict downstream output contract (unlike input `Basics`, which uses `extra="allow"` to emit unknown-key warnings).
- Fields:
  - `name`: `StrictStr` (non-empty)
  - `location`: `StrictStr` (non-empty)
  - `email`: `EmailStr` (strict email format)
  - `phone`: `StrictStr` (non-empty)
  - `linkedin`: `AnyHttpUrl` (strict HTTP/HTTPS URL format)
  - `github`: `AnyHttpUrl` (strict HTTP/HTTPS URL format)
  - `languages_spoken`: `list[StrictStr]`
  - `target_titles`: `list[StrictStr]`
  - `google_play_dev`: `AnyHttpUrl | None = None` (optional; strict URL format when provided)

### `TailoredExperienceEntry`
- `model_config = ConfigDict(extra="forbid")` — strict downstream output contract.
- `id`: `StrictStr` (non-empty; traces back to `ExperienceEntry.id`)
- `role`: `StrictStr` (non-empty)
- `company`: `StrictStr` (non-empty)
- `company_context`: `StrictStr | None = None`
- `location`: `StrictStr` (non-empty)
- `dates`: `StrictStr` (non-empty)
- `bullets`: `list[StrictStr]` (ordered, tightened bullet texts selected for this resume)

### `TailoredProjectEntry`
- `model_config = ConfigDict(extra="forbid")` — strict downstream output contract.
- `id`: `StrictStr` (non-empty; traces back to `ProjectEntry.id`)
- `name`: `StrictStr` (non-empty)
- `type`: `StrictStr` (non-empty)
- `link`: `AnyHttpUrl | None = None`
- `tech_stack`: `list[StrictStr]`
- `summary`: `StrictStr` (non-empty)

### `TailoredResume`
- `model_config = ConfigDict(extra="forbid")` — strict downstream output contract.
- Core Resume Sections:
  - `basics`: `TailoredBasics`
  - `summary`: `StrictStr` (non-empty selected/tightened summary)
  - `skills`: `dict[StrictStr, list[StrictStr]]`
  - `experience`: `list[TailoredExperienceEntry]`
  - `projects`: `list[TailoredProjectEntry] = Field(default_factory=list)`
  - `education`: `list[EducationEntry]`
  - `certifications`: `list[StrictStr] = Field(default_factory=list)`
- Optional Tailoring Metadata:
  - `target_role`: `StrictStr | None = None`
  - `summary_angle`: `StrictStr | None = None`
  - `notes`: `list[StrictStr] = Field(default_factory=list)`

---

## 3. Diagnostic Models (`src/resume_forge/validator.py`)

- `PlaceholderWarning`:
  - `path`: `str` (e.g., `basics.name`, `summary_pool.general`, `experience_pool[0].bullets[1].text`)
  - `match`: `str` (matched bracket token, e.g., `[XX]`, `[Your Name]`)
  - `value`: `str` (containing string or excerpt)
- `UnknownKeyWarning`:
  - `path`: `str` (e.g., `experiance_pool`, `basics.twitter_handle`, `experience_pool[0].bullets[0].extra_flag`)
- `ValidationResult`:
  - `profile`: `MasterProfile | None`
  - `errors`: `list[str]` (file/JSON/schema field-path errors)
  - `placeholder_warnings`: `list[PlaceholderWarning]`
  - `unknown_key_warnings`: `list[UnknownKeyWarning]`
  - `is_valid`: `bool` (`profile is not None and len(errors) == 0`)
