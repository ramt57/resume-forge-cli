# Feature Specification: Modern ATS Template, Open-Source Documentation & CI Release Readiness

**Feature Branch**: `006-polish-oss-release`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Build Phase 6 (final polish & open-source release) of resume-forge: a second ATS-safe `.docx` template variant, a comprehensive open-source `README.md`, and a GitHub Actions CI workflow. No new LLM providers or architectural rewrites."

## Clarifications

### Session 2026-12-19

- Q: How should PDF export style itself when a user passes the modern resume template? (FR-007) → A: Add an explicit `--style classic|modern` flag to PDF-exporting commands (`tailor`, `batch`) in addition to `--template`.
- Q: Which operating systems and Python versions should the GitHub Actions CI workflow run against? (FR-010) → A: Matrix of `ubuntu-latest` and `macos-latest` across Python 3.11 and 3.12.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Choose a Modern ATS-Safe Resume Template (Priority: P1)

A candidate wants an alternative, contemporary visual look for their generated resume without sacrificing Applicant Tracking System compatibility or rewriting their career profile. By generating and selecting `templates/ats_modern.docx` via the existing `--template` option across `render`, `tailor`, `batch`, and `verify`, the user receives a cleanly styled single-column resume featuring a left-aligned header with subtle navy/slate accent bars and typography, right-aligned dates, and hanging bullet indents—using the exact same profile data and placeholder contract as the classic template.

**Why this priority**: Delivering a second distinct yet strictly ATS-safe template gives users immediate aesthetic choice while proving the template pipeline is truly reusable across formats.

**Independent Test**: Can be fully tested by regenerating templates in a single command, inspecting `templates/ats_modern.docx` for ATS-safety invariants (single-column layout, zero tables, zero text boxes, zero sidebars) and modern visual styling cues, and rendering `data/master_profile.example.json` with `--template templates/ats_modern.docx` to confirm zero unrendered markers and full profile content parity.

**Acceptance Scenarios**:

1. **Given** the template generation script is run with no custom single-file output override, **When** generation completes, **Then** both `templates/ats_classic.docx` and `templates/ats_modern.docx` are created cleanly in a single run without errors.
2. **Given** `templates/ats_modern.docx` is inspected structurally, **When** ATS-safety checks run, **Then** it uses a single-column layout containing zero tables, zero floating text boxes, and zero sidebars, while exhibiting a distinct modern visual style compared to `templates/ats_classic.docx` (left-aligned header, subtle navy/slate accent bar or rule, modern sans-serif typography, right-aligned date tab stops, and hanging bullet indents).
3. **Given** a valid example profile (`data/master_profile.example.json`), **When** the user runs `resume-forge render --input data/master_profile.example.json --template templates/ats_modern.docx --output output/example_modern.docx`, **Then** the command exits with code `0`, produces a readable `.docx` containing all expected profile fields, and leaves zero unrendered template placeholders.
4. **Given** the user passes `--template templates/ats_modern.docx` to `render`, `tailor`, or `batch`, **When** those commands execute, **Then** the modern template works identically to `templates/ats_classic.docx` with no profile schema or content changes required, and `verify` validates the resulting rendered `.docx` artifact directly (without needing a `--template` flag).
5. **Given** a user exports a PDF with `tailor` or `batch` using `--pdf --style modern`, **When** PDF generation runs, **Then** the PDF remains strictly single-column and ATS-safe without external OS binaries and applies the modern left-aligned header and navy/slate accent palette (`--style classic` remains the default; invalid style values fail cleanly with a clear error and non-zero exit code).

---

### User Story 2 - Onboard Quickly via Open-Source README Documentation (Priority: P2)

A first-time open-source visitor or contributor lands on the repository and wants to understand what `resume-forge` does, why its design keeps resumes truthful and private, how to set it up locally, how to run every command with realistic examples, and how to verify changes with linting and tests—all from a single, copy-paste-ready `README.md` at the repository root.

