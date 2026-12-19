# Data Model: Phase 5 (`005-batch-cache-init`)

**Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Entities

### 1. `CacheFlags` (value object)

Normalized output-format flags that participate in cache-key derivation.

| Field | Type | Description |
|-------|------|-------------|
| `pdf` | `bool` | Whether `--pdf` export is enabled |
| `save_json` | `bool` | Whether `--save-json` export is enabled |
| `report` | `bool` | Whether `--report` Markdown report generation is enabled (`True` by default) |

**Validation / Rules**:
- `--strict` and `--force` are intentionally excluded from `CacheFlags` because neither alters generated document bytes.

---

### 2. `CacheEntry` (persisted per-JD record in `<output_dir>/.cache.json`)

Represents a single completed, passing JD build inside the cache manifest.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `jd_filename` | `str` | Non-empty filename (e.g., `acme_android.txt`) | Unique key within `CacheManifest.entries` |
| `cache_key` | `str` | 64-char lowercase hex SHA-256 | Deterministic digest over profile, JD, template, provider, model, and `CacheFlags` |
| `output_path` | `str` | Relative or resolved path string | Primary rendered `.docx` output path |
| `expected_outputs` | `list[str]` | Always includes `.docx`; includes `.json`/`.pdf`/`_report.md` per `CacheFlags` | Every artifact that must exist as a regular file for a cache hit |
| `keyword_coverage_pct` | `float \| None` | `0.0–100.0` or `None` (`N/A`) | Recorded JD keyword coverage percentage for `SKIPPED` summary display |
| `pdf_page_count` | `int \| None` | `>= 1` when `--pdf` enabled, else `None` | Recorded PDF page count for `SKIPPED` summary display and `--strict` check |

**Validation / Rules**:
- Failed JDs MUST NOT create or overwrite a `CacheEntry`.
- A non-strict JD with `pdf_page_count > 1` IS persisted with its actual `pdf_page_count`.
- On load, any entry missing required keys or containing wrong field types causes the manifest to be treated as invalid/corrupt (warning emitted, treated as empty cache).

---

### 3. `CacheManifest` (persisted at `<output_dir>/.cache.json`)

Top-level JSON document stored inside `<output_dir>/` (default `output/.cache.json`).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `version` | `int` | Must equal `CACHE_SCHEMA_VERSION` (`1`) | Manifest format version |
| `entries` | `dict[str, CacheEntry]` | Keyed by `jd_filename` | Mapping from JD filename to cached build metadata |

**Example JSON shape**:

```json
{
  "version": 1,
  "entries": {
    "acme_senior_android.txt": {
      "jd_filename": "acme_senior_android.txt",
      "cache_key": "e3b0c44298fc1c149afbf4c8996fb924...",
      "output_path": "output/acme_senior_android_Resume.docx",
      "expected_outputs": [
        "output/acme_senior_android_Resume.docx",
        "output/acme_senior_android_Resume.pdf",
        "output/acme_senior_android_Resume_report.md"
      ],
      "keyword_coverage_pct": 85.0,
      "pdf_page_count": 1
    }
  }
}
```

**Lifecycle & Recovery**:
- Missing file → empty `CacheManifest(version=1, entries={})` (no warning).
- Empty, malformed JSON, unexpected top-level type, or unsupported `version` → emit warning, start with empty `CacheManifest(version=1, entries={})`.
- Saves atomically via temporary sibling file + `os.replace` whenever an entry is updated (so partial progress survives unexpected interruption).

---

### 4. `BatchStatus` & `BatchItemResult` (in-memory per-JD summary record)

`BatchStatus = Literal["DONE", "SKIPPED", "FAILED"]`

| Field | Type | Description |
|-------|------|-------------|
| `jd_filename` | `str` | Filename of the discovered JD |
| `status` | `BatchStatus` | Final status: `DONE`, `SKIPPED`, or `FAILED` |
| `output_path` | `Path \| None` | Output `.docx` path when produced or cached, else `None` |
| `keyword_coverage_pct` | `float \| None` | Keyword coverage percentage (or `None` → `N/A`) |
| `pdf_page_count` | `int \| None` | Page count when `--pdf` enabled and available |
| `pdf_warning` | `bool` | `True` when `pdf_page_count > 1` (non-strict warning indicator) |
| `error` | `str \| None` | Concise single-line error message when `status == "FAILED"` |

**State Transitions**:

```text
Discovered JD
  ├─ Duplicate normalized output path ─────────────────────► FAILED (collision error; disk & cache untouched)
  ├─ Valid cache hit (key match + all expected files exist + not --force)
  │    ├─ --pdf & --strict & cached pdf_page_count > 1 ───► FAILED (strict page limit; no LLM call)
  │    └─ Otherwise ──────────────────────────────────────► SKIPPED (summary metadata from CacheEntry)
  └─ Cache miss / missing output / --force
       ├─ Read/tailor/render/PDF error ───────────────────► FAILED (cache unchanged)
       ├─ Post-render verification failure (incl. --strict)► FAILED (artifacts kept; cache unchanged)
       └─ Verification pass (non-strict >1p sets warning) ► DONE (CacheEntry saved atomically)
```

---

### 5. `InitResult` (in-memory workspace initialization summary)

| Field | Type | Description |
|-------|------|-------------|
| `created_dirs` | `list[Path]` | Workspace directories created (`data/`, `jds/`, `output/`, `templates/`) |
| `existing_dirs` | `list[Path]` | Directories that already existed |
| `created_files` | `list[Path]` | Starter files newly copied (`data/master_profile.json`, `.env`) |
| `overwritten_files` | `list[Path]` | Existing files overwritten because `--force` was set |
| `skipped_files` | `list[Path]` | Existing files preserved because `--force` was not set |
| `sources_used` | `dict[Path, str]` | Mapping from destination file to source origin (`"local"` or `"bundled"`) |

---

### 6. `TailorPipelineResult` (internal shared helper output)

Returned by `_execute_tailor_pipeline(...)` for both `tailor` and `batch`.

| Field | Type | Description |
|-------|------|-------------|
| `tailored` | `TailoredResume` | Validated tailored resume output |
| `rendered_path` | `Path` | Path to generated `.docx` |
| `json_path` | `Path \| None` | Path to generated `.json` when `--save-json` is set |
| `pdf_path` | `Path \| None` | Path to generated `.pdf` when `--pdf` is set |
| `pdf_page_count` | `int \| None` | Page count when `--pdf` is set |
| `report_path` | `Path \| None` | Path to generated `_report.md` when `--report` is set |
| `verification` | `VerificationReport` | Result from `verify_artifacts(...)` |
| `model_name` | `str` | Resolved model name from the active LLM provider |

## Relationships

- `BatchItemResult` is derived either from a `CacheEntry` (on cache hit) or from a `TailorPipelineResult` (on execution) or from a caught error / collision.
- `CacheManifest` stores zero or more `CacheEntry` records keyed uniquely by `jd_filename`.
- `TailorPipelineResult` reuses existing `TailoredResume`, `MasterProfile`, and `VerificationReport` types unchanged.
