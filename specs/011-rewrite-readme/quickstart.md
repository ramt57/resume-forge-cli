# Quickstart Validation Guide: Rewrite README

**Feature**: `011-rewrite-readme` | **Date**: 2026-12-20

## Prerequisites

- Repository checked out with `uv` installed and dev dependencies synced (`uv sync --dev`).
- `README.md` and `tests/test_templates.py` updated per [readme-contract.md](./contracts/readme-contract.md).

## Validation Steps

1. **Check excluded flags** (expect zero output / exit code 1 from grep):
   ```bash
   grep -inE -- "--pdf|--style" README.md
   ```
2. **Check line count** (expect `< 140` lines):
   ```bash
   wc -l README.md
   ```
3. **Check collapsible install blocks** (expect `5`):
   ```bash
   grep -c "<details>" README.md
   ```
4. **Run lint and full test suite** (expect exit code 0 for both):
   ```bash
   uv run ruff check .
   uv run pytest
   ```

## Expected Outcomes

- Zero matches for `--pdf` or `--style` in `README.md`.
- `README.md` is concise (<140 lines) with 5 collapsible `<details>` install blocks.
- `uv run ruff check .` reports zero issues.
- `uv run pytest` passes 100%, including the updated `test_readme_documents_principles_cli_privacy_and_tests`.
