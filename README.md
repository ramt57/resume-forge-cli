# resume-forge

Local-first CLI for validating a master career profile and forging deterministic, ATS-safe resumes tailored to target job descriptions.

## Design Principles

- **Offline-first**: Core validation, rendering, PDF export, verification, and caching run locally with zero cloud dependency. LLM tailoring is strictly optional and decoupled from rendering.
- **Deterministic rendering**: Identical structured inputs, templates, and style settings always produce consistent `.docx` and `.pdf` output.
- **Strict anti-hallucination grounding**: Tailoring may only select, reorder, or tighten facts present in your `master_profile.json`—never invent roles, companies, dates, degrees, links, or metrics. Every tailored artifact can be verified against your source profile.
- **Zero external OS binaries**: Pure-Python `.docx` (`python-docx` / `docxtpl`) and `.pdf` (`reportlab` / `pypdf`) generation—no LibreOffice, LaTeX, or headless browser required.

## Installation

Choose the option that fits your setup:

### 1. Portable Binary *(Recommended for most users — no Python or `uv` needed)*

Download the standalone executable for your OS from [GitHub Releases](https://github.com/ramt57/resume-forge-cli/releases):

- **Linux**: `resume-forge-linux`
- **macOS**: `resume-forge-macos`
- **Windows**: `resume-forge-windows.exe`

On **macOS / Linux**, make it executable and run it in any working folder:

```bash
chmod +x resume-forge-macos   # or resume-forge-linux
./resume-forge-macos init
```

On **Windows** (PowerShell):

```powershell
.\resume-forge-windows.exe init
```

> Move the binary into a directory on your `PATH` (or rename it to `resume-forge` / `resume-forge.exe`) to invoke it from any folder.

### 2. One-Line Install for Developers *(no repo clone)*

Requires Python **3.11+** and [`uv`](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/ramt57/resume-forge-cli.git
resume-forge init
```

Or run ephemerally without installing globally:

```bash
uvx --from git+https://github.com/ramt57/resume-forge-cli.git resume-forge init
```

### 3. From Source *(contributors)*

Requires Python **3.11+** and [`uv`](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/ramt57/resume-forge-cli.git
cd resume-forge-cli
uv sync --dev
```

## Quickstart

```bash
# 1. Scaffold local workspace directories and starter config safely
uv run resume-forge init

# 2. Render the bundled example profile with zero LLM or API key setup
uv run resume-forge render \
  --input data/master_profile.example.json \
  --template templates/ats_modern.docx \
  --output output/example_modern.docx
```

### Configure an LLM (optional, for `tailor` and `batch`)

`resume-forge init` copies `.env.example` to `.env` (gitignored). Edit `.env` to pick your backend:

- **Local Ollama / LM Studio** (default):
  ```env
  RESUME_FORGE_PROVIDER=local
  LOCAL_LLM_BASE_URL=http://localhost:11434/v1   # LM Studio: http://localhost:1234/v1
  LOCAL_LLM_MODEL=qwen2.5:14b
  LOCAL_LLM_API_KEY=ollama
  ```
- **Google Gemini API**:
  ```env
  RESUME_FORGE_PROVIDER=gemini
  GEMINI_API_KEY=your_api_key_here
  GEMINI_MODEL=gemini-2.5-flash
  ```

## Templates

Both bundled templates are single-column and strictly ATS-safe (0 tables, 0 text boxes, 0 sidebars, 0.5-inch margins, right-aligned date tab stops, hanging bullet indents) and share the exact same Jinja2 / `docxtpl` placeholders:

- `templates/ats_classic.docx` *(default)* — Centered header, Calibri typography, muted slate dividers.
- `templates/ats_modern.docx` — Left-aligned header with a `#1E3A5F` navy accent bar, Arial typography, navy section headings and rules.

Regenerate both templates in one command:

```bash
uv run python templates/build_templates.py
```

Or generate a single variant to a custom path:

```bash
uv run python templates/build_templates.py --variant modern --output /tmp/custom_modern.docx
```

### Create Your Own Template

Use `resume-forge import-template <sample_docx>` to convert an existing single-column `.docx` resume into a reusable, ATS-validated `docxtpl` template automatically, or author your own `.docx` template directly using the top-level `TailoredResume` Jinja2 placeholders:

- `basics` (`name`, `location`, `email`, `phone`, `linkedin`, `github`, optional `google_play_dev`, optional `languages_spoken`)
- `target_role` *(optional)*
- `summary`
- `skills` *(mapping of category label → list of skills)*
- `experience` *(list of roles with `role`, `company`, `location`, `dates`, optional `company_context`, `bullets`)*
- `projects` *(optional list of projects with `name`, `type`, optional `link`, `summary`, `tech_stack`)*
- `education` *(list of entries with `degree`, `institution`, `location`, `dates`)*
- `certifications` *(optional list of strings)*

## CLI Command Reference

### `init`
Scaffold `data/`, `jds/`, `output/`, and `templates/`, and copy `master_profile.example.json` → `data/master_profile.json` and `.env.example` → `.env` without overwriting existing files.

```bash
uv run resume-forge init
uv run resume-forge init --force   # Overwrite existing data/master_profile.json and .env
```

- Key flags: `--force`

### `validate`
Validate a `master_profile.json` file against the Pydantic v2 `MasterProfile` schema.

```bash
uv run resume-forge validate
uv run resume-forge validate data/master_profile.example.json
```

- Positional argument: `[path]` (default: `data/master_profile.json`)

### `render`
Render a `MasterProfile` or `TailoredResume` JSON deterministically into a `.docx` resume (no LLM required).

```bash
uv run resume-forge render \
  --input data/master_profile.example.json \
  --template templates/ats_classic.docx \
  --output output/example_classic.docx

uv run resume-forge render \
  --input data/master_profile.example.json \
  --template templates/ats_modern.docx \
  --output output/example_modern.docx
```

- Key flags: `--input/-i`, `--template/-t`, `--output/-o`

### `tailor`
Tailor your `MasterProfile` to a target job description (`.txt` or `.md`), render `.docx`, optionally export a pure-Python `.pdf`, and run quality-gate verification.

```bash
# Local Ollama/LM Studio with modern template, matching modern PDF, and saved JSON
uv run resume-forge tailor jds/acme_backend.txt \
  --template templates/ats_modern.docx \
  --pdf --style modern \
  --save-json \
  --strict

# Override provider and model for a single run
uv run resume-forge tailor jds/acme_backend.txt \
  --provider gemini \
  --model gemini-2.5-flash \
  --output output/acme_backend.docx
```

- Key flags: `--input/-i`, `--provider/-p`, `--model/-m`, `--template/-t`, `--output/-o`, `--save-json`, `--pdf`, `--style classic|modern`, `--report/--no-report`, `--strict`

### `verify`
Verify factual grounding, unrendered template tags, PDF page count, and JD keyword coverage on an existing `.docx` or `TailoredResume` `.json` without calling an LLM.

```bash
uv run resume-forge verify output/acme_backend.docx \
  --profile data/master_profile.json \
  --jd jds/acme_backend.txt \
  --pdf output/acme_backend.pdf \
  --report \
  --strict
```

- Positional argument: `<resume_path>` (`.docx` or `.json`)
- Key flags: `--profile/-i`, `--jd`, `--pdf`, `--report/--no-report`, `--strict`

### `batch`
Process all `.txt` and `.md` job descriptions in a directory with SHA-256 content-addressed caching (`output/.cache.json`) and per-JD fault isolation.

```bash
uv run resume-forge batch jds \
  --template templates/ats_modern.docx \
  --pdf --style modern \
  --save-json \
  --strict

# Bypass cache and regenerate all JDs
uv run resume-forge batch jds --force
```

- Positional argument: `[jd_dir]` (default: `jds`)
- Key flags: `--input/-i`, `--provider/-p`, `--model/-m`, `--template/-t`, `--output-dir/-o`, `--pdf`, `--style classic|modern`, `--save-json`, `--report/--no-report`, `--strict`, `--force`

> **Tip**: In `batch`, switching `--template` or switching `--style` while `--pdf` is enabled automatically invalidates cached entries so stale artifacts are never reused.

### `import-template`
Convert a user-supplied sample resume `.docx` into a reusable, ATS-validated `docxtpl` template with Jinja2 placeholders matching `TailoredResume` (no PDF conversion or external OS binaries).

```bash
# Offline heuristic import (default: templates/<sample_stem>.docx, zero LLM calls)
uv run resume-forge import-template sample.docx --output templates/custom.docx

# Optional LLM-assisted section mapping for unconventional headings (with heuristic fallback)
uv run resume-forge import-template sample.docx --provider local --model qwen2.5:14b --output templates/custom.docx

# Overwrite an existing template or write despite ATS-safety warnings
uv run resume-forge import-template sample.docx --output templates/custom.docx --force
```

- Positional argument: `<sample_docx>` (must exist and be a valid `.docx`)
- Key flags: `--output/-o`, `--provider/-p` (`local` or `gemini`), `--model/-m`, `--force`

> **Note**: By default `import-template` runs 100% offline. When `--provider` is explicitly passed, the full unredacted sample text is sent to that provider to classify sections, falling back cleanly to offline heuristics on error or invalid output. `--force` allows overwriting existing files and writing despite ATS warnings (tables, text boxes, sidebars, multi-column layouts), but never bypasses a failed render or unrendered-marker self-check. Inspect templates before committing them to tracked `templates/`.

## Privacy & Git Hygiene

Personal career data, job descriptions, generated resumes, and secrets stay strictly local and are excluded in `.gitignore`:

| Path | Status | Purpose |
|------|--------|---------|
| `data/master_profile.json` | Gitignored | Your personal career history and contact details |
| `jds/` *(except `.gitkeep` & `*.example.*`)* | Gitignored | Saved job descriptions |
| `output/` *(except `.gitkeep`)* | Gitignored | Generated `.docx`, `.pdf`, `.json`, reports, and `.cache.json` |
| `.env` | Gitignored | Local LLM configuration and API keys |

Only safe template/example files (`data/master_profile.example.json`, `.env.example`, `.gitkeep`, and `templates/*.docx`) are tracked in version control.

## Development & Testing

All automated checks run offline with zero API keys or live LLM calls:

```bash
uv run ruff check .
uv run pytest
```
