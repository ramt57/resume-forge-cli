# CLI Contract: Phase 5 (`005-batch-cache-init`)

**Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Command 1: `resume-forge init`

```text
resume-forge init [--force]
```

### Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--force` | `bool` flag | `False` | Overwrite existing `data/master_profile.json` and `.env` from starter copies |

### Behavior Contract

1. Ensures directories exist relative to CWD: `data/`, `jds/`, `output/`, `templates/`. Never deletes or modifies existing directory contents.
2. For each starter pair:
   - `data/master_profile.json` ← CWD `data/master_profile.example.json`, else bundled `resume_forge.starter/master_profile.example.json`
   - `.env` ← CWD `.env.example`, else bundled `resume_forge.starter/.env.example`
3. If destination exists and `--force` is `False`: skips copy, preserves file bytes unchanged, logs skipped status.
4. If destination does not exist, or `--force` is `True`: writes starter bytes to destination, logs created or overwritten status.
5. If neither CWD nor bundled source exists: prints clear error naming the missing starter file and exits `1`.
6. Prints concise summary and a 4-item Next Steps checklist:
   - Fill in `data/master_profile.json`
   - Configure `.env`
   - Drop JDs (`.txt`/`.md`) into `jds/`
   - Run `resume-forge batch`

### Exit Codes

- `0`: Initialization succeeded (including when existing files were safely skipped without `--force`).
- `1`: Required starter source could not be located (neither CWD nor bundled) or filesystem write error occurred.

---

## Command 2: `resume-forge batch`

```text
resume-forge batch [JD_DIR] [OPTIONS]
```

### Arguments & Options

| Name | Kind | Default | Description |
|------|------|---------|-------------|
| `jd_dir` | Argument (`Path`) | `jds/` | Directory containing `.txt` and/or `.md` job descriptions |
| `--input`, `-i` | Option (`Path`) | `data/master_profile.json` | Validated `MasterProfile` JSON path |
| `--provider`, `-p` | Option (`str \| None`) | `None` (env `RESUME_FORGE_PROVIDER`) | LLM provider (`local` or `gemini`) |
| `--model`, `-m` | Option (`str \| None`) | `None` | Model override for active provider |
| `--template`, `-t` | Option (`Path`) | `templates/ats_classic.docx` | Path to `.docx` template |
| `--output-dir`, `-o` | Option (`Path`) | `output/` | Directory for rendered outputs and `.cache.json` |
| `--pdf` | Option (`bool` flag) | `False` | Export ATS-safe `.pdf` via pure Python and check page count |
| `--save-json` | Option (`bool` flag) | `False` | Write validated `TailoredResume` `.json` alongside `.docx` |
| `--report / --no-report` | Option (`bool` flag) | `True` | Write `<output_stem>_report.md` alongside `.docx` |
| `--strict` | Option (`bool` flag) | `False` | Mark JDs with PDF page count > 1 as `FAILED` (and exit non-zero) |
| `--force` | Option (`bool` flag) | `False` | Bypass `.cache.json` hits and regenerate all discovered JDs |

### Discovery & Preflight Contract

1. Verify `jd_dir` exists and is a directory; otherwise print clear error and exit `1`.
2. Discover direct children whose suffix (case-insensitive) is `.txt` or `.md` and that are regular files. Sort deterministically by filename (`sorted(..., key=lambda p: p.name)`). Ignore subdirectories and all other files (e.g., `.gitkeep`, `.DS_Store`, `.pdf`).
3. If zero JD files are discovered, print clear error and exit `1`.
4. Validate `master_profile.json` (fail fast with validation errors and exit `1` if invalid/missing).
5. Verify `template` exists and is a regular file (fail fast and exit `1` if missing).
6. Resolve provider and model once via `create_provider(provider_name=..., model=...)` (fail fast and exit `1` on config error).
7. Ensure `output_dir` exists (`mkdir(parents=True, exist_ok=True)`).
8. Load `<output_dir>/.cache.json` (missing → empty; corrupt/invalid → warning + empty).

### Per-JD Processing & Caching Contract

- Output naming (matches `tailor`):
  - `.docx`: `<output_dir>/<jd_path.stem>_Resume.docx`
  - `.json` (if `--save-json`): `<output_dir>/<jd_path.stem>_Resume.json`
  - `.pdf` (if `--pdf`): `<output_dir>/<jd_path.stem>_Resume.pdf`
  - report (if `--report`): `report_path_for(docx_path)` → `<output_dir>/<jd_path.stem>_Resume_report.md`
- Duplicate normalized output path (e.g., `role.txt` followed by `role.md`): second file marked `FAILED` with collision error; first file unaffected.
- Cache hit requires: `not force`, entry exists for `jd_path.name`, `entry.cache_key == computed_key`, and every path in `entry.expected_outputs` exists as a regular file on disk.
  - On hit: if `pdf and strict and entry.pdf_page_count is not None and entry.pdf_page_count > 1`, mark `FAILED` (`"PDF exceeds 1 page (<n> pages) under --strict."`). Otherwise mark `SKIPPED` using stored summary metadata.
- On cache miss: execute shared `_execute_tailor_pipeline(...)` without printing per-JD verification tables/warning panels.
  - Caught error (read, LLM, render, PDF, verify) → mark `FAILED`; leave `.cache.json` unchanged for this JD.
  - `verification.has_failures` (grounding, template tags, or `--strict` >1 page) → keep generated artifacts (including `_report.md`) on disk; mark `FAILED`; leave `.cache.json` unchanged for this JD.
  - Passing verification → mark `DONE` (with `pdf_warning=True` if `pdf_page_count > 1` in non-strict mode); write/update `CacheEntry` in `<output_dir>/.cache.json` atomically.

### Terminal Output Contract

1. Live `rich.progress.Progress` bar showing progress across all discovered JDs (no per-JD verification tables or warning panels printed during the loop).
2. Final compact `rich.table.Table` titled `Batch Summary` with columns:
   - `JD` (filename)
   - `Status` (`DONE`, `SKIPPED`, `FAILED`)
   - `Output` (output `.docx` path or `-`)
   - `Keywords` (e.g., `85%` or `N/A`)
   - `Pages` (`-` when `--pdf` off or unavailable; `1`; `2 (WARN)` for non-strict >1p; `2 (STRICT)` for strict >1p failure)
   - `Error` (concise error text for `FAILED`, else `-`)

### Exit Codes

- `0`: All discovered JDs finished with status `DONE` or `SKIPPED`.
- `1`: Preflight error (missing/empty `jd_dir`, invalid profile, missing template, invalid provider config) OR one or more JDs finished with status `FAILED`.

---

## Preserved Existing Commands

`resume-forge validate`, `resume-forge render`, `resume-forge tailor`, and `resume-forge verify` retain their exact existing arguments, options, output formatting, and exit-code contracts with zero breaking changes.
