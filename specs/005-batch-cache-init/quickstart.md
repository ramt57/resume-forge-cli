# Quickstart Validation Guide: Phase 5 (`005-batch-cache-init`)

**Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md) | **CLI Contract**: [contracts/cli-contract.md](./contracts/cli-contract.md)

## Prerequisites

- Python 3.11+ and `uv` installed
- Dependencies synced (`uv sync`)
- Zero live LLM API keys or network required for automated test verification

## 1. Automated Quality Gates (Offline)

Run lint and the full offline test suite:

```bash
uv run ruff check .
uv run pytest
```

**Expected**:
- Both commands exit `0` with zero failures and zero live network calls.
- New tests verify:
  - `init` scaffolds dirs/starter files, refuses to overwrite existing files without `--force`, overwrites cleanly with `--force`, and falls back to bundled starter copies in an empty directory.
  - Cache key changes when profile, JD, template, provider, model, or `--pdf`/`--save-json`/`--report` flags change; cache hits skip provider calls when outputs exist; missing outputs, corrupt `.cache.json`, or `--force` regenerate cleanly.
  - `batch` discovers sorted `.txt`/`.md` files, renders progress bar and summary table, skips unchanged JDs on re-run, isolates single-JD failures, retains verification-failure artifacts without caching them, handles duplicate-stem collisions, enforces `--strict` on cached multi-page PDFs, and exits `0` vs `1` accurately.

## 2. Manual Smoke Check: `resume-forge init`

In this repository (where `data/master_profile.json` and `.env` may already exist):

```bash
uv run resume-forge init
```

**Expected**:
- Existing `data/master_profile.json` and `.env` are reported as skipped and remain byte-for-byte unchanged.
- Concise 4-step next-steps checklist is printed.

In a temporary empty folder:

```bash
TMPDIR=$(mktemp -d)
(cd "$TMPDIR" && uv run --project "$OLDPWD" resume-forge init)
ls -la "$TMPDIR" "$TMPDIR/data"
rm -rf "$TMPDIR"
```

**Expected**:
- `data/`, `jds/`, `output/`, `templates/`, `data/master_profile.json`, and `.env` are created from bundled starter copies.

## 3. Manual Smoke Check: `resume-forge batch` & Idempotent Cache

With a valid `data/master_profile.json`, configured `.env`, and one or more `.txt`/`.md` JDs in `jds/`:

```bash
# First run (processes uncached JDs)
uv run resume-forge batch jds/

# Second run (hits cache, skips all unchanged JDs in < 1 second)
time uv run resume-forge batch jds/
```

**Expected**:
- First run displays progress bar + `Batch Summary` table with `DONE` statuses and creates `output/.cache.json`.
- Second run displays `SKIPPED` for all unchanged JDs and finishes in under 1 second.
- `git check-ignore output/.cache.json` confirms `output/.cache.json` is ignored by Git.

## 4. Regression Check: Existing Commands

Verify existing commands remain intact:

```bash
uv run resume-forge --help
uv run resume-forge validate
```

**Expected**: `init`, `batch`, `validate`, `render`, `tailor`, and `verify` are all listed, and `validate` behaves identically to prior phases.
