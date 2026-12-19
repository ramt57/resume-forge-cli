# Quickstart Validation Guide: Sample DOCX Template Importer

**Feature**: `007-docx-template-importer`
**Date**: 2026-12-19
**Contracts**: [cli-and-importer-contract.md](./contracts/cli-and-importer-contract.md) | **Data Model**: [data-model.md](./data-model.md)

## Prerequisites

- Python 3.11+ with `uv`
- Dev dependencies installed (`uv sync --dev`)
- No API keys, LLM servers, LibreOffice, or external binaries required for any validation step below.

## 1. Automated Quality Gates (100% Offline)

```bash
uv run ruff check .
uv run pytest
```

**Expected outcome**: Zero lint errors and zero test failures, with new offline tests in `tests/test_template_importer.py` and `tests/test_cli.py` passing alongside all existing suites (`init`, `validate`, `render`, `tailor`, `verify`, `batch`, `templates`).

## 2. End-to-End Sample Import & Render Smoke Test

1. Generate a clean synthetic single-column sample `.docx` in a temporary directory (outside tracked `templates/`), or use your own clean `.docx` sample resume.
2. Import the sample into a custom template path:
   ```bash
   uv run resume-forge import-template /tmp/sample.docx --output output/test_custom_template.docx
   ```
   *(Or use `--output templates/custom.docx` when ready to keep a sanitized template, avoiding overwriting `templates/ats_classic.docx` or `templates/ats_modern.docx`.)*
3. Render the bundled example profile through the newly imported template:
   ```bash
   uv run resume-forge render \
     --input data/master_profile.example.json \
     --template output/test_custom_template.docx \
     --output output/test_custom.docx
   ```
4. Optionally verify unrendered template markers directly with the existing verifier:
   ```bash
   uv run resume-forge verify output/test_custom.docx --profile data/master_profile.example.json --no-report
   ```

**Expected outcome**:
- Step 2 exits `0`, prints detected sections, mapped Jinja2 tags, self-check `PASS`, and `uv run resume-forge render --template output/test_custom_template.docx`.
- Step 3 exits `0` and produces `output/test_custom.docx` preserving key sample styling (font family, alignment, margins) with zero unrendered Jinja2 tags.
- Step 4 reports template marker check `PASS`.

## 3. Safety Guard Verification

- **Overwrite protection**: Re-run step 2 without `--force` → exits `1`, leaves existing output file unchanged. Re-run with `--force` → exits `0` and atomically replaces it.
- **ATS warnings**: Import a `.docx` containing a table or text box without `--force` → exits `1`, prints specific ATS warning(s), writes no file. Re-run with `--force` → exits `0`, still displays ATS warnings prominently, preserves container structure with recognized sections mapped and unmapped text stripped.
- **Invalid inputs**: Run `import-template` on a missing path, a `.txt`/`.pdf` file, and a corrupt `.docx` → each exits `1` with a clear error message and writes no file.
- **Flag validation**: Run with `--provider invalid` or `--model foo` (without `--provider`) → exits `1` with a clear error message.

## 4. Documentation & Existing Templates Check

- Confirm `README.md` documents `import-template` under CLI Command Reference and lists all 8 top-level placeholders (`basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`) under "Create Your Own Template".
- Confirm `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `templates/build_templates.py` are unchanged (`git status` / `git diff templates/`).
