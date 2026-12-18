# Tasks: Pluggable LLM Resume Tailoring Engine

**Input**: Design documents from `/specs/003-llm-tailoring-engine/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Automated `pytest` unit and CLI tests with mocked providers/clients are explicitly requested in the feature scope and are included in each user story phase.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`)
- Exact file paths are included in every task description.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add Phase 3 runtime dependencies, document configuration templates, and initialize the LLM package layout.

- [X] T001 Add `openai>=1.50.0`, `google-genai>=1.0.0`, and `python-dotenv>=1.0.1` to dependencies in `pyproject.toml` and run `uv sync`
- [X] T002 [P] Update `.env.example` with `ProviderConfig.RESUME_FORGE_PROVIDER`, `ProviderConfig.LOCAL_LLM_BASE_URL`, `ProviderConfig.LOCAL_LLM_MODEL`, `ProviderConfig.LOCAL_LLM_API_KEY`, `ProviderConfig.GEMINI_API_KEY`, and `ProviderConfig.GEMINI_MODEL` placeholders (per `data-model.md`)
- [X] T003 [P] Create package initializer skeleton in `src/resume_forge/llm/__init__.py` (exposing a `create_provider` stub raising `NotImplementedError` until T014 completes)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core provider contract, error hierarchy, and job description validation shared across all user stories.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T004 Implement abstract `LLMProvider` (`generate_structured`), exception hierarchy (`LLMProviderError`, `LLMConfigError`, `LLMConnectionError`, `SchemaValidationError`), and Markdown JSON-fence stripping helper in `src/resume_forge/llm/base.py` (per `contracts/llm-provider.md`)
- [X] T005 Implement `TailoringError` and `load_job_description` enforcing `JobDescriptionInput.jd_path` rules (exists, regular file, `.txt`/`.md` suffix, non-empty UTF-8 text per `data-model.md`) in `src/resume_forge/tailor.py`

**Checkpoint**: Foundation ready — user story implementation can now begin.

---

## Phase 3: User Story 1 - Tailor a Resume to a Job Description via CLI (Priority: P1) 🎯 MVP

**Goal**: Deliver end-to-end single-command resume tailoring (`resume-forge tailor <jd_path>`) that builds a grounded prompt from `MasterProfile` and the job description, generates a validated `TailoredResume`, and renders a 1-page-oriented ATS-safe `.docx` (and optional `--save-json` sidecar) without altering existing `validate` or `render` commands.

**Independent Test**: Invoke `resume-forge tailor` with a mocked `LLMProvider` returning a deterministic `TailoredResume`; verify prompt grounding instructions, `.docx` creation at `output/<jd_stem>_Resume.docx` and custom `--output`, `--save-json` sidecar creation, zero unrendered Jinja tags, and unchanged `validate`/`render` behavior.

### Tests for User Story 1

- [X] T006 [P] [US1] Write unit tests for `load_job_description` and `build_tailoring_prompt` (asserting `MasterProfile` facts, `meta.tailoring_rules`, JD text, verbatim `basics`, `snake_case` skill keys, bullet count/<=22-word targets, and relevance selection) in `tests/test_tailor.py`
- [X] T007 [P] [US1] Write `CliRunner` tests for `resume-forge tailor` with a mocked provider (monkeypatching `create_provider` from T014/T003) covering default `output/<jd_stem>_Resume.docx`, `--input`, `--template`, `--output`, `--save-json`, zero unrendered Jinja tags, and regression checks for `validate` and `render` in `tests/test_cli.py`

### Implementation for User Story 1

- [X] T008 [US1] Implement `build_tailoring_prompt` and single-pass `tailor_resume` orchestration in `src/resume_forge/tailor.py` grounding `MasterProfile.meta`, `MasterProfile.basics`, `MasterProfile.summary_pool`, `MasterProfile.skills_pool`, `MasterProfile.experience_pool`, `MasterProfile.projects_pool`, `MasterProfile.education`, and `MasterProfile.certifications` into `TailoredResume.basics`, `TailoredResume.summary`, `TailoredResume.skills`, `TailoredResume.experience`, `TailoredResume.projects`, `TailoredResume.education`, `TailoredResume.certifications`, `TailoredResume.target_role`, `TailoredResume.summary_angle`, and `TailoredResume.notes` (per `data-model.md`), deterministically overwriting `tailored.basics` with `MasterProfile.basics` verbatim after validation so contact fields can never drift
- [X] T009 [US1] Add the `tailor` CLI command (`jd_path`, `--input/-i`, `--provider/-p`, `--model/-m`, `--template/-t`, `--output/-o`, `--save-json`) to `src/resume_forge/cli.py` per `contracts/cli-tailor.md`, wiring `validate_profile_file`, `load_job_description`, `create_provider` (depends on T014 for live resolution or T003 stub), `tailor_resume`, `render_resume`, and post-render JSON export (`resolved_output.with_suffix(".json")`) while leaving `validate` and `render` unchanged

