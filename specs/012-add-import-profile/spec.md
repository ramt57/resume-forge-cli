# Feature Specification: Add `import-profile` Command and Update README for v0.2.0

**Feature Branch**: `012-add-import-profile`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Add the `import-profile` command and update `README.md` for `v0.2.0`:
1. New CLI command: `resume-forge import-profile <input_file> [-o data/master_profile.json] [-p/--provider NAME] [-m/--model NAME] [--force]`
   - Accept `.docx` (and `.pdf` if `pypdf` is already installed; otherwise fail cleanly with a hint to pass `.docx`).
   - Extract plain text from the input resume file deterministically in Python.
   - Call the configured LLM provider (local via Ollama/LM Studio, or any configured cloud provider) using the existing `MasterProfile` Pydantic JSON schema to emit structured JSON.
   - Validate the returned JSON against `MasterProfile` before saving; exit code 1 with a clear error if validation fails or if the output file exists without `--force`.
   - Print a Rich confirmation summary (output path + reminder to review and run `resume-forge validate`).
2. Generalize cloud provider wording (`README.md` and `.env.example` / CLI help text where appropriate):
   - Replace Gemini-only phrasing ("Gemini key", etc.) with provider-agnostic wording: local models (Ollama/LM Studio) or any cloud provider (e.g., Gemini, OpenAI, Anthropic, or OpenAI-compatible API).
3. Update `README.md` (keep it concise, under ~140 lines, no `--pdf` or `--style` mentions):
   - Add `import-profile` in the Quickstart / Commands list right after `init`.
   - Briefly show both ways to create `data/master_profile.json`:
     a. `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`
     b. Or paste your existing resume text + `data/master_profile.example.json` into any LLM of your choice, save to `data/master_profile.json`, and run `resume-forge validate`.
4. Tests:
   - Add offline unit tests in `tests/` for `import-profile` mocking the LLM response (valid `MasterProfile` save, invalid JSON exit code 1, existing file without `--force` exit code 1).
   - Update README contract test if it checks command order or line count.
Run `uv run ruff check .` and `uv run pytest` once done."

## Clarifications

### Session 2026-12-20

- Q: How should `import-profile` handle required `MasterProfile` fields (such as `meta.*`, `basics.email`, `basics.linkedin`, or `basics.github`) that are missing from the source resume? → A: Relax missing contact and metadata fields to optional in `MasterProfile` so valid imports succeed without fabricating missing values or failing solely because a source resume omits them (while keeping type/format validation when values are provided).
- Q: Should this feature keep only the existing `local` and `gemini` runtime providers (updating documentation wording only), or also expand runtime provider support to additional cloud APIs? → A: Add dedicated native provider implementations for additional cloud vendors (OpenAI and Anthropic) alongside `local` (OpenAI-compatible) and `gemini`.
- Q: How should the new `anthropic` provider dependency be packaged? → A: Add `anthropic` as a required core dependency in `pyproject.toml` alongside `openai` and `google-genai`.
- Q: Should downstream tailored/render schemas (`TailoredBasics`) also relax those same contact fields to optional so an imported profile with missing links or contact details can go straight into `tailor` and `render`? → A: Relax the same contact fields to optional in both `MasterProfile` and `TailoredBasics` so imported profiles flow cleanly into `tailor` and `render`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Import an Existing Resume into a Validated Master Profile (Priority: P1)

A job seeker who already has a `.docx` (or `.pdf`, when PDF text extraction support is installed) resume wants to bootstrap `data/master_profile.json` in a single command rather than hand-authoring JSON from scratch. They run `resume-forge import-profile <input_file>` with optional output path, provider, model, and overwrite flags. The CLI extracts the document's plain text deterministically, asks the configured local or cloud LLM to emit structured JSON matching the `MasterProfile` schema, validates the result strictly before writing, saves the file, and prints a clear confirmation reminding the user to review the extracted facts and run `resume-forge validate`.

**Why this priority**: Manually creating a structured master profile is the biggest onboarding friction point in `resume-forge`. Automated import with strict schema validation eliminates manual JSON authoring while preserving factual integrity and local-first privacy.

**Independent Test**: Run `resume-forge import-profile sample.docx -o <tmp>/master_profile.json` with a mocked LLM returning a valid `MasterProfile` JSON payload; verify the output file is written, parses as valid JSON matching `MasterProfile`, exits with code 0, and prints a confirmation summary mentioning the output path and `resume-forge validate`.

