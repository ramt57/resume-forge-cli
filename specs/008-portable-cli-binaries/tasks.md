# Tasks: Standalone Portable CLI Binaries

**Input**: Design documents from `/specs/008-portable-cli-binaries/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/resource-resolution.md](./contracts/resource-resolution.md)

**Tests**: Included — explicitly requested in `spec.md` (`FR-012`, `FR-013`).

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Include exact file paths in descriptions

## Phase 1: Setup (Shared Packaging Infrastructure)

**Purpose**: Add isolated build tooling and the minimal PyInstaller launcher script so runtime installs stay lean.

- [X] T001 Add `pyinstaller>=6.10.0` to a dedicated `packaging` group in `[project.optional-dependencies]` and `[dependency-groups]` in `pyproject.toml` (leaving `[project].dependencies` unchanged)
- [X] T002 [P] Create minimal PyInstaller entry script calling `resume_forge.cli.app()` in `packaging/entry.py`

**Checkpoint**: Build tooling is isolated from runtime dependencies and the launcher targets `resume_forge.cli:app`.

---

## Phase 2: User Story 1 - Run Portable Binary Without Python Setup (Priority: P1) 🎯 MVP

**Goal**: Enable standalone execution in any empty folder with CWD-first override and frozen-aware (`sys._MEIPASS`) fallback for the four read-only starter assets (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `data/master_profile.example.json`, `.env.example`).

**Independent Test**: Run `uv run pytest tests/test_resources.py` (testing normal mode, mocked `sys.frozen = True` / `sys._MEIPASS`, CWD-first override, bundled fallback, custom missing path pass-through, and `init` in an empty isolated directory).

### Tests for User Story 1

- [X] T003 [P] [US1] Write unit tests covering `is_frozen()`, `bundle_root()`, `resolve_asset()`, `resolve_template_path()`, `read_starter_bytes()`, mocked `sys.frozen`/`sys._MEIPASS`, CWD-first override, bundled fallback, custom missing path error pass-through, and `init` in an empty temp directory in `tests/test_resources.py`

### Implementation for User Story 1

- [X] T004 [US1] Implement shared frozen-aware asset and template resolver (`is_frozen`, `bundle_root`, `BUNDLED_ASSET_PATHS`, `resolve_asset`, `resolve_template_path`, `read_starter_bytes`) per [contracts/resource-resolution.md](./contracts/resource-resolution.md) and [data-model.md](./data-model.md) (`Bundled Starter Asset`, `User Workspace`) in `src/resume_forge/resources.py`
- [X] T005 [US1] Wire `src/resume_forge/resources.py` into `initialize_workspace()` (`init`) and default template path resolution (`render`, `tailor`, `batch`) in `src/resume_forge/cli.py`, preserving `--force` semantics and leaving all tailoring, rendering, PDF export, and verification logic unchanged
- [X] T006 [P] [US1] Create single-file PyInstaller spec bundling only the four read-only starter assets (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `data/master_profile.example.json`, `.env.example`) via `datas` and targeting `packaging/entry.py` in `packaging/resume-forge.spec`

**Checkpoint**: Frozen-mode asset resolution tests pass and the single-file PyInstaller spec bundles only read-only starter assets (no user data or empty workspace folders).

---

## Phase 3: User Story 2 - Automated Multi-Platform Release Builds (Priority: P2)

**Goal**: Automate building, offline smoke-testing, and gated publishing of `resume-forge-linux`, `resume-forge-macos`, and `resume-forge-windows.exe` via GitHub Actions.

**Independent Test**: Run `uv run pytest tests/test_release_workflow.py` to validate YAML syntax, triggers (`v*` tags and `workflow_dispatch`), 3-OS matrix, offline smoke tests (`--help`, `init`, `render`), artifact upload, and the tag-gated fan-in `release` job.

### Tests for User Story 2

- [X] T007 [P] [US2] Write workflow validation test asserting `.github/workflows/release.yml` is valid YAML with `v*` tag + `workflow_dispatch` triggers, 3-OS matrix (`resume-forge-linux`, `resume-forge-macos`, `resume-forge-windows.exe`), offline smoke tests (`--help`, `init`, `render`), zero secrets in build/test steps, and a separate tag-gated `release` job in `tests/test_release_workflow.py`

### Implementation for User Story 2

- [X] T008 [US2] Create 3-OS build + offline smoke-test matrix and separate tag-gated `release` job (`needs: build`, `if: startsWith(github.ref, 'refs/tags/v')`, `permissions: contents: write`, `softprops/action-gh-release@v2`) in `.github/workflows/release.yml`

**Checkpoint**: Release workflow matches the contract in [contracts/resource-resolution.md](./contracts/resource-resolution.md) and passes automated YAML validation.

---

## Phase 4: User Story 3 - Clear Installation Options in Documentation (Priority: P3)

**Goal**: Present three clear installation paths in `README.md` (portable binary recommended, one-line developer install via `uv tool install` / `uvx` with the real repo URL, and from-source contributor setup).

**Independent Test**: Inspect the **Installation** section in `README.md` to confirm all three paths, macOS/Linux `chmod +x` instructions, `resume-forge init` usage, and the `https://github.com/ramt57/resume-forge-cli.git` URL are present and accurate.

