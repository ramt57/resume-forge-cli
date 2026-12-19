# Interface Contracts: Phase 6 (Templates, CLI `--style`, CI Workflow & README)

**Feature**: `006-polish-oss-release`  
**Date**: 2026-12-19

## 1. Template Builder CLI (`templates/build_templates.py`)

```text
python templates/build_templates.py [--output PATH] [--variant {classic,modern}]
```

| Invocation | Behavior | Exit Code |
|------------|----------|-----------|
| `python templates/build_templates.py` | Generates **both** `templates/ats_classic.docx` and `templates/ats_modern.docx` cleanly in one run and prints each generated path. | `0` |
| `python templates/build_templates.py --output PATH` | Backward-compatible single-file generation (defaults to `--variant classic`). Writes to `PATH` creating parent dirs as needed. | `0` |
| `python templates/build_templates.py --variant modern --output PATH` | Generates only `ats_modern.docx` at `PATH`. | `0` |
| `python templates/build_templates.py --variant classic --output PATH` | Generates only `ats_classic.docx` at `PATH`. | `0` |
| `python templates/build_templates.py --variant invalid` | Rejected by `argparse` choices with usage error. | `2` |

### Python Public Functions
- `build_ats_classic_template(output_path: Path = DEFAULT_CLASSIC_OUTPUT) -> Path`
- `build_ats_modern_template(output_path: Path = DEFAULT_MODERN_OUTPUT) -> Path`
- `build_all_templates(output_dir: Path = DEFAULT_TEMPLATES_DIR) -> list[Path]`

*(Preserve existing `DEFAULT_TEMPLATE_OUTPUT` alias pointing to `templates/ats_classic.docx` for backward compatibility.)*

## 2. PDF Renderer API (`src/resume_forge/pdf.py`)

```python
PDFStyle = Literal["classic", "modern"]
VALID_PDF_STYLES: tuple[PDFStyle, ...] = ("classic", "modern")

def normalize_pdf_style(style: str) -> PDFStyle: ...
def render_resume_pdf(
    resume: TailoredResume,
    output_path: Path,
    *,
    style: PDFStyle = "classic",
) -> PDFExportResult: ...
```

- `style` defaults to `"classic"` (zero breaking changes to existing callers).
- Passing an unsupported `style` raises `PDFExportError` mentioning allowed values (`classic`, `modern`) before writing any file.
- Deterministic output (`invariant=1`) for both styles.

## 3. CLI Options Update (`src/resume_forge/cli.py`)

Added **only** to PDF-exporting commands (`tailor` and `batch`):

```text
--style <str>   PDF visual style ('classic' or 'modern'). [default: classic]
```

- Normalized case-insensitively (`classic`, `modern`).
- Invalid value prints a clear error message and exits with code `1` (or Typer usage exit code `2` via validation — wait: to be consistent with existing `--provider` error handling in `cli.py`, validate via `normalize_pdf_style` early before calling `create_provider()` and exit with code `1` with `[bold red]... failed:[/bold red] Invalid PDF style '...'`).
- On `batch`: passes `pdf_style` into both `CacheFlags(pdf=pdf, save_json=save_json, report=report, pdf_style=resolved_style)` and `_execute_tailor_pipeline(..., pdf_style=resolved_style)`.
- `render`, `validate`, `verify`, and `init` CLI signatures remain **unchanged**.

## 4. GitHub Actions CI Contract (`.github/workflows/ci.yml`)

- **Triggers**:
  - `push` to branch `main`
  - `pull_request` to branch `main`
- **Matrix**:
  - `os`: `["ubuntu-latest", "macos-latest"]`
  - `python-version`: `["3.11", "3.12"]`
- **Permissions / Secrets**: Zero repository secrets, zero API keys, zero live LLM calls.
- **Required Steps**:
  1. `actions/checkout@v4`
  2. `astral-sh/setup-uv@v5` with `enable-cache: true` and `python-version: ${{ matrix.python-version }}`
  3. `uv sync --dev --frozen`
  4. `uv run ruff check .`
  5. `uv run pytest`
  6. `uv run python templates/build_templates.py`
  7. `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_classic.docx --output /tmp/example_classic.docx`
  8. `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_modern.docx --output /tmp/example_modern.docx`

## 5. `README.md` Documentation Contract

Must contain sections accurately documenting:
1. Product overview & 4 core design principles (offline-first, deterministic rendering, strict anti-hallucination grounding, zero external OS binaries such as LibreOffice).
2. Quickstart using `uv` (`uv sync`, `uv run resume-forge init`, `.env` setup for Ollama / LM Studio / Gemini).
3. Templates (`templates/ats_classic.docx`, `templates/ats_modern.docx`, and `templates/build_templates.py`).
4. Full CLI command reference covering all 6 commands with accurate flags per command:
   - `init` (`--force`)
   - `validate` (`[path]`)
   - `render` (`--input`, `--template`, `--output`)
   - `tailor` (`<jd_path>`, `--input`, `--provider`, `--model`, `--template`, `--output`, `--save-json`, `--pdf`, `--style`, `--report/--no-report`, `--strict`)
   - `verify` (`<resume_path>`, `--profile`, `--jd`, `--pdf`, `--report/--no-report`, `--strict`)
   - `batch` (`[jd_dir]`, `--input`, `--provider`, `--model`, `--template`, `--output-dir`, `--pdf`, `--style`, `--save-json`, `--report/--no-report`, `--strict`, `--force`)
5. Privacy & Git hygiene (`data/master_profile.json`, `jds/`, `output/`, `.env`).
6. Development & verification (`uv run ruff check .`, `uv run pytest`).
