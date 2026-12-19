---
description: "Task list for rewriting README.md and updating its contract test"
---

# Tasks: Rewrite README for Clarity and Conciseness

**Input**: Design documents from `/specs/011-rewrite-readme/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [readme-contract.md](./contracts/readme-contract.md), [quickstart.md](./quickstart.md)

**Tests**: Required for User Story 4 (`FR-009` / Option A clarification) — updating the existing contract test in `tests/test_templates.py` and running `uv run ruff check .` + `uv run pytest`.

**Organization**: Tasks are grouped by user story in priority order (`US1` → `US2` → `US3` → `US4`), scoped strictly to `README.md` and `tests/test_templates.py`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`US1`, `US2`, `US3`, `US4`)
- Every task includes exact file paths

## Phase 1: Setup (Shared Context)

**Purpose**: Confirm exact current contract before editing

- [X] T001 Inspect `README.md` and `tests/test_templates.py` (lines 380–429) to confirm existing README structure and assertions

---

## Phase 2: User Story 1 - First-Time Visitor Understands and Installs Quickly (Priority: P1) 🎯 MVP

**Goal**: Deliver the clean ASCII banner, concise 1–2 sentence description, and compact collapsible `<details>` install blocks for all 5 platforms.

**Independent Test**: Verify `README.md` opens with a monospace ASCII banner (width ≤ 80 chars), a 1–2 sentence local-first/offline `.docx` description, and 5 `<details>` blocks (`uv`, Linux, macOS with Intel Mac `uv` note, Windows, Android Termux) each having a blank line after `</summary>`.

- [X] T002 [US1] Write the Header section (clean ASCII art banner for `resume-forge`, 1–2 sentence description covering local-first, offline-capable CLI, ATS-safe `.docx`, `master_profile.json`, and deterministic Jinja2/`docxtpl` rendering) in `README.md` per `data-model.md` and `contracts/readme-contract.md`
- [X] T003 [US1] Write the Install section with 5 compact collapsible `<details>` blocks (`uv` recommended one-liner, Linux `resume-forge-linux`, macOS `resume-forge-macos` + Intel Mac `uv` note, Windows `resume-forge-windows.exe`, and Android Termux `pkg install` build deps + `pip install git+...`) in `README.md` (depends on T002)

**Checkpoint**: `README.md` Header and Install sections are scannable and complete.

---

## Phase 3: User Story 2 - User Runs the Core Workflow Without Confusion (Priority: P1)

**Goal**: Document the concise step-by-step Quickstart & Commands covering all 7 CLI commands with zero mentions of `--pdf` or `--style`.

**Independent Test**: Confirm `init`, `validate`, `import-template`, `render`, `tailor`, `batch`, and `verify` appear in order with accurate descriptions and flags, and `grep -inE -- "--pdf|--style" README.md` returns 0 matches.

- [X] T004 [US2] Write the concise step-by-step Quickstart & Commands section covering `init`, `validate`, `import-template` (offline default + optional `--provider local|gemini`), `render` (`--input`, `--template`, `--output`), `tailor` (local Ollama/LM Studio or Gemini), `batch` (SHA-256 caching), and `verify` (broken/leftover Jinja tags) in `README.md`, omitting `--pdf` and `--style` completely (depends on T003)

**Checkpoint**: Core workflow is documented concisely without confusing `--pdf`/`--style` flags.

---

## Phase 4: User Story 3 - User Understands Template Rules, PDF Export, and How to Contribute (Priority: P2)

**Goal**: Add brief Important Notes bullets (Content vs. Layout, Getting a PDF, Custom templates, one-line local privacy) and a brief Contributing section (with one-line `ruff`/`pytest` verification).

**Independent Test**: Confirm all 4 Important Notes bullets and the brief Contributing section are present, and total `README.md` length is under 140 lines.

- [X] T005 [US3] Write the Important Notes section (Content vs. Layout, Getting a PDF with Word/Google Docs/LibreOffice/`soffice --headless --convert-to pdf`, Custom templates `.get()` & `{%p ... %}`, and one-line local privacy note for gitignored `data/master_profile.json`, `jds/`, `output/`, `.env`) and the brief Contributing section (inviting contributions, issues, and forks + one-line `uv run ruff check .` / `uv run pytest` check) in `README.md` (depends on T004)

**Checkpoint**: All 5 required sections of `README.md` are complete and concise.

---

## Phase 5: User Story 4 - Automated Quality Checks Stay Green After README Rewrite (Priority: P2)

**Goal**: Reconcile `tests/test_templates.py` with the new README contract and verify lint, tests, and quickstart checks pass.

**Independent Test**: Run `grep`, `wc -l`, `grep -c`, `uv run ruff check .`, and `uv run pytest` and verify all pass.

- [X] T006 [P] [US4] Update `test_readme_documents_principles_cli_privacy_and_tests` in `tests/test_templates.py` to assert the new concise README contract (banner/description, 5 collapsible `<details>` install blocks, 7 commands, Important Notes bullets, privacy note, Contributing, `ruff`/`pytest`) and explicitly assert `"--pdf" not in content.lower()` and `"--style" not in content.lower()` per `contracts/readme-contract.md`

---

## Phase 6: Polish & Verification

**Purpose**: Run final validation commands from `quickstart.md`

- [X] T007 Validate `README.md` against `specs/011-rewrite-readme/quickstart.md` (`grep -inE -- "--pdf|--style" README.md` returns 0 matches, `wc -l README.md` < 140, `grep -c "<details>" README.md` == 5)
- [X] T008 Run `uv run ruff check .` and `uv run pytest` from repository root and confirm both exit with code 0

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Already completed during planning (`T001`).
- **Phase 2–4 (US1 → US2 → US3)**: Sequential edits to the same file (`README.md`) — can be written in a single clean rewrite pass covering T002–T005.
- **Phase 5 (US4 / `T006`)**: Independent file (`tests/test_templates.py`) — can run in parallel `[P]` with `README.md` edits (`T002`–`T005`).
- **Phase 6 (Polish / `T007`–`T008`)**: Depends on both `README.md` (`T005`) and `tests/test_templates.py` (`T006`) being updated.

### Parallel Opportunities

- `T002–T005` (`README.md`) and `T006` (`tests/test_templates.py`) touch distinct files and can be executed in parallel.

---

## Implementation Strategy

1. Rewrite `README.md` cleanly in one pass satisfying `T002`–`T005`.
2. In parallel, update `tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests` (`T006`).
3. Run `quickstart.md` checks (`T007`) plus `uv run ruff check .` and `uv run pytest` (`T008`).
