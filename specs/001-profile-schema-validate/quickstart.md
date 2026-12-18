# Quickstart & Validation Guide: Phase 1

**Feature**: `001-profile-schema-validate`

## Prerequisites

- Python 3.11+
- `uv` (recommended) or `pip`

## 1. Install Project & Dev Dependencies

Using `uv`:

```powershell
uv sync --extra dev
```

Or using `pip`:

```powershell
pip install -e ".[dev]"
```

## 2. Validate the Starter Profile

Run the CLI against the anonymized example profile:

```powershell
uv run resume-forge validate data/master_profile.example.json
```

Expected outcome:
- Prints a validation success summary (owner, experience/project/education counts).
- Exits with code `0`.

## 3. Test Default Path & Error Diagnostics

Run without arguments when `data/master_profile.json` does not exist:

```powershell
uv run resume-forge validate
```

Expected outcome:
- Reports that `data/master_profile.json` was not found and suggests copying `data/master_profile.example.json`.
- Exits with code `1`.

## 4. Verify Privacy & Git Ignore Guardrails

Check that personal/secret paths are ignored while example/keep files are trackable:

```powershell
git check-ignore -v data/master_profile.json jds/sample.txt output/sample.docx .env
```

Expected outcome:
- All four paths match rules in `.gitignore`.
- `data/master_profile.example.json`, `.env.example`, and `.gitkeep` markers are not ignored.

## 5. Run Phase 1 Quality Gates

```powershell
uv run ruff check .
uv run pytest
```

Expected outcome:
- `ruff check .` exits with `0` and zero lint issues.
- `pytest` exits with `0` and all unit tests passing.
