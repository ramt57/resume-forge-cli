# Feature Specification: Pluggable LLM Resume Tailoring Engine

**Feature Branch**: `003-llm-tailoring-engine`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Build Phase 3 of resume-forge: a pluggable LLM tailoring engine supporting both local OpenAI-compatible endpoints (Ollama / LM Studio) and the Gemini API, wired to a new `tailor` CLI command. No batch mode, PDF export, or verifier report yet."

## Clarifications

### Session 2026-12-18

- Q: How should candidate contact details, education entries, and certifications from the master profile be populated in the tailored resume output? → A: Allow the model to select and filter education entries and certifications based on job description relevance, while keeping contact basics verbatim.
- Q: How should the CLI load `.env` configuration when resolving LLM provider settings? → A: Automatically load `.env` when present, with shell environment variables and CLI flags taking precedence over `.env`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tailor a Resume to a Job Description via CLI (Priority: P1)

A candidate has a validated master career profile (`data/master_profile.json` or an explicit profile file) and a target job description saved as a `.txt` or `.md` file. By running `resume-forge tailor <jd_path>`, the candidate generates a 1-page-oriented, ATS-safe tailored `.docx` resume in the output directory (defaulting to `output/<jd_stem>_Resume.docx`) that highlights only the most relevant summary angle, target role subtitle, skill categories, experience bullets, and projects from their verified career history, without inventing any facts or credentials. Optionally, the candidate can pass `--save-json` to save the structured tailored resume alongside the `.docx` document for inspection or later re-rendering.

**Why this priority**: Delivering an end-to-end single-command workflow from master profile + job description to a tailored, formatted `.docx` resume is the primary value of Phase 3.

**Independent Test**: Can be fully tested by invoking `resume-forge tailor` with a sample master profile, a sample job description, and a deterministic test provider (without live network calls), verifying that a tailored `.docx` (and optional `.json` when `--save-json` is set) is created at the expected path with zero unrendered template placeholders and only facts drawn from the input profile.

**Acceptance Scenarios**:

1. **Given** a valid master profile, a `.txt` or `.md` job description file, and a configured inference provider, **When** the user runs `resume-forge tailor <jd_path>`, **Then** the system generates a tailored `.docx` resume at `output/<jd_stem>_Resume.docx` preserving single-column ATS formatting, formatted skill category labels, centered header, and right-aligned dates, and exits with code `0`.
2. **Given** a user passes `--input <profile.json>`, `--template <template.docx>`, `--output <custom.docx>`, and `--save-json`, **When** `resume-forge tailor <jd_path>` runs, **Then** the system reads the specified profile and template, writes the tailored `.docx` to `<custom.docx>`, and writes the validated tailored resume JSON alongside it (at `<custom_stem>.json` in the same directory).
3. **Given** a master profile containing `meta.tailoring_rules`, `basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, and `certifications`, **When** the tailoring engine prepares instructions for the language model, **Then** the instructions embed the candidate's verified profile facts, full job description text, and strict anti-hallucination rules forbidding invented experience, titles, dates, companies, degrees, links, or numeric metrics, while directing the model to keep contact `basics` verbatim and select the best summary angle, target role subtitle, top 4–6 skill categories (preserving original `snake_case` category keys), top 3–5 bullets per recent role (1–2 for older roles) guided by bullet tags, relevant projects, relevant education entries, relevant certifications, and concise bullets targeting at most 22 words.
4. **Given** existing `validate` and `render` CLI commands, **When** Phase 3 tailoring capabilities are added, **Then** `resume-forge validate` and `resume-forge render` continue to behave identically to prior phases without requiring any LLM configuration.

---

### User Story 2 - Switch Seamlessly Between Local and Cloud LLM Providers (Priority: P2)

A privacy-conscious candidate wants to run resume tailoring entirely offline against a local inference server (such as Ollama or LM Studio) using local environment configuration, or switch on demand to the cloud Gemini service via either a `.env` default (`RESUME_FORGE_PROVIDER`) or explicit CLI flags (`--provider` and optional `--model`). When required credentials, model settings, or endpoint reachability are missing or invalid, the candidate receives immediate, actionable diagnostics rather than cryptic failures.

**Why this priority**: Supporting both local-first and cloud providers with clear configuration boundaries fulfills the project's privacy and flexibility principles without locking users to a single vendor.

**Independent Test**: Can be tested independently by configuring `local` and `gemini` settings (and missing/invalid variants) via environment variables and CLI overrides (`--provider`, `--model`), verifying the correct provider is selected, model overrides take effect, and missing configuration or unreachable endpoints produce clear non-zero errors without live external API dependency in automated tests.

**Acceptance Scenarios**:

1. **Given** `LOCAL_LLM_BASE_URL` and `LOCAL_LLM_MODEL` (plus optional `LOCAL_LLM_API_KEY`) are configured in `.env` or environment variables, **When** the user selects `--provider local` or sets `RESUME_FORGE_PROVIDER=local`, **Then** the tailoring engine routes requests to the configured OpenAI-compatible endpoint using the specified model (or `--model` override if supplied).
2. **Given** `GEMINI_API_KEY` is configured (with optional `GEMINI_MODEL`, defaulting to `gemini-2.5-flash`), **When** the user selects `--provider gemini` or sets `RESUME_FORGE_PROVIDER=gemini`, **Then** the tailoring engine routes requests to the Gemini service using the configured or overridden model.
3. **Given** neither `--provider` nor `RESUME_FORGE_PROVIDER` is set, or required provider settings (such as `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, or `GEMINI_API_KEY`) are missing, or the local endpoint is unreachable, **When** tailoring is invoked, **Then** the system aborts before writing any output files and displays a clear diagnostic identifying the missing setting or connectivity issue and how to fix it.
4. **Given** a fresh repository checkout, **When** the user inspects `.env.example`, **Then** all local and Gemini provider configuration variables are documented with safe example defaults while `.env` remains excluded from version control.

