# Tasks: Add PDF Export and Style Selection to Render Command

**Input**: Design documents from `/specs/010-render-pdf-style/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-render.md](./contracts/cli-render.md)

**Tests**: Included as requested in FR-007 (offline CLI test in `tests/test_cli.py`).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., `US1`, `US2`, `US3`)
- Exact file paths are included in every task description.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm existing codebase boundaries before editing. No new dependencies or modules are required.

- [X] T001 Confirm existing `render`, `tailor`, and `batch` signatures in `src/resume_forge/cli.py` and verify `normalize_pdf_style` / `render_resume_pdf` imports are already present.

---

## Phase 2: User Story 1 - Export PDF Alongside DOCX During Direct Render (Priority: P1) 🎯 MVP

**Goal**: Allow `render` to export a sibling `.pdf` alongside `.docx` when `--pdf` is passed, while preserving `.docx`-only default behavior and printing ASCII-safe confirmation output with the PDF path and page count.

**Independent Test**: Run `resume-forge render --input data/master_profile.example.json --output <tmp>/out.docx --pdf` and confirm both `out.docx` and `out.pdf` exist, exit code is `0`, and output contains ASCII `->`, the PDF path, and page count (no `→`).

- [X] T002 [US1] Add `--pdf` boolean flag (default `False`) to the `render` command in `src/resume_forge/cli.py`, call `render_resume_pdf(resume, output_path.with_suffix(".pdf"), style=resolved_style)` when enabled (reusing `PDFExportResult.output_path` and `PDFExportResult.page_count` per `data-model.md`), catch `PDFExportError` with exit code `1`, and append the PDF path and page count using ASCII-safe text (no `→`).

**Checkpoint**: `render --pdf` generates both `.docx` and `.pdf` with ASCII-safe confirmation output; omitting `--pdf` still writes only `.docx`.

---

## Phase 3: User Story 2 - Choose Classic or Modern PDF Visual Style (Priority: P2)

**Goal**: Allow `render` to accept `--style` (`classic` or `modern`, default `classic`), pass it to `render_resume_pdf`, and fail cleanly with exit code `1` on invalid values (matching `tailor` and `batch`).

**Independent Test**: Run `render --pdf --style modern` (succeeds with modern PDF), `render --pdf` (defaults to `classic`), and `render --style invalid` (exits `1` with error message listing allowed values).

- [X] T003 [US2] Add `--style` option (default `"classic"`) to the `render` command in `src/resume_forge/cli.py`, validate it up front with `normalize_pdf_style(style)` (per `data-model.md` `PDFStyle` and `PDFExportError`), print `[bold red]Render failed:[/bold red] {exc}` and exit with code `1` on invalid input, and pass `resolved_style` into `render_resume_pdf(...)`.

**Checkpoint**: `--style classic|modern` works consistently across `render`, `tailor`, and `batch`; invalid `--style` exits `1` before writing `.docx`.

---

## Phase 4: User Story 3 - Document New Options and Verify Offline (Priority: P3)

**Goal**: Document `--pdf` and `--style classic|modern` on `render` in `README.md` and add an offline test verifying both `.docx` and `.pdf` creation.

**Independent Test**: Verify `README.md` mentions `render` supports `--pdf` and `--style classic|modern`, and run `uv run pytest tests/test_cli.py`.

- [X] T004 [P] [US3] Update `README.md` to briefly note that `render` also supports `--pdf` and `--style classic|modern`.
- [X] T005 [P] [US3] Add an offline test in `tests/test_cli.py` running `render --input data/master_profile.example.json --output <tmp>/out.docx --pdf --style modern` and asserting exit code `0`, both `out.docx` and `out.pdf` exist, and confirmation output is ASCII-safe (no `→`).

**Checkpoint**: Documentation and offline regression test cover the new options.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Verify lint, formatting, and full test suite pass cleanly.

- [X] T006 Run `uv run ruff check .` and `uv run pytest` from the repository root and confirm zero errors or failures.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Starts immediately.
- **Phase 2 (US1)** and **Phase 3 (US2)**: Both edit `render()` in `src/resume_forge/cli.py`; execute T002 then T003 (they can be implemented together cleanly in a single edit to `render()`).
- **Phase 4 (US3)**: T004 (`README.md`) and T005 (`tests/test_cli.py`) touch different files and can run in parallel (`[P]`); T005 passes after T002 and T003 are complete.
- **Phase 5 (Polish)**: T006 runs after T002–T005 complete.

### Parallel Example: User Story 3

```text
Task T004: Update README.md
Task T005: Add offline test in tests/test_cli.py
```

### Implementation Strategy

1. Complete T001–T003 in `src/resume_forge/cli.py` (MVP + style parity).
2. Run T004 and T005 in parallel (`README.md` and `tests/test_cli.py`).
3. Validate everything with T006 (`uv run ruff check .` and `uv run pytest`).
