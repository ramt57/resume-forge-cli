---

description: "Task list for Phase 7: Sample DOCX Template Importer (import-template)"
---

# Tasks: Sample DOCX Template Importer

**Input**: Design documents from `/specs/007-docx-template-importer/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-and-importer-contract.md](./contracts/cli-and-importer-contract.md), [quickstart.md](./quickstart.md)

**Tests**: Included per explicit requirement in [spec.md](./spec.md) (`FR-016` — 100% offline `pytest` coverage using synthetic `python-docx` fixtures and mocked `LLMProvider`).

**Organization**: Tasks are grouped by user story (`US1`–`US5`) to enable independent implementation and testing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: Which user story this task belongs to (`[US1]`–`[US5]`; omitted for Setup, Foundational, and Polish phases)
- Every task includes exact repository-relative file path(s)

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm baseline hygiene and create the typed module skeleton and contracts before foundational parsing logic.

- [X] T001 Confirm zero new dependencies are needed in `pyproject.toml` and record baseline status of `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `templates/build_templates.py` (must remain unmodified throughout Phase 7)
- [X] T002 Create `src/resume_forge/template_importer.py` with constants (`CANONICAL_PLACEHOLDERS`, `DEFAULT_TEMPLATES_DIR`, section heading alias sets), exceptions (`TemplateImportError`, `TemplateATSBlockedError`), and all data contracts citing [data-model.md](./data-model.md): `BlockStyle` (`BlockStyle.style_name`, `BlockStyle.alignment`, `BlockStyle.font_name`, `BlockStyle.font_size_pt`, `BlockStyle.font_color_hex`, `BlockStyle.is_bold`, `BlockStyle.is_italic`, `BlockStyle.is_list_item`, `BlockStyle.has_bottom_border`, `BlockStyle.has_right_tab_stop`, `BlockStyle.space_before_pt`, `BlockStyle.space_after_pt`, `BlockStyle.line_spacing`, `BlockStyle.left_indent_pt`, `BlockStyle.first_line_indent_pt`), `BlockSnapshot` (`BlockSnapshot.index`, `BlockSnapshot.container_id`, `BlockSnapshot.container_kind`, `BlockSnapshot.text`, `BlockSnapshot.is_empty`, `BlockSnapshot.style`), `DetectedHeaderFields` (`DetectedHeaderFields.name_block_index`, `DetectedHeaderFields.target_role_block_index`, `DetectedHeaderFields.languages_block_index`, `DetectedHeaderFields.inline_contact_block_indices`, `DetectedHeaderFields.mapped_tags`), `MappedSection` (`MappedSection.section_type`, `MappedSection.heading_label`, `MappedSection.heading_block_index`, `MappedSection.body_block_indices`, `MappedSection.body_container_id`), `SectionMapping` (`SectionMapping.header`, `SectionMapping.sections`, `SectionMapping.skipped_sections`, `SectionMapping.stripped_unmapped_blocks`, `SectionMapping.mapping_mode`, `SectionMapping.warnings`), `LLMMappedSection` (`LLMMappedSection.section_type`, `LLMMappedSection.heading_label`, `LLMMappedSection.heading_block_index`, `LLMMappedSection.body_block_indices`), `LLMSectionMappingResponse` (`LLMSectionMappingResponse.header_block_indices`, `LLMSectionMappingResponse.name_block_index`, `LLMSectionMappingResponse.target_role_block_index`, `LLMSectionMappingResponse.languages_block_index`, `LLMSectionMappingResponse.sections`), `ATSWarning` (`ATSWarning.code`, `ATSWarning.location`, `ATSWarning.message`), `DocumentInspection` (`DocumentInspection.sample_path`, `DocumentInspection.blocks`, `DocumentInspection.ats_warnings`, `DocumentInspection.info_notices`, `DocumentInspection.page_margins_inches`, `DocumentInspection.dominant_font`), and `TemplateImportResult` (`TemplateImportResult.sample_path`, `TemplateImportResult.output_path`, `TemplateImportResult.mapping_mode`, `TemplateImportResult.detected_sections`, `TemplateImportResult.mapped_tags`, `TemplateImportResult.skipped_sections`, `TemplateImportResult.ats_warnings`, `TemplateImportResult.warnings`, `TemplateImportResult.self_check_passed`, `TemplateImportResult.wrote_output`, `TemplateImportResult.test_command`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core read-only sample validation, unified container-aware XML inspection, in-memory self-check, and atomic writing required by every user story.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Implement `_read_and_validate_sample_bytes` (rejecting missing paths, directories, non-`.docx` extensions case-insensitively, empty files, OLE2 compound/encrypted/legacy `.doc` files, corrupt ZIPs, missing `word/document.xml` or `[Content_Types].xml`, malformed XML, and unreadable `python-docx` archives) and `inspect_sample_docx` (walking `<w:body>` paragraphs, unique `<w:tc>` table cells, and `<w:txbxContent>` text boxes in reading order to extract `DocumentInspection.sample_path`, `DocumentInspection.blocks`, `DocumentInspection.page_margins_inches`, `DocumentInspection.dominant_font`, `BlockSnapshot.*`, and `BlockStyle.*` per [data-model.md](./data-model.md)) in `src/resume_forge/template_importer.py`
- [X] T004 Implement `_load_example_profile` (preferring local `data/master_profile.example.json`, falling back to bundled `resume_forge.starter/master_profile.example.json`, raising `TemplateImportError` if neither exists), `_build_minimal_optional_resume`, `self_check_template_bytes` (rendering in memory via `DocxTemplate(BytesIO(...))` + `jinja2.StrictUndefined` against both full example and minimal-optional contexts and checking zero unrendered markers with `resume_forge.renderer.find_unrendered_marker_locations`), and `_write_bytes_atomic` (parent dir creation only on commit + sibling temp file + `flush` + `os.fsync` + `os.replace` with cleanup on error) in `src/resume_forge/template_importer.py`

**Checkpoint**: Foundation ready — user story implementation can now proceed.

---

## Phase 3: User Story 1 - Import a Clean Sample Resume Into a Reusable Template Offline (Priority: P1) 🎯 MVP

**Goal**: Convert a clean single-column sample `.docx` into a reusable `docxtpl` template completely offline, preserving visual formatting, emitting only detected header fields, wrapping one styled prototype block per repeating section in Jinja2 loops/guards, verifying zero unrendered markers in memory, writing atomically, and printing a concise Rich summary with the test render command.

**Independent Test**: Run `tests/test_template_importer.py` and `tests/test_cli.py` US1 tests with synthetic clean sample `.docx` fixtures — verify exit code `0`, preserved font/alignment/margins/spacing/borders/tab stops/bullet indents, single prototype loops, optional header/section omission, unmapped section stripping, zero unrendered markers after rendering `data/master_profile.example.json`, and summary containing `uv run resume-forge render --template <output>`.

### Tests for User Story 1

> **NOTE: Write these tests FIRST and verify they fail before implementing US1 logic**

- [X] T005 [P] [US1] Create offline unit tests for clean sample import in `tests/test_template_importer.py` covering full-section formatting preservation (font family, sizes, colors, alignment, margins, spacing, bottom borders, right-aligned date tab stops, bullet hanging indents), single-prototype repeating loops (`skills`, `experience`, `projects`, `education`, `certifications`, bullets), detected-only header fields (Q4 Option A), optional-section omission without phantom headings or `None`, unmapped extra section omission, duplicate heading skip, zero-section rejection, dual in-memory self-check, and literal `{{` marker rejection
- [X] T006 [P] [US1] Add offline CLI integration tests for `import-template` happy paths in `tests/test_cli.py` covering default output `templates/<sample_stem>.docx` (in `tmp_path`), explicit `-o`/`--output`, Rich summary fields (detected sections, mapped tags, skipped sections, self-check `PASS`, `uv run resume-forge render --template <output>`, no raw sample body text), and follow-up `render` of `data/master_profile.example.json` with zero unrendered markers

### Implementation for User Story 1

- [X] T007 [US1] Implement deterministic offline heuristic mapper `detect_section_mapping` in `src/resume_forge/template_importer.py` covering heading alias matching, detected-only header contact token parsing (preserving line count and separator style per Q4 Option A), single-prototype body grouping, unmapped/duplicate section omission, and validation rules from [data-model.md](./data-model.md) for `DetectedHeaderFields` (`DetectedHeaderFields.name_block_index`, `DetectedHeaderFields.target_role_block_index`, `DetectedHeaderFields.languages_block_index`, `DetectedHeaderFields.inline_contact_block_indices`, `DetectedHeaderFields.mapped_tags`), `MappedSection` (`MappedSection.section_type`, `MappedSection.heading_label`, `MappedSection.heading_block_index`, `MappedSection.body_block_indices`, `MappedSection.body_container_id`), and `SectionMapping` (`SectionMapping.header`, `SectionMapping.sections`, `SectionMapping.skipped_sections`, `SectionMapping.stripped_unmapped_blocks`, `SectionMapping.mapping_mode`, `SectionMapping.warnings`), failing cleanly when zero canonical sections are detected
- [X] T008 [US1] Implement container-safe in-memory template mutator `build_template_bytes` in `src/resume_forge/template_importer.py` (cloning sample from `BytesIO`, preserving `<w:rPr>`/`<w:pPr>` styling including underline, injecting single-run `{%p ... %}` control tags strictly within each container, keeping one styled prototype block per repeating section with exact `TailoredResume` placeholders, wrapping optional fields/sections in conditional guards, removing unmapped/duplicate paragraphs while keeping at least one empty `<w:p>` inside any emptied `<w:tc>` or `<w:txbxContent>` when stripping under `--force`, and returning `(template_bytes, detected_sections, mapped_tags, stripped_unmapped_blocks)` where `stripped_unmapped_blocks` is the exact count of removed unmapped/duplicate blocks)
- [X] T009 [US1] Implement offline `import_template` pipeline orchestration in `src/resume_forge/template_importer.py` (validate sample → inspect → heuristic map → build bytes → dual in-memory self-check → atomic commit → return `TemplateImportResult` populating `TemplateImportResult.sample_path`, `TemplateImportResult.output_path`, `TemplateImportResult.mapping_mode`, `TemplateImportResult.detected_sections`, `TemplateImportResult.mapped_tags`, `TemplateImportResult.skipped_sections`, `TemplateImportResult.ats_warnings`, `TemplateImportResult.warnings`, `TemplateImportResult.self_check_passed`, `TemplateImportResult.wrote_output`, `TemplateImportResult.test_command` per [data-model.md](./data-model.md))
- [X] T010 [US1] Add `import-template` Typer command (positional `sample_docx`, `-o`/`--output`) and `_print_import_summary` Rich renderer (mode, detected sections, mapped Jinja2 tags, skipped sections, self-check status, exact `uv run resume-forge render --template <output>` command, zero raw sample body text) in `src/resume_forge/cli.py`

**Checkpoint**: User Story 1 (MVP) is complete and independently testable offline.

---

## Phase 4: User Story 2 - Enforce ATS-Safety Warnings and Safe Output Protection (Priority: P2)

**Goal**: Detect ATS-hostile elements (single- and multi-column tables, text boxes, sidebars, multi-column layouts), block writes without `--force`, preserve container structure while mapping recognized sections and stripping unmapped text when `--force` is used, protect existing output files from accidental overwrite, fail cleanly on invalid/corrupt inputs, and refuse to bypass failing self-checks even with `--force`.

**Independent Test**: Run `tests/test_template_importer.py` and `tests/test_cli.py` US2 tests — verify exit `1` and zero file written/modified on ATS warnings or existing files without `--force`, warning + atomic write exit `0` with `--force` (and unmapped table/text-box text stripped), exit `1` on self-check failure even with `--force`, and exit `1` on missing/directory/non-`.docx`/encrypted/corrupt inputs.

### Tests for User Story 2

- [X] T011 [P] [US2] Add unit tests in `tests/test_template_importer.py` for ATS-safety detection (single-column table, multi-column table, DrawingML/VML text box, framed/anchored sidebar, multi-column `<w:cols>` layout), blocking without `force`, preserving container structure while mapping recognized sections and stripping unmapped sample text with `force=True` (Q2 Option A), non-blocking static footer notice, overwrite refusal vs overwrite with `force=True`, self-check failure refusal even with `force=True`, and invalid input rejection (missing, directory, non-`.docx`, empty, OLE2 encrypted, corrupt ZIP, malformed XML, missing example profile) leaving zero stray temp files or empty dirs
- [X] T012 [P] [US2] Add CLI integration tests in `tests/test_cli.py` for ATS-warning exit `1` without `--force` (no file written, warnings displayed), exit `0` with `--force` (warnings still displayed, file written), overwrite refusal leaving existing bytes untouched (including protecting an existing template file) without `--force` and overwrite with `--force`, and exit `1` on missing/non-`.docx`/corrupt input paths

### Implementation for User Story 2

- [X] T013 [US2] Implement `_scan_ats_issues` across `word/document.xml`, `word/header*.xml`, and `word/footer*.xml` in `src/resume_forge/template_importer.py` populating `ATSWarning` (`ATSWarning.code`, `ATSWarning.location`, `ATSWarning.message`), `DocumentInspection.ats_warnings`, and non-blocking `DocumentInspection.info_notices` per [data-model.md](./data-model.md) (distinguishing single- vs multi-column tables, DrawingML/VML text boxes, framed/anchored/narrow-side-column sidebars, and `<w:cols w:num>1`)
- [X] T014 [US2] Enforce fast-fail overwrite check (`output_path.exists() and not force` before conversion/LLM), `TemplateATSBlockedError` gating (`ats_warnings and not force` after self-check, attaching `TemplateImportResult`), container-preserving stripped-text warning when `force=True` maps tables/text boxes, and non-bypassable self-check failure refusal in `import_template` in `src/resume_forge/template_importer.py`
- [X] T015 [US2] Add `--force` flag and Rich ATS-warning / overwrite / git-hygiene summary panels (handling `TemplateATSBlockedError` exit `1` with actionable `--force` guidance and forced exit `0` with prominent ATS warnings + tracked `templates/` reminder) in `src/resume_forge/cli.py`

**Checkpoint**: User Stories 1 and 2 both work independently with full ATS and overwrite safety guards.

---

## Phase 5: User Story 3 - Handle Unconventional Layouts With Optional AI-Assisted Mapping (Priority: P3)

**Goal**: Support optional `-p`/`--provider local|gemini` and `-m`/`--model` by reusing `resume_forge.llm.create_provider`, always invoking the selected model with full unredacted indexed block text (Q1 Option C, Q3 Option B), validating strict index/container invariants, and falling back cleanly with a warning to deterministic offline heuristic mapping on any configuration, connection, schema, or semantic validation failure.

**Independent Test**: Run `tests/test_template_importer.py` and `tests/test_cli.py` US3 tests using mocked `LLMProvider` and patched `create_provider` (zero live network calls) — verify accurate mapping of unconventional headings, unconditional LLM call when `--provider` is set, full unredacted block text in prompt, graceful fallback warning + heuristic success on failures, and exit `1` for invalid `--provider` or `--model` without `--provider`.

### Tests for User Story 3

- [X] T016 [P] [US3] Add offline unit tests with mocked `LLMProvider` in `tests/test_template_importer.py` covering valid unconventional-heading mapping (`"Career Journey"`, `"Core Competencies"` → `mapping_mode="llm"`), unconditional invocation even on standard sample (Q3 Option B), unredacted block text passed in prompt (Q1 Option C), fallback (`mapping_mode="heuristic_fallback"` + warning without raw sample text or secrets) on `LLMConfigError`, `LLMConnectionError`, `SchemaValidationError`, out-of-bounds indices, duplicate/conflicting block assignments, cross-container `body_block_indices`, and zero canonical sections, plus invalid `provider` and `model`-without-`provider` errors
- [X] T017 [P] [US3] Add CLI integration tests in `tests/test_cli.py` for `--provider local` / `--provider gemini` with optional `--model` via patched `create_provider` (valid mapping path and fallback warning path with zero live network calls), unsupported `--provider` exit `1`, and `--model` without `--provider` exit `1`

### Implementation for User Story 3

- [X] T018 [US3] Implement `_build_llm_mapping_prompt` (full unredacted indexed block list + style cues per Q1 Option C), `_validate_llm_mapping_response` (strict bounds, conflict, container-scope for `body_block_indices`, single-occurrence section, and ≥1 canonical section checks), and `detect_section_mapping_with_llm` (catching `LLMProviderError`/`ValidationError`/`ValueError`/`OSError`, redacting secrets, never leaking raw sample text in warnings) in `src/resume_forge/template_importer.py`, citing [data-model.md](./data-model.md) `LLMMappedSection.*`, `LLMSectionMappingResponse.*`, and `SectionMapping.mapping_mode`
- [X] T019 [US3] Wire `provider`, `model`, and injected `llm_provider` into `import_template` in `src/resume_forge/template_importer.py` (pre-validating `provider` against `SUPPORTED_PROVIDERS` and rejecting `model` without `provider`, resolving via `create_provider`, always invoking the LLM when provided per Q3 Option B, falling back cleanly to `detect_section_mapping` with `SectionMapping.mapping_mode = "heuristic_fallback"` and warning on error)
- [X] T020 [US3] Expose `-p`/`--provider` and `-m`/`--model` options on `import-template` and display mapping mode (`Offline Heuristic`, `LLM-Assisted`, or `Offline Heuristic (LLM fallback)`) plus fallback warnings in `_print_import_summary` in `src/resume_forge/cli.py`

**Checkpoint**: User Stories 1, 2, and 3 all work independently offline and with mocked LLM providers.

---

## Phase 6: User Story 4 - Discover Usage & Placeholder Contract in Documentation (Priority: P4)

**Goal**: Document `import-template` in `README.md` CLI reference and add a concise "Create Your Own Template" note listing all 8 top-level placeholders.

**Independent Test**: Run `tests/test_templates.py` documentation assertions verifying `README.md` accurately covers `import-template`, its flags, and all 8 top-level placeholders without regressing existing README checks.

- [X] T021 [P] [US4] Add `README.md` assertions in `tests/test_templates.py` verifying documentation of `import-template`, `<sample_docx>`, `--output`, `--provider`, `--model`, `--force`, `Create Your Own Template`, and all 8 top-level placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`)
- [X] T022 [US4] Update `README.md` to add `### import-template` under `## CLI Command Reference` (positional arg, `--output/-o`, `--provider/-p`, `--model/-m`, `--force`, copy-paste examples, concise note on offline default, opt-in `--provider` unredacted prompt + fallback, and `--force` behavior) and `### Create Your Own Template` under `## Templates` listing all 8 top-level placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`)

**Checkpoint**: Documentation matches CLI and placeholder contracts cleanly.

---

## Phase 7: User Story 5 & Polish - Regression Verification & Quickstart Validation (Priority: P5)

**Purpose**: Verify zero regressions to existing commands and bundled templates, enforce linting and full offline test suite, and execute the end-to-end `quickstart.md` smoke test.

- [X] T023 [US5] Confirm existing bundled templates (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `templates/build_templates.py`) and existing CLI commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) are unmodified via `git diff -- templates/` and regression test results
- [X] T024 Run `uv run ruff check .` and `uv run pytest`, fixing any lint, typing, or test issues across `src/resume_forge/template_importer.py`, `src/resume_forge/cli.py`, `tests/test_template_importer.py`, `tests/test_cli.py`, and `tests/test_templates.py`
- [X] T025 Execute the end-to-end smoke validation from [quickstart.md](./quickstart.md) using a synthetic sample `.docx` in a temporary directory (`import-template` → `render` → `verify --no-report`) and remove temporary smoke artifacts afterward (leaving `templates/` and tracked files clean)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately.
- **Phase 2 (Foundational)**: Depends on Phase 1 — **BLOCKS all user story phases**.
- **Phase 3 (US1 — MVP)**: Depends on Phase 2.
- **Phase 4 (US2 — ATS & Output Safety)**: Depends on Phase 3 (`import_template` and `cli.py` command exist before gating ATS/overwrite/force behavior).
- **Phase 5 (US3 — Optional LLM Mapping)**: Depends on Phase 3 (integrates into `import_template` and `import-template` CLI; can run after US2 or in parallel if edited on separate branches, sequentially recommended since `template_importer.py` and `cli.py` are shared).
- **Phase 6 (US4 — README Documentation)**: Independent of code edits; can run anytime after Phase 1 (best placed after US3 CLI contract is finalized).
- **Phase 7 (US5 & Polish)**: Depends on Phases 3–6 completion.

