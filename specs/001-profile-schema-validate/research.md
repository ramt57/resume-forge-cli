# Research & Technical Decisions: Phase 1 Scaffold, Schemas, and Validation

**Feature**: `001-profile-schema-validate` | **Date**: 2026-12-18

## Decision 1: Packaging & Build Backend (`pyproject.toml`)

- **Decision**: Use `hatchling` as the PEP 517 build backend in `pyproject.toml` with a `src/resume_forge/` package layout, `requires-python = ">=3.11"`, runtime dependencies `typer`, `rich`, `pydantic[email]`, and dev dependencies `pytest`, `ruff` (configured in both `[project.optional-dependencies].dev` and `[dependency-groups].dev` for seamless `uv` and `pip` compatibility). Expose `[project.scripts]` entry point `resume-forge = "resume_forge.cli:app"`.
- **Rationale**: `hatchling` is lightweight, zero-boilerplate for `src/` layouts (`[tool.hatch.build.targets.wheel] packages = ["src/resume_forge"]`), and works identically under `uv sync`, `uv pip install -e .`, and standard `pip install -e ".[dev]"`.
- **Alternatives considered**:
  - `setuptools`: Slightly more verbose `src/` discovery configuration (`[tool.setuptools.packages.find] where = ["src"]`), though equally viable. `hatchling` was chosen for cleaner defaults.
  - `poetry-core`: Less aligned with standard `uv` + PEP 621 `[dependency-groups]` workflows.

## Decision 2: Pydantic v2 Strictness & Email/URL Validation

- **Decision**: Use Pydantic v2 `BaseModel` with `StrictStr`, `StrictBool`, `StrictInt | StrictFloat` on scalar fields to prevent accidental type coercion (e.g., integers coerced to strings or strings coerced to booleans), while using `EmailStr` (`pydantic[email]`) and `AnyHttpUrl` on `basics.email`, `basics.linkedin`, `basics.github`, optional `basics.google_play_dev`, and optional `projects_pool[*].link`. Add `min_length=1` / whitespace-stripping validators on non-optional identity/content strings (such as `id`, `role`, `company`, `text`, `name`).
- **Rationale**: Setting model-wide `ConfigDict(strict=True)` rejects raw Python `str` inputs for `AnyHttpUrl` when calling `model_validate(dict)` (whereas `model_validate_json` handles JSON strings). Using field-level strict primitives (`StrictStr`, `StrictBool`, `StrictInt | StrictFloat`) alongside `EmailStr` and `AnyHttpUrl` guarantees consistent behavior whether callers pass parsed dicts (`model_validate`) or raw JSON text (`model_validate_json`), while enforcing the clarified strict email/URL format rule (rejecting bracketed placeholders like `[Your Email]` in those specific fields as schema errors).
- **Alternatives considered**:
  - Global `ConfigDict(strict=True)`: Breaks `model_validate(dict)` with string URLs in unit tests unless callers pre-construct `Url` objects.
  - Unvalidated `str` for contact/URL fields: Rejected per clarification Q1 (`B`), which requires strict email/URL validation.

## Decision 3: Unknown Key Warnings & `meta` Extensibility

- **Decision**: Set `ConfigDict(extra="allow")` on `ProfileMeta` (`meta`) silently so users can add custom metadata fields as their profile evolves, and set `ConfigDict(extra="allow")` on `MasterProfile` and content models (`Basics`, `ExperienceEntry`, `ExperienceBullet`, `ProjectEntry`, `EducationEntry`) paired with a recursive `collect_unknown_keys(model)` inspector that reads `model.model_extra` and records `UnknownKeyWarning(path, key)` entries.
- **Rationale**: `extra="forbid"` would fail validation on unknown keys, violating clarification Q2 (`C`: warn on unknown keys without failing schema validation), while `extra="ignore"` discards unknown keys before they can be reported. `extra="allow"` retains unknown keys in `model_extra` so the validator can report exact paths (e.g., `experiance_pool` or `basics.twitter`), while leaving `meta` freely extensible per the user's planning constraint.
- **Alternatives considered**:
  - Diffing raw JSON dict keys manually against model fields: Duplicative and error-prone for aliases/nested lists compared to reading Pydantic's native `model_extra`.

## Decision 4: Placeholder Detection Strategy

- **Decision**: Implement a pure recursive scanner `find_placeholders(profile: MasterProfile) -> list[PlaceholderWarning]` that walks the user-facing content sections (`basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, `certifications`) and matches `re.compile(r"\[[^\[\]]+\]")` against string values (including string elements inside lists and dict values), emitting exact paths such as `basics.name`, `summary_pool.general`, `skills_pool.backend[0]`, `experience_pool[0].bullets[1].text`, `projects_pool[0].summary`, `education[0].dates`, and `certifications[0]`.
- **Rationale**: Walking the validated `MasterProfile` (rather than raw JSON) keeps placeholder scanning decoupled from malformed inputs, skips `meta` configuration fields as specified in Assumptions, handles arbitrarily nested lists/dicts uniformly, and guarantees non-empty bracketed tokens like `[XX]` or `[Your Name]` are caught without false positives on empty `[]`.
- **Alternatives considered**:
  - Scanning raw JSON text with regex: Cannot reliably distinguish `meta` from content sections or compute exact structured field paths like `experience_pool[0].bullets[1].text`.

## Decision 5: Typer + Rich CLI Architecture

- **Decision**: Create `src/resume_forge/cli.py` with a Typer app (`typer.Typer(no_args_is_help=True, add_completion=False)`) and a `validate` command accepting `path: Path = typer.Argument(Path("data/master_profile.json"), ...)`. Keep pure validation logic (`validate_profile_file` / `validate_profile_data`) in a testable module (`src/resume_forge/validator.py` or `schema.py`) returning a structured `ValidationReport` consumed by `cli.py` for Rich-formatted output.
- **Rationale**: Separating validation logic from Rich terminal presentation enables clean unit testing of both pure validation behavior and Typer `CliRunner` invocation. Using `typer.Exit(code=1)` for missing files, invalid UTF-8/JSON, and Pydantic `ValidationError` ensures deterministic exit codes (`0` on valid schema with optional warnings; `1` on errors).
- **Alternatives considered**:
  - Putting all file reading, JSON parsing, scanning, and printing directly inside the CLI command handler: Harder to unit test and violates separation of concerns.

## Decision 6: Privacy & Git Hygiene

- **Decision**: Configure `.gitignore` to ignore `data/master_profile.json`, `jds/*` (with `!jds/.gitkeep`), `output/*` (with `!output/.gitkeep`), `.env`, plus standard Python artifacts (`.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/`, `dist/`, `*.egg-info/`). Place `.gitkeep` in `jds/`, `templates/`, and `output/` (and ensure `data/` and `tests/` contain tracked starter/test files). Provide `.env.example` documenting future Phase 2+ optional LLM environment variables (`LLM_PROVIDER`, `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`) without activating any LLM code in Phase 1.
- **Rationale**: Satisfies Constitution Principle II (`Privacy & Git Hygiene`) and `FR-009`–`FR-010` while preparing clean repository boundaries for later phases.
- **Alternatives considered**:
  - Ignoring `data/*` instead of `data/master_profile.json`: Would risk ignoring `data/master_profile.example.json` unless extra negation rules are carefully maintained; ignoring `data/master_profile.json` directly (or `data/*` with `!data/master_profile.example.json` and `!data/.gitkeep`) — ignoring `data/master_profile.json` matches the explicit spec rule cleanly while we can also verify `git check-ignore` on all four target paths.
