# Tasks: ATS-Safe DOCX Template Generation and Deterministic Rendering

**Input**: Design documents from `specs/002-docx-template-render/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [cli-and-template-contract.md](./contracts/cli-and-template-contract.md), [quickstart.md](./quickstart.md)

**Tests**: Explicitly requested in the feature scope and `quickstart.md`; `pytest` unit and CLI tests are included for each user story.

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths are included in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add Phase 2 `.docx` dependencies and confirm baseline tooling health

- [X] T001 Add `python-docx>=1.1.2` and `docxtpl>=0.18.0` runtime dependencies in `pyproject.toml` and sync the environment with `uv sync`
- [X] T002 Run `uv run ruff check .` and `uv run pytest` to confirm existing Phase 1 tests pass cleanly before Phase 2 changes

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared deterministic conversion, template context construction, and input loading used across all user stories

**⚠️ CRITICAL**: Complete this phase before implementing user story rendering and template tasks

- [X] T003 Implement `RenderError`, `RenderResult`, `master_profile_to_tailored()`, and `build_render_context()` in `src/resume_forge/renderer.py` per `data-model.md`, enforcing mappings for `MasterProfile.basics` → `TailoredResume.basics`, `Basics.target_titles` → `TailoredResume.target_role`, `MasterProfile.summary_pool` → `TailoredResume.summary` / `TailoredResume.summary_angle`, `MasterProfile.skills_pool` → `TailoredResume.skills`, `MasterProfile.experience_pool` → `TailoredResume.experience`, `MasterProfile.projects_pool` + `ProjectEntry.include_by_default` → `TailoredResume.projects`, `MasterProfile.education` + `EducationEntry.include_by_default` → `TailoredResume.education`, `MasterProfile.certifications` → `TailoredResume.certifications`, and `TailoredResume.notes`
- [X] T004 Implement `load_resume_input()` in `src/resume_forge/renderer.py` to read UTF-8 JSON, distinguish `MasterProfile` vs. `TailoredResume` payloads, validate against `schema.py` (reusing `format_pydantic_errors()` from `src/resume_forge/validator.py`), and convert `MasterProfile` inputs via `master_profile_to_tailored()`

**Checkpoint**: Foundation ready — user story test and implementation tasks can now begin

---

## Phase 3: User Story 1 - Render a Resume Document Directly via CLI (Priority: P1) 🎯 MVP

**Goal**: Render a `MasterProfile` or `TailoredResume` JSON into a valid `.docx` file deterministically via `resume-forge render` with zero LLM calls

**Independent Test**: Invoke `render_resume()` and `resume-forge render` with both `MasterProfile` and `TailoredResume` payloads (using explicit flags and default paths) and verify exit code `0`, output file creation, parent directory creation, and deterministic rendered content

### Tests for User Story 1

- [X] T005 [P] [US1] Write unit tests for `format_skill_category()`, `master_profile_to_tailored()`, `load_resume_input()`, `build_render_context()`, and `render_resume()` (covering `TailoredResume` direct rendering, `MasterProfile` conversion, formatted skill category labels with acronym preservation, `include_by_default` filtering, empty optional sections, and deterministic extracted text and XML body structure across repeated renders rather than raw `.docx` ZIP timestamps) in `tests/test_renderer.py`
- [X] T006 [P] [US1] Write CLI tests for `resume-forge render` (default `--input`/`--template`/`--output` paths, explicit `--input`/`--template`/`--output` overrides, and nested output directory creation) in `tests/test_cli.py`

### Implementation for User Story 1

- [X] T007 [US1] Implement `render_resume()` in `src/resume_forge/renderer.py` using `docxtpl.DocxTemplate` to render `build_render_context()` output into a valid `.docx` at `output_path` (creating `output_path.parent` directories if absent)
- [X] T008 [US1] Add the `render` Typer subcommand to `src/resume_forge/cli.py` with `--input`/`-i` (default `data/master_profile.json`), `--template`/`-t` (default `templates/ats_classic.docx`), and `--output`/`-o` (default `output/resume.docx`) and Rich success output

**Checkpoint**: User Story 1 is functional and independently testable with fixture `.docx` templates

---

## Phase 4: User Story 2 - Generate an ATS-Safe Single-Column Resume Template (Priority: P2)

**Goal**: Programmatically generate `templates/ats_classic.docx` with an ATS-safe single-column layout, 0.5 in margins, Calibri 10–10.5 pt typography, bold bottom-bordered headers, and `TailoredResume` placeholders

**Independent Test**: Run `uv run python templates/build_templates.py` and verify `templates/ats_classic.docx` layout invariants (0.5 in margins, Calibri 10–10.5 pt, zero tables/text boxes/sidebars, bold bottom-bordered section headings) and full rendering of `data/master_profile.example.json`

### Tests for User Story 2

- [X] T009 [P] [US2] Write tests in `tests/test_templates.py` verifying `templates/build_templates.py` generates `templates/ats_classic.docx` cleanly with 0.5-inch margins, Calibri 10–10.5 pt styling, zero tables, zero `w:txbxContent` text boxes, bold bottom-bordered headings, and end-to-end rendering of `data/master_profile.example.json` (confirming all included sections and exclusion of `Terraform Drift Notifier`)

### Implementation for User Story 2

- [X] T010 [US2] Create `templates/build_templates.py` using `python-docx` to build `templates/ats_classic.docx` with single-column layout, 0.5-inch margins, Calibri 10–10.5 pt body font, bold bottom-bordered section headers, and unsplit-run `docxtpl` placeholders matching `data-model.md` (`TailoredResume.basics`, `TailoredResume.target_role` subtitle, `TailoredBasics.languages_spoken` in contact block, `TailoredResume.summary`, formatted `TailoredResume.skills`, `TailoredResume.experience`, `TailoredResume.projects`, `TailoredResume.education`, `TailoredResume.certifications`)
- [X] T011 [US2] Run `uv run python templates/build_templates.py` to generate `templates/ats_classic.docx` and verify the artifact is ready for default CLI rendering

**Checkpoint**: `templates/ats_classic.docx` is generated and renders `data/master_profile.example.json` cleanly end-to-end

---

## Phase 5: User Story 3 - Detect Unrendered Placeholders and Invalid Inputs Safely (Priority: P3)

**Goal**: Fail loudly before writing `--output` whenever unrendered `{{` / `{%` markers remain, a template is missing/corrupted, or input JSON is invalid

**Independent Test**: Invoke `render_resume()` and `resume-forge render` with missing templates, non-DOCX/corrupted templates, templates leaving `{{ ... }}` or `{% ... %}` markers in body/tables/headers/footers, empty `summary_pool`, and malformed/invalid JSON, confirming non-zero exit codes and untouched `--output`

### Tests for User Story 3

- [X] T012 [P] [US3] Add tests in `tests/test_renderer.py` covering `find_unrendered_markers()` across paragraphs, tables, headers, and footers, verifying `--output` is never written or overwritten when unrendered markers remain, plus missing/corrupted template errors, empty `summary_pool`, and invalid JSON inputs
- [X] T013 [P] [US3] Add CLI failure-path tests in `tests/test_cli.py` verifying `resume-forge render` exits with code `1` and clear error messages for missing/invalid templates, leftover unrendered template markers (preserving existing `--output`), and invalid input JSON

### Implementation for User Story 3

- [X] T014 [US3] Implement `find_unrendered_markers()` inspecting rendered `.docx` XML parts (document body, tables, headers, footers) and update `render_resume()` in `src/resume_forge/renderer.py` to render into an in-memory `BytesIO` buffer, validate `template_path` (exists, file, valid `.docx`), catch template rendering errors, verify zero unrendered markers before writing `output_path`, and raise `RenderError`
- [X] T015 [US3] Update `render` error handling in `src/resume_forge/cli.py` to catch `RenderError` and print clear Rich error diagnostics with `typer.Exit(code=1)`

**Checkpoint**: All error and unrendered-marker failure paths are enforced and tested

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end quickstart verification, privacy hygiene check, and final quality gates

- [X] T016 Execute `quickstart.md` validation commands (`uv run python templates/build_templates.py` and `uv run resume-forge render --input data/master_profile.example.json --output output/example.docx`) and confirm `output/example.docx` renders cleanly with zero unrendered `{{` or `{%` tags
- [X] T017 Verify `git status` keeps `output/example.docx` ignored per Constitution Principle II and run final `uv run ruff check .` and `uv run pytest` with zero warnings/failures

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — starts immediately (`T001` → `T002`)
- **Foundational (Phase 2)**: Depends on Phase 1 (`T003` → `T004`) — blocks all user stories
- **User Story 1 (Phase 3)**: Depends on Phase 2 (`T005`, `T006` parallel; `T007` → `T008`)
- **User Story 2 (Phase 4)**: Depends on Phase 2 (`T009` parallel with US1; `T010` → `T011`; `T009` integration test also exercises `T007`/`T010`)
- **User Story 3 (Phase 5)**: Depends on Phase 2 and `render_resume()` / `cli.py` from US1 (`T012`, `T013` parallel; `T014` → `T015`)
- **Polish (Phase 6)**: Depends on Phases 3, 4, and 5 (`T016` → `T017`)

### User Story Dependencies

- **User Story 1 (P1)**: Independent of US2/US3 when tested with a minimal fixture template; integrates seamlessly with `templates/ats_classic.docx` once US2 completes
- **User Story 2 (P2)**: Can be authored in parallel with US1 after Phase 2; full example rendering check uses `render_resume()` from US1
- **User Story 3 (P3)**: Hardens US1's `render_resume()` and `resume-forge render` CLI with in-memory verification and template error handling

### Parallel Opportunities

- `T005` (`tests/test_renderer.py`) and `T006` (`tests/test_cli.py`) can be written in parallel
- `T010` (`templates/build_templates.py`) can be developed in parallel with `T007`/`T008` (`src/resume_forge/renderer.py` and `src/resume_forge/cli.py`)
- `T012` (`tests/test_renderer.py`) and `T013` (`tests/test_cli.py`) can be written in parallel

---

## Parallel Example: User Story 1 & User Story 2

```bash
# After Phase 2 (T003-T004) completes, test & template authoring can run concurrently:
Task: "T005 [P] [US1] Unit tests for conversion & rendering in tests/test_renderer.py"
Task: "T006 [P] [US1] CLI tests for resume-forge render in tests/test_cli.py"
Task: "T009 [P] [US2] Template layout & example render tests in tests/test_templates.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`–`T002`)
2. Complete Phase 2: Foundational (`T003`–`T004`)
3. Complete Phase 3: User Story 1 (`T005`–`T008`)
4. **STOP and VALIDATE**: Run `pytest tests/test_renderer.py tests/test_cli.py` against a fixture template

### Incremental Delivery

1. Setup + Foundational → Core `MasterProfile` → `TailoredResume` mapping ready
2. User Story 1 → `render_resume()` + `resume-forge render` CLI working
3. User Story 2 → `templates/build_templates.py` + `templates/ats_classic.docx` generated & verified against `data/master_profile.example.json`
4. User Story 3 → In-memory unrendered-marker verification + invalid template/input error handling verified
5. Polish → Full `quickstart.md`, privacy check, `ruff check .`, and `pytest` pass cleanly
