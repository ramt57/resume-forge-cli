# Quickstart Validation Guide: Phase 6

**Feature**: `006-polish-oss-release`  
**Date**: 2026-12-19  
**Contracts**: [cli-and-ci-contract.md](./contracts/cli-and-ci-contract.md) | **Data Model**: [data-model.md](./data-model.md)

## Prerequisites

- Python 3.11+ and `uv` installed.
- Clean repository checkout with zero API keys or running LLM servers required.

## End-to-End Validation Steps

### 1. Sync environment (including dev dependencies)
```bash
uv sync --dev
```
Expected: Environment installs cleanly including `pytest`, `ruff`, and dev-only `pyyaml`.

### 2. Regenerate both ATS-safe templates
```bash
uv run python templates/build_templates.py
```
Expected: Exits `0` and writes both `templates/ats_classic.docx` and `templates/ats_modern.docx`.

### 3. Render the example profile with the modern template
```bash
uv run resume-forge render \
  --input data/master_profile.example.json \
  --template templates/ats_modern.docx \
  --output output/example_modern.docx
```
Expected: Exits `0`, creates `output/example_modern.docx` containing all populated sections from `data/master_profile.example.json` with zero unrendered Jinja2 tags or `None` artifacts.

*(For CI-clean checks without touching `output/`, render to `/tmp/example_classic.docx` and `/tmp/example_modern.docx`.)*

### 4. Verify CLI `--style` option help & validation
```bash
uv run resume-forge tailor --help
uv run resume-forge batch --help
```
Expected: Both commands display `--style` accepting `classic` or `modern` with default `classic`. Passing an invalid value (e.g., `--style fancy`) exits non-zero with a clear error message.

### 5. Run lint and full offline test suite
```bash
uv run ruff check .
uv run pytest
```
Expected:
- `ruff check .` exits `0` with zero errors.
- `pytest` exits `0` with zero failures and zero live network calls — covering ATS-safety checks for both templates, modern PDF rendering/validation, cache sensitivity to `pdf_style`, `README.md` presence/sections, and `yaml.safe_load` validation of `.github/workflows/ci.yml`.

### 6. Confirm Git privacy hygiene
```bash
git status --short
```
Expected: Personal data files (`data/master_profile.json`, `jds/*` excluding `.gitkeep`/`*.example.*`, `output/*` excluding `.gitkeep`, `.env`) remain ignored and untracked.
