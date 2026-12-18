# Feature Specification: ATS-Safe DOCX Template Generation and Deterministic Rendering

**Feature Branch**: `002-docx-template-render`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Build Phase 2 of resume-forge: programmatic ATS-safe single-column .docx template generation and deterministic rendering via a `render` CLI command. No LLM calls and no PDF export yet."

## Clarifications

### Session 2026-12-18

- Q: How should skill category keys (such as `android_core_and_ui`, `ai_llm_and_pipelines`, and `frameworks_and_libraries`) be formatted in the rendered resume document? → A: Format `snake_case` skill category keys into human-readable Title Case labels (preserving acronyms such as `UI`, `QA`, `API`, `KMP`, `AI`, `LLM`, `CI/CD`, `AWS`, `SDK`, and `AAOS` uppercase) during rendering while leaving the underlying JSON keys unchanged and preserving already-formatted keys as-is.
- Q: Where should optional candidate metadata (`target_role` and `languages_spoken`) appear in the `ats_classic.docx` template when present? → A: Show `target_role` as a subtitle beneath the candidate name, and show `languages_spoken` in the top contact block (omitting either if empty).
- Q: When unrendered template markers (such as `{{` or `{%`) are detected after rendering, what should happen to the `--output` file path? → A: Validate rendered document text in memory (or a temporary buffer) first and never write or overwrite `--output` if unrendered markers remain.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Render a Resume Document Directly via CLI (Priority: P1)

A candidate wants to convert either their master career profile (`data/master_profile.json` or an explicit file such as `data/master_profile.example.json`) or an already-tailored resume JSON into a polished, ATS-ready Word document (`.docx`) using the `resume-forge render` command, without configuring or calling any language model. The command accepts optional input, template, and output paths with sensible workspace defaults and produces a complete, readable resume document.

**Why this priority**: Deterministic offline rendering is the core deliverable of Phase 2; users must be able to generate a complete `.docx` resume from a validated profile immediately, independent of future AI tailoring or PDF conversion phases.

**Independent Test**: Can be fully tested by running `resume-forge render --input data/master_profile.example.json --output output/example.docx` (as well as with a tailored resume payload and default arguments), confirming exit code `0` and verifying the resulting `.docx` contains the expected resume sections with no unrendered template markers.

**Acceptance Scenarios**:

1. **Given** a valid master profile at `data/master_profile.example.json` and the generated template `templates/ats_classic.docx`, **When** the user runs `resume-forge render --input data/master_profile.example.json --output output/example.docx`, **Then** the command exits with code `0` and creates a valid `.docx` resume at `output/example.docx` containing the candidate's contact header, target role, summary, categorized skills, work experience bullets, default-included projects, default-included education, and certifications.
2. **Given** a valid master profile at `data/master_profile.json` and template at `templates/ats_classic.docx`, **When** the user runs `resume-forge render` with no flags, **Then** it reads `data/master_profile.json`, renders using `templates/ats_classic.docx`, writes to `output/resume.docx` (creating the output directory if needed), and exits with code `0`.
3. **Given** a valid `TailoredResume` JSON file, **When** the user runs `resume-forge render --input <tailored.json> --output <out.docx>`, **Then** the command renders all provided tailored sections directly without alteration and exits with code `0`.
4. **Given** a `MasterProfile` JSON input rendered without an LLM, **When** the system converts it for rendering, **Then** it deterministically selects the first available summary angle from `summary_pool`, includes all skill categories from `skills_pool`, includes all work experience roles and their ordered bullets, includes only projects and education entries marked `include_by_default`, and includes all certifications without inventing or modifying any factual claims.

---

### User Story 2 - Generate an ATS-Safe Single-Column Resume Template (Priority: P2)

A user or maintainer needs a standard, reproducible `.docx` resume template (`templates/ats_classic.docx`) generated programmatically from a repeatable build process rather than hand-edited in a word processor. The generated template follows strict Applicant Tracking System (ATS) readability rules—single-column flow, clean typography, narrow uniform margins, and distinct bold section headings with subtle bottom dividers—while exposing template placeholders aligned with the `TailoredResume` contract.

**Why this priority**: A programmatically built, ATS-safe template guarantees consistent layout, eliminates invisible word-processor artifacts or multi-column parsing failures, and makes template maintenance reproducible across environments.

**Independent Test**: Can be fully tested by running the template builder to regenerate `templates/ats_classic.docx` and inspecting the resulting `.docx` structure to verify 0.5-inch page margins, sans-serif typography (Calibri 10–10.5 pt body), single-column layout (zero multi-column tables, text boxes, or sidebars), bold section headers with bottom borders, and presence of all expected section placeholders.

**Acceptance Scenarios**:

1. **Given** a clean workspace, **When** the template generation process is executed, **Then** it produces `templates/ats_classic.docx` deterministically without errors.
2. **Given** the generated `templates/ats_classic.docx`, **When** its document structure and styles are inspected, **Then** it uses a strict single-column layout with zero multi-column tables, floating text boxes, or sidebars, sets all four page margins to 0.5 inches, uses Calibri at 10–10.5 pt for body text, and formats section headings in bold with subtle bottom borders.
3. **Given** the generated `templates/ats_classic.docx`, **When** inspected for data bindings, **Then** it includes structured placeholders covering candidate basics and links, target title/role, professional summary, categorized skills, work experience entries with bullet lists, optional projects, education, and certifications.

