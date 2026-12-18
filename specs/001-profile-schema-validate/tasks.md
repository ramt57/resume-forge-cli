# Tasks: Profile Schema, Privacy Guardrails, and CLI Validation

**Input**: Design documents from `/specs/001-profile-schema-validate/`
**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/`, `quickstart.md`

**Tests**: Unit and CLI tests are explicitly included per Phase 1 specification and Constitution Principle VI (`pytest` + `ruff`).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `US1`, `US2`, `US3`)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/resume_forge/`, `tests/`, `data/`, `jds/`, `templates/`, `output/` at repository root

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize package layout, dependency management, and quality tooling

- [X] T001 Create repository scaffold directories and package/keep markers in `src/resume_forge/__init__.py`, `tests/__init__.py`, `data/.gitkeep`, `jds/.gitkeep`, `templates/.gitkeep`, and `output/.gitkeep`
- [X] T002 Create PEP 621 `pyproject.toml` with `hatchling` build backend, Python `>=3.11`, dependencies (`typer`, `rich`, `pydantic[email]`), dev dependencies (`pytest`, `ruff`), and `resume-forge = "resume_forge.cli:app"` script entry point in `pyproject.toml`
- [X] T003 Configure `ruff` (target `py311`, line length 100, lint rules) and `pytest` (`testpaths = ["tests"]`) sections in `pyproject.toml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core `MasterProfile` Pydantic v2 input models required before validation, example verification, and CLI work

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T004 Implement non-empty `StrictStr` helper, `ProfileMeta` (`extra="allow"`, citing `data-model.md` for `ProfileMeta.schema_version`, `ProfileMeta.owner`, `ProfileMeta.years_of_experience`, `ProfileMeta.primary_focus`, `ProfileMeta.primary_domain`, `ProfileMeta.career_interests`, `ProfileMeta.secondary_strengths`, `ProfileMeta.description`, `ProfileMeta.tailoring_rules`, `ProfileMeta.status`), and `Basics` (`extra="allow"`, citing `data-model.md` for `Basics.name`, `Basics.location`, `Basics.email`, `Basics.phone`, `Basics.linkedin`, `Basics.github`, `Basics.languages_spoken`, `Basics.target_titles`, `Basics.google_play_dev`) in `src/resume_forge/schema.py`
- [X] T005 Implement `ExperienceBullet`, `ExperienceEntry`, `ProjectEntry`, `EducationEntry`, and `MasterProfile` (`extra="allow"`, citing `data-model.md` for `ExperienceBullet.id`, `ExperienceBullet.tags`, `ExperienceBullet.text`, `ExperienceEntry.id`, `ExperienceEntry.role`, `ExperienceEntry.company`, `ExperienceEntry.company_context`, `ExperienceEntry.location`, `ExperienceEntry.dates`, `ExperienceEntry.bullets`, `ProjectEntry.id`, `ProjectEntry.name`, `ProjectEntry.type`, `ProjectEntry.include_by_default`, `ProjectEntry.link`, `ProjectEntry.tech_stack`, `ProjectEntry.tags`, `ProjectEntry.summary`, `EducationEntry.degree`, `EducationEntry.institution`, `EducationEntry.location`, `EducationEntry.dates`, `EducationEntry.include_by_default`, `MasterProfile.meta`, `MasterProfile.basics`, `MasterProfile.summary_pool`, `MasterProfile.skills_pool`, `MasterProfile.experience_pool`, `MasterProfile.projects_pool`, `MasterProfile.education`, `MasterProfile.certifications`) in `src/resume_forge/schema.py`

**Checkpoint**: `MasterProfile` input schema is ready — user story phases can now proceed

---

## Phase 3: User Story 1 - Validate Master Profile via CLI (Priority: P1) 🎯 MVP

**Goal**: Enable users to run `resume-forge validate [PATH]` to verify schema compliance, receive exact-path errors on malformed profiles, and receive non-fatal warnings for `[bracket]` placeholders and unknown keys.

**Independent Test**: Run unit tests for validator diagnostics and Typer `CliRunner` tests covering valid profiles, missing/invalid JSON, missing required fields, malformed bullets, `[bracket]` placeholders, and unknown keys without invoking any LLM or renderer.

### Tests for User Story 1

- [X] T006 [P] [US1] Write unit tests for missing file, invalid UTF-8/JSON, missing required fields, invalid email/URL format, malformed bullets, recursive `[bracket]` placeholder path detection, and unknown-key warning paths (including silent extra keys in `meta`) in `tests/test_validator.py`
- [X] T007 [P] [US1] Write CLI tests using Typer `CliRunner` for `validate` default path (`data/master_profile.json`), explicit path, exit code `0` with placeholder/unknown-key warnings, and exit code `1` on errors in `tests/test_cli.py`

### Implementation for User Story 1

- [X] T008 [US1] Implement `PlaceholderWarning` (`PlaceholderWarning.path`, `PlaceholderWarning.match`, `PlaceholderWarning.value`), `UnknownKeyWarning` (`UnknownKeyWarning.path`), `ValidationResult` (`ValidationResult.profile`, `ValidationResult.errors`, `ValidationResult.placeholder_warnings`, `ValidationResult.unknown_key_warnings`, `ValidationResult.is_valid`) per `data-model.md`, plus `find_placeholders`, `collect_unknown_keys`, `validate_profile_data`, and `validate_profile_file` in `src/resume_forge/validator.py`
- [X] T009 [US1] Implement Typer + Rich CLI app and `validate` command defaulting to `data/master_profile.json` with Rich error/warning/summary output and `0`/`1` exit codes per `contracts/cli-validate.md` in `src/resume_forge/cli.py`

**Checkpoint**: User Story 1 (`resume-forge validate`) is fully functional and independently testable (MVP complete)

---

## Phase 4: User Story 2 - Initialize Workspace with Privacy Guardrails and Starter Example (Priority: P2)

**Goal**: Protect user PII/secrets via `.gitignore`, provide `.env.example`, and ship a clean anonymized `data/master_profile.example.json` passing `resume-forge validate`.

**Independent Test**: Validate `data/master_profile.example.json` exits `0` with zero warnings, and verify `git check-ignore` ignores `data/master_profile.json`, `jds/sample.txt`, `output/sample.docx`, and `.env` while keeping `.env.example`, `data/master_profile.example.json`, and `.gitkeep` trackable.

### Implementation & Verification for User Story 2

- [X] T010 [P] [US2] Create `.gitignore` ignoring `data/master_profile.json`, `jds/*` (with `!jds/.gitkeep`), `output/*` (with `!output/.gitkeep`), `.env`, and Python virtual environment/cache artifacts in `.gitignore`
- [X] T011 [P] [US2] Create `.env.example` documenting optional future LLM backend settings (`LLM_PROVIDER`, `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`) in `.env.example`
- [X] T012 [P] [US2] Create anonymized starter profile matching all `MasterProfile` sections and strict email/URL formats per `contracts/profile-contracts.md` in `data/master_profile.example.json`
- [X] T013 [US2] Add test verifying `data/master_profile.example.json` passes `validate_profile_file` with zero errors, zero placeholder warnings, and zero unknown-key warnings in `tests/test_validator.py`

**Checkpoint**: Privacy guardrails and starter example profile are verified and ready for user onboarding

---

## Phase 5: User Story 3 - Define Structured Input and Output Data Contracts (Priority: P3)

**Goal**: Establish the strict `TailoredResume` output contract for Phases 2+ and comprehensive schema contract unit tests for both `MasterProfile` and `TailoredResume`.

**Independent Test**: Instantiate and validate `MasterProfile` and `TailoredResume` models against valid and invalid payloads in unit tests without any LLM or renderer.

### Implementation & Tests for User Story 3

- [X] T014 [US3] Implement `TailoredBasics` (`extra="forbid"`), `TailoredExperienceEntry` (`extra="forbid"`), `TailoredProjectEntry` (`extra="forbid"`), and `TailoredResume` (`extra="forbid"`, citing `data-model.md` for `TailoredBasics.name`, `TailoredBasics.location`, `TailoredBasics.email`, `TailoredBasics.phone`, `TailoredBasics.linkedin`, `TailoredBasics.github`, `TailoredBasics.languages_spoken`, `TailoredBasics.target_titles`, `TailoredBasics.google_play_dev`, `TailoredExperienceEntry.id`, `TailoredExperienceEntry.role`, `TailoredExperienceEntry.company`, `TailoredExperienceEntry.company_context`, `TailoredExperienceEntry.location`, `TailoredExperienceEntry.dates`, `TailoredExperienceEntry.bullets`, `TailoredProjectEntry.id`, `TailoredProjectEntry.name`, `TailoredProjectEntry.type`, `TailoredProjectEntry.link`, `TailoredProjectEntry.tech_stack`, `TailoredProjectEntry.summary`, `TailoredResume.basics`, `TailoredResume.summary`, `TailoredResume.skills`, `TailoredResume.experience`, `TailoredResume.projects`, `TailoredResume.education`, `TailoredResume.certifications`, `TailoredResume.target_role`, `TailoredResume.summary_angle`, `TailoredResume.notes`) in `src/resume_forge/schema.py`
- [X] T015 [P] [US3] Write unit tests covering `MasterProfile` strict scalar types, `meta` extra keys, `meta.tailoring_rules` list/dict union, optional `projects_pool`/`certifications` defaults, and `TailoredResume`/`TailoredBasics`/`TailoredExperienceEntry`/`TailoredProjectEntry` contract validation (`extra="forbid"`, optional metadata) in `tests/test_schema.py`

**Checkpoint**: Both input and output contracts are tested and frozen for Phase 2+

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end environment sync, lint/format check, test suite execution, and privacy verification

- [X] T016 Install editable package and dev dependencies (`uv sync --extra dev`) and run `uv run ruff check .` across `src/` and `tests/`
- [X] T017 Run full test suite (`uv run pytest`) and CLI validation (`uv run resume-forge validate data/master_profile.example.json`) per `specs/001-profile-schema-validate/quickstart.md`
- [X] T018 Verify Git ignore rules using `git check-ignore -v data/master_profile.json jds/sample.txt output/sample.docx .env` and confirm `.env.example`, `data/master_profile.example.json`, and `.gitkeep` files remain trackable

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — starts immediately (`T001` → `T002` → `T003`)
- **Foundational (Phase 2)**: Depends on Setup (`T004` → `T005`) — BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Phase 2 (`T006` and `T007` can run in parallel; `T008` → `T009`)
- **User Story 2 (Phase 4)**: Depends on Phase 2 (for `T013` validation check); `T010`, `T011`, `T012` can run in parallel
- **User Story 3 (Phase 5)**: Depends on Phase 2 (`T014` → `T015`)
- **Polish (Phase 6)**: Depends on Phases 3, 4, and 5 (`T016` → `T017` → `T018`)

### Parallel Opportunities

- Within US1: `T006` (`tests/test_validator.py`) and `T007` (`tests/test_cli.py`) touch separate files and can run in parallel.
- Within US2: `T010` (`.gitignore`), `T011` (`.env.example`), and `T012` (`data/master_profile.example.json`) touch separate files and can run in parallel.
- Across stories after Phase 2: US2 (`T010`–`T012`) and US3 (`T014`–`T015`) can proceed in parallel with US1 (`T006`–`T009`) since `T014` adds new classes to `src/resume_forge/schema.py` once Phase 2 finishes.

---

## Parallel Example: User Story 1 & User Story 2

```text
# Parallel US1 tests:
T006 [P] [US1] -> tests/test_validator.py
T007 [P] [US1] -> tests/test_cli.py

# Parallel US2 workspace files:
T010 [P] [US2] -> .gitignore
T011 [P] [US2] -> .env.example
T012 [P] [US2] -> data/master_profile.example.json
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup: `T001`–`T003`)
2. Complete Phase 2 (Foundational `MasterProfile` models: `T004`–`T005`)
3. Complete Phase 3 (User Story 1: `T006`–`T009`)
4. **STOP and VALIDATE**: Run `uv run pytest tests/test_validator.py tests/test_cli.py` and `uv run ruff check .`

### Incremental Delivery

1. Phase 1 + Phase 2 → Package & `MasterProfile` contract ready
2. Phase 3 (US1) → Working `resume-forge validate` CLI (MVP!)
3. Phase 4 (US2) → Privacy guardrails & verified `data/master_profile.example.json`
4. Phase 5 (US3) → `TailoredResume` output contract & full schema tests
5. Phase 6 → Full `ruff`, `pytest`, CLI, and `git check-ignore` gate sign-off