### User Story Dependencies

- **US1 (P1)**: Independent MVP once Foundational (Phase 2) is done.
- **US2 (P2)**: Builds on US1's `import_template` and `import-template` CLI to add ATS scanning, overwrite gating, and `--force`.
- **US3 (P3)**: Builds on US1's `import_template` and `detect_section_mapping` fallback; coexists cleanly with US2's `--force` and ATS gates.
- **US4 (P4)**: Pure documentation + test assertions; zero code dependency on US1–US3.
- **US5 (P5)**: Regression and final gate check across all prior phases.

### Within Each User Story

- Test tasks are written before implementation tasks (verify failing first).
- Core logic (`src/resume_forge/template_importer.py`) precedes CLI wiring (`src/resume_forge/cli.py`).
- Story checkpoint passes before advancing.

---

## Parallel Opportunities

- **US1 tests**: `T005` (`tests/test_template_importer.py`) and `T006` (`tests/test_cli.py`) run in parallel.
- **US2 tests**: `T011` (`tests/test_template_importer.py`) and `T012` (`tests/test_cli.py`) run in parallel.
- **US3 tests**: `T016` (`tests/test_template_importer.py`) and `T017` (`tests/test_cli.py`) run in parallel.
- **US4**: `T021` (`tests/test_templates.py`) and `T022` (`README.md`) can be drafted concurrently with US2/US3 implementation since they touch disjoint files.