---

### User Story 3 - Detect Unrendered Placeholders and Invalid Inputs Safely (Priority: P3)

When rendering fails due to a missing template, corrupted template file, missing or invalid input profile, or leftover unrendered template markers in the generated document, the user receives clear, actionable error diagnostics and a non-zero exit code instead of silently receiving a broken or half-rendered resume.

**Why this priority**: Silent template bugs or missing fields can cause embarrassing unrendered `{{ ... }}` tags to appear in job applications; failing loudly protects candidate credibility.

**Independent Test**: Can be fully tested by invoking rendering with a missing template path, a corrupted/non-docx template file, a template containing an unresolvable variable or syntax marker, and invalid JSON input, confirming non-zero exit codes and clear error messages in every case.

**Acceptance Scenarios**:

1. **Given** a template path that does not exist or is not a valid `.docx` file, **When** the user runs `resume-forge render`, **Then** the command prints a clear error explaining the template problem and exits with a non-zero status code.
2. **Given** a template that leaves any unrendered template markers (such as `{{ ... }}` or `{% ... %}`) in the rendered document text, headers, footers, or tables, **When** rendering runs, **Then** the system detects the unrendered markers before writing to `--output`, leaves `--output` unwritten or untouched, raises a clear error identifying the unrendered markers, and exits with a non-zero status code.
3. **Given** an input JSON file that does not exist, contains malformed JSON, or fails validation against both `TailoredResume` and `MasterProfile`, **When** the user runs `resume-forge render`, **Then** the command displays clear validation diagnostics and exits with a non-zero status code.

---

### Edge Cases

- What happens when optional fields or sections are empty or omitted—such as empty `projects`, empty `education`, empty `certifications`, `company_context` set to `null`, project `link` set to `null`, `google_play_dev` set to `null`, empty `languages_spoken`, or `target_role` absent? Empty optional sections MUST be omitted entirely (no orphan section headers), and `null`/empty optional inline or subtitle fields MUST be skipped without extra separators, blank lines, or literal `"None"` text.
- What happens when a `MasterProfile` has an empty `summary_pool` (no summary angles available to pick)? Deterministic conversion MUST fail with a clear validation/conversion error rather than rendering an empty summary or placeholder.
- What happens when `MasterProfile` has `projects_pool` or `education` entries where `include_by_default` is `false`? Those entries MUST be excluded during direct `MasterProfile` rendering, while entries with `include_by_default: true` MUST be preserved in order.
- What happens when `resume-forge render` is run with the default `--output` (`output/resume.docx`) or a nested `--output` path whose parent directory does not yet exist? Parent directories MUST be created automatically before writing the file.
- What happens when `MasterProfile` or `TailoredResume` skill category keys use `snake_case` identifiers (such as `android_core_and_ui`, `ai_llm_and_pipelines`, or `android_testing_and_qa`)? Category labels MUST be formatted into clean human-readable Title Case labels during rendering (for example, `Android Core & UI`, `AI, LLM & Pipelines`, `Android Testing & QA`, preserving acronyms such as `UI`, `QA`, `API`, `KMP`, `AI`, `LLM`, `CI/CD`, `AWS`, `SDK`, and `AAOS` uppercase), while leaving the underlying JSON keys unchanged and keeping already-formatted category keys intact.
- What happens when unrendered template markers appear inside paragraphs, bullet lists, tables, headers, or footers? Post-render verification MUST inspect all document text surfaces so no unrendered `{{` or `{%` markers can slip through undetected.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST provide a repeatable template-generation process that programmatically creates `templates/ats_classic.docx`.
- **FR-002**: The generated `templates/ats_classic.docx` template MUST enforce an ATS-safe single-column layout containing zero multi-column tables, zero floating text boxes, and zero sidebars.
- **FR-003**: The generated `templates/ats_classic.docx` template MUST configure 0.5-inch page margins on all sides, use a clean sans-serif body font (Calibri, 10–10.5 pt), and style section headers in bold with subtle bottom borders.
- **FR-004**: The generated `templates/ats_classic.docx` template MUST define structured placeholders aligned with the `TailoredResume` schema covering: candidate basics (`name`, `location`, `email`, `phone`, `linkedin`, `github`, optional `google_play_dev`, and `languages_spoken` rendered in the top contact block when non-empty), `target_role` (rendered as a subtitle beneath the candidate name when non-empty), professional summary, categorized skills, work experience entries (role, company, optional company context, location, dates, and achievement bullets), optional projects (name, type, optional link, tech stack, summary), education entries (degree, institution, location, dates), and optional certifications.
- **FR-005**: The rendering component MUST accept a `TailoredResume` or convert a `MasterProfile` deterministically into a `TailoredResume` without invoking any LLM, and render it against a `.docx` template to produce an output `.docx` file.
- **FR-006**: When converting a `MasterProfile` into a `TailoredResume` for direct rendering, the system MUST deterministically select:
  - Target role from the first entry in `basics.target_titles` when non-empty.
  - Summary text from the first entry in `summary_pool` (recording its key as `summary_angle`).
  - All skill categories and skills from `skills_pool`, formatting `snake_case` category keys into human-readable Title Case display labels (preserving uppercase acronyms such as `UI`, `QA`, `API`, `KMP`, `AI`, `LLM`, `CI/CD`, `AWS`, `SDK`, and `AAOS`) during rendering while keeping underlying JSON keys unchanged.
  - All experience entries and all their bullets (preserving order) from `experience_pool`.
  - Only projects from `projects_pool` with `include_by_default` enabled.
  - Only education entries from `education` with `include_by_default` enabled.
  - All entries from `certifications`.
