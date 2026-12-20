---

description: "Task list for Clickable Resume Links and Complete Standalone Workspace Initialization"
---

# Tasks: Clickable Resume Links and Complete Standalone Workspace Initialization

**Input**: Design documents from `/specs/013-fix-links-and-init/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/hyperlink-and-init-contracts.md](contracts/hyperlink-and-init-contracts.md), [quickstart.md](quickstart.md)

**Tests**: Included for every user story (explicitly requested in the specification and user prompt; all tests run 100% offline).

**Organization**: Tasks are grouped by user story (`US1`, `US2`, `US3`) so each story can be implemented, tested, and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`) — omitted in Setup, Foundational, and Polish phases
- Every task specifies exact repository file path(s)

## Path Conventions

Single-project Python package at repository root (`src/resume_forge/`, `tests/`, `packaging/`, `.github/workflows/`).

---

## Phase 1: Setup (Shared Asset Inspection)

**Purpose**: Ensure canonical starter asset copies and packaging inputs match before story work begins.

- [X] T001 Verify `templates/ats_classic.docx`, `templates/ats_modern.docx`, `.env.example`, and `packaging/resume-forge.spec` are present and up to date (per `Bundled Package Assets` in `data-model.md`)

---

## Phase 2: Foundational (Shared Starter Lookup Capability)

**Purpose**: Add bundled-only asset lookup support required by both User Story 2 and User Story 3 so `init --force` restores bundled defaults instead of reading modified CWD files onto themselves.

**⚠️ CRITICAL**: Must complete before User Story 2 and User Story 3 `init` updates begin. User Story 1 has no dependency on Phase 2 and can proceed in parallel.

- [X] T002 Update `read_starter_bytes()` in `src/resume_forge/resources.py` to accept keyword-only `prefer_local: bool = True`, skipping `cwd / local_src` lookup when `prefer_local=False` and returning origin `"bundled"` from PyInstaller `_MEIPASS`, `importlib.resources` (`resume_forge.starter`), or `_REPO_ROOT` (per `contracts/hyperlink-and-init-contracts.md` section 2)
- [X] T003 [P] Add unit tests in `tests/test_resources.py` verifying `read_starter_bytes(..., prefer_local=False)` ignores modified CWD files and returns bundled bytes in both frozen (`_MEIPASS`) and non-frozen modes

**Checkpoint**: Shared bundled-only starter lookup ready; US2 and US3 can proceed cleanly.

---

## Phase 3: User Story 1 - Clickable Web Links in Rendered Resumes (Priority: P1) 🎯 MVP

**Goal**: Convert every plain-text `http://` and `https://` URL in rendered `.docx` body paragraphs, table cells (including nested tables), and attached headers/footers into a clickable OOXML `<w:hyperlink>` element with external OPC relationship, while keeping emails plain text, preserving exact `<w:rPr>` formatting unchanged, avoiding double-wrapping existing hyperlinks, handling split runs, and trimming trailing sentence punctuation (preserving balanced parentheses).

**Independent Test**: Render a `.docx` containing plain-text `http://`/`https://` URLs, emails, `mailto:`/`ftp:`/`javascript:`/bare domains, split runs, trailing punctuation, balanced parentheses, styled runs, nested tables, merged cells, headers/footers, and pre-existing hyperlinks; inspect XML parts and `.rels` files to confirm every HTTP(S) URL is a valid external hyperlink with exact run styling unchanged and zero email/non-web links.

### Tests for User Story 1

> **NOTE: Write these tests FIRST and verify they FAIL before implementing T005–T006.**

- [X] T004 [P] [US1] Add offline unit tests in `tests/test_renderer.py` covering `add_hyperlinks_to_docx_bytes()` and `render_resume()` for: body paragraphs, table cells, nested tables, merged cells, headers and footers (without creating phantom parts), split-run URLs, duplicate identical URLs, exact `<w:rPr>` preservation (font, size, color, bold, italic, underline untouched), existing `<w:hyperlink>` non-duplication, trailing punctuation stripping with balanced parentheses kept, and exclusion of emails, `mailto:`, `ftp:`, `javascript:`, and bare domains

### Implementation for User Story 1

