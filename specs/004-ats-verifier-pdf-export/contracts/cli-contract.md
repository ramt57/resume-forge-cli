# CLI Contract: Phase 4 Quality Gate, Reporting & PDF Export

## `resume-forge tailor` (Extended)

Existing options remain unchanged (`jd_path`, `--input/-i`, `--provider/-p`, `--model/-m`, `--template/-t`, `--output/-o`, `--save-json`).

### New Flags

| Flag | Default | Description |
|------|---------|-------------|
| `--pdf` | `False` | Render the `TailoredResume` directly to `<output_stem>.pdf` via pure-Python ReportLab (no LibreOffice / OS binaries) and verify page count. |
| `--report / --no-report` | `True` | Write `<output_stem>_report.md` alongside the rendered `.docx` (safe for multi-dot filenames). |
| `--strict` | `False` | Elevate PDF page count `> 1` from `WARN` (exit `0`) to `FAIL` (exit `1`). |

### Behavior & Exit Codes
- Runs the quality gate automatically after tailoring and rendering.
- Writes `<output_stem>_report.md` when `--report` is active (even if grounding fails, so the user can inspect exact mismatches).
- Always prints the compact Rich pass/fail summary table.
- Exit code `0`: grounding `PASS`, template tags `PASS`, PDF either skipped or `1` page (or `>1` page without `--strict`).
- Exit code `1`: profile/JD/LLM/render/PDF-export error, grounding `FAIL`, template-tag `FAIL`, or (`--strict` and PDF `>1` page).

---

## `resume-forge verify` (New Standalone Command)

```text
resume-forge verify <resume_json_or_docx> [OPTIONS]
```

### Arguments & Options

| Argument / Option | Default | Description |
|-------------------|---------|-------------|
| `resume_path` | *(required)* | Path to a `TailoredResume` `.json` file or a rendered `.docx` file. |
| `--profile`, `-i` | `data/master_profile.json` | Path to the source `MasterProfile` JSON for grounding & profile-skill keyword extraction. |
| `--jd` | `None` | Optional path to a `.txt` or `.md` job description for keyword coverage reporting. |
| `--pdf` | `None` | Optional path to an existing `.pdf` file for page-count verification. |
| `--report / --no-report` | `False` | Optionally write `<resume_stem>_report.md` alongside the verified resume file. |
| `--strict` | `False` | Elevate PDF page count `> 1` from `WARN` (exit `0`) to `FAIL` (exit `1`). |

### Sibling Auto-Discovery Rules
- Passing `<name>.json`:
  - Runs grounding against `--profile`.
  - Runs JD keyword coverage if `--jd` is given.
  - If `<name>.docx` exists in the same directory, automatically inspects it for unrendered template tags; otherwise marks template tags `SKIP`.
- Passing `<name>.docx`:
  - Runs template-tag inspection directly on `<name>.docx`.
  - If `<name>.json` exists in the same directory, loads it as `TailoredResume` and runs grounding against `--profile` (and JD coverage if `--jd` is given); otherwise marks grounding (and JD coverage) as `SKIP`.

### Exit Codes
- `0`: No blocking check failed (grounding `PASS`/`SKIP`, template tags `PASS`/`SKIP`, PDF `PASS`/`WARN`/`SKIP`).
- `1`: Grounding `FAIL`, unrendered template marker `FAIL`, `--strict` with PDF `>1` page, or missing/invalid input file (unsupported extension, invalid JSON/schema, unreadable `.docx`/`.pdf`, missing `--profile` when grounding is required).
- Zero LLM calls, zero network access, zero external OS binary dependencies.

---

## Rich Terminal Summary Table

Printed at the end of both `tailor` and `verify`:

| Check | Status | Details |
|-------|--------|---------|
| Grounding | `PASS` / `FAIL` / `SKIP` | Exact match vs. MasterProfile (or count + first mismatch paths) |
| Template Tags | `PASS` / `FAIL` / `SKIP` | `0 unrendered markers` (or marker count + locations) |
| PDF Pages | `PASS` / `WARN` / `FAIL` / `SKIP` | `1 page` / `2 pages (exceeds 1-page target)` / `N/A` |
| JD Keywords | `PASS` / `SKIP` | `78.6% (11/14 matched)` / `N/A (0 keywords)` / `N/A` |

If grounding or template-tag issues exist, exact field paths / locations and mismatched values are listed beneath the table so failures are immediately actionable.

---

## Markdown Report (`<output_stem>_report.md`)

Concise structure:
1. Title (`# Resume Quality Gate Report`) + Overall Status + Target/Artifact paths.
2. Summary Table (Check | Status | Details).
3. Grounding Findings (only when `FAIL`, listing every `field_path`, expected constraint, and actual value).
4. Template Tag Findings (only when `FAIL`, listing every location and unrendered marker).
5. PDF Page Count note (when a PDF was generated or verified, noting warning if `> 1` page).
6. JD Keyword Coverage section (when JD analyzed): coverage percentage, **Matched** bullet/inline list, and **Missing** bullet/inline list.