- **FR-007**: Before writing to the target output file, the renderer MUST inspect the rendered document content (including paragraphs, tables, headers, and footers) in memory or a temporary buffer and raise a clear error—without writing or overwriting `--output`—if any unrendered template markers (such as `{{ ... }}` or `{% ... %}`) remain.
- **FR-008**: The system MUST expose a `resume-forge render` CLI command accepting:
  - `--input` / `-i`: path to input JSON (a `MasterProfile` or `TailoredResume`), defaulting to `data/master_profile.json`.
  - `--template` / `-t`: path to `.docx` template, defaulting to `templates/ats_classic.docx`.
  - `--output` / `-o`: path for rendered `.docx` file, defaulting to `output/resume.docx`.
- **FR-009**: On missing or invalid input files, missing or invalid template files, conversion errors, or leftover unrendered template markers, `resume-forge render` MUST display clear, actionable error diagnostics and exit with a non-zero exit code.
- **FR-010**: On successful rendering, `resume-forge render` MUST create parent output directories if absent, write a valid `.docx` file to the target `--output` path, report the generated output location, and exit with code `0`.
- **FR-011**: Phase 2 MUST NOT perform any LLM API calls or local model inference and MUST NOT implement PDF export.

### Key Entities

- **ATS Resume Template (`templates/ats_classic.docx`)**: A single-column Word document layout containing styled sections and template placeholders matching the `TailoredResume` structure.
- **Master Profile Input (`MasterProfile`)**: The candidate's complete structured career record containing pools of summaries, skills, experiences, projects, education, and certifications.
- **Tailored Resume Payload (`TailoredResume`)**: The selected, render-ready resume representation containing a single summary, active skill categories, selected experience bullets, selected projects, included education, and certifications.
- **Rendered Resume Artifact (`.docx`)**: The final single-column Word document produced by combining a `TailoredResume` with a template and verified to contain zero unrendered template markers.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Executing the template builder generates `templates/ats_classic.docx` cleanly in under 5 seconds with zero errors and 100% adherence to single-column, 0.5-inch margin, and Calibri 10–10.5 pt layout rules.
- **SC-002**: Running `resume-forge render --input data/master_profile.example.json --output output/example.docx` exits with code `0` and produces a valid `.docx` file containing 0 unrendered `{{` or `{%` markers.
- **SC-003**: 100% of candidate sections present in `data/master_profile.example.json` (contact details, first summary angle, all 4 skill categories, both experience roles and their 5 bullets, the 1 default-included project, the 1 default-included education entry, and 1 certification) appear accurately in the rendered document, while non-default projects (`include_by_default: false`) are excluded.
- **SC-004**: Repeatedly rendering identical inputs with the same template produces identical document content and structure deterministically with zero external network or LLM calls.
- **SC-005**: 100% of tested error conditions (missing template, corrupted template, missing/invalid input JSON, and leftover unrendered template markers) fail cleanly with a non-zero exit code and human-readable error message.

## Assumptions

- `MasterProfile` and `TailoredResume` schemas established in Phase 1 (`001-profile-schema-validate`) are reused as the canonical input and render-ready contracts.
- Input JSON files passed to `resume-forge render --input` are distinguished automatically between `TailoredResume` and `MasterProfile` based on their top-level schema structure (validating strictly against the matched contract).
- When rendering directly from `MasterProfile`, "first summary angle" means the first key-value entry in `summary_pool` following standard JSON key insertion order; an empty `summary_pool` is treated as an invalid input for direct rendering.
- `snake_case` skill category keys from `skills_pool` or `TailoredResume.skills` are formatted into human-readable Title Case display labels (preserving acronyms such as `UI`, `QA`, `API`, `KMP`, `AI`, `LLM`, `CI/CD`, `AWS`, `SDK`, and `AAOS` uppercase, and turning `_and_` into `&` with comma-separated leading acronym groups such as `AI, LLM & Pipelines`) during rendering, while keeping the underlying JSON files unchanged and leaving pre-formatted category labels intact.
- PDF conversion (`--pdf` / LibreOffice or Word automation) and LLM-based bullet selection/tailoring remain deferred to later phases.
