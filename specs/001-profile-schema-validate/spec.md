# Feature Specification: Profile Schema, Privacy Guardrails, and CLI Validation

**Feature Branch**: `001-profile-schema-validate`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Build Phase 1 of resume-forge: repository scaffold, privacy guardrails, Pydantic v2 schemas, and the validate CLI command. No LLM calls and no .docx rendering yet."

## Clarifications

### Session 2026-12-18

- Q: Should contact and link fields (`email`, `linkedin`, `github`, `google_play_dev`, and project `link`) be validated as plain strings rather than strict email or URL formats? → A: Enforce strict email/URL format validation (rejecting non-URL/non-email strings, including placeholders, as schema errors).
- Q: How should the profile schema handle unexpected or misspelled JSON keys in a user's `master_profile.json`? → A: Warn on unknown keys without failing schema validation.
- Q: Should the `TailoredResume` output contract include tailoring metadata alongside the rendered resume sections? → A: Include core resume sections plus optional tailoring metadata (`target_role`, `summary_angle`, `notes`).
- Q: What data shape should `meta.tailoring_rules` accept in `MasterProfile`? → A: Accept either a list of rule strings or a key-value object.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Validate Master Profile via CLI (Priority: P1)

A user prepares a master career profile JSON file (either at the default path `data/master_profile.json` or an explicit file path such as `data/master_profile.example.json`) and runs the `resume-forge validate` command to verify that their data is complete, well-structured, and ready for downstream resume generation. The command reports whether the profile passes structural validation, warns about any remaining unfilled `[bracket]` placeholders along with their exact field paths, and returns an appropriate exit status.

**Why this priority**: Profile validation is the entry point for every user workflow; catching structural errors and leftover template placeholders before tailoring prevents downstream failures and broken resumes.

**Independent Test**: Can be fully tested by invoking `resume-forge validate` against the starter example profile, a valid custom profile, profiles with missing fields or malformed entries, and profiles containing `[bracket]` placeholders, verifying exit codes and diagnostic output without needing any LLM or document renderer.

**Acceptance Scenarios**:

1. **Given** a valid profile file at `data/master_profile.example.json`, **When** the user runs `resume-forge validate data/master_profile.example.json`, **Then** the tool reports successful validation and exits with code `0`.
2. **Given** a valid profile file exists at the default location `data/master_profile.json`, **When** the user runs `resume-forge validate` with no path argument, **Then** the tool validates `data/master_profile.json`, reports success, and exits with code `0`.
3. **Given** a profile file has valid structure but contains unfilled placeholders such as `[XX]` or `[Your Name]` in `basics`, `summary_pool`, `experience_pool`, or `projects_pool` (or other content sections), **When** the user runs `resume-forge validate <path>`, **Then** the tool prints a clear warning identifying each placeholder and its exact field path (for example, `basics.name` or `experience_pool[0].bullets[1].text`), does not crash, and exits with code `0`.
4. **Given** a profile file is missing required fields, contains malformed experience bullets, or has invalid JSON syntax, **When** the user runs `resume-forge validate <path>`, **Then** the tool displays clear validation errors identifying the failing field paths and exits with a non-zero status code.
5. **Given** the target profile path does not exist, **When** the user runs `resume-forge validate <path>`, **Then** the tool displays a clear file-not-found error message and exits with a non-zero status code.

---

### User Story 2 - Initialize Workspace with Privacy Guardrails and Starter Example (Priority: P2)

A user clones or sets up the `resume-forge` repository and receives an immediately usable workspace layout containing an anonymized starter profile (`data/master_profile.example.json`), an example environment configuration (`.env.example`), standard working directories (`data/`, `jds/`, `templates/`, `output/`, `tests/`), and strict version-control ignore rules so personal profiles, job descriptions, generated resumes, and secrets are never accidentally committed.

**Why this priority**: Protecting personal career and contact information while giving users an accurate starter template is essential before anyone adds real data to the repository.

**Independent Test**: Can be fully tested by inspecting the repository directory structure, validating the anonymized starter profile, and verifying that version-control ignore rules exclude personal data paths while permitting `.gitkeep` and `*.example.*` files.

**Acceptance Scenarios**:

1. **Given** a fresh repository workspace, **When** a user inspects the directory layout, **Then** `data/master_profile.example.json`, `.env.example`, and working directories (`data/`, `jds/`, `templates/`, `output/`, `tests/`) are present, and `data/master_profile.example.json` contains no real personal identifiable information.
2. **Given** a user places personal files at `data/master_profile.json`, `jds/sample.txt`, `output/resume.docx`, and `.env`, **When** version-control status is checked, **Then** all four personal/secret locations are ignored while `.gitkeep` and `*.example.*` template files remain trackable.

