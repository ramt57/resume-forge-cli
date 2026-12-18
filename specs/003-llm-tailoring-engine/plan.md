# Implementation Plan: Pluggable LLM Resume Tailoring Engine

**Branch**: `003-llm-tailoring-engine` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

## Summary

Build Phase 3 of `resume-forge`: a pluggable LLM tailoring engine under `src/resume_forge/llm/` supporting local OpenAI-compatible servers (Ollama / LM Studio) and the Gemini API (`google-genai`), a grounding & bounded-retry tailoring orchestrator in `src/resume_forge/tailor.py`, and a new `resume-forge tailor` command in `src/resume_forge/cli.py` that reuses the Phase 1 profile validator and Phase 2 deterministic ATS-safe `.docx` renderer. All configuration variables are documented in `.env.example` (`.env` remains gitignored), and all automated tests run offline with mocked providers/clients.

## Technical Context

**Language/Version**: Python 3.11+ (project verified on Python 3.15.2 via `uv`)

**Primary Dependencies**:
- Existing: `typer>=0.12.0`, `rich>=13.7.0`, `pydantic[email]>=2.7.0`, `docxtpl>=0.18.0`, `python-docx>=1.1.2`
- Phase 3 additions: `openai>=1.50.0` (OpenAI-compatible client for Ollama/LM Studio), `google-genai>=1.0.0` (official Gemini SDK), `python-dotenv>=1.0.1` (`.env` loading with `override=False`)

**Storage**: Local filesystem inputs (`MasterProfile` JSON, `.txt`/`.md` job description, `.docx` template, optional `.env`) and outputs (`.docx` resume, optional `.json` sidecar)

**Testing**: `pytest` + `typer.testing.CliRunner` + `ruff` (linting/formatting), zero live network calls

**Target Platform**: Cross-platform local CLI (Windows, macOS, Linux)

**Project Type**: Single Python `src/` package CLI (`resume-forge`)

**Performance Goals**: Single-resume tailoring completes within one LLM round-trip (up to 2 on schema retry) plus <100ms local validation and `.docx` rendering

**Constraints**:
- Strictly single-column ATS-safe `.docx` output reusing `templates/ats_classic.docx` and `renderer.py`
- Zero live network/API calls in automated tests
- Strict `TailoredResume` (`extra="forbid"`) schema compliance with bounded 2-attempt retry
- Out of scope: batch mode, PDF export, verifier report

**Scale/Scope**: Single job description and single `MasterProfile` per invocation; 4 new modules under `llm/`, 1 orchestrator module (`tailor.py`), CLI subcommand (`tailor`), `.env.example` update, and unit/CLI tests

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design Gate | Post-Design Gate | Evidence |
|-----------|-----------------|------------------|----------|
| **I. Runtime & Packaging** | PASS | PASS | Python 3.11+ `src/resume_forge/` layout, Typer CLI, Rich output, Pydantic v2 validation, `pytest` + `ruff`. |
| **II. Privacy & Git Hygiene** | PASS | PASS | `.env` stays in `.gitignore`; `.env.example` updated with placeholder values; tests use mocked providers and temporary fixtures only. |
| **III. Anti-Hallucination & Factual Integrity** | PASS | PASS | Prompt embeds verified `MasterProfile` + `meta.tailoring_rules` + JD, preserves `basics` verbatim, forbids invented claims/metrics, and validates strictly against `TailoredResume` (`extra="forbid"`). |
| **IV. Local-First & Pluggable LLMs** | PASS | PASS | `validate` and `render` remain decoupled from LLM inference; `LLMProvider` abstraction supports both offline local OpenAI-compatible servers and Gemini API. |
| **V. Deterministic ATS-Safe Formatting** | PASS | PASS | `tailor` delegates rendering to existing `render_resume()` and `templates/ats_classic.docx`, preserving formatted `snake_case` skill labels, centered header, and tab-stopped dates. |
| **VI. Small, Verifiable Phases** | PASS | PASS | Scoped strictly to Phase 3 (no batch/PDF/verifier); gated on `uv run ruff check .` and `uv run pytest`. |

## Project Structure

### Documentation (this feature)

```text
specs/003-llm-tailoring-engine/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    ├── cli-tailor.md
    └── llm-provider.md
```

### Source Code (repository root)

```text
src/resume_forge/
├── __init__.py
├── cli.py                  # Add `tailor` command; keep `validate` & `render` unchanged
├── renderer.py             # Existing Phase 2 renderer (reused)
├── schema.py               # Existing MasterProfile & TailoredResume models (reused)
├── validator.py            # Existing MasterProfile validator (reused)
├── tailor.py               # New: JD loader, prompt builder, bounded-retry tailoring engine
└── llm/
    ├── __init__.py         # Exports LLMProvider, errors, create_provider
    ├── base.py             # Abstract LLMProvider, exception hierarchy, JSON fence cleaner
    ├── factory.py          # .env loader, config resolution, provider factory
    ├── local_provider.py   # OpenAI-compatible client (Ollama / LM Studio)
    └── gemini_provider.py  # Google GenAI SDK provider

tests/
├── test_cli.py             # Existing + `tailor` end-to-end CLI tests (mocked provider)
├── test_llm_providers.py   # New: provider selection, `.env` precedence, error handling, SDK mocks
├── test_tailor.py          # New: prompt grounding, strict validation, retry recovery/exhaustion, JD checks
├── test_renderer.py        # Existing (unchanged)
├── test_schema.py          # Existing (unchanged)
├── test_templates.py       # Existing (unchanged)
└── test_validator.py       # Existing (unchanged)

.env.example                # Updated with RESUME_FORGE_PROVIDER, LOCAL_LLM_*, GEMINI_*
pyproject.toml              # Add openai, google-genai, python-dotenv dependencies
```

**Structure Decision**: Single-package `src/resume_forge/` layout extending Phase 1–2 cleanly with a dedicated `llm/` subpackage and `tailor.py` orchestrator, matching the repository structure and Constitution Principle I.

## Complexity Tracking

No Constitution violations; all gates pass without exceptions.
