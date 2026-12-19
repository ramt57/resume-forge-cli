---

description: "Task list for Phase 6: Modern ATS Template, Open-Source Documentation & CI Release Readiness"
---

# Tasks: Modern ATS Template, Open-Source Documentation & CI Release Readiness

**Input**: Design documents from `/specs/006-polish-oss-release/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-and-ci-contract.md](./contracts/cli-and-ci-contract.md), [quickstart.md](./quickstart.md)

**Tests**: Included as explicitly requested by the specification (`FR-011`, `FR-012`) and implementation plan.

**Organization**: Tasks are grouped by user story to enable independent implementation, testing, and verification of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`)
- Exact file paths are included in every task description

## Phase 1: Setup (Shared Dev Tooling)

**Purpose**: Add dev-only YAML parsing support required for cross-platform CI workflow validation in tests (zero runtime dependency changes).

- [X] T001 Add dev-only `pyyaml>=6.0` to `[project.optional-dependencies].dev` and `[dependency-groups].dev` in `pyproject.toml` and update `uv.lock` via `uv sync --dev`

**Checkpoint**: Environment ready with `pytest`, `ruff`, and dev-only `pyyaml` installed. No blocking database/schema/auth foundation tasks are required for this feature.

---

## Phase 2: User Story 1 - Choose a Modern ATS-Safe Resume Template (Priority: P1) 🎯 MVP

**Goal**: Deliver `templates/ats_modern.docx` (strictly single-column, zero tables/text boxes/sidebars, exact same Jinja2/`docxtpl` placeholders as `ats_classic.docx`), generate both templates in one default run of `templates/build_templates.py`, and add explicit `--style classic|modern` pure-Python PDF styling on `tailor` and `batch` with cache-key invalidation when `--pdf` is enabled.

**Independent Test**: Run `uv run python templates/build_templates.py` to generate both templates, run `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_modern.docx --output output/example_modern.docx`, and execute `uv run pytest tests/test_templates.py tests/test_pdf.py tests/test_cache.py tests/test_cli.py`.

### Implementation for User Story 1

- [X] T002 [P] [US1] Refactor `templates/build_templates.py` to introduce `_TemplateTheme` (fields and constraints per `data-model.md`: `_TemplateTheme.name`, `_TemplateTheme.font_name`, `_TemplateTheme.header_alignment`, `_TemplateTheme.name_size_pt`, `_TemplateTheme.name_color`, `_TemplateTheme.accent_color`, `_TemplateTheme.accent_hex`, `_TemplateTheme.subtle_text_color`, `_TemplateTheme.body_text_color`, `_TemplateTheme.header_bottom_border_hex`, `_TemplateTheme.header_bottom_border_sz`, `_TemplateTheme.heading_size_pt`, `_TemplateTheme.heading_border_sz`), share a single Jinja2/`docxtpl` body builder, expose `build_ats_classic_template`, `build_ats_modern_template`, and `build_all_templates` (preserving `DEFAULT_TEMPLATE_OUTPUT`), generate both templates on default CLI run, and keep `--output` backward-compatible with optional `--variant classic|modern` per `contracts/cli-and-ci-contract.md`
- [X] T003 [P] [US1] Update `src/resume_forge/pdf.py` to add `PDFStyle`, `VALID_PDF_STYLES`, `_PDFTheme` (fields and constraints per `data-model.md`: `_PDFTheme.name`, `_PDFTheme.header_alignment`, `_PDFTheme.name_color`, `_PDFTheme.accent_color`, `_PDFTheme.divider_color`, `_PDFTheme.divider_thickness`, `_PDFTheme.subtle_text_color`, `_PDFTheme.body_text_color`, `_PDFTheme.header_rule_color`, `_PDFTheme.header_rule_thickness`), `normalize_pdf_style()`, and optional keyword parameter `style: PDFStyle = "classic"` on `render_resume_pdf()` per `contracts/cli-and-ci-contract.md`
- [X] T004 [P] [US1] Update `src/resume_forge/cache.py` to add `CacheFlags.pdf_style` (default and hashing rule per `data-model.md`: `CacheFlags.pdf_style`) so `compute_cache_key()` includes normalized `"pdf_style"` only when `flags.pdf` is `True` while keeping `CACHE_SCHEMA_VERSION = 1`
- [X] T005 [US1] Run `uv run python templates/build_templates.py` to regenerate `templates/ats_classic.docx` and generate `templates/ats_modern.docx` (depends on T002)
- [X] T006 [US1] Update `src/resume_forge/cli.py` to add `--style` (`classic` default, accepting `classic|modern` case-insensitively) on `tailor` and `batch`, validate early with `normalize_pdf_style()` before calling `create_provider()` (exiting non-zero with a clear error message on invalid values), and pass `pdf_style: PDFStyle = "classic"` (defaulted keyword parameter for backward compatibility) into `_execute_tailor_pipeline()` and `CacheFlags` per `contracts/cli-and-ci-contract.md` (depends on T003, T004)