---

### User Story 3 - Enforce Strict Output Validation and Bounded Retries (Priority: P3)

Language models occasionally return malformed payloads, unexpected keys, or missing required fields. Before any tailored resume is written to disk or rendered into a `.docx` file, the system strictly validates the model's structured response against the `TailoredResume` contract (rejecting any extra or unrecognized fields). If validation fails, the system automatically performs a bounded retry (up to 2 attempts total) with corrective feedback before failing cleanly with a clear error message.

**Why this priority**: Strict schema enforcement prevents malformed or hallucinated fields from leaking into rendered resumes and ensures predictable failure behavior when an LLM misbehaves.

**Independent Test**: Can be tested independently using mocked provider responses that return extra/unrecognized keys or invalid structure on the first attempt and valid data on the second attempt (confirming recovery), as well as repeated invalid responses (confirming bounded retry stops at the attempt cap and raises a clear error without writing output).

**Acceptance Scenarios**:

1. **Given** an inference provider returns a structured response containing unexpected or extra keys not defined by the tailored resume contract, **When** the tailoring engine validates the response, **Then** validation rejects the payload and triggers a retry attempt.
2. **Given** the first attempt fails schema validation and the second attempt returns a valid tailored resume payload, **When** tailoring runs, **Then** the system succeeds within its bounded retry budget and returns the validated tailored resume.
3. **Given** all allowed validation attempts (up to 2 attempts) fail schema validation, **When** tailoring runs, **Then** the system stops retrying, raises a clear validation diagnostic, and does not write or overwrite the target `.docx` or `.json` output files.

---

### Edge Cases

