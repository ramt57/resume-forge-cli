# Quickstart Validation Guide: `render --pdf --style`

## Prerequisites

- Python 3.11+ environment managed with `uv`.
- No LLM or network connection required.

## Validation Scenarios

1. **Render `.docx` + modern `.pdf` offline**
   ```bash
   uv run resume-forge render \
     --input data/master_profile.example.json \
     --output /tmp/out.docx \
     --pdf \
     --style modern
   ```
   Expected: Exits `0`, creates both `/tmp/out.docx` and `/tmp/out.pdf`, and prints confirmation with ASCII `->`, the PDF path, and page count (see [cli-render.md](./contracts/cli-render.md)).

2. **Render default behavior (no `--pdf`)**
   ```bash
   uv run resume-forge render \
     --input data/master_profile.example.json \
     --output /tmp/docx_only.docx
   ```
   Expected: Exits `0`, creates `/tmp/docx_only.docx`, and does not create `/tmp/docx_only.pdf`.

3. **Reject invalid `--style`**
   ```bash
   uv run resume-forge render \
     --input data/master_profile.example.json \
     --output /tmp/bad.docx \
     --pdf \
     --style neon
   ```
   Expected: Exits `1` with an error naming the allowed styles (`classic`, `modern`).

4. **Lint & Test Suite**
   ```bash
   uv run ruff check .
   uv run pytest
   ```
   Expected: Both commands exit `0` with zero failures.