**Why this priority**: Clear, accurate, copy-paste-ready documentation is essential for open-source adoption, prevents accidental commits of personal data, and lets new users get productive within minutes.

**Independent Test**: Can be verified by checking that the root `README.md` exists, contains every required section (overview & design principles, quickstart, full CLI reference for all six commands with key flags, privacy & Git hygiene, and local lint/test instructions), and matches the actual CLI command names, flags, and example file paths in the workspace.

**Acceptance Scenarios**:

1. **Given** a reader opens the repository root `README.md`, **When** they read the introduction and principles, **Then** they see what `resume-forge` is and its four core principles: offline-first operation, deterministic rendering, strict anti-hallucination grounding, and zero external OS binary dependencies (such as LibreOffice).
2. **Given** a new user follows the quickstart section step by step, **When** they install dependencies, initialize the workspace, and optionally configure `.env` for Ollama, LM Studio, or Gemini, **Then** every command and configuration example matches the real repository setup (`.env.example`, `data/master_profile.example.json`, and `resume-forge init`).
3. **Given** a user looks up command usage in the CLI reference, **When** they review `init`, `validate`, `render`, `tailor`, `verify`, and `batch`, **Then** each command includes concise real-world copy-paste examples and documents key flags including `--pdf`, `--save-json`, `--template`, `--strict`, and `--force` accurately.
4. **Given** a privacy-conscious user checks what is safe to commit, **When** they read the Privacy & Git Hygiene section, **Then** it explicitly lists the personal paths that remain local and ignored (`data/master_profile.json`, `jds/`, `output/`, `.env`) and explains what sample files are committed instead.
5. **Given** a contributor wants to run quality checks locally, **When** they follow the development/testing section, **Then** copy-paste commands for linting and running the test suite are provided without requiring live API keys or external services.

---

### User Story 3 - Enforce Automated Quality Checks in Continuous Integration (Priority: P3)

A repository maintainer or contributor opens a pull request or pushes to `main` and wants automated verification that code style, automated tests, template generation, and a real end-to-end example render all succeed cleanly—without relying on any secret keys, paid APIs, or live network LLM calls.

**Why this priority**: Continuous integration locks in quality and prevents regressions across future open-source contributions while validating that the tool remains genuinely offline-first and reproducible.

**Independent Test**: Can be verified by confirming `.github/workflows/ci.yml` exists, parses as valid workflow YAML, triggers on pushes and pull requests to `main`, runs dependency installation, linting, full test suite, template generation, and an example profile render to a temporary path, and references zero API secrets or live LLM calls.

**Acceptance Scenarios**:

1. **Given** code is pushed to `main` or a pull request targets `main`, **When** the CI workflow triggers, **Then** it executes across a matrix of `ubuntu-latest` and `macos-latest` on both Python `3.11` and `3.12` using an automated dependency setup step.
2. **Given** the CI job runs from a clean checkout, **When** its verification steps execute, **Then** it installs dev dependencies, runs linting, runs the full test suite, regenerates the `.docx` templates, and executes a smoke-test render of `data/master_profile.example.json` to a temporary output path.
3. **Given** the repository has zero configured LLM secrets or live model servers in CI, **When** the CI workflow executes, **Then** every step passes cleanly without requiring any API keys or live LLM network calls.

---

### Edge Cases

