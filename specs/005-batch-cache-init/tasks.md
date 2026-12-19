---

description: "Task list for Phase 5: Batch Processing, Idempotent Caching & Workspace Initialization"
---

# Tasks: Batch Processing, Idempotent Caching & Workspace Initialization

**Input**: Design documents from `specs/005-batch-cache-init/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-contract.md](./contracts/cli-contract.md), [quickstart.md](./quickstart.md)

**Tests**: Included and required by the user request (100% offline with mocked `LLMProvider`, zero live network calls).

**Organization**: Tasks are grouped by user story in priority order (`US1` → `US2` → `US3` → `US4`) so each story can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`) — omitted for Setup, Foundational, and Polish phases
- Exact file paths included in every task

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Bundle canonical starter template copies inside the package so `resume-forge init` works both inside a cloned repository and in isolated empty directories.

- [X] T001 [P] Create `src/resume_forge/starter/__init__.py` (empty package marker) and copy `data/master_profile.example.json` to `src/resume_forge/starter/master_profile.example.json`
- [X] T002 [P] Copy `.env.example` to `src/resume_forge/starter/.env.example`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Expose normalized provider identifiers on real LLM provider classes and extract the shared single-JD pipeline helper reused by both `tailor` and `batch`.

**⚠️ CRITICAL**: Complete Phase 2 before implementing user stories that call providers or run the tailoring pipeline.

- [X] T003 [P] Add class/instance attribute `provider_name: str = "local"` on `LocalOpenAIProvider` in `src/resume_forge/llm/local_provider.py`
- [X] T004 [P] Add class/instance attribute `provider_name: str = "gemini"` on `GeminiProvider` in `src/resume_forge/llm/gemini_provider.py`
- [X] T005 Define `TailorPipelineResult` dataclass (`data-model.md`: `TailorPipelineResult.tailored`, `TailorPipelineResult.rendered_path`, `TailorPipelineResult.json_path`, `TailorPipelineResult.pdf_path`, `TailorPipelineResult.pdf_page_count`, `TailorPipelineResult.report_path`, `TailorPipelineResult.verification`, `TailorPipelineResult.model_name`) and extract non-printing `_execute_tailor_pipeline(...)` helper in `src/resume_forge/cli.py`, updating `tailor` to call it with zero behavioral change

**Checkpoint**: Provider identity attributes and shared pipeline helper are ready; user story work can begin.

---

## Phase 3: User Story 1 - Initialize a Fresh Workspace Safely (Priority: P1) 🎯 MVP

**Goal**: Provide `resume-forge init [--force]` to scaffold workspace directories and safely copy starter configuration files (CWD first, bundled fallback) with a clear 4-step next-steps checklist.

**Independent Test**: Run `resume-forge init` in an empty temporary directory (verifies dirs, files from bundled fallback, and checklist), in a directory with local `.example` files, in a directory with existing `data/master_profile.json` and `.env` (verifies zero bytes overwritten), and with `--force` (verifies starter files overwritten while unrelated user files remain intact).

### Tests for User Story 1

- [X] T006 [US1] Add offline CLI unit tests for `resume-forge init` in `tests/test_cli.py` covering: fresh empty directory using bundled starter fallback, cloned-repo directory using local `.example` files, safe skip preserving existing `data/master_profile.json` and `.env` bytes without `--force`, partial existing state (only one file present), `--force` overwrite leaving unrelated files in `jds/`/`output/`/`templates/` untouched, missing-both-sources error exit `1`, next-steps checklist output, and byte-for-byte parity between repo-root `.example` files and `src/resume_forge/starter/`

### Implementation for User Story 1

- [X] T007 [US1] Implement `InitResult` dataclass (`data-model.md`: `InitResult.created_dirs`, `InitResult.existing_dirs`, `InitResult.created_files`, `InitResult.overwritten_files`, `InitResult.skipped_files`, `InitResult.sources_used`), CWD-first + `importlib.resources.files("resume_forge.starter")` fallback resolver, `initialize_workspace(force=...)` helper (using `read_bytes()`/`write_bytes()`), and the `init` Typer command (`--force`, Rich status summary, 4-step next-steps checklist) in `src/resume_forge/cli.py` per `contracts/cli-contract.md` (depends on T001, T002, T006)

**Checkpoint**: `resume-forge init` works end-to-end and passes all US1 tests independently.

---

## Phase 4: User Story 2 - Process Multiple Job Descriptions in One Batch (Priority: P2)

**Goal**: Provide `resume-forge batch [jd_dir]` to discover `.txt`/`.md` JDs deterministically, execute the shared pipeline with a Rich progress bar, isolate per-JD failures, handle duplicate-stem collisions, suppress per-JD tables during execution, print the compact `Batch Summary` table, and exit `0` iff zero JDs failed.

**Independent Test**: Run `resume-forge batch` offline with mocked `LLMProvider` over multiple `.txt`/`.md` JDs plus ignored files (`.gitkeep`, subdirs), verifying sorted order, progress bar, compact summary table, per-JD failure isolation (keeping post-render verification failure artifacts on disk), non-strict >1-page warning (`DONE`), strict >1-page failure (`FAILED`), duplicate-stem collision error, and exit codes.

