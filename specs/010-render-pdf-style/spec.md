# Feature Specification: Add PDF Export and Style Selection to Render Command

**Feature Branch**: `010-render-pdf-style`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Add `--pdf` and `--style` options to the `render` command in `src/resume_forge/cli.py`, matching the existing behavior on `tailor` and `batch`"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Export PDF Alongside DOCX During Direct Render (Priority: P1)

A user who wants to generate a resume directly from their master profile (without running an LLM tailoring step) passes `--pdf` to the `render` command so they receive both the Word document and a matching PDF file in a single invocation.

**Why this priority**: Users frequently want a ready-to-submit PDF directly from their master profile without extra conversion steps or configuring an LLM.

**Independent Test**: Run `render` with `--pdf` against an example master profile and verify that both the `.docx` output and a sibling `.pdf` file are created, the command succeeds, and the confirmation message displays the generated PDF path (and page count when available).

**Acceptance Scenarios**:

1. **Given** a valid master profile and an output path ending in `.docx`, **When** the user runs `render` with `--pdf`, **Then** both the `.docx` file and a sibling `.pdf` file at the same base name are created and the command exits successfully.
2. **Given** a valid master profile and an output path ending in `.docx`, **When** the user runs `render` without `--pdf`, **Then** only the `.docx` file is created and no `.pdf` file is generated (preserving existing default behavior).
3. **Given** a successful render with `--pdf`, **When** confirmation output is printed to the terminal, **Then** the output includes the generated PDF path and page count (when provided) using ASCII-safe text without arrow glyphs.

---

### User Story 2 - Choose Classic or Modern PDF Visual Style (Priority: P2)

A user exporting a PDF from the `render` command passes `--style classic` or `--style modern` to choose between the supported resume visual styles, matching the options already available on `tailor` and `batch`.

**Why this priority**: Style parity across `render`, `tailor`, and `batch` gives users a consistent experience and lets them pick their preferred presentation style regardless of which command produced the resume.

**Independent Test**: Run `render --pdf --style modern` to confirm a modern-styled PDF is created, run `render --pdf` without `--style` to confirm `classic` is used by default, and run `render --pdf --style invalid` to confirm the command fails cleanly with a clear error message and exit code 1.

**Acceptance Scenarios**:

1. **Given** a valid master profile, **When** the user runs `render` with `--pdf` and omits `--style`, **Then** the PDF is generated using the `classic` style by default.
2. **Given** a valid master profile, **When** the user runs `render` with `--pdf --style modern`, **Then** the PDF is generated using the `modern` style and the command exits successfully.
3. **Given** an unsupported style value (anything other than `classic` or `modern`), **When** the user runs `render` with `--style <invalid>`, **Then** the command exits with status code 1 and displays a clear validation error naming the allowed values.

---

### User Story 3 - Document New Options and Verify Offline (Priority: P3)

A user reading the project documentation can immediately see that `render` supports `--pdf` and `--style classic|modern`, and maintainers have an automated offline test confirming both artifacts are produced.

**Why this priority**: Discoverability in documentation and automated regression coverage prevent drift between `render`, `tailor`, and `batch`.

**Independent Test**: Inspect `README.md` for mention of `render` supporting `--pdf` and `--style classic|modern`, and run the test suite offline to verify the `render --pdf --style modern` test passes without network access.

**Acceptance Scenarios**:

1. **Given** a user reading `README.md`, **When** they look at the `render` command documentation, **Then** they see that `--pdf` and `--style classic|modern` are supported.
2. **Given** an offline development environment, **When** the automated test suite runs, **Then** the test invoking `render` with the example profile, `--pdf`, and `--style modern` passes and verifies both output files exist.

---

### Edge Cases

- What happens when `--style` is given an invalid value even if `--pdf` is omitted? Style validation rejects invalid values cleanly with exit code 1 so users get immediate feedback.
- What happens when the output path does not already exist in its parent directory? Both the `.docx` and sibling `.pdf` are written to the resolved output directory, preserving existing directory-creation behavior.
- What happens when the PDF exporter returns a page count? The confirmation output displays the page count alongside the PDF path using ASCII-safe formatting.
- What happens when running on terminals with limited Unicode support? Confirmation output avoids non-ASCII arrow symbols (such as `→`) so output renders cleanly everywhere.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The `render` command MUST accept an optional `--pdf` boolean flag (defaulting to off) that exports a PDF alongside the generated `.docx` file at the same base path with a `.pdf` extension.
- **FR-002**: The `render` command MUST accept an optional `--style` option accepting `classic` or `modern` (defaulting to `classic`) and apply the chosen style when exporting the PDF.
- **FR-003**: The `render` command MUST validate `--style` against the allowed values (`classic`, `modern`) and exit with status code 1 and a clear error message when an invalid value is supplied, matching the behavior of `tailor` and `batch`.
- **FR-004**: When `--pdf` is enabled, the `render` command MUST display the generated PDF path (and page count if provided by the export step) in its terminal confirmation output using ASCII-safe text (no arrow glyph `→`).
- **FR-005**: The `render` command MUST preserve existing behavior when `--pdf` is omitted, producing only the `.docx` artifact.
- **FR-006**: Project documentation (`README.md`) MUST note that `render` supports `--pdf` and `--style classic|modern`.
- **FR-007**: An offline automated test MUST verify that running `render` with the example master profile, `--output <tmp>/out.docx`, `--pdf`, and `--style modern` exits with code 0 and creates both `out.docx` and `out.pdf`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can produce both a `.docx` and a matching `.pdf` resume from a master profile in a single `render` command invocation with zero manual post-processing.
- **SC-002**: 100% of supported PDF styles (`classic`, `modern`) work consistently across `render`, `tailor`, and `batch`.
- **SC-003**: 100% of invalid `--style` values passed to `render` are rejected with exit code 1 and an informative message.
- **SC-004**: The offline test suite passes with zero failures, confirming both `.docx` and `.pdf` creation without requiring network connectivity or an LLM.

## Assumptions

- The existing PDF export capability and style options already used by `tailor` and `batch` are reused directly without changing PDF layout behavior.
- The `render` command already defaults to offline deterministic rendering from a master profile; adding `--pdf` and `--style` keeps it 100% offline.
- Confirmation output formatting follows the project's ASCII-safe convention (avoiding `→`).