- What happens when a user or existing script invokes the template generator with a single-file `--output` path? Existing single-file generation behavior for `ats_classic.docx` remains compatible while running with no `--output` override generates both `ats_classic.docx` and `ats_modern.docx`.
- What happens when an optional profile field (such as target role, spoken languages, Google Play link, company context, projects, education, or certifications) is missing or empty when rendering `templates/ats_modern.docx`? Conditional sections omit cleanly with no orphaned blank headers, leftover template markers, or literal `None` text.
- What happens when a user runs `tailor` or `batch` with `--pdf` and switches between `--style classic` and `--style modern` (or passes an unsupported `--style` value)? PDF generation stays pure-Python, single-column, and deterministic for both valid styles; unsupported values fail with a clear validation error and non-zero exit code; in `batch`, changing `--style` invalidates cached PDF outputs so stale renders are not reused.
- What happens when `README.md` commands reference flags that only apply to specific subcommands (e.g., `--force` on `init`/`batch`, `--strict` on `verify`/`tailor`/`batch`, `--pdf` on `tailor`/`batch`)? Each flag is documented accurately under the commands that actually accept it so copy-paste invocations never fail with unknown-option errors.
- What happens when CI runs on a clean environment where `output/` is empty and `data/master_profile.json` does not exist? Smoke tests read only `data/master_profile.example.json` and write rendered output to a temporary path outside tracked repository directories.
- What happens when the modern template's cache fingerprint is evaluated during `batch`? Switching between `templates/ats_classic.docx` and `templates/ats_modern.docx` produces distinct inputs so previously cached classic renders are not reused in place of modern renders.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The template generator MUST produce both `templates/ats_classic.docx` and `templates/ats_modern.docx` cleanly in a single invocation when invoked with default arguments.
- **FR-002**: The template generator MUST preserve backward compatibility with explicit single-file output targeting (e.g., `--output <path>`) so existing workflows and tests continue to pass unchanged.
- **FR-003**: `templates/ats_modern.docx` MUST satisfy strict ATS-safety invariants: single-column layout, zero tables, zero floating text boxes, zero sidebars, standard 0.5-inch page margins on US Letter paper, consistent right-aligned date tab stops, and hanging bullet indents.
- **FR-004**: `templates/ats_modern.docx` MUST provide a visually distinct modern aesthetic compared to `templates/ats_classic.docx`—specifically featuring a left-aligned header with a subtle navy/slate accent bar or rule, slate/navy accent section headings, and clean modern sans-serif typography (Calibri or Arial).
- **FR-005**: `templates/ats_modern.docx` MUST reuse the exact same placeholder and conditional section contract as `templates/ats_classic.docx` so `render`, `tailor`, and `batch` work seamlessly via `--template templates/ats_modern.docx`, and `verify` validates the resulting rendered `.docx` artifact directly (no `--template` flag on `verify`), without altering profile schemas or tailoring rules.
- **FR-006**: When rendering `data/master_profile.example.json` into `templates/ats_modern.docx`, the output MUST contain zero unrendered template markers, zero literal `None` artifacts, and every expected populated section and field.
- **FR-007**: PDF export MUST remain pure-Python, single-column, ATS-safe, and free of external OS binaries, and MUST support an explicit `--style classic|modern` option on PDF-exporting commands (`tailor`, `batch`) defaulting to `classic` (`modern` applies a left-aligned header and matching navy/slate accent palette). Invalid `--style` values MUST fail cleanly with a non-zero exit code, and `batch` caching MUST account for `--style` when `--pdf` is enabled.
- **FR-008**: A root-level `README.md` MUST exist and provide clear, copy-paste-ready documentation covering: (a) product overview and core design principles (offline-first, deterministic rendering, strict anti-hallucination grounding, zero external OS binaries), (b) quickstart setup using `uv` (install, workspace initialization, `.env` setup for Ollama/LM Studio or Gemini), (c) complete CLI reference for `init`, `validate`, `render`, `tailor`, `verify`, and `batch` with realistic examples and accurate key flags (`--pdf`, `--save-json`, `--template`, `--style`, `--strict`, `--force`), (d) Privacy & Git Hygiene listing ignored personal paths (`data/master_profile.json`, `jds/`, `output/`, `.env`), and (e) local lint and test commands.
- **FR-009**: A GitHub Actions CI workflow MUST exist at `.github/workflows/ci.yml` as valid YAML that triggers on `push` and `pull_request` events targeting `main`.
- **FR-010**: The CI workflow MUST run across a matrix of `ubuntu-latest` and `macos-latest` on Python `3.11` and `3.12`, install dependencies with dev tooling, run linting, run the automated test suite, regenerate both templates, and execute a smoke-test render of `data/master_profile.example.json` to a temporary file path—requiring zero API keys and zero live LLM network calls.
- **FR-011**: Automated tests MUST verify that `templates/ats_modern.docx` passes all ATS-safety rules (zero tables, zero text boxes, zero sidebars), satisfies its distinct modern formatting properties (left-aligned header, accent color styling, right-aligned date tab stops, hanging bullet indents), and renders `data/master_profile.example.json` cleanly with zero unrendered markers.
- **FR-012**: Automated tests MUST verify that `README.md` and `.github/workflows/ci.yml` exist, are non-empty, parse cleanly where structured (valid YAML for the CI workflow), and reference expected sections and verification steps.
- **FR-013**: Scope MUST exclude adding new LLM providers, introducing external OS binary dependencies, modifying the core profile schema, or rewriting existing CLI/tailoring/verifier architecture.