### Tests for User Story 1

- [X] T007 [US1] Extend `tests/test_templates.py` to verify default dual-template generation, `--variant modern --output`, `templates/ats_modern.docx` ATS-safety invariants (0 tables, 0 `txbxContent`, 0 multi-column `<w:cols>`, 0.5 in margins), distinct modern styling (Arial font, left-aligned header, `#1E3A5F` accent bottom borders, 7.5 in right-aligned date tab stops, hanging bullet indents, bold skill labels), clean rendering of `data/master_profile.example.json` with zero unrendered markers or literal `None`, and a minimal-profile render test against `templates/ats_modern.docx` with empty optional fields (`target_role=None`, `languages_spoken=[]`, `google_play_dev=None`, `projects=[]`, `certifications=[]`) verifying no orphaned headings, leftover tags, or literal `None` (depends on T002, T005)
- [X] T008 [P] [US1] Extend `tests/test_pdf.py` to verify `style="modern"` produces a deterministic single-page left-aligned accented PDF with intact XML escaping and content parity, `style="classic"` stays unchanged, and unsupported styles raise `PDFExportError` (depends on T003)
- [X] T009 [P] [US1] Extend `tests/test_cache.py` to verify `CacheFlags.pdf_style` (per `data-model.md`: `CacheFlags.pdf_style`) changes the cache key when `pdf=True` (and normalizes case/whitespace) while leaving keys unchanged when `pdf=False` (depends on T004)
- [X] T010 [US1] Extend `tests/test_cli.py` to verify `--style classic|modern` on `tailor` and `batch`, non-zero exit on invalid `--style` before invoking the LLM provider, `render` with `--template templates/ats_modern.docx` (plus a lightweight assertion that the rendered `.docx` passes `resume-forge verify`), and `batch` cache invalidation when `--pdf` is enabled and `--style` changes (depends on T005, T006)

**Checkpoint**: User Story 1 is fully implemented and independently testable. Both templates and `--style` PDF export work end-to-end with zero regressions.

---

## Phase 3: User Story 2 - Onboard Quickly via Open-Source README Documentation (Priority: P2)

**Goal**: Provide a comprehensive, copy-paste-ready root `README.md` matching every real CLI command, flag, design principle, privacy boundary, and local quality-check command.

**Independent Test**: Verify `README.md` exists at repo root and passes automated content assertions checking all 4 design principles, `uv` quickstart, all 6 CLI commands with accurate flags, all 4 ignored privacy paths, and lint/test instructions.

- [X] T011 [P] [US2] Create root `README.md` per `contracts/cli-and-ci-contract.md` covering: (1) product overview and 4 design principles (offline-first, deterministic rendering, strict anti-hallucination grounding, zero external OS binaries such as LibreOffice), (2) `uv` quickstart (`uv sync`, `uv run resume-forge init`, configuring `.env` for Ollama / LM Studio / Gemini), (3) template variants (`ats_classic.docx` and `ats_modern.docx`) and `templates/build_templates.py`, (4) full CLI command reference (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) with copy-paste examples and accurate flags (`--pdf`, `--save-json`, `--template`, `--style`, `--strict`, `--force` only on commands that accept them), (5) Privacy & Git hygiene (`data/master_profile.json`, `jds/`, `output/`, `.env`), and (6) local testing and linting (`uv run ruff check .`, `uv run pytest`)
- [X] T012 [US2] Extend `tests/test_templates.py` to assert `README.md` exists, is non-empty, and documents all 6 CLI commands, key flags (`--pdf`, `--save-json`, `--template`, `--style`, `--strict`, `--force`), ignored privacy paths (`data/master_profile.json`, `jds/`, `output/`, `.env`), and local lint/test commands (depends on T007, T011)

**Checkpoint**: User Story 2 is complete and verified independently against the real CLI contract.

---

## Phase 4: User Story 3 - Enforce Automated Quality Checks in Continuous Integration (Priority: P3)

**Goal**: Add a valid GitHub Actions workflow `.github/workflows/ci.yml` running lint, tests, template generation, and example-profile smoke renders across `ubuntu-latest` and `macos-latest` on Python `3.11` and `3.12` with zero secrets or live LLM calls.

