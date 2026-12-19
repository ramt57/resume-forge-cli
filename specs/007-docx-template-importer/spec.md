# Feature Specification: Sample DOCX Template Importer

**Feature Branch**: `007-docx-template-importer`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Build Phase 7 of resume-forge: a `.docx` template importer (`import-template`) that converts a user-supplied sample resume `.docx` into a reusable, ATS-validated `docxtpl` template with Jinja2 placeholders matching `TailoredResume`. No PDF auto-conversion, no external OS binaries, and no changes to existing templates."

## Clarifications

### Session 2026-12-19

- Q: When a user enables `--provider local` or `--provider gemini` to help map unconventional sections, what sample resume content may be sent to the model? → A: Send full unredacted sample paragraph text to whichever provider the user selects for maximum classification context.
- Q: When a sample `.docx` contains ATS-hostile elements such as tables or text boxes and the user passes `--force`, how should the importer handle the content inside those elements? → A: Preserve the table/text-box structure, map recognized sections inside it to placeholders, and strip unmapped sample text with a warning.
- Q: When a user explicitly passes `--provider local` or `--provider gemini`, when should the importer call the model? → A: Always invoke the LLM to classify the full document structure, falling back to offline heuristics only if the call fails or fails validation.
- Q: When a sample resume header omits optional contact fields (such as LinkedIn, GitHub, target role, or spoken languages), what should the generated template header include? → A: Map only the contact fields detected in the sample header (matching the sample's line count and layout), omitting undetected optional placeholders.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Import a Clean Sample Resume Into a Reusable Template Offline (Priority: P1)

A candidate who already likes the visual styling of an existing single-column resume document wants to turn it into a reusable `resume-forge` template without manually editing placeholder tags or writing code. By running `resume-forge import-template <sample_docx>` with zero network access or AI configuration, the tool inspects the sample's visual formatting and section structure, replaces sample text with canonical resume placeholders, verifies the template renders cleanly against the bundled example profile, saves the new template safely, and prints a concise summary along with the exact command to test it.

**Why this priority**: Offline, deterministic sample-to-template conversion is the core value of Phase 7, enabling users to bring their preferred typography, spacing, colors, margins, and alignment while preserving full offline reliability and repeatability.

**Independent Test**: Can be fully tested offline with a clean synthetic sample `.docx` containing standard resume sections and distinctive styling (font family, sizes, colors, alignment, margins, spacing), verifying that the command exits `0`, writes a reusable template defaulting to `templates/<sample_stem>.docx` (or the `--output` path), preserves key formatting, renders `data/master_profile.example.json` cleanly with zero unrendered markers, and prints detected sections, mapped tags, and the test command.

**Acceptance Scenarios**:

1. **Given** a clean single-column sample `.docx` containing a header/contact block, summary, skills, experience, projects, education, and certifications with custom font family, sizes, colors, alignment, margins, and spacing, **When** the user runs `resume-forge import-template sample.docx` without `--provider`, **Then** zero external model calls occur, the tool detects all sections deterministically, replaces sample content with canonical placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`), keeps one styled prototype block per repeating section wrapped in loop markers, passes the in-memory self-check against `data/master_profile.example.json` with zero unrendered markers, writes `templates/sample.docx` atomically, prints a concise summary with detected sections, mapped tags, and `uv run resume-forge render --template templates/sample.docx`, and exits with code `0`.
2. **Given** a clean sample `.docx` and an explicit `--output templates/custom.docx` (or `-o templates/custom.docx`), **When** the user runs `resume-forge import-template sample.docx --output templates/custom.docx`, **Then** the validated template is written to `templates/custom.docx`, the summary reports `uv run resume-forge render --template templates/custom.docx`, and running `resume-forge render --input data/master_profile.example.json --template templates/custom.docx --output output/test_custom.docx` succeeds with zero unrendered placeholders and preserves key formatting properties (font, alignment, margins).
3. **Given** a clean sample `.docx` that omits one or more optional sections (such as projects or certifications) or optional header contact fields (such as LinkedIn, GitHub, target role, or spoken languages), **When** `import-template` runs, **Then** only the detected sections and header contact fields are mapped and styled (preserving the sample's visual line count and layout without inventing phantom sections or extra header lines), optional detected fields and sections are guarded so missing profile fields omit cleanly without orphaned headers or literal `None`, and the template still passes the self-check against `data/master_profile.example.json`.

---

### User Story 2 - Enforce ATS-Safety Warnings and Safe Output Protection (Priority: P2)

A user importing a sample resume that contains layout structures hostile to Applicant Tracking Systems (such as tables, multi-column layouts, floating text boxes, or sidebars)—or accidentally targeting an existing template path—must be protected from silently generating broken, non-ATS-safe, or overwritten templates. By default, the importer warns clearly and refuses to write the output file; users who intentionally accept ATS layout warnings or want to replace an existing file can opt in explicitly with `--force`.

**Why this priority**: Guarding against silent overwrites and ATS-breaking layouts protects users' existing templates (including bundled templates) and upholds deterministic ATS-safe formatting standards.

**Independent Test**: Can be fully tested offline with synthetic `.docx` samples containing a table or text box and with a pre-existing output file, verifying exit code `1` and no file written/modified without `--force`, and verifying clear warnings plus atomic overwrite/write when `--force` is supplied (while broken templates that fail rendering or leave unrendered markers are still rejected even with `--force`).

**Acceptance Scenarios**:

1. **Given** a sample `.docx` containing ATS-hostile elements (such as a table, multi-column table, text box, sidebar, or multi-column page layout), **When** the user runs `resume-forge import-template sample.docx --output templates/risky.docx` without `--force`, **Then** the tool detects and reports specific ATS-safety warnings, refuses to write `templates/risky.docx`, leaves no partial file on disk, and exits with code `1`.
2. **Given** the same ATS-warning sample `.docx`, **When** the user passes `--force`, **Then** the tool still displays the ATS-safety warnings clearly, preserves the table/text-box structure while mapping recognized sections inside it to placeholders and stripping unmapped sample text with a warning, runs the in-memory render and unrendered-marker self-check, writes `templates/risky.docx` atomically only if the self-check passes, prints the summary and test command, and exits with code `0`.
3. **Given** an existing file already present at the target output path (including bundled templates such as `templates/ats_classic.docx` or `templates/ats_modern.docx`), **When** the user runs `import-template` without `--force`, **Then** the command refuses to overwrite the existing file, leaves its bytes completely unchanged, reports how to re-run with `--force` or pick another `--output`, and exits with code `1`.
4. **Given** an existing file at the target output path and a valid sample `.docx`, **When** the user runs `import-template` with `--force`, **Then** the existing file is atomically replaced after self-check validation passes and the command exits with code `0`.
5. **Given** an invalid input path—missing file, directory, non-`.docx` file, or corrupted/unreadable `.docx` archive—**When** the user runs `resume-forge import-template <bad_path>`, **Then** the command reports a clear, user-friendly error message, writes no output file, and exits with code `1`.

---

### User Story 3 - Handle Unconventional Layouts With Optional AI-Assisted Mapping (Priority: P3)

A candidate whose sample resume uses non-standard headings (such as "Career Journey", "Core Competencies", or "Selected Wins") or ambiguous layout structure wants optional help classifying those sections accurately by passing `--provider local` or `--provider gemini` (with an optional `--model` override). If the configured provider is unreachable, unconfigured, or returns invalid or unsafe mapping output, the importer degrades gracefully back to deterministic offline heuristic mapping with a clear warning instead of aborting the user's workflow.

**Why this priority**: Optional assisted mapping improves accuracy on real-world, unconventional sample resumes while keeping the tool strictly offline-first and resilient to unavailable or misbehaving model endpoints.

**Independent Test**: Can be fully tested offline using a synthetic sample `.docx` with unconventional section labels and a mocked provider backend (covering both a valid structured mapping response and failure/invalid-tag fallback responses), confirming zero live network calls, accurate mapping on success, clean warning + heuristic fallback on failure, and non-zero exit for invalid `--provider` values or `--model` without `--provider`.

**Acceptance Scenarios**:

1. **Given** a sample `.docx` (including one with unconventional section headings) and `--provider local` (or `--provider gemini`, optionally paired with `--model <name>`), **When** `import-template` runs and the provider returns a valid mapping referencing only existing document elements and supported canonical resume placeholders, **Then** the importer invokes the provider to classify the full document structure, applies the validated mapping, preserves original visual formatting, passes the in-memory self-check, writes the output template atomically, and reports the mapped sections and tags.
2. **Given** the user passes `--provider local` or `--provider gemini`, **When** the provider is unavailable (missing credentials, unreachable endpoint, timeout) or returns invalid/malformed output or unknown placeholder names, **Then** the importer emits a clear warning explaining why assisted mapping was skipped, falls back automatically to deterministic offline heuristic mapping, and completes normally if heuristic mapping produces a valid template.
3. **Given** the user passes an unsupported `--provider` value (anything other than `local` or `gemini`) or passes `--model` without `--provider`, **When** `import-template` runs, **Then** the command stops immediately with a clear error message and exits with code `1`.

---

### User Story 4 - Discover Usage & Placeholder Contract in Documentation (Priority: P4)

A user reading the repository `README.md` wants to quickly learn how to invoke `import-template` with its flags and see the top-level placeholders supported by custom `resume-forge` templates without digging into source files.

**Why this priority**: Clear, concise documentation makes template importing self-service and helps users inspect or manually tweak their generated templates.

**Independent Test**: Can be verified by checking that `README.md` includes a concise `import-template` entry in the CLI command reference and a "Create Your Own Template" note listing all eight top-level placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`).

