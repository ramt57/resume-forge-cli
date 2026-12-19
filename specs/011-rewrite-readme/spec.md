# Feature Specification: Rewrite README for Clarity and Conciseness

**Feature Branch**: `011-rewrite-readme`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Rewrite `README.md` to be short, scannable, and user-friendly—removing verbose explanations and keeping vertical space minimal.

Requirements:
1. Header: Add a clean ASCII art banner for `resume-forge` with a 1–2 sentence description of what it does (local-first, offline-capable CLI that tailors ATS-safe `.docx` resumes from a single `master_profile.json` using deterministic Jinja2/`docxtpl` rendering).
2. Install (compact, minimized vertical space): Use collapsible `<details>` blocks (acting like tabs) covering:
   - `uv` (recommended, one-liner from GitHub)
   - Linux (`resume-forge-linux` portable binary)
   - macOS (`resume-forge-macos` portable binary, plus note to use `uv` on older Intel Macs)
   - Windows (`resume-forge-windows.exe`)
   - Android Termux (`pkg install` build deps + `pip install git+...`)
3. Quickstart & Commands (step-by-step, concise):
   - `init` — create workspace (`data/`, `jds/`, `output/`, `templates/`, `.env`)
   - `validate` — verify `data/master_profile.json`
   - `import-template` — convert a sample `.docx` into a reusable template (offline default + optional `--provider local|gemini`)
   - `render` — deterministic, zero-LLM template rendering (`--input`, `--template`, `--output`)
   - `tailor` — tailor a single JD using configured LLM (local Ollama/LM Studio or Gemini)
   - `batch` — tailor an entire folder of JDs with SHA-256 caching
   - `verify` — check generated `.docx` for broken or leftover Jinja tags
   - **Important:** Do NOT mention `--pdf` or `--style` anywhere in the README (avoids confusing users about why custom `.docx` templates aren't exported by ReportLab).
4. Important Notes (brief bullets):
   - **Content vs. Layout:** The LLM only tailors resume *content*; your `.docx` template controls the *layout* deterministically.
   - **Getting a PDF:** Open the generated `.docx` in Word, Google Docs, or LibreOffice and export as PDF (or run `soffice --headless --convert-to pdf`).
   - **Custom templates:** Use safe `.get()` lookups for optional fields and `{%p ... %}` paragraph tags to avoid blank lines.
5. Contributing: Add a brief 1–2 line section inviting contributions, issues, and forks.

Run `uv run ruff check .` and `uv run pytest` after updating `README.md` to ensure no repo tests break."

## Clarifications

### Session 2026-12-20

- Q: How should the existing README contract test in `tests/test_templates.py` be updated when `README.md` is rewritten without `--pdf`, `--style`, and the verbose template/section prose? → A: Option A — Update the test to assert the new concise README sections (banner/description, all 5 install blocks, all 7 commands, the 3 Important Notes bullets, Contributing) and explicitly assert `--pdf` and `--style` are absent.
- Q: Should the rewritten `README.md` stay strictly limited to the five requested sections, or include a brief 1–2 line note on local privacy (gitignored data paths) and developer checks (`ruff`/`pytest`)? → A: Option A — Keep strictly the 5 sections; add one compact line about gitignored local data paths in Important Notes and one compact line referencing `uv run ruff check .` and `uv run pytest` in Contributing.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - First-Time Visitor Understands and Installs Quickly (Priority: P1)

A new visitor opens the repository homepage and immediately understands what `resume-forge` does, then selects the installation method matching their platform without scrolling through long setup instructions.

**Why this priority**: First impressions and frictionless installation determine whether users try the tool at all.

**Independent Test**: Open `README.md` in a Markdown renderer and confirm the banner and 1–2 sentence overview appear above the fold, and that all five platform installation sections are collapsed by default and can be expanded individually.

**Acceptance Scenarios**:

1. **Given** a reader lands on `README.md`, **When** they read the top header section, **Then** they see a clean ASCII art banner for `resume-forge` followed by a 1–2 sentence description stating it is a local-first, offline-capable CLI that tailors ATS-safe `.docx` resumes from a single `master_profile.json` using deterministic template rendering.
2. **Given** a reader wants to install on their platform, **When** they view the Install section, **Then** they see compact collapsible sections for `uv` (marked recommended), Linux, macOS, Windows, and Android Termux.
3. **Given** a reader on an older Intel Mac expands the macOS install section, **When** they read the instructions, **Then** they see a note directing them to use `uv` instead of the portable macOS binary.
4. **Given** a reader on Android Termux expands the Termux install section, **When** they read the instructions, **Then** they see the required system package install step followed by installing from GitHub.

---

### User Story 2 - User Runs the Core Workflow Without Confusion (Priority: P1)

A user who has installed `resume-forge` follows a short, step-by-step Quickstart and command summary covering every core command—from workspace creation to tailoring, batching, and verification—without encountering confusing or unsupported flags for custom templates.

**Why this priority**: Users need accurate, scannable command guidance that matches the tool's real `.docx`-first workflow.

**Independent Test**: Follow each command listed in the Quickstart & Commands section in order and verify every command listed (`init`, `validate`, `import-template`, `render`, `tailor`, `batch`, `verify`) is clearly explained in concise form, with zero mentions of `--pdf` or `--style`.

**Acceptance Scenarios**:

1. **Given** a user reads the Quickstart & Commands section, **When** they scan the workflow, **Then** they find concise steps for `init`, `validate`, `import-template`, `render`, `tailor`, `batch`, and `verify` in logical order.
2. **Given** a user checks `import-template`, **When** they read its description, **Then** it clearly states offline operation is the default and optional LLM-assisted mapping supports `--provider local|gemini`.
3. **Given** a user checks `render`, **When** they read its description, **Then** it specifies deterministic, zero-LLM rendering with `--input`, `--template`, and `--output`.
4. **Given** a user reads the entire `README.md`, **When** they search for `--pdf` or `--style`, **Then** zero occurrences are found.

---

### User Story 3 - User Understands Template Rules, PDF Export, and How to Contribute (Priority: P2)

A user customizing their own `.docx` template or exporting a finished resume to PDF quickly finds concise guidance explaining content-vs-layout separation, how to obtain a PDF externally, safe template authoring habits, and how to contribute back.

**Why this priority**: Preventing common template and PDF-export misconceptions reduces user frustration and support issues.

**Independent Test**: Read the Important Notes and Contributing sections and verify each required bullet and invitation is present and concise.

**Acceptance Scenarios**:

1. **Given** a user reads Important Notes, **When** they look for how tailoring affects formatting, **Then** a brief bullet explains that the LLM only tailors resume *content* while the `.docx` template controls *layout* deterministically.
2. **Given** a user wants a PDF resume, **When** they read Important Notes, **Then** a brief bullet directs them to open the generated `.docx` in Word, Google Docs, or LibreOffice to export as PDF, or run `soffice --headless --convert-to pdf`.
3. **Given** a user builds a custom `.docx` template, **When** they read Important Notes, **Then** a brief bullet advises using safe `.get()` lookups for optional fields and `{%p ... %}` paragraph tags to avoid blank lines.
4. **Given** a user wants to contribute, **When** they reach the Contributing section, **Then** they see a brief 1–2 line invitation welcoming contributions, issues, and forks.

---

### User Story 4 - Automated Quality Checks Stay Green After README Rewrite (Priority: P2)

Maintainers run the repository's lint and test checks after rewriting `README.md` so no existing documentation contract checks fail unexpectedly.

**Why this priority**: Project governance requires all quality gates to pass cleanly before completing any change.

**Independent Test**: Run `uv run ruff check .` and `uv run pytest` after the rewrite and verify both exit with status code 0.

**Acceptance Scenarios**:

1. **Given** `README.md` has been rewritten to match the new concise structure, **When** repository lint and test suites are executed, **Then** any README assertion test that expects removed content (specifically `--pdf`, `--style`, or verbose sections) is reconciled with the new documentation contract so the full suite passes.

### Edge Cases

- **Existing documentation test conflict**: `tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests` currently asserts the presence of strings including `--pdf`, `--style`, and verbose headings/phrases that this rewrite intentionally omits. Per clarification, it will be updated to assert the new concise README structure and explicitly verify that `--pdf` and `--style` are absent.
- **Collapsible block rendering**: Markdown inside `<details>` blocks requires a blank line after `</summary>` so GitHub and standard Markdown renderers parse fenced code blocks correctly inside collapsed sections.
- **Zero accidental flag references**: Removing `--pdf` and `--style` applies to the entire `README.md` file (including examples, notes, and comments), verified via case-insensitive search.
- **Termux and Intel Mac caveats**: Platform-specific notes (Intel Mac fallback to `uv`, Termux build dependencies) must remain visible inside their respective collapsible blocks without cluttering other platforms.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `README.md` MUST open with a clean ASCII art banner displaying `resume-forge`.
- **FR-002**: Immediately below the banner, `README.md` MUST include a 1–2 sentence description explaining that `resume-forge` is a local-first, offline-capable CLI that tailors ATS-safe `.docx` resumes from a single `master_profile.json` using deterministic Jinja2/`docxtpl` rendering.
- **FR-003**: `README.md` MUST present installation options using compact collapsible `<details>` blocks covering all five methods:
  - `uv` (marked as recommended, single-line install from GitHub)
  - Linux (`resume-forge-linux` portable binary)
  - macOS (`resume-forge-macos` portable binary, with an explicit note to use `uv` on older Intel Macs)
  - Windows (`resume-forge-windows.exe` portable binary)
  - Android Termux (`pkg install` build dependencies followed by `pip install git+...`)
- **FR-004**: `README.md` MUST include a concise, step-by-step Quickstart & Commands section covering all seven commands:
  - `init` — create workspace (`data/`, `jds/`, `output/`, `templates/`, `.env`)
  - `validate` — verify `data/master_profile.json`
  - `import-template` — convert a sample `.docx` into a reusable template (offline default, optional `--provider local|gemini`)
  - `render` — deterministic, zero-LLM template rendering (`--input`, `--template`, `--output`)
  - `tailor` — tailor a single JD using configured LLM (local Ollama/LM Studio or Gemini)
  - `batch` — tailor an entire folder of JDs with SHA-256 caching
  - `verify` — check generated `.docx` for broken or leftover Jinja tags
- **FR-005**: `README.md` MUST NOT contain `--pdf` or `--style` anywhere in the document (case-insensitive).
- **FR-006**: `README.md` MUST include a brief Important Notes section with bullets covering:
  - Content vs. Layout (LLM only tailors resume *content*; `.docx` template controls *layout* deterministically)
  - Getting a PDF (open `.docx` in Word, Google Docs, or LibreOffice and export as PDF, or run `soffice --headless --convert-to pdf`)
  - Custom templates (use safe `.get()` lookups for optional fields and `{%p ... %}` paragraph tags to avoid blank lines)
  - Local privacy (one compact line noting `data/master_profile.json`, `jds/`, `output/`, and `.env` are gitignored)
- **FR-007**: `README.md` MUST end with a brief Contributing section inviting contributions, issues, and forks, including one compact line mentioning `uv run ruff check .` and `uv run pytest` for local verification.
- **FR-008**: `README.md` MUST remove verbose prose and minimize vertical space so the document is fast to scan on first visit.
- **FR-009**: Following the `README.md` update, `uv run ruff check .` and `uv run pytest` MUST both pass with zero failures. The existing README contract test (`tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests`) MUST be updated to assert the new concise README contract (banner/description, all 5 collapsible install blocks, all 7 commands, the 3 Important Notes bullets, and Contributing) and explicitly assert that `--pdf` and `--style` are absent (case-insensitive).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `README.md` is substantially shorter and more scannable than the current 259-line version (target: under 140 lines including banner and collapsible install blocks).
- **SC-002**: 100% of the five requested installation options are present inside collapsible `<details>` blocks, keeping default collapsed height minimal.
- **SC-003**: 100% of the seven specified CLI commands (`init`, `validate`, `import-template`, `render`, `tailor`, `batch`, `verify`) are documented in order with accurate descriptions.
- **SC-004**: Case-insensitive search for `--pdf` and `--style` in `README.md` returns 0 matches.
- **SC-005**: All required Important Notes bullets (Content vs. Layout, Getting a PDF, Custom templates, and the one-line local privacy note) and the brief Contributing section (with the one-line `ruff`/`pytest` check note) are present and complete.
- **SC-006**: `uv run ruff check .` and `uv run pytest` both exit with code 0 after the rewrite.

## Assumptions

- The GitHub repository URL remains `https://github.com/ramt57/resume-forge-cli` and release binaries remain named `resume-forge-linux`, `resume-forge-macos`, and `resume-forge-windows.exe` under GitHub Releases.
- Because the user explicitly prohibited `--pdf` and `--style` in `README.md` while requesting `uv run pytest` to pass, reconciling the existing `tests/test_templates.py` README assertion test with the new requirements is in scope for implementation.
- No CLI source code behavior is changed by this specification; only `README.md` and its corresponding documentation contract test (where conflicting) are updated.
- Privacy/Git hygiene rules remain untouched: no personal data paths or secrets are included in `README.md`.
