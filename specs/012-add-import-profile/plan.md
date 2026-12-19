# Implementation Plan: Add `import-profile` Command, Multi-Provider Support & README v0.2.0

**Branch**: `012-add-import-profile` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

## Summary

Add the `resume-forge import-profile` CLI command to deterministically extract plain text from `.docx` (and `.pdf` when `pypdf` is available) and convert it into a validated `MasterProfile` JSON file using any configured LLM provider. Expand the LLM provider layer with native `openai` and `anthropic` providers alongside `local` and `gemini` (adding `anthropic` as a core dependency), relax optional metadata and contact fields in both `MasterProfile` and `TailoredBasics` so real resumes import cleanly without fabricating data, generalize provider wording across CLI/templates/docs, and update `README.md` concisely (< 140 lines) for `v0.2.0` with full offline test coverage.

## Technical Context

**Language/Version**: Python 3.11+ (`src/resume_forge/` layout)

**Primary Dependencies**: Typer, Rich, Pydantic v2 (`pydantic[email]`), `python-docx`, `docxtpl`, `python-dotenv`, `reportlab`, `pypdf>=5.0.0`, `openai>=1.50.0`, `google-genai>=1.0.0`, plus new core dependency `anthropic`

**Storage**: Local filesystem only (`data/master_profile.json`, `.env`, gitignored workspace files)

**Testing**: `pytest` (offline mocked unit/integration tests) and `ruff` (linting/formatting)

**Target Platform**: Cross-platform CLI (macOS, Linux, Windows, Termux)

**Project Type**: CLI tool

**Performance Goals**: Deterministic local extraction & validation complete in < 1s; overwrite/file checks fail fast before any LLM network call

**Constraints**: Offline-capable core and tests; never commit personal data or API keys; `README.md` strictly `< 140` lines with zero `--pdf` or `--style` mentions; strict JSON validation before writing output

**Scale/Scope**: Single-user local CLI; single resume file per `import-profile` invocation; 4 supported LLM providers (`local`, `gemini`, `openai`, `anthropic`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|-----------|--------|--------------|
| I. Runtime & Packaging | PASS | Python 3.11+, `src/resume_forge/`, Typer CLI, Rich output, Pydantic v2 schemas, `pytest` + `ruff` |
| II. Privacy & Git Hygiene (NON-NEGOTIABLE) | PASS | `data/master_profile.json`, `jds/*`, `output/*`, `.env` remain gitignored; API keys sanitized from error strings |
| III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE) | PASS | Prompt forbids inventing facts; relaxing missing contact/metadata fields avoids fabricating placeholders; Rich reminder prompts user review + `validate` |
| IV. Local-First & Pluggable LLMs | PASS | Rendering remains decoupled from LLMs; pluggable backends extended cleanly to `local`, `gemini`, `openai`, `anthropic` |
| V. Deterministic ATS-Safe Formatting | PASS | Plain-text extraction is deterministic; renderer formatting unchanged |
| VI. Small, Verifiable Phases | PASS | Changes scoped cleanly across schema, LLM providers, `profile_importer.py`, CLI, docs, and tests; gated by `uv run ruff check .` and `uv run pytest` |

**Post-Design Re-Check**: All 6 core principles remain PASS after Phase 0 & Phase 1 design. Note that relaxing `MasterProfile`/`TailoredBasics` directly reinforces Principle III (no fabricated placeholders). No constitutional violations require justification.

## Project Structure

### Documentation (this feature)

```text
specs/012-add-import-profile/
├── spec.md              # Feature specification (with Clarifications)
├── plan.md              # This file (/speckit-plan output)
├── research.md          # Phase 0 design decisions
├── data-model.md        # Phase 1 schema & provider data model
├── quickstart.md        # Phase 1 validation guide
├── contracts/
│   └── cli-contract.md  # CLI, provider factory & README contracts
└── checklists/
    └── requirements.md  # Spec quality checklist
```

### Source Code (repository root)

```text
pyproject.toml                        # Add `anthropic` core dependency
.env.example                          # Provider-agnostic wording + OpenAI/Anthropic vars
README.md                             # Concise v0.2.0 docs (<140 lines), import-profile after init

src/resume_forge/
├── schema.py                         # Relax optional meta & contact fields in MasterProfile/TailoredBasics
├── profile_importer.py               # NEW: deterministic .docx/.pdf text extraction & LLM import flow
├── cli.py                            # Add `import-profile`; update validate fallback & provider help text
├── tailor.py                         # Handle optional profile.meta / tailoring_rules safely
├── pdf.py                            # Skip None/empty contact fields when formatting header lines
├── template_importer.py              # Generalize hardcoded "(local or gemini)" error text
├── starter/
│   └── .env.example                  # Keep in sync with root .env.example
└── llm/
    ├── __init__.py                   # Export OpenAIProvider, AnthropicProvider & defaults
    ├── factory.py                    # Support local | gemini | openai | anthropic
    ├── openai_provider.py            # NEW: native OpenAI structured-output provider
    └── anthropic_provider.py         # NEW: native Anthropic structured-output provider

tests/
├── test_profile_importer.py          # NEW: offline unit & CLI tests for import-profile
├── test_llm_providers.py             # Extend with OpenAIProvider, AnthropicProvider & factory tests
├── test_schema.py                    # Update/add tests for relaxed optional fields
├── test_validator.py                 # Update/add tests matching relaxed schema & optional meta
├── test_cli.py                       # Update provider help assertions if needed
└── test_templates.py                 # Update README contract test (order, provider list, <140 lines)
```

**Structure Decision**: Single-project `src/resume_forge/` layout matching all prior features, introducing only `profile_importer.py`, `llm/openai_provider.py`, `llm/anthropic_provider.py`, and `tests/test_profile_importer.py`.

## Complexity Tracking

No Constitution Check violations. No extra abstractions beyond the existing module boundaries.