- [X] T005 [US1] Implement `add_hyperlinks_to_docx_bytes(doc_bytes: bytes) -> bytes` and its internal helpers (URL regex + trailing-punctuation trimmer, contiguous plain-text run-group splitter with `copy.deepcopy(<w:rPr>)` and `xml:space="preserve"`, existing `<w:hyperlink>` skipper, `doc.part` + nested table + merged-cell `id(p_elm)` deduplication, and attached `HeaderPart`/`FooterPart` traversal via `doc.part.related_parts`) in `src/resume_forge/renderer.py` (per `Rendered DOCX Hyperlink Pass` in `data-model.md` and `contracts/hyperlink-and-init-contracts.md` section 1)
- [X] T006 [US1] Call `add_hyperlinks_to_docx_bytes()` inside `render_resume()` in `src/resume_forge/renderer.py` after `find_unrendered_markers()` passes and before writing `output_path`
- [X] T007 [US1] Run `uv run pytest tests/test_renderer.py` and confirm all User Story 1 tests pass

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable.

---

## Phase 4: User Story 2 - Bundled Default Templates Provisioned During Initialization (Priority: P2)

**Goal**: Bundle `ats_classic.docx` and `ats_modern.docx` as package resources alongside PyInstaller data files, and update `resume-forge init` to copy both templates into `templates/` when missing, skip user-modified templates without `--force`, and restore bundled defaults when `--force` is passed.

**Independent Test**: Run `init` from an empty temporary directory with no local repo files (in frozen `_MEIPASS` simulation and `importlib.resources` wheel simulation); confirm both `templates/ats_classic.docx` and `templates/ats_modern.docx` are created as valid `.docx` files, preserved across `init` without `--force`, and restored to bundled defaults under `init --force`.

### Tests for User Story 2

> **NOTE: Write/update these tests FIRST and verify they FAIL before implementing T010–T011.**

- [X] T008 [P] [US2] Extend `test_starter_fallback_files_match_repo_root_examples` and offline `init` tests in `tests/test_cli.py` to assert byte parity for `src/resume_forge/starter/ats_classic.docx` and `src/resume_forge/starter/ats_modern.docx` plus creation, skip-without-`--force`, and bundled-restore-with-`--force` behavior (including simulated wheel `importlib.resources` lookup when `_REPO_ROOT` has no files)
- [X] T009 [P] [US2] Extend frozen `init` test and add a `packaging/resume-forge.spec` asset-inclusion assertion in `tests/test_resources.py` verifying both `templates/ats_classic.docx` and `templates/ats_modern.docx` are bundled and provisioned in frozen mode without overwriting existing edits unless `force=True`

### Implementation for User Story 2

- [X] T010 [US2] Copy `templates/ats_classic.docx` and `templates/ats_modern.docx` into `src/resume_forge/starter/ats_classic.docx` and `src/resume_forge/starter/ats_modern.docx` (per `Bundled Package Assets` in `data-model.md`)
- [X] T011 [US2] Add `(Path("templates/ats_classic.docx"), Path("templates/ats_classic.docx"), "ats_classic.docx")` and `(Path("templates/ats_modern.docx"), Path("templates/ats_modern.docx"), "ats_modern.docx")` to `_STARTER_TARGETS` in `src/resume_forge/cli.py`, update `initialize_workspace()` to pass `prefer_local=False` when `dest == local_src`, and update the `--force` option help text on `init` (per `Starter Asset Mapping` in `data-model.md` and `contracts/hyperlink-and-init-contracts.md` section 3)
- [X] T012 [US2] Run `uv run pytest tests/test_resources.py tests/test_cli.py -k "starter or init"` and confirm User Story 2 tests pass

**Checkpoint**: User Story 2 is complete and independently verifiable.

---

## Phase 5: User Story 3 - Bundled `.env.example` Provisioned During Initialization (Priority: P3)

**Goal**: Copy bundled `.env.example` into the workspace root alongside `.env` during `resume-forge init` when missing (skipping existing edits without `--force` and restoring bundled defaults with `--force`), and ensure portable release build spec and CI smoke tests explicitly verify both default templates and `.env.example`.

**Independent Test**: Run `init` from an empty temporary directory in normal, frozen `_MEIPASS`, and simulated wheel modes; confirm `.env.example` is created alongside `.env`, skipped when already present without `--force`, and restored to bundled defaults under `--force`. Verify `packaging/resume-forge.spec` and `.github/workflows/release.yml` include and smoke-check both templates and `.env.example`.

### Tests for User Story 3

> **NOTE: Write/update these tests FIRST and verify they FAIL before implementing T015–T016.**