**Acceptance Scenarios**:

1. **Given** a user opens the root `README.md`, **When** they inspect the CLI command reference, **Then** they find an `import-template` section showing the positional `<sample_docx>` argument, key flags (`--output/-o`, `--provider/-p`, `--model/-m`, `--force`), and a copy-paste example.
2. **Given** a user wants to create or customize a template manually, **When** they read the "Create Your Own Template" note in `README.md`, **Then** it lists all eight top-level placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`).

---

### User Story 5 - Preserve All Existing Commands and Bundled Templates (Priority: P5)

Existing users running `init`, `validate`, `render`, `tailor`, `verify`, and `batch`—and relying on the bundled `templates/ats_classic.docx` and `templates/ats_modern.docx` templates—continue working with zero regressions or changes to existing templates.

**Why this priority**: Phase 7 is strictly additive and must preserve stability across all prior phases.

**Independent Test**: Can be fully tested by running the full offline quality-check and automated test suite, plus confirming both bundled templates remain unmodified.

**Acceptance Scenarios**:

1. **Given** Phase 7 is added to `resume-forge`, **When** existing commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) and bundled templates (`templates/ats_classic.docx`, `templates/ats_modern.docx`) are used, **Then** all existing behavior, flags, outputs, and bundled templates remain completely intact with zero regressions.

---

### Edge Cases

- **Missing, directory, non-`.docx`, or corrupt input**: Passing a path that does not exist, points to a directory, lacks a `.docx` extension (case-insensitive check), is empty, is password-protected/encrypted, or is not a valid readable `.docx` archive MUST fail cleanly with a clear error message and exit code `1`, creating no output file.
- **Zero recognizable resume sections**: If the sample `.docx` is blank or contains only unrelated prose with zero recognizable resume sections (both offline and after any optional assisted mapping), the importer MUST fail cleanly with exit code `1` instead of writing a useless or empty template.
- **Sample with unmapped extra sections**: If a sample resume contains sections that do not map to the canonical resume contract (such as "Volunteer Work", "Publications", or "Interests"), those unmapped sections MUST be omitted from the generated template (preventing personal sample text from leaking into a reusable template) and listed clearly as skipped/unrecognized in the summary output.
- **Personal data hygiene in templates and summaries**: The importer MUST never modify the input sample file, MUST replace detected sample content with placeholders, and MUST avoid printing full raw sample body paragraphs (like personal email, phone, or work history text) in the terminal summary.
- **Literal braces in sample text**: If a sample resume accidentally contains `{{`, `}}`, `{%`, or `%}` in text, leftover template markers MUST be caught by the unrendered-marker self-check and prevented from silently slipping into a validated template.
- **Missing or empty parent directories for `--output`**: When `--output path/to/new/custom.docx` points to nested directories that do not yet exist, parent directories MUST be created only when committing the validated output atomically—so failed imports leave no empty directories, partial files, or leftover temporary files behind.
- **Self-check failure even with `--force`**: Passing `--force` allows overwriting an existing output file and writing despite ATS layout warnings, but MUST NOT bypass a failing render self-check or unrendered template markers. A template that fails to render or contains unrendered markers MUST never be written.
- **Multiple sample experience/project/education/certification entries**: When a sample resume lists multiple jobs, projects, degrees, skills lines, or certifications, the importer MUST preserve only **one** styled prototype block per repeating section wrapped in loop markers (`{% for ... %}` / `{% endfor %}`) rather than duplicating placeholders for each sample item.
- **Header variations**: Sample headers may place contact details on one pipe-separated line, multiple centered/left-aligned lines, or omit optional items like LinkedIn, GitHub, target role, secondary portfolio link, or spoken languages. Detected header alignment, name emphasis, font, size, and color MUST be preserved, and only contact fields detected in the sample header are mapped (preserving its visual line count and layout), while detected optional fields remain safely guarded.
- **Duplicate/ambiguous section headings**: Headings with common aliases (e.g., "Professional Summary" / "About" / "Profile", "Technical Skills" / "Core Competencies", "Work Experience" / "Employment History", "Academic Background", "Licenses & Certifications") MUST be recognized deterministically offline. When a document has repeated occurrences of the same section type, handling must be deterministic and must never produce duplicate conflicting loops or unrendered tags.
- **Scope exclusions**: PDF auto-conversion, external OS binaries (such as LibreOffice, LaTeX, or headless browsers), and modifications to `templates/ats_classic.docx`, `templates/ats_modern.docx`, or `templates/build_templates.py` are strictly out of scope.
- **Bundled template protection**: Default output resolution `templates/<sample_stem>.docx` automatically refuses to overwrite `templates/ats_classic.docx` or `templates/ats_modern.docx` unless the user explicitly passes `--force`.
- **Bundled example profile missing**: If `data/master_profile.example.json` is absent from the current working directory and no package-bundled example profile is available for the self-check, the importer MUST fail cleanly with a clear error message and exit code `1`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a `resume-forge import-template <sample_docx>` CLI command accepting:
  - positional argument `sample_docx` (required path to an existing, valid `.docx` file),
  - `-o`, `--output PATH` (optional output template path; default: `templates/<sample_stem>.docx`),
  - `-p`, `--provider TEXT` (optional `local` or `gemini`; default: offline heuristic mode with zero model calls),
  - `-m`, `--model TEXT` (optional model override used when `--provider` is set),
  - `--force` (boolean flag allowing overwrite of an existing output file and writing despite ATS layout warnings; default: `False`).
- **FR-002**: Before attempting conversion, the system MUST validate the input path and reject missing paths, directories, non-`.docx` extensions (case-insensitive), unreadable/encrypted files, or corrupt `.docx` archives with a clear error message and exit code `1`.
- **FR-003**: System MUST reject unsupported `--provider` values (anything other than `local` or `gemini`) and `--model` passed without `--provider` with a clear error message and exit code `1`.
- **FR-004**: System MUST check whether the resolved output path already exists before writing; if it exists and `--force` is not set, the command MUST refuse to overwrite it, leave existing contents untouched, explain how to proceed, and exit with code `1`.
- **FR-005**: System MUST inspect the sample `.docx` document to extract and preserve key visual formatting—including paragraph styles, run styling (bold, italic, underline), text alignment, font family, font sizes, font colors, page margins, line/paragraph spacing, tab stops, borders, and bullet indentation—without converting to PDF, invoking external OS binaries, or altering the input file.
- **FR-006**: System MUST support deterministic offline heuristic detection (zero model calls) for common resume sections and aliases covering: header/contact block, summary, skills, experience, projects, education, and certifications.
- **FR-007**: System MUST replace detected sample content with the exact reusable template placeholders matching the tailored resume contract: `basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, and `certifications`. Within the header, the system MUST map only the contact fields detected in the sample header (matching its line count and layout) and omit undetected optional placeholders. For each repeating section (`skills`, `experience`, `projects`, `education`, `certifications`, and bullets within experience), the system MUST retain one styled prototype block wrapped in matching loop markers (`{% for ... %}` / `{% endfor %}`), and wrap optional sections and optional fields in conditional guards so missing values omit cleanly without orphaned headers or literal `None`.
- **FR-008**: If a sample contains zero recognizable resume sections, the system MUST fail cleanly with a clear error message and exit code `1` without writing an output file. Unmapped extra sections MUST be omitted from the generated template (to avoid leaking personal sample text) and reported as skipped/unrecognized in the output summary.
- **FR-009**: When `--provider local` or `--provider gemini` is supplied, the system MUST reuse the existing pluggable provider configuration and always invoke the selected model to classify the full document structure (rather than gating invocation on heuristic failures), and MAY send full unredacted sample paragraph text to the explicitly selected provider for maximum classification context. Assisted mapping MUST only classify/map existing structural elements in the sample document to supported canonical placeholders and MUST never invent resume facts or modify profile data. If the provider is unconfigured, unreachable, errors out, or returns output failing structural/tag validation, the system MUST emit a clear warning and fall back cleanly to deterministic offline heuristic mapping.
- **FR-010**: System MUST inspect the sample document and generated template for ATS-safety issues—including tables (single- and multi-column), floating text boxes, sidebars, and multi-column page layouts—and emit clear, specific warnings identifying each detected risk. When writing is permitted with `--force`, the system MUST preserve the table/text-box structure (rather than flattening it into paragraphs), map recognized sections found inside tables or text boxes to canonical placeholders, and strip unmapped sample text inside them with a warning.
- **FR-011**: Before writing the output file, the system MUST run an automatic self-check using the existing rendering and verification pipeline: render the newly generated template against `data/master_profile.example.json` without writing to disk and verify zero unrendered template markers (`{{`, `}}`, `{%`, `%}`) across all document parts (body, headers, footers, footnotes, endnotes).
- **FR-012**: Output writing MUST be atomic (no partial or corrupt files left on failure):
  - If the in-memory render or unrendered-marker self-check fails, the system MUST refuse to write the output file and exit with code `1` (even when `--force` is passed).
  - If ATS-safety warnings are detected and `--force` is not passed, the system MUST refuse to write the output file, display the warnings clearly, explain that `--force` can override ATS warnings, and exit with code `1`.
  - If the self-check passes and either zero ATS warnings exist or `--force` is passed, the system MUST commit the output file atomically (creating parent directories as needed).
