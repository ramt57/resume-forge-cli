# Quickstart Validation Guide: Phase 4 Quality Gate, Verifier & PDF Export

## Prerequisites
- Python 3.11+ and `uv`
- No LibreOffice or external OS binaries required (PDF generation and page counting are 100% pure Python via `reportlab` and `pypdf`).
- No live LLM or network access required for verification or tests.

## Setup
Install the updated dependencies (after implementation adds `reportlab` and `pypdf` to `pyproject.toml`):

```bash
uv sync
```

## Automated Quality Checks
Run linting and the full offline test suite:

```bash
uv run ruff check .
uv run pytest
```

Expected: both exit `0` with zero network calls and zero external binary requirements.

## Manual End-to-End Validation Scenarios

### 1. Tailor with automatic quality gate, report, and PDF export
```bash
uv run resume-forge tailor jds/sample_jd.txt --provider local --save-json --pdf
```
Expected:
- Writes `output/sample_jd_Resume.docx`, `output/sample_jd_Resume.json`, `output/sample_jd_Resume.pdf`, and `output/sample_jd_Resume_report.md`.
- Prints compact Rich summary table (Grounding, Template Tags, PDF Pages, JD Keywords).
- Exits `0` if grounding & template tags pass (warns without failing if PDF exceeds 1 page).

### 2. Tailor without writing a Markdown report
```bash
uv run resume-forge tailor jds/sample_jd.txt --provider local --no-report
```
Expected:
- Prints Rich summary table; does **not** create `output/sample_jd_Resume_report.md`.

### 3. Re-verify a saved tailored resume independently (zero LLM calls)
```bash
uv run resume-forge verify output/sample_jd_Resume.json \
  --profile data/master_profile.json \
  --jd jds/sample_jd.txt \
  --pdf output/sample_jd_Resume.pdf
```
Expected:
- Automatically detects sibling `output/sample_jd_Resume.docx` for template-tag inspection.
- Runs grounding, JD keyword coverage, and PDF page count offline.
- Exits `0` on pass; exits `1` on grounding mismatch, unrendered tag, or `>1` page when `--strict` is added.

### 4. Strict single-page gating
```bash
uv run resume-forge verify output/sample_jd_Resume.json --pdf output/two_page.pdf --strict
```
Expected:
- Prints warning/failure for `2 pages` and exits with code `1`.

### 5. Standalone `.docx` template-tag check (no sibling JSON)
```bash
uv run resume-forge verify output/only_doc.docx
```
Expected:
- Checks body, tables, headers, and footers for `{{`, `}}`, `{%`, `%}`.
- Marks Grounding and JD Keywords as `SKIP` (does not fail on skipped checks, even with `--strict`).
- Exits `0` if clean, `1` if any unrendered marker is found.

See [contracts/cli-contract.md](./contracts/cli-contract.md) and [data-model.md](./data-model.md) for exact flag defaults, status definitions, and report schema.