### Tests for User Story 2

- [X] T008 [US2] Add offline CLI integration tests for `resume-forge batch` (mocked `LLMProvider`, zero network) in `tests/test_cli.py` covering: missing/non-dir/empty `jd_dir` error exit `1`, preflight failure on invalid profile / missing template / invalid provider config, deterministic sorted case-insensitive `.txt`/`.md` discovery ignoring unrelated files, `--output-dir` creation, `--pdf`/`--save-json`/`--report/--no-report`/`--strict`, non-strict PDF > 1 page (`DONE` with `WARN` page count, exit `0`), strict PDF > 1 page (`FAILED`, exit `1`), single-JD failure isolation without aborting remaining JDs, retaining artifacts (including `_report.md`) on post-render verification failure, duplicate-stem collision (`role.txt` proceeds, `role.md` fails), suppressed per-JD verification tables during batch execution, and compact `Batch Summary` table verification

### Implementation for User Story 2

- [X] T009 [US2] Implement `BatchStatus`, `BatchItemResult` dataclass (`data-model.md`: `BatchItemResult.jd_filename`, `BatchItemResult.status`, `BatchItemResult.output_path`, `BatchItemResult.keyword_coverage_pct`, `BatchItemResult.pdf_page_count`, `BatchItemResult.pdf_warning`, `BatchItemResult.error`), `discover_jd_files(jd_dir)`, normalized output-path collision tracking (`os.path.normcase(str(path.resolve()))`), Rich `Progress` bar loop, `_print_batch_summary(...)` (`Batch Summary` table with columns `JD`, `Status`, `Output`, `Keywords`, `Pages`, `Error`), and the `batch` Typer command (`jd_dir` default `jds/`, `--input/-i`, `--provider/-p`, `--model/-m`, `--template/-t`, `--output-dir/-o`, `--pdf`, `--save-json`, `--report/--no-report`, `--strict`, `--force`) in `src/resume_forge/cli.py` per `contracts/cli-contract.md` (depends on T003, T004, T005, T008)

**Checkpoint**: `resume-forge batch` processes multi-JD directories end-to-end with fault isolation and passes all US2 tests.

---

## Phase 5: User Story 3 - Skip Unchanged Job Descriptions via Idempotent Caching (Priority: P3)

**Goal**: Add `src/resume_forge/cache.py` for deterministic SHA-256 content-addressed caching stored atomically in `<output_dir>/.cache.json`, integrate it into `batch`, skip unchanged JDs in under 1 second with zero LLM calls, enforce `--strict` on cached multi-page PDFs, and gracefully recover from corrupt manifests.

**Independent Test**: Run `test_cache.py` for all key-sensitivity, missing-output, corrupt-manifest, and atomic-write behaviors; then run `batch` twice in `test_cli.py` verifying zero provider calls and `<1s` runtime on the second run, selective invalidation per input/flag change, missing output regeneration, `--force` bypass, failed-JD exclusion, corrupt `.cache.json` warning/recovery, and cached `--strict` multi-page failure.

### Tests & Cache Module for User Story 3

- [X] T010 [P] [US3] Create offline unit tests in `tests/test_cache.py` covering: deterministic SHA-256 `compute_cache_key` sensitivity to profile bytes, JD bytes, template bytes, normalized provider name, resolved model name, `pdf`, `save_json`, and `report` flags; exclusion of `--strict`/`--force` from key; `expected_outputs_for` including multi-dot JD stems; `load_cache_manifest` for missing, empty, malformed JSON, wrong `version`, and invalid entry types; atomic `save_cache_manifest`; and `lookup_cache_hit` returning miss when key differs or any expected output file is missing
- [X] T011 [P] [US3] Add offline `batch` caching integration tests in `tests/test_cli.py` (after T008/T009 complete) covering: repeat run skips unchanged JDs with zero `generate_structured` calls in under 1 second, mutating profile/JD/template/provider/model/flags regenerates only affected JD(s), deleting an expected output file regenerates, `--force` bypasses cache, failed JD writes no cache entry, corrupt `.cache.json` warns and recovers cleanly, and cached multi-page PDF under `--strict` reports `FAILED` without calling the LLM
- [X] T012 [P] [US3] Create `src/resume_forge/cache.py` implementing `CACHE_SCHEMA_VERSION = 1`, `CacheFlags` (`data-model.md`: `CacheFlags.pdf`, `CacheFlags.save_json`, `CacheFlags.report`), `CacheEntry` (`data-model.md`: `CacheEntry.jd_filename`, `CacheEntry.cache_key`, `CacheEntry.output_path`, `CacheEntry.expected_outputs`, `CacheEntry.keyword_coverage_pct`, `CacheEntry.pdf_page_count`), `CacheManifest` (`data-model.md`: `CacheManifest.version`, `CacheManifest.entries`), chunked `sha256_file`, canonical-JSON `compute_cache_key`, `expected_outputs_for`, `load_cache_manifest` (returning manifest + optional warning), atomic `save_cache_manifest` (temp sibling + `os.replace`), and `lookup_cache_hit`

