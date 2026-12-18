# Quickstart & Validation Guide: Pluggable LLM Resume Tailoring Engine

**Feature**: `003-llm-tailoring-engine` | **Date**: 2026-12-18

## Prerequisites

1. Python 3.11+ environment synced with `uv sync` (including Phase 3 dependencies: `openai`, `google-genai`, `python-dotenv`).
2. Validated profile (`data/master_profile.json`, or `data/master_profile.example.json` for dry runs) and generated template (`templates/ats_classic.docx`).
3. Provider configuration in `.env` (copied from `.env.example`, never committed) or shell environment variables:
   - Local server: `RESUME_FORGE_PROVIDER=local`, `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL` (optional `LOCAL_LLM_API_KEY`).
   - Gemini API: `RESUME_FORGE_PROVIDER=gemini`, `GEMINI_API_KEY` (optional `GEMINI_MODEL`, defaults to `gemini-2.5-flash`).

## Automated Verification (Zero Live Network Calls)

Run linting and full unit/CLI tests:

```powershell
uv run ruff check .
uv run pytest
```

**Expected Outcome**:
- Zero `ruff` lint errors across `src/` and `tests/`.
- All Phase 1 (`validate`), Phase 2 (`render`, `templates`), and Phase 3 (`llm` providers, `tailor`, `cli tailor`) tests pass with zero live HTTP/API calls.

## Manual End-to-End Smoke Runs

### Local Provider (Ollama / LM Studio)

```powershell
uv run resume-forge tailor jds/sample_jd.txt --provider local --save-json
```

**Expected Outcome**:
- Creates `output/sample_jd_Resume.docx` (and `output/sample_jd_Resume.json`) with formatted skill labels, centered header, tab-stopped dates, and zero unrendered Jinja tags.

### Gemini Provider

```powershell
uv run resume-forge tailor jds/sample_jd.txt --provider gemini --output output/custom_gemini.docx
```

**Expected Outcome**:
- Creates `output/custom_gemini.docx` using `GEMINI_MODEL` (default `gemini-2.5-flash`) or `--model` override.

### Regression Check (Offline Commands)

```powershell
uv run resume-forge validate data/master_profile.example.json
uv run resume-forge render -i data/master_profile.example.json -o output/example.docx
```

**Expected Outcome**: Both commands succeed with exit code `0` even when `.env` is absent and no LLM variables are set.