**Checkpoint**: User Story 1 is functional and independently testable using a mocked `LLMProvider`.

---

## Phase 4: User Story 2 - Switch Seamlessly Between Local and Cloud LLM Providers (Priority: P2)

**Goal**: Provide interchangeable `local` (Ollama / LM Studio OpenAI-compatible) and `gemini` (`google-genai`) providers plus `.env`-aware factory resolution (`--provider` / `RESUME_FORGE_PROVIDER`, `--model` override) with actionable diagnostics for missing config or unreachable endpoints.

**Independent Test**: Inject mocked SDK clients into `LocalOpenAIProvider` and `GeminiProvider` and test `create_provider` with `monkeypatch`/temporary `.env` files to verify provider selection, `override=False` precedence, `--model` override, default `gemini-2.5-flash`, optional `LOCAL_LLM_API_KEY`, and fail-fast diagnostics without secret leaks.

### Tests for User Story 2

- [X] T010 [P] [US2] Write unit tests for `LocalOpenAIProvider` (`json_schema` `response_format`, 400 `json_object` fallback, optional `api_key`, and connection/timeout translation to `LLMConnectionError`) in `tests/test_llm_providers.py`
- [X] T011 [US2] Write unit tests for `GeminiProvider` (`response_json_schema`, `gemini-2.5-flash` default, API error translation without leaking `GEMINI_API_KEY`) and `create_provider` (`.env` `override=False` precedence, `--provider`/`--model` overrides, missing env var diagnostics) in `tests/test_llm_providers.py` (extends T010)

### Implementation for User Story 2

- [X] T012 [P] [US2] Implement `LocalOpenAIProvider` in `src/resume_forge/llm/local_provider.py` per `contracts/llm-provider.md`, reading `ProviderConfig.LOCAL_LLM_BASE_URL`, `ProviderConfig.LOCAL_LLM_MODEL`, and optional `ProviderConfig.LOCAL_LLM_API_KEY` (per `data-model.md`)
- [X] T013 [P] [US2] Implement `GeminiProvider` in `src/resume_forge/llm/gemini_provider.py` per `contracts/llm-provider.md`, reading `ProviderConfig.GEMINI_API_KEY` and `ProviderConfig.GEMINI_MODEL` defaulting to `gemini-2.5-flash` (per `data-model.md`)
- [X] T014 [US2] Implement `create_provider` with `load_dotenv(dotenv_path=..., override=False)` resolving `ProviderConfig.RESUME_FORGE_PROVIDER`, `ProviderConfig.LOCAL_LLM_BASE_URL`, `ProviderConfig.LOCAL_LLM_MODEL`, `ProviderConfig.LOCAL_LLM_API_KEY`, `ProviderConfig.GEMINI_API_KEY`, and `ProviderConfig.GEMINI_MODEL` (per `data-model.md`) in `src/resume_forge/llm/factory.py` and re-export public symbols in `src/resume_forge/llm/__init__.py`

**Checkpoint**: Both `local` and `gemini` providers and factory resolution work independently and integrate with `cli.py`.

---

## Phase 5: User Story 3 - Enforce Strict Output Validation and Bounded Retries (Priority: P3)

**Goal**: Strictly validate LLM outputs against `TailoredResume` (`extra="forbid"`) and recover from transient schema failures via bounded 2-attempt retry with corrective feedback, while failing fast on connectivity/config errors and never writing partial `.docx` or `.json` files.

**Independent Test**: Script mocked `LLMProvider` implementations to return hallucinated extra keys or malformed JSON on attempt 1 and valid `TailoredResume` on attempt 2 (verifying recovery), repeated invalid payloads (verifying stop at 2 attempts and clean error), and `LLMConnectionError` (verifying immediate fail-fast with 1 attempt and zero files written).

### Tests for User Story 3

- [X] T015 [P] [US3] Add unit tests in `tests/test_tailor.py` covering strict `TailoredResume` (`extra="forbid"`) rejection of extra keys, 2-attempt retry recovery with corrective validation feedback in the prompt, retry exhaustion raising `TailoringError`, and zero retries on `LLMConnectionError`
- [X] T016 [P] [US3] Add CLI negative-path tests in `tests/test_cli.py` verifying non-zero exit code and zero `.docx`/`.json` file creation when retries exhaust, provider config is missing, endpoint is unreachable, or `jd_path` is invalid