**Acceptance Scenarios**:

1. **Given** a readable `.docx` resume file and no existing file at the output path, **When** the user runs `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`, **Then** plain text is extracted deterministically, the configured LLM emits structured JSON matching the `MasterProfile` schema, the response passes `MasterProfile` validation, the JSON is saved to `data/master_profile.json`, the command exits with code 0, and a Rich confirmation summary displays the output path plus a reminder to review the data and run `resume-forge validate`.
2. **Given** a readable `.pdf` resume file and the optional PDF reader (`pypdf`) is installed, **When** the user runs `resume-forge import-profile path/to/resume.pdf`, **Then** plain text is extracted from the PDF, processed through the same LLM structuring and validation flow, saved to the default `data/master_profile.json`, and confirmed with exit code 0.
3. **Given** a readable `.pdf` resume file and the optional PDF reader (`pypdf`) is **not** installed, **When** the user runs `resume-forge import-profile path/to/resume.pdf`, **Then** the command fails cleanly with exit code 1 and a clear hint advising the user to pass a `.docx` file instead (no unhandled traceback).
4. **Given** the user specifies `-p/--provider NAME` and/or `-m/--model NAME`, **When** the command runs, **Then** those overrides take precedence over environment defaults when invoking the LLM.
5. **Given** the user omits `-o/--output`, **When** the command runs, **Then** the output defaults to `data/master_profile.json` (creating parent directories if needed).

---

### User Story 2 - Safe Failure Modes and Overwrite Protection (Priority: P2)

A user accidentally runs `import-profile` pointing at an existing `data/master_profile.json`, provides an unsupported/missing file, or receives malformed or schema-invalid JSON from an LLM. The command refuses to overwrite existing data unless `--force` is explicitly provided, never writes invalid JSON to disk, and exits with code 1 and an actionable error message.

**Why this priority**: `data/master_profile.json` is the user's single source of truth for career history; silent overwrites or corrupted output files would cause data loss or downstream failures.

**Independent Test**: Run `import-profile` against (a) an existing output file without `--force`, (b) an existing output file with `--force`, and (c) a mocked LLM returning invalid JSON or JSON failing `MasterProfile` validation; verify exit codes, file preservation, and error messages.

**Acceptance Scenarios**:

1. **Given** the output file already exists and `--force` is **not** passed, **When** the user runs `resume-forge import-profile resume.docx -o existing.json`, **Then** the command exits with code 1, leaves `existing.json` untouched, and instructs the user to pass `--force` to overwrite.
2. **Given** the output file already exists and `--force` **is** passed, **When** the user runs `resume-forge import-profile resume.docx -o existing.json --force` and the LLM returns valid `MasterProfile` JSON, **Then** `existing.json` is overwritten with the validated profile and the command exits with code 0.
3. **Given** the LLM returns malformed JSON or JSON that fails `MasterProfile` validation, **When** the command validates the response, **Then** the command exits with code 1, prints a clear error describing the failure, and does **not** create or overwrite the output file.
4. **Given** the input file does not exist or has an unsupported extension (e.g., `.txt`, `.rtf`), **When** the user runs `resume-forge import-profile`, **Then** the command exits with code 1 with a clear error message listing supported formats (`.docx`, and `.pdf` when available).

---

### User Story 3 - Provider-Agnostic Documentation & Concise v0.2.0 README (Priority: P3)

A new user reading the documentation (`README.md`, `.env.example`, and CLI help text) understands immediately that `resume-forge` works with local models (Ollama / LM Studio) or any cloud provider (e.g., Gemini, OpenAI, Anthropic, or any OpenAI-compatible API), not just Gemini. The `README.md` stays concise (under ~140 lines), introduces `import-profile` right after `init` in the Quickstart & Commands section, and clearly shows both the automated `import-profile` path and the manual copy-paste LLM path for creating `data/master_profile.json`.

**Why this priority**: Clear, provider-agnostic onboarding documentation ensures users know they have full flexibility in choosing local or cloud models and shows the fastest path to a valid `master_profile.json` in `v0.2.0`.

**Independent Test**: Inspect `README.md`, `.env.example`, and CLI help text; run automated documentation contract tests verifying `README.md` length (<= 140 lines), command ordering (`init` followed by `import-profile`), presence of both profile-creation methods, absence of `--pdf`/`--style` mentions, and provider-agnostic wording.