### Integration for User Story 3

- [X] T013 [US3] Integrate `src/resume_forge/cache.py` into `batch` in `src/resume_forge/cli.py`: resolve normalized provider identity (`getattr(llm_provider, "provider_name", None)` with CLI/env/class fallback), load `<output_dir>/.cache.json` (printing a Rich warning if corrupt), check cache hits before invoking `_execute_tailor_pipeline(...)`, enforce `--strict` on cached `pdf_page_count > 1`, populate `SKIPPED` summary rows from `CacheEntry`, and atomically save `CacheEntry` only for passing (`DONE`) JDs (depends on T009, T010, T011, T012)

**Checkpoint**: `batch` performs deterministic SHA-256 idempotent caching across repeated runs and passes all US1–US3 tests.

---

## Phase 6: User Story 4 & Polish (Regression Checks & Final Verification)

**Purpose**: Verify full backward compatibility with Phases 1–4 commands, lint/format/test gates, git hygiene, and quickstart validation scenarios.

- [X] T014 [US4] Verify `validate`, `render`, `tailor`, and `verify` remain intact (`uv run resume-forge --help` lists `init`, `batch`, `validate`, `render`, `tailor`, and `verify`) and all pre-existing Phase 1–4 unit/CLI tests pass with zero regressions
- [X] T015 Run final verification gates: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`, `git check-ignore output/.cache.json`, and the fresh-directory `init` smoke check from `specs/005-batch-cache-init/quickstart.md`; confirm no new templates, README overhaul, or GitHub Actions CI files were added

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — `T001` and `T002` run in parallel.
- **Phase 2 (Foundational)**: `T003`, `T004`, and `T005` run in parallel (independent files). BLOCKS user stories that invoke providers or `_execute_tailor_pipeline`.
- **Phase 3 (US1 - `init`)**: Depends on Phase 1 (`T001`, `T002`) and benefits from completing after `T005` since both edit `src/resume_forge/cli.py`.
- **Phase 4 (US2 - `batch`)**: Depends on Phase 2 (`T003`, `T004`, `T005`); edits `src/resume_forge/cli.py` and `tests/test_cli.py` sequentially after Phase 3.
- **Phase 5 (US3 - caching)**: `T010` (`tests/test_cache.py`) and `T012` (`src/resume_forge/cache.py`) have NO dependency on Phases 3–4 and can run in parallel with them; `T011` (`tests/test_cli.py`) and `T013` (`src/resume_forge/cli.py`) depend on Phase 4 (`T009`).
- **Phase 6 (US4 & Polish)**: Depends on all prior phases completing.

### User Story Dependencies

- **US1 (`init`, P1)**: Standalone MVP after Phase 1.
- **US2 (`batch`, P2)**: Standalone after Phase 2.
- **US3 (caching, P3)**: `cache.py` and `test_cache.py` are standalone; CLI wiring integrates into US2's `batch` command.
- **US4 (backward compatibility, P4)**: Verified across the full suite in Phase 6.

### Parallel Opportunities

- Phase 1: `T001` ‖ `T002`
- Phase 2: `T003` ‖ `T004` ‖ `T005`
- Cross-story: `T010` (`tests/test_cache.py`) and `T012` (`src/resume_forge/cache.py`) can run in parallel with US1 (`T006`–`T007`) and US2 (`T008`–`T009`) because they touch completely separate files.

---

## Implementation Strategy

### MVP First (US1 Only)

1. Complete Phase 1 (`T001`–`T002`)
2. Complete Phase 3 (`T006`–`T007`)
3. Validate `resume-forge init` independently in an empty directory and existing repo

### Full Incremental Delivery

1. Phase 1 (`T001`–`T002`) + Phase 2 (`T003`–`T005`) in parallel batches
2. Phase 3 (`T006`–`T007`) — US1 `init`
3. Phase 4 (`T008`–`T009`) — US2 `batch`
4. Phase 5 (`T010`–`T013`) — US3 SHA-256 caching + `batch` integration
5. Phase 6 (`T014`–`T015`) — US4 regression check, `ruff`, `pytest`, gitignore check, quickstart smoke check

---

## Notes

- Zero new runtime dependencies added to `pyproject.toml`.
- Keep all tests 100% offline using `tmp_path`, `monkeypatch`, Typer `CliRunner`, and fake `LLMProvider` subclasses.
- Every constrained field from `data-model.md` (`CacheFlags.*`, `CacheEntry.*`, `CacheManifest.*`, `BatchItemResult.*`, `InitResult.*`, `TailorPipelineResult.*`) is explicitly cited in its implementing task (`T005`, `T007`, `T009`, `T012`).
- Deferred out-of-scope items remain excluded: no new templates, no README overhaul, no GitHub Actions CI.

---

## Phase 7: Convergence

- [X] T016 [US3] Extend `test_cli_batch_cache_skip_speed_invalidation_force_and_corrupt_recovery` in `tests/test_cli.py` to also assert end-to-end `batch` regeneration when profile bytes, template bytes, provider name, `--pdf`, or `--save-json` change per T011 / SC-005 (partial)