- [X] T013 [P] [US3] Extend offline `init` tests in `tests/test_cli.py` and `tests/test_resources.py` to assert `.env.example` is created alongside `.env`, skipped when existing without `--force`, restored to bundled defaults with `--force` (while preserving existing local-first `.env` seeding behavior), and included in `packaging/resume-forge.spec`
- [X] T014 [P] [US3] Update `tests/test_release_workflow.py` to assert both Unix and Windows smoke-test steps in `.github/workflows/release.yml` verify `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `.env.example` exist and are non-empty after `init` (per `contracts/hyperlink-and-init-contracts.md` section 4)

### Implementation for User Story 3

- [X] T015 [US3] Add `(Path(".env.example"), Path(".env.example"), ".env.example")` to `_STARTER_TARGETS` in `src/resume_forge/cli.py` **after** the `.env` target so existing `.env` local-first seeding is preserved while `.env.example` uses `prefer_local=False` on create/force-restore (per `Starter Asset Mapping` in `data-model.md`)
- [X] T016 [US3] Update both the Unix and Windows offline smoke-test steps in `.github/workflows/release.yml` to assert `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `.env.example` exist and are non-empty right after running `init`
- [X] T017 [US3] Run `uv run pytest tests/test_release_workflow.py tests/test_resources.py tests/test_cli.py -k "release or starter or init"` and confirm User Story 3 tests pass

**Checkpoint**: All three user stories are complete and independently verifiable.

---

## Phase 6: Polish & Cross-Cutting Verification

**Purpose**: Confirm lint cleanliness, full offline test suite pass, quickstart smoke validation, and strict Git hygiene.

- [X] T018 Run `uv run ruff check .` and fix any lint or formatting issues across changed files
- [X] T019 Run `uv run pytest` and confirm 100% pass with zero failures
- [X] T020 Execute the manual offline smoke check in `specs/013-fix-links-and-init/quickstart.md` section 2 (empty temp dir `init`, overwrite protection & `--force` restore, render starter profile and inspect `<w:hyperlink>` + `.rels` + zero `mailto:`), then confirm `git status` shows no personal data (`.env`, `data/master_profile.json`, `jds/*`, `output/*`) tracked

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1. Blocks US2 and US3 (`init` tasks). Does **not** block US1.
- **Phase 3 (US1 — Clickable URLs, P1 MVP)**: Can start immediately after Phase 1 (completely independent of Phase 2, US2, and US3).
- **Phase 4 (US2 — Bundled Templates, P2)**: Depends on Phase 2 (`prefer_local` in `resources.py`).
- **Phase 5 (US3 — Bundled `.env.example` & Release Smoke Checks, P3)**: Depends on Phase 2; shares `src/resume_forge/cli.py`, `tests/test_cli.py`, and `tests/test_resources.py` with US2, so sequence US3's edits cleanly after US2 (or batch T011 + T015 carefully if desired).
- **Phase 6 (Polish & Verification)**: Depends on Phases 3, 4, and 5 completing.

### Parallel Opportunities

- **Cross-story**: US1 (`src/resume_forge/renderer.py`, `tests/test_renderer.py`) can execute completely in parallel with Phase 2 + US2 + US3!
- **Within Phase 2**: T002 and T003 touch different files (`resources.py` vs `test_resources.py`) — write test T003 alongside/before T002.
- **Within Phase 4**: T008 (`tests/test_cli.py`), T009 (`tests/test_resources.py`), and T010 (`src/resume_forge/starter/*.docx`) touch different files and can run in parallel.
- **Within Phase 5**: T014 (`tests/test_release_workflow.py`) and T016 (`.github/workflows/release.yml`) are independent of `cli.py` edits and can run in parallel with T013/T015.

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (T001) and Phase 3 (T004–T007).
2. Validate clickable URLs independently via `uv run pytest tests/test_renderer.py`.

### Incremental Full Delivery

1. Phase 1 → Phase 2 (`prefer_local=False` helper)
2. Phase 3 (US1: clickable `.docx` links) — independently verifiable
3. Phase 4 (US2: bundled classic/modern templates copied on `init`) — independently verifiable
4. Phase 5 (US3: `.env.example` copied on `init` + release workflow smoke assertions) — independently verifiable
5. Phase 6 (`uv run ruff check .`, `uv run pytest`, quickstart smoke check, git hygiene check)

---

## Notes

- All 20 tasks run 100% offline with zero network calls, zero LLM calls, and zero new dependencies.
- Keep `src/resume_forge/starter/ats_classic.docx` and `ats_modern.docx` byte-identical to `templates/ats_classic.docx` and `templates/ats_modern.docx` (enforced by T008 parity test).
- Never track or bundle `.env`, `data/master_profile.json`, `jds/*`, or `output/*` (Constitution Principle II).

---

## Phase 7: Convergence

- [X] T021 Reject starter destination paths occupied by a directory (`if dest.is_dir(): raise InitError(...)`) before the skip-existing check in `initialize_workspace()` in `src/resume_forge/cli.py`, and add an offline unit test in `tests/test_cli.py` verifying `init` exits with code 1 and a clear error when a template destination is a directory per spec.md:L102 / data-model.md State Transition 4 (partial)
