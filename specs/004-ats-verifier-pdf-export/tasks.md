---
description: "Dependency-ordered task list for Phase 4: Automated ATS Quality Gate, Grounding Verification & Pure-Python PDF Export"
---

# Tasks: Automated ATS Quality Gate, Grounding Verification & Optional PDF Export

**Input**: Design documents from `specs/004-ats-verifier-pdf-export/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-contract.md](./contracts/cli-contract.md), [quickstart.md](./quickstart.md)

**Tests**: Included — automated `pytest` verification (100% offline, zero external OS binaries) is explicitly required by the feature specification and constitution.

**Organization**: Tasks are grouped by user story (`US1`–`US4`) in priority order so each slice can be built and verified independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`US1`, `US2`, `US3`, `US4`) — used only in user story phases
- Include exact file paths in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Add Phase 4 pure-Python dependencies and prepare the environment.

- [X] T001 Add `reportlab>=4.2.0` and `pypdf>=5.0.0` to project dependencies in `pyproject.toml` and sync the environment with `uv sync`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared XML marker location scanning and core verification data contracts that all user stories depend on.

**⚠️ CRITICAL**: Complete Phase 2 before starting user story implementation.

- [X] T002 Extract `find_unrendered_marker_locations(doc_bytes: bytes) -> list[tuple[str, str]]` in `src/resume_forge/renderer.py` reusing `_WORD_XML_PART_PATTERN`, `_W_NS`, and `_UNRENDERED_MARKER_PATTERN` while keeping `find_unrendered_markers(doc_bytes: bytes) -> list[str]` backward compatible
- [X] T003 [P] Create `src/resume_forge/verifier.py` defining `CheckStatus`, `GroundingIssue` (`GroundingIssue.field_path`, `GroundingIssue.expected`, `GroundingIssue.actual`), `TemplateMarkerIssue` (`TemplateMarkerIssue.part`, `TemplateMarkerIssue.location`, `TemplateMarkerIssue.marker`), `KeywordCoverageResult` (`KeywordCoverageResult.jd_keywords`, `KeywordCoverageResult.matched_keywords`, `KeywordCoverageResult.missing_keywords`, `KeywordCoverageResult.coverage_percent`), and `VerificationReport` (`VerificationReport.resume_name`, `VerificationReport.target_path`, `VerificationReport.docx_path`, `VerificationReport.pdf_path`, `VerificationReport.jd_path`, `VerificationReport.strict`, `VerificationReport.grounding_status`, `VerificationReport.grounding_issues`, `VerificationReport.template_status`, `VerificationReport.template_issues`, `VerificationReport.keyword_status`, `VerificationReport.keyword_coverage`, `VerificationReport.pdf_status`, `VerificationReport.pdf_page_count`, `VerificationReport.warnings`, plus computed `has_failures`, `overall_status`, `exit_code`) per [data-model.md](./data-model.md)

**Checkpoint**: Shared marker helper and verification data model ready; user story work can begin.

---

## Phase 3: User Story 1 - Verify Factual Grounding and Document Integrity Automatically (Priority: P1) 🎯 MVP

**Goal**: Verify factual fidelity of `TailoredResume` against `MasterProfile`, detect unrendered Jinja2 markers across `.docx` body/tables/headers/footers with exact locations, and run the quality gate + Rich summary table automatically in `resume-forge tailor`.

**Independent Test**: Valid `TailoredResume` + clean `.docx` returns `PASS` and exit code `0`; altered `basics`, experience `company`/`role`/`dates` (including cross-role mixing), education `degree`/`institution`, certifications, or `.docx` files with markers in body/table/header/footer return `FAIL` with exact paths/locations and exit code `1`.

### Implementation for User Story 1

- [X] T004 [US1] Implement `check_grounding(tailored: TailoredResume, profile: MasterProfile) -> list[GroundingIssue]` in `src/resume_forge/verifier.py` enforcing verbatim canonical `basics` field checks, exact trimmed `(company, role, dates)` tuple matching against `experience_pool` (comparing against all `experience_pool` entries sharing the same company name before attributing a mismatch to `.role` or `.dates`), exact trimmed `(degree, institution)` tuple matching against `education`, and exact trimmed membership for `certifications`, populating `GroundingIssue.field_path`, `GroundingIssue.expected`, and `GroundingIssue.actual` per [data-model.md](./data-model.md) and [research.md](./research.md)
- [X] T005 [US1] Implement `check_template_tags(docx_path: Path) -> list[TemplateMarkerIssue]` in `src/resume_forge/verifier.py` calling `renderer.find_unrendered_marker_locations()` and mapping XML part names to human-readable regions (`body`, `header`, `footer`, `footnotes`, `endnotes`) in `TemplateMarkerIssue.part`, `TemplateMarkerIssue.location`, and `TemplateMarkerIssue.marker` per [data-model.md](./data-model.md), raising a clear error on missing/corrupt `.docx` files
- [X] T006 [US1] Implement `verify_artifacts(...) -> VerificationReport` orchestration helper in `src/resume_forge/verifier.py` populating `VerificationReport.grounding_status`, `VerificationReport.grounding_issues`, `VerificationReport.template_status`, `VerificationReport.template_issues`, `VerificationReport.keyword_status`, `VerificationReport.keyword_coverage`, `VerificationReport.pdf_status`, `VerificationReport.pdf_page_count`, and `VerificationReport.warnings` per [data-model.md](./data-model.md) (supporting optional `jd_text` and `pdf_page_count` hooks for US2–US4)
- [X] T007 [US1] Add a shared Rich summary table helper `_print_verification_summary(report: VerificationReport) -> None` (plus detailed failure lines for grounding and template-tag issues) in `src/resume_forge/cli.py` and wire `tailor` to automatically invoke `verify_artifacts()`, display the summary table, and exit non-zero when `report.has_failures` per [contracts/cli-contract.md](./contracts/cli-contract.md)

### Tests for User Story 1

- [X] T008 [P] [US1] Add unit tests in `tests/test_verifier.py` covering grounding pass on a valid `TailoredResume`, failures on altered `basics` fields (ignoring extra keys on `MasterProfile.basics`), altered experience `company`/`role`/`dates`, cross-role tuple mixing, altered education `degree`/`institution`, and ungrounded `certifications`, plus `.docx` unrendered marker detection across body paragraphs, tables, headers, footers, and split XML runs

**Checkpoint**: User Story 1 MVP is complete — automatic grounding + template-tag verification works in `tailor` and unit tests pass.

---

## Phase 4: User Story 2 - Measure Job Description Keyword Coverage and Save a Markdown Report (Priority: P2)

**Goal**: Compute deterministic hybrid offline JD keyword coverage (matched, missing, percentage) and write `<output_stem>_report.md` (safe for multi-dot filenames) from `tailor` by default (`--report/--no-report`).

**Independent Test**: Running keyword coverage on a JD + `TailoredResume` returns accurate normalized matched/missing lists and percentage (including `C++`, `C#`, `.NET`, `Node.js`, `CI/CD`, multi-word terms, and empty-JD `None` / `N/A`); `<output_stem>_report.md` preserves multi-dot stems and `--no-report` suppresses file creation while keeping the Rich table.

