---

description: "Task list for Domain-Agnostic Skill Formatting & Keyword Matching"
---

# Tasks: Domain-Agnostic Skill Formatting & Keyword Matching

**Input**: Design documents from `specs/009-domain-agnostic-skills/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/cli-and-api.md`, `quickstart.md`

**Tests**: Explicitly requested by the user specification (`FR-010`) for `tests/test_renderer.py`, `tests/test_verifier.py`, and `tests/test_cli.py`, including a non-software profession test.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`)
- Exact file paths included in every task description

## Phase 1: Setup (Baseline Inspection)

**Purpose**: Confirm exact test sites relying on removed hardcoded software lists before refactoring.

- [X] T001 Inspect `tests/test_renderer.py`, `tests/test_verifier.py`, and `tests/test_cli.py` for assertions depending on `_SKILL_ACRONYMS`, `_SPECIAL_SKILL_TOKENS`, `ci_cd` collapsing, or `_CURATED_TECH_KEYWORDS`

---

## Phase 2: User Story 1 - Display Skill Categories for Any Profession (Priority: P1) 🎯 MVP

**Goal**: Remove software-specific hardcoded skill-casing tables and simplify `format_skill_category()` to universal `snake_case` → Title Case conversion with verbatim passthrough for pre-cased labels.

**Independent Test**: Run `uv run pytest tests/test_renderer.py` and confirm `snake_case` keys (`patient_care_and_triage`, `electrical_systems`, `sql_and_apis`), pre-cased keys (`HVAC`, `iOS`, `OSHA Compliance`, `CI/CD`), and lowercase slash keys (`ci/cd` → `Ci/Cd`) all format per `data-model.md` (`Skill Category Label`).

- [X] T002 [P] [US1] Remove `_SKILL_ACRONYMS`, `_SPECIAL_SKILL_TOKENS`, `_format_skill_token()`, and `_format_skill_segment()` and simplify `format_skill_category()` in `src/resume_forge/renderer.py` per `data-model.md` (`Skill Category Label`) and `research.md` §1
- [X] T003 [US1] Update existing category-formatting assertions and add non-tech, verbatim passthrough, and `ci/cd` → `Ci/Cd` tests in `tests/test_renderer.py` (depends on T002)

**Checkpoint**: User Story 1 is independently functional and passes `uv run pytest tests/test_renderer.py`.

---

## Phase 3: User Story 2 - Offline Job Description Keyword Matching Without Software Bias (Priority: P1)

**Goal**: Remove `_CURATED_TECH_KEYWORDS` and source offline JD keyword matching solely from `MasterProfile` (`skills_pool` and `projects_pool[].tech_stack`), optional `extra_keywords`, and filtered 2–6 character uppercase acronyms / slash & special tokens.

**Independent Test**: Run `uv run pytest tests/test_verifier.py` and confirm non-tech JDs match profile skills and uppercase acronyms (`OSHA`, `CPR`, `HVAC`, `CDL`) while unreferenced software-only terms (e.g., `Kubernetes`, `FastAPI`, `Jetpack Compose`) are no longer injected from a hardcoded list.

- [X] T004 [P] [US2] Remove `_CURATED_TECH_KEYWORDS`, add `load_keywords_file(path: Path) -> list[str]` per `data-model.md` (`Custom Keywords File`), and update `_build_candidate_dictionary()`, `extract_jd_keywords()`, `compute_keyword_coverage()`, and `verify_artifacts()` to accept `extra_keywords: Sequence[str] | None = None` in `src/resume_forge/verifier.py` per `data-model.md` (`Candidate Keyword Dictionary`) and `contracts/cli-and-api.md` §2
- [X] T005 [US2] Update existing keyword-extraction tests in `tests/test_verifier.py` to remove assumptions about `_CURATED_TECH_KEYWORDS` and verify domain-neutral stopwords, span masking, and non-injection of absent software terms (depends on T004)
- [X] T006 [US2] Add unit tests for `load_keywords_file()` (comments starting with `#`, blank lines, case-insensitive deduplication, empty file, missing/directory/unreadable file) and a non-tech profession profile/JD test (electrician or nurse with `OSHA`, `HVAC`, `CPR`, and custom keywords) in `tests/test_verifier.py` (depends on T004)

**Checkpoint**: User Story 2 is independently functional and passes `uv run pytest tests/test_verifier.py`.

---

## Phase 4: User Story 3 - Custom Profession Keyword List via Optional File (Priority: P2)

**Goal**: Add optional `--keywords PATH` flag to `tailor`, `verify`, and `batch` commands in `src/resume_forge/cli.py`, load once with fail-fast error handling, and thread `extra_keywords` to `verify_artifacts(...)`.

**Independent Test**: Run `uv run pytest tests/test_cli.py` and confirm `--keywords PATH` works identically on `tailor`, `verify`, and `batch` (including a non-tech example) and exits with code 1 and a clear message referencing the path when missing or unreadable.

- [X] T007 [US3] Add optional `--keywords PATH` option to `tailor`, `verify`, and `batch` in `src/resume_forge/cli.py`, calling `load_keywords_file()` once upfront with `VerificationError` handled as `typer.Exit(code=1)` and threading `extra_keywords` to `verify_artifacts(...)` per `contracts/cli-and-api.md` §1 (depends on T004)
- [X] T008 [US3] Update/add CLI tests in `tests/test_cli.py` covering `--keywords PATH` on `tailor`, `verify`, and `batch` (including a non-tech profession JD + custom keyword file) and missing/unreadable `--keywords` file errors (depends on T007)

**Checkpoint**: User Story 3 is independently functional and passes `uv run pytest tests/test_cli.py`.

---

## Phase 5: Polish & Quality Gates

**Purpose**: Verify full repository lint and test compliance and confirm no stray hardcoded software lists remain.

- [X] T009 Confirm zero references to `_SKILL_ACRONYMS`, `_SPECIAL_SKILL_TOKENS`, or `_CURATED_TECH_KEYWORDS` remain under `src/` and `tests/`
- [X] T010 Run `uv run ruff check .` and `uv run pytest` and fix any issues until both exit 0 per `quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies
- **Setup (Phase 1)**: No dependencies — starts immediately.
- **US1 (Phase 2)** and **US2 (Phase 3)**: Independent of each other — `T002` (`renderer.py`) and `T004` (`verifier.py`) can run in parallel.
- **US3 (Phase 4)**: Depends on `T004` (`load_keywords_file` and `extra_keywords` parameter in `verifier.py`).
- **Polish (Phase 5)**: Depends on Phases 2, 3, and 4 completing.

### Parallel Opportunities
- `T002` (`src/resume_forge/renderer.py`) and `T004` (`src/resume_forge/verifier.py`) modify separate files and can run concurrently.
- After `T004`, `T005`/`T006` (`tests/test_verifier.py`) and `T007` (`src/resume_forge/cli.py`) can run concurrently.

## Implementation Strategy

- **MVP First**: Complete US1 (`T002`–`T003`) for universal skill category formatting, then US2 (`T004`–`T006`) for unbiased offline JD keyword matching, then US3 (`T007`–`T008`) for CLI `--keywords` support, finishing with `T009`–`T010`.
