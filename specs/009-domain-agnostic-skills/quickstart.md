# Quickstart Validation Guide

**Feature**: `009-domain-agnostic-skills` | **Date**: 2026-12-19

## Prerequisites
- Repository environment installed with `uv` (Python 3.11+).
- Existing test suite runnable via `uv run pytest` and linter via `uv run ruff check .`.

## Validation Steps

### 1. Run Full Lint & Test Suite
```bash
uv run ruff check .
uv run pytest
```
Expected: zero lint errors and all tests passing.

### 2. Verify Non-Tech Category Formatting & Keyword Matching (Automated Test)
Run the targeted test modules:
```bash
uv run pytest tests/test_renderer.py tests/test_verifier.py tests/test_cli.py
```
Verify coverage of:
- `snake_case` → Title Case (`patient_care_and_triage` → `Patient Care & Triage`)
- Pre-cased passthrough (`HVAC`, `iOS`, `OSHA Compliance`, `CI/CD`)
- Lowercase slash key (`ci/cd` → `Ci/Cd`)
- Non-tech JD matching (e.g., electrician or nurse profile with `OSHA`, `HVAC`, `CPR`)
- Custom `--keywords` file parsing (comments starting with `#`, blank lines, case-insensitive deduplication)
- Removal of hardcoded software dictionary (software-only mixed-case terms absent from profile/keywords file are not injected)
- Missing `--keywords` path error on `tailor`, `verify`, and `batch`

### 3. Verify CLI `--help` Output
```bash
uv run resume-forge tailor --help
uv run resume-forge verify --help
uv run resume-forge batch --help
```
Expected: each command displays `--keywords` as an optional path flag.