### Implementation for User Story 2

- [X] T009 [US2] Implement hybrid offline JD keyword extraction (`extract_jd_keywords(jd_text: str, profile: MasterProfile | None = None) -> list[str]`) and boundary-safe coverage analysis (`compute_keyword_coverage(tailored: TailoredResume, jd_text: str, profile: MasterProfile | None = None) -> KeywordCoverageResult`) in `src/resume_forge/verifier.py`, combining the curated offline skill dictionary, `MasterProfile` `skills_pool`/`projects_pool` tech-stack terms, and technical token regex patterns (`C++`, `C#`, `.NET`, `Node.js`, `CI/CD`, filtered uppercase acronyms), populating `KeywordCoverageResult.jd_keywords`, `KeywordCoverageResult.matched_keywords`, `KeywordCoverageResult.missing_keywords`, and `KeywordCoverageResult.coverage_percent` per [data-model.md](./data-model.md) and [research.md](./research.md)
- [X] T010 [US2] Implement `report_path_for(output_path: Path) -> Path` (using `output_path.with_name(f"{output_path.stem}_report.md")` for multi-dot safety) and `write_markdown_report(report: VerificationReport, report_path: Path) -> Path` in `src/resume_forge/verifier.py` summarizing overall status, check table, grounding issues, template-tag findings, optional PDF page count, and matched/missing JD keywords per [contracts/cli-contract.md](./contracts/cli-contract.md)
- [X] T011 [US2] Wire `jd_text` into `verify_artifacts()` call inside `tailor` and add `--report / --no-report` (default `True`) to `resume-forge tailor` in `src/resume_forge/cli.py`, writing `<output_stem>_report.md` even when grounding fails so failures can be inspected per [contracts/cli-contract.md](./contracts/cli-contract.md)

### Tests for User Story 2

- [X] T012 [P] [US2] Extend `tests/test_verifier.py` with tests for hybrid JD keyword extraction and matching (including `C++`, `.NET`, `Node.js`, `CI/CD`, multi-word skills, substring non-matches like `Go` vs `good` and `Java` vs `JavaScript`, profile-missing JD skills, and empty-JD `None` percentage), `report_path_for()` multi-dot filenames, and `write_markdown_report()` content

