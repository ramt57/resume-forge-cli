# Tasks: Add `import-profile` Command, Multi-Provider Support & README v0.2.0

**Input**: Design documents from `/specs/012-add-import-profile/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/cli-contract.md`, `quickstart.md`

**Tests**: Included — explicitly requested in `spec.md` (`FR-011`) and `quickstart.md`.

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) so each slice can be implemented and tested independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`) — omitted for Setup, Foundational, and Polish phases
- Exact file paths included in every task

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependency registration and provider-agnostic environment templates

- [X] T001 Add `anthropic` as a required core dependency in `pyproject.toml` and sync the environment/lockfile via `uv sync --dev`
- [X] T002 [P] Update `.env.example` and `src/resume_forge/starter/.env.example` with provider-agnostic wording and `OPENAI_API_KEY`/`OPENAI_MODEL`/`OPENAI_BASE_URL` and `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL` blocks per `specs/012-add-import-profile/contracts/cli-contract.md` (§3)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Relaxed profile schemas, downstream null-safety, and native `openai`/`anthropic` LLM providers

**⚠️ CRITICAL**: Must complete before User Story phases begin

- [X] T003 Relax optional fields in `src/resume_forge/schema.py` per `specs/012-add-import-profile/data-model.md`: `ProfileMeta.schema_version`, `ProfileMeta.owner`, `ProfileMeta.years_of_experience`, `ProfileMeta.primary_focus`, `ProfileMeta.primary_domain`, `ProfileMeta.career_interests`, `ProfileMeta.secondary_strengths`, `ProfileMeta.description`, `ProfileMeta.tailoring_rules`, `ProfileMeta.status`; `Basics.name`, `Basics.location`, `Basics.email`, `Basics.phone`, `Basics.linkedin`, `Basics.github`, `Basics.languages_spoken`, `Basics.target_titles`, `Basics.google_play_dev`; `TailoredBasics.name`, `TailoredBasics.location`, `TailoredBasics.email`, `TailoredBasics.phone`, `TailoredBasics.linkedin`, `TailoredBasics.github`, `TailoredBasics.languages_spoken`, `TailoredBasics.target_titles`, `TailoredBasics.google_play_dev`; and `MasterProfile.meta`, `MasterProfile.basics`, `MasterProfile.summary_pool`, `MasterProfile.skills_pool`, `MasterProfile.experience_pool`, `MasterProfile.projects_pool`, `MasterProfile.education`, `MasterProfile.certifications`
- [X] T004 [P] Handle optional `MasterProfile.meta` / `ProfileMeta.tailoring_rules` safely in `src/resume_forge/tailor.py` (default empty rules when `None`) and `src/resume_forge/cli.py` (`validate` summary owner falls back to `profile.basics.name`)
- [X] T005 [P] Skip `None`/empty optional contact fields (`TailoredBasics.email`, `TailoredBasics.phone`, `TailoredBasics.linkedin`, `TailoredBasics.github` per `specs/012-add-import-profile/data-model.md`) when rendering PDF header lines in `src/resume_forge/pdf.py`
- [X] T006 [P] Implement `OpenAIProvider` in `src/resume_forge/llm/openai_provider.py` reusing the `openai` SDK with `response_format={"type": "json_object"}`, optional `OPENAI_BASE_URL`, API key sanitization, and `validate_json_response`
- [X] T007 [P] Implement `AnthropicProvider` in `src/resume_forge/llm/anthropic_provider.py` using the `anthropic` SDK with JSON-only schema prompting, API key sanitization, and `validate_json_response`
- [X] T008 Extend `SUPPORTED_PROVIDERS` and `create_provider()` in `src/resume_forge/llm/factory.py` and re-export `OpenAIProvider`, `AnthropicProvider`, and default model constants in `src/resume_forge/llm/__init__.py` per `specs/012-add-import-profile/contracts/cli-contract.md` (§2)
- [X] T009 [P] Update and extend unit tests for relaxed optional fields and format validation when values are present in `tests/test_schema.py` and `tests/test_validator.py`
- [X] T010 [P] Add offline mocked unit tests for `OpenAIProvider`, `AnthropicProvider`, and `create_provider()` (`local`, `gemini`, `openai`, `anthropic`, missing keys, unsupported provider) in `tests/test_llm_providers.py`

**Checkpoint**: Foundation ready — relaxed schemas, null-safe downstream consumers, and all 4 LLM providers verified offline

---

## Phase 3: User Story 1 - Import an Existing Resume into a Validated Master Profile (Priority: P1) 🎯 MVP

**Goal**: Provide `resume-forge import-profile <input_file> [-o data/master_profile.json] [-p/--provider NAME] [-m/--model NAME] [--force]` with deterministic `.docx`/`.pdf` text extraction, LLM structuring against `MasterProfile`, validation before saving, and a Rich confirmation summary.

**Independent Test**: Run `resume-forge import-profile sample.docx -o <tmp>/master_profile.json` with a mocked LLM returning valid `MasterProfile` JSON; confirm exit code `0`, valid saved JSON, and Rich confirmation mentioning the output path and `resume-forge validate`.

### Tests for User Story 1

- [X] T011 [P] [US1] Create offline happy-path and extraction tests in `tests/test_profile_importer.py` covering valid `.docx` (including tables/headers), `.pdf` with `pypdf` available, `.pdf` with simulated missing `pypdf` failing cleanly with `.docx` hint, `-p`/`-m` overrides, default `-o data/master_profile.json`, and Rich confirmation summary containing output path and `resume-forge validate`

### Implementation for User Story 1

- [X] T012 [US1] Create `src/resume_forge/profile_importer.py` with `ProfileImportError`, deterministic `.docx` extraction (headers/footers, body paragraphs, tables via `python-docx`), runtime-guarded `.pdf` extraction (`pypdf` `ImportError` yields clean `.docx` hint), grounded `MasterProfile` JSON prompt builder (no fabricated facts), and `import_profile()` orchestration writing pretty UTF-8 JSON only after `MasterProfile` validation passes
- [X] T013 [US1] Add the `import-profile` command (`input_file`, `-o`/`--output`, `-p`/`--provider`, `-m`/`--model`, `--force`) to `src/resume_forge/cli.py` calling `import_profile()` and printing a Rich confirmation summary (output path, provider/model, reminder to review and run `resume-forge validate`) per `specs/012-add-import-profile/contracts/cli-contract.md` (§1)
- [X] T014 [US1] Run `uv run pytest tests/test_profile_importer.py` to verify all User Story 1 scenarios pass offline

**Checkpoint**: User Story 1 (MVP) works end-to-end and is independently testable

---

## Phase 4: User Story 2 - Safe Failure Modes and Overwrite Protection (Priority: P2)

**Goal**: Protect existing profiles unless `--force` is passed (checked before calling the LLM), reject invalid/empty inputs cleanly, and never write malformed or schema-invalid JSON to disk.

**Independent Test**: Run `import-profile` against an existing file without `--force`, with `--force`, with invalid LLM JSON, with missing/unsupported/empty input files, and with LLM errors; verify exit codes and unchanged output files.

### Tests for User Story 2

- [X] T015 [P] [US2] Add failure-mode and overwrite-protection tests in `tests/test_profile_importer.py` covering existing output without `--force` (exit `1`, file unchanged, LLM not invoked), existing output with `--force` (exit `0`, file overwritten), malformed JSON / `MasterProfile` validation failure (exit `1`, output not created/overwritten, parent dir not created), missing file / unsupported extension / empty text (exit `1`), and `LLMProviderError` handling (exit `1`)

### Implementation for User Story 2

- [X] T016 [US2] Verify and tighten pre-flight guards (`output_path.exists() and not force` before extraction/LLM call, missing/directory/unsupported extension checks, empty text check, deferred `mkdir` until post-validation) and actionable error reporting in `src/resume_forge/profile_importer.py` and `src/resume_forge/cli.py`
- [X] T017 [US2] Run `uv run pytest tests/test_profile_importer.py` to verify all User Story 2 failure modes exit with code `1` and leave output files untouched

**Checkpoint**: User Stories 1 and 2 both pass independently with safe failure guarantees

---

## Phase 5: User Story 3 - Provider-Agnostic Documentation & Concise v0.2.0 README (Priority: P3)

**Goal**: Generalize provider wording across CLI/templates/docs and update `README.md` concisely (`< 140` lines, no `--pdf`/`--style`, `import-profile` right after `init`, both profile-creation paths).

**Independent Test**: Run README contract tests in `tests/test_templates.py` and CLI help checks in `tests/test_cli.py`; verify `< 140` lines, command order, both creation methods, provider-agnostic wording, and zero `--pdf`/`--style` mentions.

### Implementation for User Story 3

- [X] T018 [P] [US3] Generalize hardcoded `'local' or 'gemini'` help/error strings in `src/resume_forge/cli.py` and `src/resume_forge/template_importer.py` to reference `local`, `gemini`, `openai`, and `anthropic`
- [X] T019 [P] [US3] Update `README.md` for `v0.2.0` per `specs/012-add-import-profile/contracts/cli-contract.md` (§3): keep `< 140` lines and 5 `<details>` install blocks, zero `--pdf`/`--style` mentions, add `import-profile` right after `init`, show both ways to create `data/master_profile.json` (`resume-forge import-profile path/to/resume.docx -o data/master_profile.json`, or paste resume text + `data/master_profile.example.json` into any LLM, save, and run `resume-forge validate`), and use provider-agnostic wording (Ollama/LM Studio or cloud providers: Gemini, OpenAI, Anthropic, or OpenAI-compatible API)
- [X] T020 [P] [US3] Update `test_readme_documents_principles_cli_privacy_and_tests` in `tests/test_templates.py` (check `import-profile` immediately after `init`, both profile-creation methods, `< 140` lines, zero `--pdf`/`--style`, generalized provider wording) and update any affected CLI help assertions in `tests/test_cli.py`
- [X] T021 [US3] Run `uv run pytest tests/test_templates.py tests/test_cli.py` to confirm documentation and CLI help contracts pass

**Checkpoint**: All three user stories and documentation contracts pass independently

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Final repository quality gates and quickstart verification

- [X] T022 Run `uv run ruff check .` across the repository and resolve any lint, formatting, or import issues
- [X] T023 Run `uv run pytest` across the full offline suite and verify `specs/012-add-import-profile/quickstart.md` checks pass with zero tracked personal data (`git status`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately (`T001`, `T002` in parallel).
- **Phase 2 (Foundational)**: Depends on Phase 1 (`T001` required for `T007`/`T010`). Blocks all user story phases.
  - `T003` precedes `T004`, `T005`, `T009` (schema contract consumers).
  - `T006` and `T007` run in parallel, then `T008`, then `T010`.
- **Phase 3 (US1 — MVP)**: Depends on Phase 2. `T011` → `T012` → `T013` → `T014`.
- **Phase 4 (US2)**: Depends on US1 (`T012`/`T013` exist). `T015` → `T016` → `T017`.
- **Phase 5 (US3)**: Depends on Phase 2 (for provider names) and `T013` (so `import-profile` help text exists when checking `cli.py`). `T018`, `T019`, `T020` run in parallel → `T021`.
- **Phase 6 (Polish)**: Depends on Phases 3–5. `T022` → `T023`.

### Parallel Opportunities

- Phase 1: `T001` ‖ `T002`
- Phase 2: `T006` ‖ `T007` ‖ `T003`; after `T003`: `T004` ‖ `T005` ‖ `T009`
- Phase 5: `T018` ‖ `T019` ‖ `T020`

### Parallel Example (Phase 2)

```text
Task: "T006 [P] Implement OpenAIProvider in src/resume_forge/llm/openai_provider.py"
Task: "T007 [P] Implement AnthropicProvider in src/resume_forge/llm/anthropic_provider.py"
Task: "T004 [P] Handle optional meta/tailoring_rules in src/resume_forge/tailor.py and src/resume_forge/cli.py"
Task: "T005 [P] Skip None/empty contact fields in src/resume_forge/pdf.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (User Story 1).
3. Validate `uv run pytest tests/test_profile_importer.py` — delivers working `import-profile` MVP.

### Incremental Delivery

1. Setup + Foundational → relaxed schema + 4 LLM providers ready.
2. US1 → working `import-profile` command with deterministic extraction and Rich summary.
3. US2 → hardened overwrite protection and failure modes.
4. US3 → provider-agnostic docs and concise `v0.2.0` `README.md`.
5. Polish → `uv run ruff check .` and `uv run pytest` clean gate.