---

### User Story 3 - Define Structured Input and Output Data Contracts (Priority: P3)

Downstream tailoring and document-rendering phases require a strict, shared contract separating the raw `MasterProfile` input from the `TailoredResume` output structure so later features can select, reorder, and tighten profile facts without inventing ungrounded attributes.

**Why this priority**: Defining both input and output contracts in Phase 1 establishes the anti-hallucination boundary before any tailoring or rendering code is written.

**Independent Test**: Can be tested independently via automated contract checks that instantiate and validate both `MasterProfile` and `TailoredResume` data models against valid and invalid payloads.

**Acceptance Scenarios**:

1. **Given** a complete master profile payload matching the documented top-level sections (`meta`, `basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, `certifications`), **When** validated against the `MasterProfile` contract, **Then** all fields are parsed and normalized cleanly.
2. **Given** a tailored resume payload containing selected basics, chosen summary, filtered skills, selected experience entries with bullets, selected projects, included education, and certifications, **When** validated against the `TailoredResume` contract, **Then** it passes validation and enforces required structural constraints without invoking any LLM or renderer.

---

### Edge Cases

- What happens when `resume-forge validate` is run with no arguments and `data/master_profile.json` does not yet exist? The command MUST emit an actionable error message (suggesting copying `data/master_profile.example.json` or providing a path) and exit non-zero.
- What happens when the input file exists but is empty, contains invalid UTF-8, or is malformed JSON? The command MUST report a readable parse error and exit non-zero without an unhandled traceback.
- What happens when optional fields (such as `basics.google_play_dev` or `experience_pool[*].company_context`) are omitted or `null`, or when `projects_pool` or `certifications` is omitted or empty (`[]`)? Schema validation MUST succeed cleanly.
- What happens when `experience_pool` bullets contain non-bracketed square text vs. placeholder patterns, or when placeholders appear inside nested lists or dictionaries (such as `skills_pool`, `summary_pool`, `experience_pool[i].bullets[j].text`, `projects_pool[i].summary`)? Placeholder scanning MUST walk nested structures recursively and report exact dot/index paths (e.g., `experience_pool[0].bullets[1].text`, `summary_pool.general`, `basics.name`) without crashing. Note: if a bracketed placeholder is placed in a strictly typed email or URL field (`basics.email`, `basics.linkedin`, `basics.github`, `basics.google_play_dev`, or non-null `projects_pool[*].link`), schema validation rejects it as a format error rather than a warning.
- What happens when a user runs `resume-forge validate` on `data/master_profile.example.json` vs. a customized profile with `[XX]` metrics? Both must exit `0` if structurally valid, while clearly listing any detected placeholder warnings.
- What happens when a profile JSON includes unexpected or misspelled keys (such as `experiance_pool` or custom comment fields like `_note`)? Extra optional keys inside `meta` MUST be silently permitted so users can evolve their profile, while unknown keys anywhere else in the profile MUST allow schema validation to pass (exit `0` if all required fields are valid) and emit a clear warning identifying each unknown key path.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST provide an installable command-line entry point named `resume-forge` with a `validate` subcommand accepting an optional file path argument that defaults to `data/master_profile.json`.
- **FR-002**: The `validate` command MUST verify that the target JSON file exists, is readable UTF-8 JSON, and conforms to the `MasterProfile` data contract.
- **FR-003**: On schema validation failure, missing file, or malformed JSON, `resume-forge validate` MUST display clear, field-level error diagnostics and exit with a non-zero exit code.
- **FR-004**: On valid schema compliance, `resume-forge validate` MUST exit with code `0`, even when placeholder warnings are reported.
- **FR-005**: The validation workflow MUST inspect content sections (`basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, `certifications`) for unfilled `[bracket]` placeholders (such as `[XX]`, `[Your Name]`, or `[Company]`, excluding strictly typed email/URL fields, which fail schema validation first) and report each finding as a warning with its exact nested field path without crashing.
- **FR-006**: The `MasterProfile` contract MUST validate all top-level sections and their fields:
  - `meta`: `schema_version`, `owner`, `years_of_experience`, `primary_focus`, `primary_domain`, `career_interests`, `secondary_strengths`, `description`, `tailoring_rules` (either a list of rule strings or a key-value object), `status`.
  - `basics`: `name`, `location`, `email` (strict email format), `phone`, `linkedin` (strict URL format), `github` (strict URL format), `languages_spoken`, `target_titles`, and optional `google_play_dev` (strict URL format when provided).
  - `summary_pool`: mapping of angle key to summary string.
  - `skills_pool`: mapping of category key to list of skill strings.
  - `experience_pool`: list of entries containing `id`, `role`, `company`, optional `company_context`, `location`, `dates`, and `bullets` (each bullet having `id`, `tags`, `text`).
  - `projects_pool`: list of optional entries containing `id`, `name`, `type`, `include_by_default`, `link` (optional/nullable; strict URL format when provided), `tech_stack`, `tags`, `summary`.
  - `education`: list of entries containing `degree`, `institution`, `location`, `dates`, `include_by_default`.
  - `certifications`: list of certification strings.
