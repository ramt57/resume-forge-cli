# Implementation Plan: Profile Schema, Privacy Guardrails, and CLI Validation

**Branch**: `001-profile-schema-validate` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

**Note**: This plan was produced by `/speckit-plan` for Phase 1 of `resume-forge`.

## Summary

Phase 1 establishes the `resume-forge` Python package scaffold (`src/resume_forge/`), privacy-first `.gitignore` rules and `.env.example`, an anonymized starter `data/master_profile.example.json`, strict-where-appropriate Pydantic v2 contracts for `MasterProfile` (input) and `TailoredResume` (output), recursive placeholder and unknown-key inspection, the Typer + Rich `resume-forge validate` CLI command, and pure unit tests in `tests/`. No LLM inference or `.docx`/`.pdf` rendering is included in Phase 1.

## Technical Context

**Language/Version**: Python 3.11+ (`requires-python = ">=3.11"`)

**Primary Dependencies**: `typer` (CLI), `rich` (terminal output), `pydantic[email]` (Pydantic v2 schema + `EmailStr`/`AnyHttpUrl` validation); build backend `hatchling` (`uv` / `pip` compatible `pyproject.toml`)

**Storage**: Local JSON files (`data/master_profile.json`, `data/master_profile.example.json`), local `.env` configuration (`.env.example` template)

**Testing**: `pytest` (unit + CLI runner tests) and `ruff` (linting/formatting)

**Target Platform**: Cross-platform local CLI (Windows, macOS, Linux)

**Project Type**: Local-first Python CLI & reusable library (`src` layout)

**Performance Goals**: `resume-forge validate` completes in `< 2s` on typical master profiles

**Constraints**: Offline-only in Phase 1 (zero LLM calls, zero `.docx`/`.pdf` rendering); strict Git exclusion of `data/master_profile.json`, `jds/*`, `output/*`, `.env`; strict email/URL format checks on contact/link fields; non-fatal warnings for `[bracket]` placeholders and unknown keys (with `meta` allowing extra keys silently)

**Scale/Scope**: Single-user local profile validation (tens of experience entries, tens to hundreds of bullets, lightweight JSON payloads < 1 MB)

## Constitution Check

*GATE: Evaluated before Phase 0 research and re-checked after Phase 1 design.*

| Principle | Pre-Design Gate | Post-Design Re-Check | Notes |
|-----------|-----------------|----------------------|-------|
| I. Runtime & Packaging | PASS | PASS | Python 3.11+, `src/resume_forge/`, `pyproject.toml`, Typer, Rich, Pydantic v2, `pytest`, `ruff` |
| II. Privacy & Git Hygiene (NON-NEGOTIABLE) | PASS | PASS | `.gitignore` ignores `data/master_profile.json`, `jds/*` (`!jds/.gitkeep`), `output/*` (`!output/.gitkeep`), `.env`; commits only `.gitkeep` and `*.example.*` |
| III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE) | PASS | PASS | `TailoredResume` contract cleanly separates grounded input pool from downstream tailored output; no fabrication/LLM in Phase 1 |
| IV. Local-First & Pluggable LLMs | PASS | PASS | Phase 1 has zero LLM dependencies or network calls; `.env.example` documents optional future backend settings only |
| V. Deterministic ATS-Safe Formatting | PASS | PASS | `.docx`/`.pdf` rendering deferred; `templates/` scaffolded with `.gitkeep` and `TailoredResume` contract ready for Phase 3 |
| VI. Small, Verifiable Phases | PASS | PASS | Scope strictly bounded to Phase 1; verified by `ruff check .` and `pytest` |

Zero constitutional violations or exceptions required.

## Project Structure

### Documentation (this feature)

```text
specs/001-profile-schema-validate/
├── plan.md              # This file (/speckit-plan output)
├── research.md          # Phase 0 technical decisions
├── data-model.md        # Phase 1 Pydantic v2 models & diagnostics
├── quickstart.md        # Phase 1 setup & validation guide
├── contracts/           # Phase 1 CLI & JSON schema contracts
│   ├── cli-validate.md
│   └── profile-contracts.md
└── tasks.md             # Phase 2 output (/speckit-tasks - not created here)
```

### Source Code (repository root)

```text
.
├── .gitignore
├── .env.example
├── pyproject.toml
├── data/
│   └── master_profile.example.json
├── jds/
│   └── .gitkeep
├── templates/
│   └── .gitkeep
├── output/
│   └── .gitkeep
├── src/
│   └── resume_forge/
│       ├── __init__.py
│       ├── schema.py        # Pydantic v2 MasterProfile & TailoredResume models
│       ├── validator.py     # File loading, schema validation, placeholder & unknown-key scanners
│       └── cli.py           # Typer + Rich CLI (`resume-forge validate [PATH]`)
└── tests/
    ├── __init__.py
    ├── test_schema.py       # MasterProfile & TailoredResume contract tests
    ├── test_validator.py    # Placeholder detection, unknown keys, malformed JSON/bullets tests
    └── test_cli.py          # Typer CliRunner tests for validate command & exit codes
```

**Structure Decision**: Single-package `src/` layout (`src/resume_forge/`) with pure validation logic split into `schema.py` + `validator.py` and presentation/exit-code handling in `cli.py`, paired with pure unit tests in `tests/` and privacy-guarded working directories at repository root.

## Complexity Tracking

> No Constitution Check violations; no complexity justifications needed.
