# Data Model: Phase 2 Template & Deterministic Renderer

**Feature**: [spec.md](./spec.md) | **Date**: 2026-12-18

## Existing Canonical Contracts (`src/resume_forge/schema.py`)

Phase 2 reuses the Phase 1 Pydantic v2 models without altering their validation rules:

1. **`MasterProfile`** (Input Pool)
   - `meta`: `ProfileMeta`
   - `basics`: `Basics` (`name`, `location`, `email`, `phone`, `linkedin`, `github`, `languages_spoken`, `target_titles`, optional `google_play_dev`)
   - `summary_pool`: `dict[str, str]`
   - `skills_pool`: `dict[str, list[str]]`
   - `experience_pool`: `list[ExperienceEntry]` (`id`, `role`, `company`, optional `company_context`, `location`, `dates`, `bullets` with `id`, `tags`, `text`)
   - `projects_pool`: `list[ProjectEntry]` (`id`, `name`, `type`, `include_by_default`, optional `link`, `tech_stack`, `tags`, `summary`)
   - `education`: `list[EducationEntry]` (`degree`, `institution`, `location`, `dates`, `include_by_default`)
   - `certifications`: `list[str]`

2. **`TailoredResume`** (Render-Ready Contract)
   - `basics`: `TailoredBasics` (`extra="forbid"`)
   - `summary`: `NonEmptyStr`
   - `skills`: `dict[str, list[str]]`
   - `experience`: `list[TailoredExperienceEntry]` (`bullets: list[str]`)
   - `projects`: `list[TailoredProjectEntry]`
   - `education`: `list[EducationEntry]`
   - `certifications`: `list[str]`
   - `target_role`: `str | None`
   - `summary_angle`: `str | None`
   - `notes`: `list[str]`

## Deterministic Conversion: `MasterProfile` → `TailoredResume`

Implemented as a pure function `master_profile_to_tailored(profile: MasterProfile) -> TailoredResume`:

| Target Field (`TailoredResume`) | Source (`MasterProfile`) & Rule | Validation / Edge Case |
|---|---|---|
| `basics` | `TailoredBasics.model_validate(profile.basics.model_dump())` (keeping only schema-defined fields, converting `AnyHttpUrl` / `EmailStr` cleanly) | Fails if `basics` contains invalid fields |
| `target_role` | `profile.basics.target_titles[0]` if `profile.basics.target_titles` is non-empty, else `None` | If `target_titles` is empty, `target_role` is `None` (subtitle omitted) |
| `summary_angle`, `summary` | First `(key, value)` pair from `profile.summary_pool` (insertion order) | Fails with `RenderError` if `summary_pool` is empty or first summary text is blank |
| `skills` | Copy of `profile.skills_pool` preserving key order, with `snake_case` keys formatted into human-readable Title Case display labels (`format_skill_category()`) | Pre-formatted keys preserved intact; acronyms (`UI`, `QA`, `API`, `KMP`, `AI`, `LLM`, `CI/CD`, `AWS`, `SDK`, `AAOS`) kept uppercase; source JSON unchanged |
| `experience` | All entries from `profile.experience_pool` in order; `bullets` mapped to `[b.text for b in entry.bullets]` | `company_context` preserved as `str \| None` |
| `projects` | Entries from `profile.projects_pool` where `entry.include_by_default is True`, mapped to `TailoredProjectEntry` | Empty list if none have `include_by_default=True` (section omitted) |
| `education` | Entries from `profile.education` where `entry.include_by_default is True` | Empty list if none have `include_by_default=True` (section omitted) |
| `certifications` | `list(profile.certifications)` | Empty list omits Certifications section |
| `notes` | `[]` | Unused in deterministic rendering |

## Template Context Shape (`build_render_context`)

`TailoredResume` is serialized to a Jinja2-friendly plain dictionary (`dict[str, Any]`) with URL objects (`AnyHttpUrl`) converted to strings (`str(url)`) so `docxtpl` renders clean URLs without type surprises:

- `basics`:
  - `name: str`
  - `location: str`
  - `email: str`
  - `phone: str`
  - `linkedin: str`
  - `github: str`
  - `google_play_dev: str | None`
  - `languages_spoken: list[str]`
  - `languages_display: str` (e.g., `", ".join(languages_spoken)` or `""`)
  - `target_titles: list[str]`
- `target_role: str | None`
- `summary: str`
- `skills`: `dict[str, list[str]]`
  - Dictionary mapping formatted display category labels (via `format_skill_category()`) -> list of skills, compatible with `{%p for category, items in skills.items() %}` in `docxtpl`.
- `experience`: list of dicts (`id`, `role`, `company`, `company_context`, `location`, `dates`, `bullets: list[str]`)
- `projects`: list of dicts (`id`, `name`, `type`, `link: str | None`, `tech_stack: list[str]`, `summary`)
- `education`: list of dicts (`degree`, `institution`, `location`, `dates`, `include_by_default`)
- `certifications`: `list[str]`

## Rendering Outcome & Error Types

- `RenderError(Exception)`: Raised for missing/unreadable/corrupted template files, invalid/missing input JSON, empty `summary_pool`, Jinja2 rendering errors, or residual unrendered `{{` / `{%` markers.
- `RenderResult` (dataclass):
  - `output_path: Path`
  - `source_kind: Literal["master_profile", "tailored_resume"]`
  - `resume: TailoredResume`