**Independent Test**: Parse `.github/workflows/ci.yml` with `yaml.safe_load` in `tests/test_templates.py` and verify triggers, 2×2 matrix, required commands, smoke render paths, and zero secrets/API key references.

- [X] T013 [P] [US3] Create `.github/workflows/ci.yml` per `contracts/cli-and-ci-contract.md` with `push` and `pull_request` triggers on `main`, a 2×2 matrix (`os: [ubuntu-latest, macos-latest]`, `python-version: ["3.11", "3.12"]`), `actions/checkout@v4`, `astral-sh/setup-uv@v5` (`enable-cache: true`), `uv sync --dev --frozen`, `uv run ruff check .`, `uv run pytest`, `uv run python templates/build_templates.py`, and smoke renders of `data/master_profile.example.json` to `/tmp/example_classic.docx` and `/tmp/example_modern.docx` with zero secrets or live LLM calls
- [X] T014 [US3] Extend `tests/test_templates.py` to parse `.github/workflows/ci.yml` using `yaml.safe_load` and assert `main` push/PR triggers, `ubuntu-latest` + `macos-latest` × `3.11` + `3.12` matrix, `astral-sh/setup-uv`, `uv sync --dev --frozen`, `uv run ruff check .`, `uv run pytest`, template generation, example smoke render to `/tmp/`, and absence of secret/API-key references (depends on T001, T012, T013)

**Checkpoint**: All three user stories (US1, US2, US3) are complete and independently verified.

---

## Phase 5: Polish & Cross-Cutting Verification

**Purpose**: Execute final end-to-end verification checks from `quickstart.md` and confirm repository privacy hygiene.

- [X] T015 Run end-to-end validation per `quickstart.md`: `uv run python templates/build_templates.py`, `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_modern.docx --output output/example_modern.docx`, `uv run ruff check .`, and `uv run pytest` (depends on T007, T008, T009, T010, T012, T014)
- [X] T016 Run `git status --short` to confirm no personal data files (`data/master_profile.json`, non-example `jds/*`, non-`.gitkeep` `output/*`, `.env`) are tracked or staged (depends on T015)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: `T001` — no dependencies; unblocks real YAML validation in `T014` (`uv sync --dev`).
- **User Story 1 (Phase 2 — P1, MVP)**: Can begin immediately in parallel with `T011` and `T013`! `T002`, `T003`, `T004` run in parallel; `T005` depends on `T002`; `T006` depends on `T003`, `T004`; tests `T007`, `T008`, `T009`, `T010` follow their respective implementations.
- **User Story 2 (Phase 3 — P2)**: `T011` (`README.md`) has zero code dependencies and can run in parallel with Phase 2. `T012` appends to `tests/test_templates.py`, so it runs after `T007` to avoid same-file edit conflicts.
- **User Story 3 (Phase 4 — P3)**: `T013` (`.github/workflows/ci.yml`) has zero code dependencies and can run in parallel with Phases 2 and 3. `T014` appends to `tests/test_templates.py`, so it runs after `T001`, `T012`, and `T013`.
- **Polish (Phase 5)**: `T015` → `T016` after all user stories and tests are complete.

### Parallel Opportunities

- **Wave 1 (all different files)**: `T001` (`pyproject.toml`/`uv.lock`), `T002` (`templates/build_templates.py`), `T003` (`src/resume_forge/pdf.py`), `T004` (`src/resume_forge/cache.py`), `T011` (`README.md`), `T013` (`.github/workflows/ci.yml`).
- **Wave 2**: `T005` (generate templates), `T006` (`src/resume_forge/cli.py`), `T008` (`tests/test_pdf.py`), `T009` (`tests/test_cache.py`).
- **Wave 3**: `T007` (`tests/test_templates.py`), `T010` (`tests/test_cli.py`).
- **Wave 4**: `T012` → `T014` (sequential additions to `tests/test_templates.py`).
- **Wave 5**: `T015` → `T016` (final verification & Git hygiene).

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete `T002`–`T006` to ship `templates/ats_modern.docx` and `--style classic|modern` PDF export.
2. Validate independently with `T007`–`T010` and `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_modern.docx --output output/example_modern.docx`.

### Full Release Delivery

1. Run Wave 1 in parallel (`T001`, `T002`, `T003`, `T004`, `T011`, `T013`).
2. Complete Wave 2–4 integration and tests (`T005`, `T006`, `T008`, `T009`, `T007`, `T010`, `T012`, `T014`).
3. Finish with Wave 5 (`T015`, `T016`) confirming zero lint errors, zero failing tests, zero live network calls, and clean Git privacy hygiene.