**Checkpoint**: User Stories 1 and 2 work together cleanly — `tailor` prints keyword coverage and writes `<output_stem>_report.md` by default.

---

## Phase 5: User Story 3 - Export Optional PDF and Verify Single-Page Length (Priority: P3)

**Goal**: Provide pure-Python ATS-safe PDF rendering directly from `TailoredResume` via `reportlab` (zero LibreOffice / OS binaries) mirroring `templates/build_templates.py`, plus `pypdf`-based page counting with >1-page warnings (non-fatal by default, fatal under `--strict`).

**Independent Test**: `render_resume_pdf()` produces a valid single-column PDF matching the Phase 2 `.docx` layout with zero external OS binaries; `count_pdf_pages()` counts 1-page and multi-page PDFs accurately; `tailor --pdf` exports `<output_stem>.pdf`, reports page count in the Rich table and Markdown report, warns without failing on >1 page by default, and exits `1` under `--strict`.

### Implementation for User Story 3

- [X] T013 [P] [US3] Create `src/resume_forge/pdf.py` implementing `PDFExportError`, `PDFExportResult` (`PDFExportResult.output_path`, `PDFExportResult.page_count` per [data-model.md](./data-model.md)), custom single-line `RightAlignedRowFlowable` (tab-stop-equivalent right-aligned dates with zero layout tables), XML escaping via `xml.sax.saxutils.escape`, `render_resume_pdf(resume: TailoredResume, output_path: Path) -> PDFExportResult` rendering into an in-memory `BytesIO` buffer before writing to disk (so failed renders never leave truncated files) and mirroring `templates/build_templates.py` (US Letter, 0.5 in margins, `#111111`/`#334155`/`#555555`/`#CBD5E1` palette, Helvetica family, centered header, `renderer.format_skill_category()` labels, hanging bullet indents), and `count_pdf_pages(pdf_path: Path) -> int` using `pypdf.PdfReader`
- [X] T014 [US3] Add `--pdf` (default `False`) and `--strict` (default `False`) flags to `resume-forge tailor` in `src/resume_forge/cli.py`, invoking `render_resume_pdf()` when `--pdf` is set, passing `pdf_path`, `pdf_page_count`, and `strict` into `verify_artifacts()`, catching `PDFExportError` cleanly without traceback (exit `1`), and surfacing `WARN` vs `FAIL` for `>1` page per [contracts/cli-contract.md](./contracts/cli-contract.md)

### Tests for User Story 3

- [X] T015 [P] [US3] Create `tests/test_pdf.py` testing pure-Python PDF generation from `TailoredResume` (text extraction via `pypdf` verifying header, formatted skill labels, right-aligned dates, bullets, XML-special characters like `AT&T` and `<20ms`), 1-page `count_pdf_pages()`, multi-page (>1 page) detection, `VerificationReport` `WARN` (default) vs `FAIL` (`--strict`) semantics, and graceful `PDFExportError` on unwritable paths and corrupt/missing PDFs

**Checkpoint**: User Stories 1, 2, and 3 work cleanly — pure-Python `--pdf` export and page-count gating are verified offline.

---

## Phase 6: User Story 4 - Re-run Quality Checks Independently via `verify` (Priority: P4)

**Goal**: Add standalone `resume-forge verify <resume_json_or_docx>` CLI command supporting `--profile/-i`, `--jd`, `--pdf`, `--report/--no-report`, and `--strict` with sibling `.docx`/`.json` auto-discovery and zero LLM or network calls.

**Independent Test**: `CliRunner` tests run `resume-forge verify` on valid/invalid JSON and `.docx` fixtures (with and without sibling files, `--jd`, `--pdf`, `--report`, and `--strict`) verifying exact exit codes (`0` on pass/warn/skip, `1` on grounding/tag failure or `>1` page under `--strict`) with zero LLM imports or calls.

### Implementation for User Story 4

- [X] T016 [US4] Add the `verify` Typer command to `src/resume_forge/cli.py` accepting positional `resume_path`, `--profile/-i` (default `data/master_profile.json`), `--jd` (optional `.txt`/`.md`, loaded via `tailor.load_job_description(jd_path)`), `--pdf` (optional existing `.pdf`), `--report/--no-report` (default `False`), and `--strict` (default `False`), implementing sibling `.docx`/`.json` auto-discovery, explicit `SKIP` reporting when a `.docx` has no sibling `.json`, graceful error messages for missing/invalid inputs, Rich summary table output, optional Markdown report writing, and exit code `report.exit_code` per [contracts/cli-contract.md](./contracts/cli-contract.md)

### Tests for User Story 4