**Acceptance Scenarios**:

1. **Given** a reader views `README.md`, **When** they scan the Quickstart & Commands section, **Then** `import-profile` appears immediately after `init`, both ways to create `data/master_profile.json` are documented (running `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`, or pasting existing resume text + `data/master_profile.example.json` into any LLM of choice, saving to `data/master_profile.json`, and running `resume-forge validate`), total line count is under ~140 lines, and neither `--pdf` nor `--style` is mentioned.
2. **Given** a reader checks `README.md`, `.env.example`, or CLI help text, **When** LLM provider options are described, **Then** wording is provider-agnostic—referencing local models (Ollama/LM Studio) or any cloud provider (e.g., Gemini, OpenAI, Anthropic, or OpenAI-compatible API)—rather than Gemini-only phrasing such as "Gemini key".

---

### Edge Cases

- What happens when an input `.docx` file is empty or contains only whitespace (no extractable text)? Exit with code 1 and a clear error rather than sending an empty prompt to the LLM.
- What happens when a source resume omits contact links or internal metadata (e.g., no GitHub URL, no LinkedIn URL, no `meta` fields)? Because those fields are relaxed to optional in `MasterProfile`, the import succeeds with omitted fields left unset/null rather than fabricating placeholder values.
- What happens when a `.docx` resume stores key information (contact info, experience, skills) inside tables or headers/footers in addition to body paragraphs? Deterministic extraction should read body paragraphs and table cells (and headers/footers if present) so important resume details are not silently dropped.
- What happens when the LLM wraps its JSON response in Markdown code fences (e.g., ```` ```json ... ``` ````)? The parser should handle clean JSON (and strip surrounding code fences if the existing LLM layer already does so) before validating against `MasterProfile`.
- What happens when the target output directory (e.g., `data/`) does not yet exist? Create parent directories automatically after validation succeeds so a failed import never leaves empty directories or partial files behind.
- What happens when no LLM provider is configured or reachable (e.g., missing credentials or local server offline)? Fail cleanly with exit code 1 and an actionable configuration error message.
- What happens when the existing output file is protected and `--force` is absent? Check overwrite protection *before* invoking the LLM so the user does not waste time or API credits.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a CLI command `resume-forge import-profile <input_file>` supporting optional flags `-o` / `--output` (default: `data/master_profile.json`), `-p` / `--provider NAME`, `-m` / `--model NAME`, and `--force`.
- **FR-002**: System MUST check that the output file does not already exist (unless `--force` is passed) **before** calling the LLM; if it exists without `--force`, the command MUST exit with code 1, leave the existing file unchanged, and display an error instructing the user to pass `--force`.
- **FR-003**: System MUST accept `.docx` input files unconditionally and `.pdf` input files when `pypdf` is already installed; if a `.pdf` file is provided and `pypdf` is not installed, the command MUST exit with code 1 and display a clear hint to pass a `.docx` file instead.
- **FR-004**: System MUST reject missing input files and unsupported file extensions with exit code 1 and a clear error listing accepted formats.
- **FR-005**: System MUST extract plain text from supported resume files deterministically in Python (without sending raw binary files to the LLM), and fail with exit code 1 if the extracted text is empty or whitespace-only.
- **FR-006**: System MUST support pluggable structured-output LLM providers for `local` (OpenAI-compatible endpoints such as Ollama/LM Studio), `gemini`, `openai`, and `anthropic`, respecting `-p`/`--provider` and `-m`/`--model` overrides, and MUST invoke the selected provider using the `MasterProfile` JSON schema to emit structured JSON representing the extracted resume while instructing the model not to fabricate missing facts.
- **FR-007**: System MUST relax contact and metadata fields that may be absent from real resumes (such as `meta` / `meta.*` and `basics` contact fields like email, phone, LinkedIn, and GitHub) to optional in `MasterProfile`—and relax the same contact fields to optional in `TailoredBasics` so imported profiles flow cleanly into `tailor` and `render`—while preserving type and format validation whenever a value is provided. Before writing to disk, `import-profile` MUST validate the LLM's returned JSON against `MasterProfile`; if parsing or validation fails, the command MUST exit with code 1, print a clear error message, and MUST NOT write or overwrite the output file.
- **FR-008**: Upon successful validation and write, the command MUST print a Rich confirmation summary including the output path and a reminder to review the generated profile and run `resume-forge validate`.
- **FR-009**: Documentation (`README.md`), `.env.example`, and relevant CLI help text MUST use provider-agnostic wording referencing local models (Ollama/LM Studio) or any cloud provider (e.g., Gemini, OpenAI, Anthropic, or OpenAI-compatible API) instead of Gemini-only phrasing (e.g., "Gemini key").
- **FR-010**: `README.md` MUST remain concise (under ~140 lines), omit any mention of `--pdf` or `--style`, place `import-profile` right after `init` in the Quickstart & Commands section, and briefly show both ways to create `data/master_profile.json`: (a) `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`, and (b) pasting existing resume text + `data/master_profile.example.json` into any LLM of choice, saving to `data/master_profile.json`, and running `resume-forge validate`.
- **FR-011**: Offline automated tests MUST cover `import-profile` with mocked LLM responses (valid `MasterProfile` saved, invalid JSON exit code 1 without writing, existing output file without `--force` exit code 1 without overwriting), relaxed optional fields in `MasterProfile`/`TailoredBasics`, and the new `openai`/`anthropic` provider adapters (mocked offline). README contract tests MUST be updated to reflect the new command order, provider list, and line count.
- **FR-012**: All changes MUST pass repository linting and test gates (`uv run ruff check .` and `uv run pytest`).