### Implementation for User Story 3

- [X] T009 [P] [US3] Reorganize the **Installation** section in `README.md` with three clearly ordered paths: (1) Portable Binary from GitHub Releases (recommended, with `chmod +x` for macOS/Linux and `resume-forge init`), (2) `uv tool install git+https://github.com/ramt57/resume-forge-cli.git` and `uvx` option, and (3) From source (`git clone` + `uv sync --dev`)

**Checkpoint**: All three user installation paths are clearly documented without removing existing CLI Command Reference sections.

---

## Phase 5: Polish & Cross-Cutting Concerns

**Purpose**: Verify lint, tests, packaging hygiene, and zero regressions across existing commands.

- [X] T010 Run `uv run ruff check .` and fix any lint issues introduced by Phase 8 changes
- [X] T011 Run `uv run pytest` and confirm all unit/integration tests pass with zero live network calls (including existing `init`, `validate`, `render`, `tailor`, `verify`, `batch`, and `import-template` test coverage)
- [X] T012 Confirm `packaging/resume-forge.spec` bundles no personal data (`data/master_profile.json`, `.env`, `jds/*`, `output/*`) or empty directories, and verify `git status` shows only intended Phase 8 files

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately (`T001`, `T002` in parallel).
- **User Story 1 (Phase 2 — MVP)**: `T004`–`T005` depend on no blockers; `T006` depends on `T002`. `T003` can run in parallel with `T006` and precedes verifying `T004`–`T005`.
- **User Story 2 (Phase 3)**: `T007` and `T008` are independent of US1 code edits, though executing the workflow end-to-end requires `T001`, `T002`, `T004`, `T005`, `T006`.
- **User Story 3 (Phase 4)**: `T009` is completely independent and can run in parallel with US1/US2.
- **Polish (Phase 5)**: `T010`–`T012` run after Phases 1–4 are complete.

### Parallel Opportunities

- `T001` (`pyproject.toml`) ∥ `T002` (`packaging/entry.py`)
- `T003` (`tests/test_resources.py`) ∥ `T006` (`packaging/resume-forge.spec`) ∥ `T007` (`tests/test_release_workflow.py`) ∥ `T009` (`README.md`)

### Implementation Strategy

1. **MVP First (US1)**: Complete Phase 1 + Phase 2 (`T001`–`T006`) to deliver frozen-aware asset resolution and PyInstaller spec.
2. **Release Automation (US2)**: Complete Phase 3 (`T007`–`T008`) for 3-OS CI builds and gated GitHub Releases.
3. **Docs & Polish (US3 + Phase 5)**: Complete `T009` and run final lint/test/hygiene gates (`T010`–`T012`).
