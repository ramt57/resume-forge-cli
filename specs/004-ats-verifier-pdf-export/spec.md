# Feature Specification: Automated ATS Quality Gate, Grounding Verification & Optional PDF Export

**Feature Branch**: `004-ats-verifier-pdf-export`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Build Phase 4 of resume-forge: an automated quality gate / ATS verifier, anti-hallucination grounding checks, JD keyword coverage reporting, and optional PDF export with page-count verification. No batch mode or caching yet."

## Clarifications

### Session 2026-12-19

- Q: When a user passes `--pdf` to `resume-forge tailor` and LibreOffice (`soffice`) is not installed on `PATH`, should the command fail with a non-zero exit code or print a warning and still exit `0`? → A: Do not use LibreOffice or any external OS binary for PDF export. Generate PDFs directly from `TailoredResume` in pure Python (`reportlab`, added to `pyproject.toml`, via `src/resume_forge/pdf.py`) mirroring the Phase 2 `.docx` layout (single-column ATS-safe, centered header, right-aligned dates, formatted skill category labels via `format_skill_category()`, bullet indentation, 0.5 in margins), count generated pages directly, and warn if the PDF exceeds 1 page.
- Q: How should the verifier extract skill and technology keywords from a job description when computing the coverage percentage? → A: Hybrid offline extraction combining a curated tech/skill dictionary, all terms from `MasterProfile` (`skills_pool` and `projects_pool` tech stacks), and targeted technical token patterns (e.g., `C++`, `C#`, `.NET`, `Node.js`, `CI/CD`, uppercase acronyms).
- Q: Which non-grounding checks should cause a non-zero exit code when the user passes `--strict`? → A: PDF page count > 1 page only (grounding and unrendered template tags always fail in both default and `--strict` modes; JD keyword coverage is informational and skipped checks do not fail under `--strict`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Verify Factual Grounding and Document Integrity Automatically (Priority: P1)

A candidate who generates a tailored resume needs high confidence that no personal details, employers, roles, employment dates, degrees, institutions, or certifications were altered or fabricated during tailoring, and that the rendered `.docx` resume contains zero leftover template markup in its body, headers, or footers. Every run of `resume-forge tailor` automatically executes these quality checks, displays a compact pass/fail summary table, and fails with a non-zero exit code when any factual grounding mismatch or unrendered template marker is detected.

**Why this priority**: Preventing fabricated career facts and broken template artifacts from reaching recruiters directly protects the project's core integrity and ATS-safety guarantees.

**Independent Test**: Can be fully tested by verifying a valid tailored resume against its source master profile (confirming all checks pass with exit code `0`), then testing altered contact fields, companies, roles, employment dates, degrees, institutions, certifications, and a `.docx` containing unrendered template markers in body/header/footer text (confirming exact field paths/locations and mismatched values are reported and exit status is non-zero).

**Acceptance Scenarios**:

1. **Given** a `TailoredResume` whose `basics`, `experience` entries (`company`, `role`, `dates`), `education` entries (`degree`, `institution`), and `certifications` all match the source `MasterProfile`, and a rendered `.docx` with zero unrendered template markers, **When** verification runs, **Then** grounding and template-integrity checks report `PASS` and the command exits with code `0`.
2. **Given** a `TailoredResume` with any altered contact field in `basics`, or an experience entry whose `company`, `role`, or `dates` does not match an entry in `MasterProfile.experience_pool`, or an education entry whose `degree` or `institution` does not match `MasterProfile.education`, or a certification absent from `MasterProfile.certifications`, **When** verification runs, **Then** the grounding check reports `FAIL`, lists the exact field path and mismatched value(s), and exits with a non-zero code.
3. **Given** a rendered `.docx` document containing any unrendered template markers (`{{`, `}}`, `{%`, or `%}`) in its body paragraphs, tables, headers, or footers, **When** template-tag integrity verification runs, **Then** the check reports `FAIL` identifying where the marker(s) were found and exits with a non-zero code.
4. **Given** a user runs `resume-forge tailor <jd_path>`, **When** tailoring and rendering complete, **Then** the quality gate runs automatically, prints a compact pass/fail summary table (grounding, unrendered tags, page count, keyword coverage %), and preserves existing `validate`, `render`, and `tailor` workflows.

---

### User Story 2 - Measure Job Description Keyword Coverage and Save a Markdown Report (Priority: P2)

A candidate wants quick visibility into how well their tailored resume aligns with a target job description—seeing which skill and technology keywords were matched, which ones are missing, and the overall coverage percentage—both in the terminal summary and in a persisted Markdown report saved alongside the generated resume.

**Why this priority**: Actionable keyword-coverage feedback helps candidates decide whether to tweak their profile or review missing skills before submitting an application, without requiring another model call.

**Independent Test**: Can be fully tested with a sample job description and tailored resume by verifying normalized skill/technology keyword extraction, accurate matched/missing sets, coverage percentage calculation, and generation of `<output_stem>_report.md` (including multi-dot output filenames) containing pass/fail checks, grounding status, optional page count, and matched vs. missing keywords.

**Acceptance Scenarios**:

1. **Given** a target job description and a `TailoredResume`, **When** keyword coverage analysis runs, **Then** the system extracts normalized skill and technology keywords from the job description, compares them against the resume's skills, summary, experience bullets, and projects, and computes matched keywords, missing keywords, and coverage percentage.
2. **Given** a user runs `resume-forge tailor <jd_path>` with default reporting enabled (`--report`), **When** the command completes, **Then** a concise Markdown report is saved alongside the output resume at `<output_stem>_report.md` summarizing check pass/fail statuses, grounding findings, PDF page count (when a PDF was generated), and matched vs. missing JD keywords.
3. **Given** a user runs `resume-forge tailor <jd_path> --no-report`, **When** the command completes, **Then** the terminal quality-gate summary table is still displayed, but no Markdown report file is written to disk.
4. **Given** an output resume path containing multiple dots (such as `output/acme.sr.android.resume.docx`), **When** the report filename is derived, **Then** the report path is cleanly formed next to the output file (e.g., `output/acme.sr.android.resume_report.md`) without truncating the base name at the first dot.

---

### User Story 3 - Export Optional PDF and Verify Single-Page Length (Priority: P3)

A candidate ready to submit an application wants the option to render the tailored resume directly to a clean, single-column, ATS-safe `.pdf` matching the `.docx` layout—without installing LibreOffice or any external OS binary—and verify that the resume fits on a single page. If the generated PDF exceeds 1 page, the user sees a clear warning (or a non-zero exit when strict mode is enabled).

**Why this priority**: Pure-Python PDF export and page-count verification complete the end-to-end submission workflow with zero external OS prerequisites and deterministic cross-platform formatting.

**Independent Test**: Can be fully tested by rendering a valid `TailoredResume` directly to `.pdf` without any external OS binaries, confirming the PDF is created with ATS-safe single-column text mirroring the `.docx` layout (centered header, right-aligned dates, formatted skill category labels, bullet indentation, 0.5 in margins), confirming page count is measured accurately, and confirming PDFs with more than 1 page emit a warning (exit `0` by default, non-zero under `--strict`).

**Acceptance Scenarios**:

1. **Given** a valid `TailoredResume`, **When** the user runs `resume-forge tailor <jd_path> --pdf`, **Then** the resume is rendered directly to a `.pdf` alongside the `.docx` using pure Python (zero external OS binaries) mirroring the Phase 2 `.docx` layout (centered header, right-aligned dates, formatted skill category labels, bullet indentation, 0.5 in margins), its page count is measured and reported in the summary table and Markdown report, and a 1-page PDF reports `PASS`.
2. **Given** the generated PDF exceeds 1 page, **When** `--strict` is not set, **Then** the system emits a clear warning about exceeding 1 page, records the page count in the summary table and report, and does not fail the command solely due to page count; **When** `--strict` is set, **Then** the command exits with a non-zero code.
3. **Given** a clean environment with no LibreOffice or external PDF converter installed, **When** the user passes `--pdf`, **Then** PDF export succeeds identically without relying on any system-level binary.
4. **Given** a user runs `resume-forge tailor <jd_path>` without `--pdf`, **When** the command runs, **Then** no PDF file is generated and the page-count row in the summary indicates it was not run (`N/A` / skipped).

---

### User Story 4 - Re-run Quality Checks Independently via `verify` (Priority: P4)

A candidate who manually edits a saved tailored resume JSON, re-renders a `.docx`, or exports a PDF later wants to re-run grounding checks, template-tag verification, JD keyword coverage, and PDF page-count checks independently—without calling an LLM or regenerating the resume.

**Why this priority**: Decoupled verification lets users validate hand-edited outputs and integrate quality checks into local scripts or CI pipelines with fast, zero-cost, offline execution.

**Independent Test**: Can be fully tested by running `resume-forge verify <resume_json_or_docx>` against valid and invalid JSON and `.docx` fixtures with optional `--profile/-i`, `--jd`, and `--pdf`, confirming the summary table prints and exit codes are `0` on pass and non-zero on grounding or template-tag failures (or >1 page with `--strict`).

**Acceptance Scenarios**:

1. **Given** a saved tailored resume JSON file and a master profile, **When** the user runs `resume-forge verify <resume.json> --profile <master_profile.json> --jd <jd_path>`, **Then** the command validates grounding against the master profile, computes JD keyword coverage, checks template-tag integrity if a corresponding `.docx` exists alongside the JSON, prints the compact pass/fail summary table, and exits `0` when all blocking checks pass (or non-zero if grounding or template-tag checks fail).
2. **Given** a rendered `.docx` file, **When** the user runs `resume-forge verify <resume.docx>`, **Then** the command inspects body text, tables, headers, and footers for unrendered template markers, runs grounding and keyword checks if a matching sibling `.json` exists (otherwise clearly marks grounding as skipped/not applicable), prints the summary table, and exits non-zero if any unrendered marker is found.
3. **Given** an existing `.pdf` path passed via `--pdf <resume.pdf>`, **When** `resume-forge verify` runs, **Then** the command counts the PDF pages, includes page count in the summary table, warns if page count exceeds 1, and exits non-zero only if `--strict` is set (or another blocking check fails).
4. **Given** `--profile/-i` is omitted on `resume-forge verify`, **When** the command runs, **Then** it defaults to `data/master_profile.json`.

---

### Edge Cases

- **Unrendered markers in non-body document regions**: Template markers split across formatting runs or placed inside headers, footers, or nested tables MUST still be detected when inspecting a `.docx` file.
- **Duplicate company names with different roles or dates**: Grounding MUST match each experience entry against a single consistent entry in `MasterProfile.experience_pool` (company, role, and dates matching the *same* source role), not mix fields from different roles.
- **Whitespace or trailing punctuation normalization**: Grounding comparisons MUST enforce exact verbatim equality for `basics` contact fields and exact trimmed-string matching for experience `company`/`role`/`dates`, education `degree`/`institution`, and `certifications` (no silent fuzzy matching that hides altered dates or titles).
- **Empty or symbol-heavy job descriptions**: If a JD yields zero extractable skill/technology keywords, keyword coverage MUST handle division-by-zero safely (reporting `N/A` with 0 total keywords) without crashing.
- **Multi-dot filenames**: Output paths such as `john.doe.v2.resume.docx` MUST yield report paths like `john.doe.v2.resume_report.md` (preserving the full stem before the final suffix).
- **Special-character technology keywords**: Keywords such as `C++`, `C#`, `.NET`, `Node.js`, `CI/CD`, `REST`, `SQL`, and `Jetpack Compose` MUST be matched cleanly without false negatives from naive word-boundary splitting or false positives from short substrings (e.g., matching `Go` inside `good` or `SQL` inside `MySQL` incorrectly when distinct).
- **Missing or unreadable input files**: Missing profile JSON, missing resume JSON/DOCX, invalid JSON schema, missing JD file, or unreadable/corrupt PDF file MUST produce a clear, user-friendly error message and non-zero exit code without raw tracebacks.
- **PDF rendering failure**: If PDF generation fails due to an invalid output path or unwritable destination directory, the system MUST print a clear, user-friendly error message without a raw traceback and avoid leaving a partial PDF file behind.
- **Strict mode vs. default page-count warning**: Grounding failures and unrendered template markers MUST always exit non-zero in both default and `--strict` modes. Exceeding 1 page in a generated or verified PDF MUST warn by default (exit `0` if all blocking checks pass) and MUST exit non-zero when `--strict` is specified. JD keyword coverage is informational only, and skipped checks (e.g., verifying a standalone `.docx` with no sibling `.json`) do not fail under `--strict`.
- **Grounding failure on `tailor`**: Even when `tailor` produces a schema-valid `TailoredResume`, if grounding or template-tag checks fail, the command MUST print the diagnostic summary table, write the report (when `--report` is enabled) so the user can inspect failures, and exit with a non-zero code.
- **No LLM calls in `verify`**: Standalone `resume-forge verify` MUST never invoke an LLM provider or require network access or API keys.
- **Out-of-scope features**: Batch processing across multiple JDs and prompt/response caching remain excluded from this phase.
- **Extra keys on `MasterProfile.basics`**: Comparing `TailoredResume.basics` against `MasterProfile.basics` compares the canonical contact fields (ignoring any extra undocumented keys allowed on `MasterProfile.basics`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST inspect rendered `.docx` files for unrendered template markers (`{{`, `}}`, `{%`, `%}`) across body paragraphs, table cells, headers, and footers, reporting each marker occurrence and its document location.
- **FR-002**: System MUST verify factual grounding of a `TailoredResume` against its source `MasterProfile` and assert that:
  - All canonical contact fields in `basics` match `MasterProfile.basics` verbatim.
  - Every `experience` entry's `(company, role, dates)` tuple matches an entry in `MasterProfile.experience_pool`.
  - Every `education` entry's `(degree, institution)` tuple matches an entry in `MasterProfile.education`.
  - Every entry in `certifications` matches an entry in `MasterProfile.certifications`.
- **FR-003**: When any grounding assertion fails, the system MUST report the exact field path (e.g., `basics.phone`, `experience[0].dates`, `education[1].degree`, `certifications[0]`) and the mismatched value(s), and exit with a non-zero status code.
- **FR-004**: System MUST extract normalized skill and technology keywords from a job description using a deterministic hybrid offline strategy—combining a curated tech/skill dictionary, all terms from `MasterProfile` (`skills_pool` and `projects_pool` tech stacks when available), and targeted technical token patterns (e.g., `C++`, `C#`, `.NET`, `Node.js`, `CI/CD`, uppercase acronyms)—and compare them against the `TailoredResume` text (skills, summary, experience bullets, and projects) to compute matched keywords, missing keywords, and coverage percentage.
- **FR-005**: System MUST support writing a concise Markdown quality report alongside the resume (`<output_stem>_report.md`, derived cleanly even for multi-dot filenames) summarizing overall pass/fail checks, grounding findings, template-tag integrity status, PDF page count (when a PDF is available), and matched vs. missing JD keywords with coverage percentage.
- **FR-006**: System MUST provide optional pure-Python PDF export (`--pdf`) that renders a `TailoredResume` directly to a deterministic, single-column, ATS-safe `.pdf` without LibreOffice or any external OS binary, mirroring the Phase 2 `.docx` layout (centered header, right-aligned dates, formatted skill category labels matching `.docx` rendering, bullet indentation, and 0.5 in margins).
- **FR-007**: System MUST count pages in any exported or provided PDF file; when the PDF exceeds 1 page, the system MUST emit a clear warning while keeping the exit code `0` by default unless `--strict` is enabled. `--strict` applies strictly to PDF page count (>1 page); grounding and unrendered template markers always fail in both default and `--strict` modes, while keyword coverage remains informational and skipped checks do not trigger failure.
- **FR-008**: System MUST extend `resume-forge tailor` with `--pdf` (default `False`), `--report/--no-report` (default `True`), and `--strict` (default `False`). After tailoring and rendering, `tailor` MUST automatically run the quality gate, optionally export the PDF, save `<output_stem>_report.md` when `--report` is active, print a compact pass/fail summary table, and exit non-zero on grounding failure, template-tag failure, PDF export error when requested, or >1 page under `--strict`.
- **FR-009**: System MUST expose a standalone `resume-forge verify <resume_json_or_docx>` CLI command accepting `--profile/-i` (default `data/master_profile.json`), optional `--jd <jd_path>`, optional `--pdf <pdf_path>`, optional `--report/--no-report` (default `False` on `verify`), and `--strict` (default `False`). It MUST run without requiring LLM configuration or network access and print the same compact pass/fail summary table.
- **FR-010**: For `resume-forge verify`, when given a `.docx` without a matching sibling `.json`, template-tag integrity (and optional PDF page count) MUST run while grounding and JSON-based keyword checks are explicitly reported as skipped/not applicable (rather than silently passed). When given a `.json` with a matching sibling `.docx`, template-tag checks MUST run against that `.docx` automatically.
- **FR-011**: System MUST print a compact, readable pass/fail summary table at the end of both `tailor` and `verify` showing status and details for grounding, unrendered template tags, PDF page count, and JD keyword coverage percentage.
- **FR-012**: System MUST preserve existing `validate`, `render`, and `tailor` workflows unchanged (aside from the new automatic quality gate, reporting, and optional PDF export on `tailor`), MUST keep personal data and generated output files excluded from Git, and MUST exclude batch mode and caching from this phase.
- **FR-013**: Automated verification (including PDF export and page-count checks) MUST execute completely offline with zero live network calls and zero external OS binary dependencies.

### Key Entities *(include if feature involves data)*

- **Verification Report / Result**: Structured outcome of running the quality gate against a tailored resume, optional `.docx`, optional job description, and optional `.pdf`. Contains individual check statuses (`PASS`, `WARN`, `FAIL`, `SKIP`), grounding mismatch items, unrendered template marker findings, keyword coverage metrics, and PDF page count.
- **Grounding Issue**: A single factual discrepancy between a tailored resume and its source master profile, recording the exact field path, expected constraint or source context, and the mismatched value found.
- **Keyword Coverage Result**: Summary of job-description alignment consisting of the normalized JD keyword set, matched keywords, missing keywords, and coverage percentage (or `N/A` if no keywords are extracted).
- **PDF Export Result**: Outcome of rendering a `TailoredResume` directly to `.pdf` (output path and page count on success, or clear error reason on failure).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of tested grounding violations (altered contact basics, experience company, role, dates, education degree, institution, and certifications) are detected with exact field paths and cause a non-zero exit code.
- **SC-002**: 100% of unrendered template markers (`{{`, `}}`, `{%`, `%}`) placed in `.docx` body text, tables, headers, or footers are detected and cause a non-zero exit code.
- **SC-003**: Users running `resume-forge tailor` with default options automatically receive a terminal pass/fail summary table and a companion `<output_stem>_report.md` report with matched/missing JD keywords and coverage percentage in a single command invocation.
- **SC-004**: Users running `resume-forge verify` can re-verify any saved tailored resume JSON or `.docx` (plus optional JD and PDF) completely offline with zero LLM calls and deterministic exit codes (`0` on pass, non-zero on blocking failures).
- **SC-005**: When `--pdf` is requested, a single-column ATS-safe PDF matching the `.docx` layout is generated deterministically with zero external OS binaries; when a generated or verified PDF exceeds 1 page, a warning is always emitted (non-fatal by default, fatal under `--strict`).
- **SC-006**: 100% of automated lint and unit/integration checks pass offline without external network access or any external OS PDF converter installed.

## Assumptions

- **Report filename convention**: For an output resume `<dir>/<name>.docx` (including multi-dot names such as `<dir>/acme.sr.android.docx`), the companion report is written to `<dir>/<name>_report.md` by combining the full stem before the final suffix with `_report.md`.
- **Single-page target**: A 1-page resume is the default length target for `resume-forge`; 2 or more pages trigger a warning by default and fail only under `--strict`.
- **Grounding scope**: Exact matching enforces verbatim equality for `basics` contact fields, exact matching for `(company, role, dates)` on `experience`, exact matching for `(degree, institution)` on `education`, and exact string membership for `certifications`. Bullet-level paraphrasing/tightening remains allowed by design (consistent with tailoring rules).
- **Keyword extraction approach**: JD keyword extraction uses deterministic, offline, hybrid extraction combining a curated skill/technology dictionary, `MasterProfile` skill and project tech-stack terms, and targeted technical token patterns (no external API or LLM call), ensuring reproducible coverage scores while catching both profile-known and profile-missing JD skills.
- **PDF export backend**: PDF generation and page counting run entirely in pure Python with zero external OS binaries (no LibreOffice / `soffice` dependency). Layout mirrors the Phase 2 `.docx` template conventions (0.5 in margins, centered header, right-aligned dates, formatted skill category labels, indented bullets, single-column ATS-safe flow).
- **No batch mode or caching**: Multi-JD batch processing and LLM/JD caching are intentionally deferred to a later phase.
- **Sibling file discovery in `verify`**: When `verify` receives `foo.json`, it checks for `foo.docx` in the same directory for template-tag inspection; when it receives `foo.docx`, it checks for `foo.json` in the same directory for grounding and keyword inspection.
- **Privacy & Git hygiene**: All generated reports (`output/*_report.md`) and PDFs (`output/*.pdf`) stay within the ignored `output/` directory (or user-selected path) and must never cause personal data to be committed.