```bash
# Example parallel test launch for US1:
Task: "T005 [P] [US1] Create offline unit tests in tests/test_template_importer.py"
Task: "T006 [P] [US1] Add offline CLI integration tests in tests/test_cli.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (`T001`–`T002`) + Phase 2 (`T003`–`T004`).
2. Complete Phase 3 (`T005`–`T010`).
3. **STOP and VALIDATE**: Confirm clean offline sample import, formatting preservation, dual in-memory self-check, atomic write, and CLI summary work end-to-end.

### Incremental Delivery

1. Setup + Foundational → Core inspection, self-check, atomic write ready.
2. US1 → Offline deterministic sample-to-template MVP.
3. US2 → ATS-safety blocking/warnings, overwrite protection, `--force`, invalid input hardening.
4. US3 → Optional `--provider local|gemini` + `--model` assisted mapping with clean heuristic fallback.
5. US4 → Concise `README.md` CLI reference & placeholder list.
6. US5 & Polish → Untouched baseline templates, clean `ruff` + `pytest`, quickstart smoke check.

## Notes

- Zero new dependencies in `pyproject.toml`.
- Zero external OS binaries and zero PDF auto-conversion.
- Do not modify `templates/ats_classic.docx`, `templates/ats_modern.docx`, or `templates/build_templates.py`.
- All automated tests run 100% offline with synthetic `python-docx` fixtures and mocked `LLMProvider`.
- Every task follows `- [X] T### [P?] [US#?] Description with file path`.