### Key Entities

- **Resume Template Variant (`ats_classic`, `ats_modern`)**: A single-column, ATS-safe `.docx` layout sharing the canonical placeholder contract while defining distinct visual presentation rules (header alignment, accent treatment, heading border styling, typography, and spacing).
- **PDF Visual Style Profile**: A lightweight visual styling preset (`classic` or `modern`) aligned with the corresponding `.docx` template variant so exported PDFs stay cohesive without requiring external converters.
- **Open-Source README**: The canonical user- and contributor-facing repository landing document summarizing principles, setup, CLI usage, privacy boundaries, and local verification.
- **CI Workflow Definition**: The automated check configuration ensuring every push and pull request to `main` passes linting, tests, template generation, and an offline example resume render.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A single default run of the template generator produces 2 valid, ATS-safe `.docx` templates (`ats_classic.docx` and `ats_modern.docx`) with 0 tables, 0 text boxes, and 0 sidebars in each file.
- **SC-002**: Rendering the bundled example profile with the modern template completes with exit code `0`, 100% of expected populated fields present, and 0 unrendered template markers.
- **SC-003**: A first-time user can read the root `README.md` and find accurate, copy-paste-ready documentation covering all 6 CLI commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`), all 4 ignored personal data boundaries, and local quality-check commands without inspecting source code.
- **SC-004**: 100% of CI workflow verification steps (dependency install, lint, test suite, template regeneration, and example render smoke test) are defined in valid YAML and pass with 0 required API keys or live network LLM calls.
- **SC-005**: The entire local linting and automated test suite passes with 0 errors and 0 regressions across existing classic-template, tailoring, verification, PDF, caching, and CLI workflows.

## Assumptions

- Existing `templates/ats_classic.docx` remains the default `--template` across all CLI commands; users opt into `templates/ats_modern.docx` explicitly via `--template templates/ats_modern.docx`.
- `templates/build_templates.py` supports generating both templates in one default run while preserving `--output <path>` compatibility (for classic generation or paired with a lightweight variant selector when targeting a single custom output file).
- PDF visual styling uses an explicit `--style classic|modern` CLI option on `tailor` and `batch` (defaulting to `classic`) and an optional style parameter in the PDF renderer so existing callers remain backward-compatible.
- CI runs across a 2x2 matrix of `ubuntu-latest` and `macos-latest` on Python `3.11` and `3.12`; smoke tests write output to a temporary path (e.g., `/tmp/example.docx` or `$RUNNER_TEMP/example.docx`).
- Both generated templates (`templates/ats_classic.docx` and `templates/ats_modern.docx`) are committed to version control so users can render immediately after cloning.
- `README.md` documents the exact existing CLI flags confirmed from the current CLI commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) and does not document unimplemented features.
- No personal files (`data/master_profile.json`, `jds/*`, `output/*`, `.env`) are committed or modified by this phase; all smoke tests and CI checks use `data/master_profile.example.json` and temporary paths.
