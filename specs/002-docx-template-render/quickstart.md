# Quickstart Validation Guide: Phase 2 (`ats_classic.docx` & `resume-forge render`)

**Feature**: [spec.md](./spec.md) | **Contract**: [cli-and-template-contract.md](./contracts/cli-and-template-contract.md)

## Prerequisites

- Python 3.11+ with `uv` installed
- Dependencies synced (`uv sync` after `pyproject.toml` includes `python-docx` and `docxtpl`)

## Validation Scenarios

### 1. Build the ATS-Safe DOCX Template

```powershell
uv run python templates/build_templates.py
```

**Expected outcome**:
- Exits cleanly with code `0` and writes `templates/ats_classic.docx`.
- Generated file uses 0.5-inch margins, Calibri typography, bold section headers with bottom borders, and zero tables or text boxes.

### 2. Render the Example Master Profile (No LLM)

```powershell
uv run resume-forge render --input data/master_profile.example.json --output output/example.docx
```

**Expected outcome**:
- Exits with code `0` and creates `output/example.docx`.
- Document contains Alex Rivera's contact info, `Senior Backend Engineer` subtitle, `Languages: English, Spanish`, `general` summary, all 4 formatted skill categories (`Languages`, `Frameworks & Libraries`, `Cloud & Infrastructure`, `Observability & CI`), both experience entries with 5 bullets, `Structured Log CLI` project, `B.S. in Computer Science` education entry, and `Certified Kubernetes Administrator (CKA)`.
- Non-default project (`Terraform Drift Notifier`) is excluded.
- Zero unrendered `{{` or `{%` markers appear anywhere in `output/example.docx`.

### 3. Run Automated Quality Gates

```powershell
uv run ruff check .
uv run pytest
```

**Expected outcome**:
- `ruff check .` passes with zero lint errors.
- `pytest` passes all Phase 1 and Phase 2 tests (template layout invariants, example rendering, unrendered marker rejection, missing/invalid template errors, and CLI flags).