- **FR-007**: The system MUST define a `TailoredResume` output contract representing the structured resume content produced for downstream rendering phases: core resume sections (`basics`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`) plus optional tailoring metadata (`target_role`, `summary_angle`, `notes`).
- **FR-008**: The repository MUST include an anonymized starter profile at `data/master_profile.example.json` that conforms to the `MasterProfile` schema and passes `resume-forge validate` with exit code `0`.
- **FR-009**: The repository MUST enforce privacy guardrails via version-control ignore rules that exclude `data/master_profile.json`, `jds/*`, `output/*`, and `.env` while allowing `.gitkeep` placeholders and `*.example.*` template files (including `.env.example` and `data/master_profile.example.json`).
- **FR-010**: The repository MUST scaffold standard workspace directories (`data/`, `jds/`, `templates/`, `output/`, `tests/`) and exclude LLM inference calls and `.docx`/`.pdf` document rendering from Phase 1.
- **FR-011**: When unexpected or unknown keys appear in a `MasterProfile` JSON input outside of `meta`, validation MUST emit a clear non-fatal warning identifying each unknown key path rather than failing schema compliance; extra optional keys inside `meta` MUST be silently permitted without warnings.

### Key Entities *(include if feature involves data)*

- **MasterProfile**: Complete single-source-of-truth candidate dataset containing `meta`, `basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, and `certifications`.
- **ExperienceEntry & ExperienceBullet**: A career position record (`id`, `role`, `company`, optional `company_context`, `location`, `dates`) paired with structured, taggable achievement statements (`id`, `tags`, `text`).
- **ProjectEntry**: An optional portfolio or side-project record (`id`, `name`, `type`, `include_by_default`, `link`, `tech_stack`, `tags`, `summary`).
- **EducationEntry**: An academic credential record (`degree`, `institution`, `location`, `dates`, `include_by_default`).
- **TailoredResume**: Downstream output contract capturing the subset and ordering of facts selected from a `MasterProfile` for rendering (selected `basics`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`) plus optional tailoring metadata (`target_role`, `summary_angle`, `notes`).
- **PlaceholderWarning**: A non-fatal validation diagnostic recording an unfilled bracketed token and its exact field path in the profile.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Running `resume-forge validate data/master_profile.example.json` completes in under 2 seconds and exits with code `0`.
- **SC-002**: 100% of tested invalid profiles (missing required fields, malformed bullets, or invalid JSON) exit with a non-zero code and identify the failing field path in output.
- **SC-003**: 100% of tested profiles containing unfilled `[bracket]` placeholders across `basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, or `certifications` report a warning containing the exact field path without crashing.
- **SC-004**: Checking version-control tracking against sample files at `data/master_profile.json`, `jds/sample.txt`, `output/sample.docx`, and `.env` confirms 0 personal or secret files are eligible to be tracked, while `.env.example`, `data/master_profile.example.json`, and directory `.gitkeep` markers remain tracked.
- **SC-005**: Automated verification suite covers valid example profile loading, missing required fields, malformed bullets, `TailoredResume` contract validation, and placeholder detection with 100% of tests and static quality checks passing.

## Assumptions

- Bracket placeholder detection targets `[...]` patterns inside user-facing content sections (`basics`, `summary_pool`, `skills_pool`, `experience_pool`, `projects_pool`, `education`, `certifications`) rather than `meta` configuration fields, while avoiding false-positive failures by emitting warnings instead of rejecting structurally valid profiles.
- Optional fields such as `basics.google_play_dev`, `experience_pool[*].company_context`, and optional project link/fields accept `None`/`null` or empty values as appropriate, and list fields such as `projects_pool` and `certifications` may be omitted or empty lists.
- `data/master_profile.example.json` uses realistic, clearly synthetic/anonymized placeholder data (and does not include real personal contact details); any intentional example metric/text does not contain real PII.
- `TailoredResume` is established in Phase 1 as the typed output contract for Phases 2+ (tailoring and rendering) and does not require a CLI command or renderer execution in Phase 1.
- Phase 1 explicitly defers all LLM client integration, job description parsing, and `.docx`/`.pdf` document generation to subsequent phases.