- [X] T017 [US4] Extend `tests/test_cli.py` with end-to-end `CliRunner` tests covering `tailor` automatic quality gate + `--report`/`--no-report` + `--pdf` + `--strict` + grounding failure exit code `1` (mocked LLM provider), `verify` on `.json` (pass, grounding fail, auto-discovered sibling `.docx` tag fail, `--jd`, `--pdf` 1-page / >1-page / `--strict`, `--report`), `verify` on standalone `.docx` (clean pass with `SKIP` grounding even under `--strict`, unrendered marker fail), and invalid/missing input error exits

**Checkpoint**: All four user stories are implemented and independently verified.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Verify code quality, offline suite cleanliness, git hygiene, and quickstart regression checks.

- [X] T018 Run `uv run ruff check .` and `uv run pytest` from repository root and resolve any lint, formatting, or test issues
- [X] T019 Verify `git status` confirms no personal data (`data/master_profile.json`, `jds/*`, `output/*`, `.env`) is staged or tracked and run quickstart smoke checks on `validate`, `render`, and `verify` against synthetic/example fixtures

---

## Dependencies & Execution Order

### Phase Dependencies
- **Setup (Phase 1)**: No dependencies — runs first (`T001`).
- **Foundational (Phase 2)**: Depends on Phase 1 — `T002` and `T003` can run in parallel.
- **US1 (Phase 3)**: Depends on Phase 2 (`T002`, `T003`). Delivers MVP.
- **US2 (Phase 4)**: Depends on Phase 2 (`T003`); integrates into `cli.py` after `T007`.
- **US3 (Phase 5)**: `T013` (`pdf.py`) depends only on Phase 1 (`T001`) and `renderer.format_skill_category()` — can run in parallel with Phase 2/3/4! `T014` integrates into `cli.py` after `T011`.
- **US4 (Phase 6)**: Depends on `T006`, `T009`, `T010`, `T013`, and `T014` (`verify` reuses shared helpers and `cli.py` table printer).
- **Polish (Phase 7)**: Depends on all desired user stories being complete.

### Parallel Opportunities
- `T002` (`renderer.py`) and `T003` (`verifier.py`) in Phase 2 touch distinct files.
- `T013` (`pdf.py`) and `T015` (`tests/test_pdf.py`) touch distinct files from `verifier.py` / `cli.py`.
- `T008` (`tests/test_verifier.py`) and `T015` (`tests/test_pdf.py`) can be written in parallel once their target modules exist.

---

## Parallel Example: Foundational + PDF Module

```bash
# Run in parallel after T001:
Task: "T002 Extract find_unrendered_marker_locations() in src/resume_forge/renderer.py"
Task: "T003 Create verifier data models in src/resume_forge/verifier.py"
Task: "T013 Create pure-Python ReportLab PDF renderer & pypdf counter in src/resume_forge/pdf.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)
1. Complete Phase 1 (`T001`) + Phase 2 (`T002`, `T003`).
2. Complete Phase 3 (`T004`–`T008`).
3. Confirm grounding + template-tag verification runs automatically on `tailor` with passing unit tests.

### Incremental Delivery
1. **MVP**: Phase 1 + Phase 2 + US1 (grounding + template integrity + Rich summary table).
2. **+ US2**: Hybrid JD keyword coverage + `<output_stem>_report.md` + `--report/--no-report`.
3. **+ US3**: Pure-Python `reportlab` PDF export + `pypdf` page counting + `--pdf` / `--strict`.
4. **+ US4**: Standalone `resume-forge verify` command + full `CliRunner` test coverage.
5. **Polish**: `uv run ruff check .`, `uv run pytest`, and git-hygiene verification.

---

## Notes

- Zero LibreOffice or external OS binaries anywhere in source or tests.
- Every constrained field from [data-model.md](./data-model.md) is cited explicitly in implementing tasks (`T003`, `T004`, `T005`, `T006`, `T009`, `T013`).
- `src/resume_forge/schema.py`, `src/resume_forge/tailor.py`, and `src/resume_forge/llm/*` remain untouched.


---

## Phase 8: Convergence

- [X] T020 Fix `extract_jd_keywords()` in `src/resume_forge/verifier.py` to mask already-matched compound/special spans (preventing sub-token inflation such as `CI`/`CD` from `CI/CD`, `NET` from `.NET`, `ASP`/`NET` from `ASP.NET`, and `UI`/`UX` from `UI/UX`), filter slash-pair halves against `_ACRONYM_STOPWORDS` (excluding `AND/OR`), and add regression assertions in `tests/test_verifier.py` per FR-004 (partial)
- [X] T021 Add `CliRunner` test coverage in `tests/test_cli.py` for `resume-forge tailor --pdf` when the generated PDF exceeds 1 page (default `WARN` exit `0` vs `--strict` `FAIL` exit `1`) per SC-005 (partial)
