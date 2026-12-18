<!--
Sync Impact Report
- Version change: uninitialized template -> 1.0.0
- Modified principles:
  - [PRINCIPLE_1_NAME] -> I. Runtime & Packaging
  - [PRINCIPLE_2_NAME] -> II. Privacy & Git Hygiene (NON-NEGOTIABLE)
  - [PRINCIPLE_3_NAME] -> III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE)
  - [PRINCIPLE_4_NAME] -> IV. Local-First & Pluggable LLMs
  - [PRINCIPLE_5_NAME] -> V. Deterministic ATS-Safe Formatting
- Added sections:
  - VI. Small, Verifiable Phases
  - Technology & Repository Constraints
  - Development Workflow & Quality Gates
- Removed sections: None
- Follow-up TODOs: None
-->
# resume-forge Constitution

## Core Principles

### I. Runtime & Packaging

The project MUST target Python 3.11+ using a standard `src` layout (`src/resume_forge/`) configured
via `pyproject.toml`. CLI commands MUST be built with Typer, terminal output MUST use Rich, domain
schemas and validation MUST use Pydantic v2, and automated quality checks MUST use `pytest` and
`ruff`.

Rationale: Standardized packaging, typed schema validation, and unified tooling keep the CLI
installable, maintainable, and verifiable across local environments.

### II. Privacy & Git Hygiene (NON-NEGOTIABLE)

Personal user data MUST NEVER be tracked or committed to Git. Repository ignore rules MUST strictly
exclude `data/master_profile.json`, `jds/*`, `output/*`, and `.env`, permitting only `.gitkeep`
placeholders and `*.example.*` template files in version control.

Rationale: Users drop sensitive career histories, contact details, and target job descriptions
directly into the workspace; strict Git hygiene prevents accidental credential or PII leaks.

### III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE)

Resume tailoring and generation logic MUST NEVER invent experience, job titles, employment dates,
companies, degrees, links, or numeric metrics. Tailoring logic MAY only select, reorder, or tighten
facts explicitly present in the input `master_profile.json`.

Rationale: Generated resumes must remain strictly truthful representations of the candidate's
provided record, free from fabricated achievements or credentials.

### IV. Local-First & Pluggable LLMs

Document rendering MUST remain decoupled from LLM inference so users can generate resumes without
any LLM configured. When LLM-assisted tailoring is enabled, the architecture MUST support pluggable
backends—including local OpenAI-compatible endpoints (such as Ollama or LM Studio) and the Gemini
API—without requiring cloud connectivity for core CLI or rendering operation.

Rationale: Decoupling rendering from inference guarantees offline reliability, full data ownership,
and seamless switching between no-LLM, local model, and hosted API workflows.

### V. Deterministic ATS-Safe Formatting

The renderer MUST generate clean, single-column `.docx` templates programmatically without
multi-column tables or text boxes, and produce ATS-safe `.docx` and `.pdf` resume artifacts. Given
identical structured inputs and template configuration, formatting output MUST be deterministic.

Rationale: Complex layout primitives such as multi-column tables and floating text boxes frequently
break Applicant Tracking System parsers and introduce non-reproducible formatting drift.

### VI. Small, Verifiable Phases

Implementation MUST advance in small, incremental phases with well-defined verification boundaries.
Every phase MUST pass both `ruff` and `pytest` cleanly before the phase is marked complete.

Rationale: Enforcing lint, formatting, and test gates at every phase boundary catches regressions
early and keeps each change set small and auditable.

## Technology & Repository Constraints

- **Language & Packaging**: Python 3.11+, `pyproject.toml`, `src/resume_forge/` package layout.
- **Core Libraries**: Typer (CLI), Pydantic v2 (profile/config validation), Rich (CLI output).
- **Quality Tooling**: `pytest` (unit/integration tests), `ruff` (linting and formatting).
- **Workspace Data Boundaries**:
  - `data/master_profile.json` (ignored; sample schema provided only via `*.example.*` files)
  - `jds/` (ignored contents except `.gitkeep` or `*.example.*`)
  - `output/` (ignored contents except `.gitkeep`)
  - `.env` (ignored; sample variables provided only via `*.example.*` files)
- **Inference Modes**: Standalone deterministic mode (no LLM), local OpenAI-compatible endpoint
  (Ollama / LM Studio), and Gemini API.

## Development Workflow & Quality Gates

- All feature specifications, implementation plans, and task lists MUST trace their design choices
  to Core Principles I–VI before coding begins.
- Before completing any phase or task, contributors MUST run `ruff` and `pytest` and verify zero
  failures or skipped quality gates.
- Changes touching `.gitignore`, profile schemas, LLM prompts/adapters, or `.docx`/`.pdf` renderers
  MUST include verification that no personal data paths are tracked and no ungrounded fields are
  introduced during tailoring.

## Governance

This constitution supersedes all ad-hoc development practices in `resume-forge`. Any conflict
between a feature specification, plan, or implementation and these Core Principles MUST be resolved
in favor of the constitution or handled via an explicit constitutional amendment.

Amendments MUST update `.specify/memory/constitution.md`, document the rationale and impacted
principles, increment the version according to semantic versioning (`MAJOR` for incompatible principle
removals or redefinitions, `MINOR` for added principles or materially expanded guidance, `PATCH`
for clarifications and wording refinements), and refresh `Last Amended` to the current ISO date.

Compliance with Core Principles I–VI MUST be verified during specification review, planning, and
phase-completion checks.

**Version**: 1.0.0 | **Ratified**: 2026-12-18 | **Last Amended**: 2026-12-18