- What happens when `jd_path` does not exist, is a directory, is empty/whitespace-only, or has an unsupported file extension (anything other than `.txt` or `.md`)? The system fails before calling any LLM with a clear diagnostic explaining the invalid job description path or format.
- What happens when the input `MasterProfile` JSON is missing or fails validation? The system stops before calling any LLM and reports the profile validation errors.
- What happens when `--provider` is given an unknown provider name (neither `local` nor `gemini`)? The system exits with a non-zero code and lists the supported provider names.
- What happens when `--model` is supplied on the command line? It overrides the configured default model for whichever provider (`local` or `gemini`) is active for that invocation only.
- What happens when the output directory (e.g., `output/`) does not yet exist? The system creates parent directories automatically only after validation and rendering succeed (preserving safe write behavior if tailoring or rendering fails).
- What happens when a local OpenAI-compatible server (such as LM Studio) requires no real API key? `LOCAL_LLM_API_KEY` is optional and defaults safely so local servers without authentication work out of the box.
- What happens if an LLM response passes schema validation yet leaves unrendered template tags in the template? Existing template safety checks block writing broken `.docx` files and fail cleanly.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a unified tailoring provider abstraction capable of requesting structured resume outputs conforming to a target data contract, supporting interchangeable inference backends.
- **FR-002**: System MUST support a local OpenAI-compatible provider configurable via environment variables (`LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, and optional `LOCAL_LLM_API_KEY`) compatible with local servers such as Ollama and LM Studio.
- **FR-003**: System MUST support a Gemini provider configurable via `GEMINI_API_KEY` and `GEMINI_MODEL` (defaulting to `gemini-2.5-flash` when `GEMINI_MODEL` is unset).
- **FR-004**: System MUST automatically load a local `.env` file when present without overwriting already-set shell environment variables, resolve the active provider from `--provider` first and `RESUME_FORGE_PROVIDER` second (and `--model` over configured model defaults), and MUST fail with clear diagnostics if the provider is unspecified, unrecognized, missing required configuration, or unable to reach the configured endpoint.
- **FR-005**: System MUST load and validate the input `MasterProfile` JSON and read the job description from a `.txt` or `.md` file before invoking any LLM provider.
- **FR-006**: System MUST construct a grounding prompt that includes the candidate's verified `MasterProfile` facts, `meta.tailoring_rules`, and the job description text, explicitly prohibiting invention of experience, job titles, dates, companies, degrees, links, or numeric metrics, and requiring candidate contact `basics` to be preserved verbatim; after schema validation, the tailoring engine MUST deterministically restore `tailored.basics` from `MasterProfile.basics` verbatim so contact fields can never drift.
- **FR-007**: System MUST instruct the LLM to tailor content for a concise 1-page resume by choosing the best `summary_angle` and target role subtitle, selecting the top 4–6 relevant skill categories while preserving original `snake_case` category keys, selecting the top 3–5 bullets per recent role (1–2 for older roles) using bullet tags, selecting only relevant `projects_pool`, `education`, and `certifications` entries based on job description relevance, and keeping bullets concise (targeting at most 22 words).
- **FR-008**: System MUST strictly validate the LLM output against the `TailoredResume` contract (forbidding extra or unrecognized fields) and perform a bounded retry (up to 2 attempts total) upon schema validation failure before raising a clear error.
- **FR-009**: System MUST expose a `resume-forge tailor` CLI command accepting positional `jd_path`, `--input/-i` (defaulting to `data/master_profile.json`), `--provider/-p` (`local` or `gemini`), `--model/-m` (optional model override), `--template/-t` (defaulting to `templates/ats_classic.docx`), `--output/-o` (defaulting to `output/<jd_stem>_Resume.docx`), and `--save-json` (optional flag to also write the tailored resume JSON alongside the `.docx`).
- **FR-010**: System MUST render the validated tailored resume into a `.docx` document using the existing deterministic ATS-safe template rendering pipeline (preserving formatted skill labels, centered header, and tab-stopped right-aligned dates).
- **FR-011**: System MUST document all local and Gemini provider configuration variables in `.env.example` while keeping `.env` strictly excluded from version control.
- **FR-012**: System MUST preserve existing `resume-forge validate` and `resume-forge render` behavior unchanged without requiring LLM configuration, and MUST exclude batch mode, PDF export, and verifier reports from this phase.

### Key Entities *(include if feature involves data)*

- **Master Profile**: The candidate's validated source-of-truth career record containing metadata (`tailoring_rules`), contact basics, summary pool, categorized skills pool, tagged experience roles and bullets, optional projects, education, and certifications.
- **Job Description**: A `.txt` or `.md` document describing the target role requirements and qualifications used to guide selection and ordering of candidate facts.
- **Tailored Resume**: The strictly bounded, validated subset and ordering of candidate facts selected for a single target job description—containing `basics`, `summary`, `summary_angle`, `target_role`, selected `skills`, selected `experience` bullets, relevant `projects`, `education`, and `certifications`, with zero extra fields permitted.
- **LLM Provider Configuration**: Settings determining which inference backend (`local` or `gemini`), endpoint URL, credentials, and model identifier are used for a tailoring run.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Users can generate a tailored, ATS-safe `.docx` resume (and optional `.json` sidecar) from a valid master profile and `.txt`/`.md` job description in a single command (`resume-forge tailor <jd_path>`).
- **SC-002**: 100% of malformed or extra-field model outputs are caught by strict validation, with automatic bounded retry recovering transient formatting failures within 2 attempts and failing cleanly without writing corrupted files when retries are exhausted.
- **SC-003**: Automated verification suites achieve 100% pass rates across all unit and end-to-end CLI tests with zero live external network or LLM API calls required.
- **SC-004**: Existing profile validation and offline rendering workflows continue to pass 100% of existing checks with zero regressions or new LLM configuration prerequisites.

## Assumptions

- Users supply their own local inference server (such as Ollama or LM Studio) or Gemini API credentials when running live tailoring outside automated tests.
- When `--save-json` is passed, the tailored JSON file is written in the same directory as the `.docx` output using the same file stem (e.g., `output/<jd_stem>_Resume.json` or `<output_stem>.json` when `--output` is specified).
- Strict validation enforces schema structure and prohibits unrecognized fields in this phase; automated factual cross-checking ("verifier report"), batch processing across multiple job descriptions, and PDF conversion are explicitly deferred to subsequent phases.
- The existing single-column `.docx` template (`templates/ats_classic.docx`) already supports rendering `TailoredResume` fields including `target_role`, `summary_angle`, formatted skill labels, centered header, and tab-stopped dates.