### Key Entities

- **Input Resume File**: A user-supplied `.docx` (or `.pdf` when optional PDF extraction is available) containing the candidate's existing resume text.
- **Extracted Plain Text**: Deterministic text representation read from the input resume file prior to LLM structuring.
- **MasterProfile**: The existing validated Pydantic schema representing a candidate's structured career profile (contact info, summary, experience, projects, education, skills, etc.) stored locally in `data/master_profile.json`, with metadata and optional contact fields relaxed to optional while keeping type/format checks when provided.
- **TailoredBasics**: The downstream contact-details contract used by `TailoredResume`, `tailor`, and `render`, relaxed consistently with `Basics` so imported profiles omitting optional contact links/details continue to validate downstream.
- **LLM Provider Configuration**: Active provider name (`local`, `gemini`, `openai`, or `anthropic`), endpoint, model name, and credentials resolved from CLI flags (`-p`/`--provider`, `-m`/`--model`) or environment configuration (`.env`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can convert an existing `.docx` resume into a schema-validated `data/master_profile.json` in a single CLI invocation, exiting with code 0 and displaying a clear confirmation and next-step reminder.
- **SC-002**: 100% of error conditions tested (missing `pypdf` for `.pdf`, unsupported extension, empty text, invalid JSON/schema output, existing output without `--force`) exit with code 1 and never create or overwrite the output file.
- **SC-003**: `README.md` remains under 140 lines, documents `import-profile` immediately after `init`, shows both profile-creation methods, contains zero mentions of `--pdf` or `--style`, and uses provider-agnostic LLM wording.
- **SC-004**: All offline unit tests for `import-profile` and all existing quality checks (`uv run ruff check .` and `uv run pytest`) pass with zero failures and zero live network calls.

## Assumptions

- `import-profile` and tailoring reuse the shared LLM provider abstraction in `src/resume_forge/llm/`, extended with native `openai` (reusing the existing `openai` dependency) and `anthropic` (added as a core dependency in `pyproject.toml`) provider implementations alongside `local` (OpenAI-compatible) and `gemini`.
- Although `pypdf>=5.0.0` is already listed in `pyproject.toml`, `import-profile` still guards the import at runtime so that if `pypdf` is unavailable in a given environment, `.pdf` inputs fail cleanly with exit code 1 and a hint to pass `.docx`.
- Existing `.env` variable names (`RESUME_FORGE_PROVIDER`, `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, `LOCAL_LLM_API_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`) remain backward-compatible; new provider settings (`OPENAI_API_KEY`/`OPENAI_MODEL`, `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL`) are documented alongside them in `.env.example`.
- Users remain responsible for reviewing the extracted `data/master_profile.json` for accuracy before running `resume-forge validate` and generating tailored resumes, in line with Constitution Principle III (Anti-Hallucination & Factual Integrity).
- Personal data files (`data/master_profile.json`, `jds/*`, `output/*`, `.env`) remain strictly gitignored per Constitution Principle II (Privacy & Git Hygiene).