- **FR-013**: After a successful import (and when warning/reporting on a blocked import), the CLI MUST print a concise, readable summary displaying: detected sections, mapped placeholders/tags, skipped/unrecognized sections (if any), ATS-safety warnings (if any), and—on success—the exact test command `uv run resume-forge render --template <output>`.
- **FR-014**: The root `README.md` MUST be updated with: (a) a concise `import-template` entry in the CLI command reference covering `<sample_docx>`, `-o/--output`, `-p/--provider`, `-m/--model`, `--force`, and a usage example, and (b) a concise "Create Your Own Template" note listing all eight top-level placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`).
- **FR-015**: Phase 7 MUST NOT add PDF auto-conversion, MUST NOT introduce external OS binary dependencies, MUST NOT modify existing bundled templates (`templates/ats_classic.docx`, `templates/ats_modern.docx`), and MUST keep all existing commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) fully intact.
- **FR-016**: Automated offline verification tests MUST cover:
  - clean synthetic sample import producing a valid template that renders `data/master_profile.example.json` with zero unrendered markers and preserves key formatting (font, alignment, margins),
  - detection and warning on ATS-hostile elements (tables and text boxes), blocking write without `--force` and warning clearly while writing with `--force`,
  - overwrite refusal on existing output files without `--force` and overwrite success with `--force`,
  - clean failure (non-zero exit code) on missing, non-`.docx`, and corrupt input files,
  - optional `--provider` assisted mapping path using a mocked provider (including both successful mapping and graceful fallback) with zero live network calls.

### Key Entities *(include if feature involves data)*

- **Sample Resume Document**: A user-supplied `.docx` file inspected read-only to extract visual styling (margins, fonts, sizes, colors, alignment, spacing, borders, bullet indentation), section structure, and ATS-safety characteristics.
- **Extracted Section Structure**: An ordered representation of recognized resume regions (header/contact block, summary, skills, experience, projects, education, certifications) paired with their representative styling metadata and any skipped/unrecognized regions.
- **Section Mapping Result**: The validated assignment linking detected document regions to canonical tailored-resume placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`), produced either deterministically offline or via validated optional LLM assistance.
- **Template Import Report**: The summary outcome capturing input/output paths, detected sections, mapped placeholders, skipped sections, mapping mode used (offline heuristic, assisted, or heuristic fallback), ATS-safety warnings, self-check render status, and the test render command.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Importing a clean synthetic sample `.docx` in offline mode completes with zero external network or model calls, preserves key formatting attributes (font family, alignment, and page margins), and produces a reusable template whose render against `data/master_profile.example.json` contains 0 unrendered template markers and 100% of expected mapped sections.
- **SC-002**: 100% of tested ATS-hostile sample documents (containing tables or text boxes) produce explicit ATS-safety warnings, leave no output file written without `--force` (exit code `1`), and still warn clearly when written with `--force`.
- **SC-003**: 100% of overwrite attempts without `--force` leave pre-existing output file bytes untouched (exit code `1`), and 100% of tested invalid inputs (missing, non-`.docx`, corrupt) exit with code `1` and leave no stray output files.
- **SC-004**: Optional `--provider` assisted mapping works end-to-end with a mocked provider and falls back to offline heuristic mapping on provider failure or invalid mapping output with 0 live network calls.
- **SC-005**: Running `uv run resume-forge import-template sample.docx --output templates/custom.docx` followed by `uv run resume-forge render --input data/master_profile.example.json --template templates/custom.docx --output output/test_custom.docx` produces a valid rendered resume with 0 unrendered template markers.
- **SC-006**: 100% of repository linting and automated offline tests pass cleanly with 0 live network calls, 0 modifications to existing bundled templates, and 0 regressions across `init`, `validate`, `render`, `tailor`, `verify`, and `batch`.
- **SC-007**: A user reading `README.md` can locate accurate `import-template` CLI usage and all 8 top-level template placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`) in a single pass.

## Assumptions

- **Default output path**: When `-o`/`--output` is omitted, output defaults to `templates/<sample_stem>.docx` relative to the current working directory (matching the workspace convention used by other commands).
- **Example profile resolution for self-check**: The in-memory self-check reads `data/master_profile.example.json` from the current working directory first, falling back to the package-bundled example profile when run outside the repository root (consistent with `init` starter resolution in Phase 5); if neither exists, import fails cleanly with exit code `1`.
- **ATS-safety warnings vs `--force`**: Tables (single- or multi-column), floating text boxes, sidebars, and multi-column section layouts trigger ATS-safety warnings. Without `--force`, any ATS-safety warning blocks writing the output file (exit code `1`). With `--force`, ATS-safety warnings are still displayed prominently while permitting atomic output write if the render and unrendered-marker self-check pass. Tables and text boxes are preserved structurally with warnings rather than destructively flattened into paragraphs; recognized sections inside them are mapped to placeholders and unmapped sample text inside them is stripped with a warning.
- **Overwrite vs render failure with `--force`**: `--force` overrides existing-file protection and ATS-safety layout warnings only; it does not override invalid input files, zero-section detection failure, or failing render/unrendered-marker self-checks.
- **Unmapped extra sections**: Sample sections outside the eight canonical tailored-resume fields are omitted from the generated template and listed in the summary as skipped so personal content from a sample resume is not accidentally carried into a reusable template.
- **Placeholder rendering contract**: Repeating sections and optional fields reuse the exact same placeholder conventions as existing bundled templates (`basics.name`, `basics.location`, `basics.email`, `basics.phone`, `basics.linkedin`, `basics.github`, `basics.google_play_dev`, `basics.languages_spoken`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`), ensuring 100% compatibility with `render`, `tailor`, `verify`, and `batch`.
- **Model override validation**: Passing `--model` without `--provider` exits with code `1` and an explanatory message so accidental omissions are caught immediately rather than silently ignored.
- **Test command hint**: The summary prints `uv run resume-forge render --template <output>` as requested; users can optionally include `--input` and `--output` paths (matching the existing `render` command defaults and options).
- **Git hygiene notice**: Because `templates/*.docx` is tracked in Git in this repository, users importing personal resumes should inspect generated templates or choose a gitignored output path (such as `output/`) before committing changes. The importer itself only strips sample text for detected and unmapped sections and never commits or modifies repository tracking rules.
- **Opt-in LLM prompt content**: Default offline import makes zero model calls; only when a user explicitly passes `--provider local` or `--provider gemini` is the model invoked to classify the full document structure, and full unredacted sample paragraph text may be sent to that selected provider for classification context (never persisting sample text in logs or generated templates).
- **Zero external binaries & no PDF auto-conversion**: All `.docx` inspection, template generation, self-check rendering, and marker scanning run purely locally without LibreOffice, LaTeX, headless browsers, or PDF conversion.
- **Header-only documents**: A document containing only a header/contact block with zero recognized body sections (`summary`, `skills`, `experience`, `projects`, `education`, `certifications`) fails cleanly with exit code `1`.