### Implementation for User Story 3

- [X] T017 [US3] Enhance `tailor_resume` in `src/resume_forge/tailor.py` with bounded `max_attempts=2` retry on `(SchemaValidationError, ValidationError)`, appending formatted validation error feedback to the retry prompt, enforcing `TailoredResume.model_validate` across `TailoredResume.basics`, `TailoredResume.summary`, `TailoredResume.skills`, `TailoredResume.experience`, `TailoredResume.projects`, `TailoredResume.education`, `TailoredResume.certifications`, `TailoredResume.target_role`, `TailoredResume.summary_angle`, and `TailoredResume.notes` (per `data-model.md`), and propagating `LLMConfigError`/`LLMConnectionError` immediately

**Checkpoint**: All user stories (P1, P2, P3) are complete, strictly validated, and independently testable.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Final hygiene checks, lint/test gates, and quickstart validation across the complete workspace.

- [X] T018 [P] Verify `.gitignore` keeps `.env`, `data/master_profile.json`, `jds/*` (except `.gitkeep`/`*.example.*`), and `output/*` (except `.gitkeep`) untracked via `git status`
- [X] T019 Run `uv run ruff check .` and `uv run pytest` to confirm zero lint errors, zero live network calls, and 100% test pass rate per `specs/003-llm-tailoring-engine/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately (`T001`–`T003`).
- **Foundational (Phase 2)**: Depends on Setup (`T001`, `T003`) — `T004` and `T005` block all user stories.
- **User Story 1 (Phase 3 - P1)**: Depends on Phase 2 (`T004`, `T005`). Uses a mocked `LLMProvider` for independent verification; `T009`/`T007` depend on `create_provider` from `T014` (implement `T014` before running `T007`/`T009` integration, or rely on the `T003` stub during isolated US1 tests).
- **User Story 2 (Phase 4 - P2)**: Depends on Phase 2 (`T004`). Independent of Phase 3 internal prompt/retry logic; wires into `cli.py` via `create_provider`.
- **User Story 3 (Phase 5 - P3)**: Depends on Phase 3 (`T008`, `T009`).
- **Polish (Phase 6)**: Depends on Phases 3, 4, and 5 completion.

### User Story Dependencies

- **US1 (P1)**: Independent of US2 at the tailoring/CLI test boundary (mocked `LLMProvider` / patched `create_provider`).
- **US2 (P2)**: Independent of US1; implements `LocalOpenAIProvider`, `GeminiProvider`, and `create_provider`.
- **US3 (P3)**: Extends `tailor_resume` from US1 (`src/resume_forge/tailor.py`) with bounded retry and error-boundary hardening.

### Parallel Opportunities

- **Phase 1**: `T002` and `T003` can run in parallel with or immediately after `T001`.
- **Phase 2**: `T004` (`llm/base.py`) and `T005` (`tailor.py`) touch distinct files and can run in parallel.
- **Phase 3 (US1)**: `T006` (`tests/test_tailor.py`) and `T007` (`tests/test_cli.py`) can be written in parallel before `T008`/`T009`.
- **Phase 4 (US2)**: `T012` (`local_provider.py`) and `T013` (`gemini_provider.py`) can be implemented in parallel once `T004` is complete.
- **Phase 5 (US3)**: `T015` (`tests/test_tailor.py`) and `T016` (`tests/test_cli.py`) can be written in parallel before `T017`.

---

## Parallel Example: User Story 2

```text
# Implement both LLM backends concurrently (distinct files, shared base.py contract):
Task: T012 [P] [US2] Implement LocalOpenAIProvider in src/resume_forge/llm/local_provider.py
Task: T013 [P] [US2] Implement GeminiProvider in src/resume_forge/llm/gemini_provider.py
```

---

## Implementation Strategy

### MVP First (User Story 1 + Factory Stub / Phase 4)

1. Complete Phase 1 (Setup) + Phase 2 (Foundational).
2. Complete Phase 3 (US1) + Phase 4 (US2) so `resume-forge tailor` works both in offline mocked tests and against real `local` / `gemini` endpoints.
3. Complete Phase 5 (US3) to harden strict `extra="forbid"` retry recovery and fail-fast error paths.
4. Run Phase 6 (`uv run ruff check .` and `uv run pytest`) before completion.
