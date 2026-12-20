# Quickstart Validation Guide

**Feature**: `013-fix-links-and-init`
**Date**: 2026-12-20

This guide validates all three bug fixes offline once implementation is complete. See [data-model.md](data-model.md) and [contracts/hyperlink-and-init-contracts.md](contracts/hyperlink-and-init-contracts.md) for exact rules and guarantees.

## Prerequisites

- Local dev environment synced with `uv` (Python 3.11+).
- No internet access or LLM API keys required.

## 1. Automated Lint & Test Verification

Run from the repository root:

```bash
uv run ruff check .
uv run pytest
```

**Expected outcome**: Zero lint errors and 100% passing tests, including:
- Renderer hyperlink tests (body paragraphs, table cells, nested tables, headers/footers, split runs, trailing punctuation, balanced parentheses, exact run-style preservation, existing hyperlink preservation, email and non-HTTP(S) scheme exclusion).
- Starter asset parity test (all 4 files in `src/resume_forge/starter/` match repo root copies).
- Offline `init` tests (empty directory in source mode, frozen `_MEIPASS` simulation, and `importlib.resources` wheel simulation; skip-existing without `--force`; restore bundled defaults with `--force`).
- Spec & release workflow contract tests (`packaging/resume-forge.spec` and `.github/workflows/release.yml`).

## 2. Manual Smoke Check: Standalone `init` + Clickable `.docx` Render

Run inside a fresh temporary directory outside the repository:

```bash
TMPDIR="$(mktemp -d)"
cd "$TMPDIR"
uv run --project /Users/ramtripathi/IdeaProjects/resume-forge-cli resume-forge init
ls -la . templates/ data/
```

**Expected outcome**:
- Directories `data/`, `jds/`, `output/`, `templates/` exist.
- `.env` and `.env.example` exist in `$TMPDIR`.
- `templates/ats_classic.docx` and `templates/ats_modern.docx` exist and are non-empty.
- `data/master_profile.json` exists.

Modify `templates/ats_classic.docx` or `.env.example`, then verify overwrite protection:

```bash
echo "# modified" >> .env.example
uv run --project /Users/ramtripathi/IdeaProjects/resume-forge-cli resume-forge init
tail -n 1 .env.example   # Expected: "# modified"

uv run --project /Users/ramtripathi/IdeaProjects/resume-forge-cli resume-forge init --force
tail -n 1 .env.example   # Expected: original bundled last line (restored)
```

Render the starter profile and inspect hyperlinks:

```bash
uv run --project /Users/ramtripathi/IdeaProjects/resume-forge-cli resume-forge render \
  --input data/master_profile.json \
  --template templates/ats_classic.docx \
  --output output/check.docx
```

**Expected outcome**:
- Opening `output/check.docx` (or inspecting `word/document.xml` + `word/_rels/document.xml.rels`) shows `<w:hyperlink>` elements with external `Target` URLs for every `http://`/`https://` link in the profile, matching the original run formatting, and zero `mailto:` hyperlinks for email addresses.
