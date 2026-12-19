# Phase 0 Research: Modern ATS Template, Open-Source Documentation & CI Release Readiness

**Feature**: `006-polish-oss-release`  
**Date**: 2026-12-19  
**Spec**: [spec.md](./spec.md)

## Decisions

### 1. Template Generator Architecture (`templates/build_templates.py`)

- **Decision**: Extract a shared, parameterized theme configuration (`_TemplateTheme` frozen dataclass) and a common body-builder helper inside `templates/build_templates.py`. Expose `build_ats_classic_template(output_path)` and `build_ats_modern_template(output_path)`, plus `build_all_templates(output_dir)`. When invoked with no CLI arguments, `main()` generates both `templates/ats_classic.docx` and `templates/ats_modern.docx`. Preserve `--output <path>` for backward compatibility with existing tests and scripts, and add an optional `--variant classic|modern` selector (defaulting to `classic` when `--output` is supplied) so tests can generate either variant to an isolated temp path.
- **Rationale**: Sharing a single body-builder guarantees that `ats_classic.docx` and `ats_modern.docx` emit the exact same Jinja2 / `docxtpl` tags, conditional blocks, right-aligned date tab stops (7.5 in), and hanging bullet indents with zero drift. Parameterizing only typography, header alignment, and accent borders keeps the two variants visually distinct while preserving strict single-column ATS safety.
- **Modern Visual Style**:
  - Single-column US Letter layout, 0.5 in margins on all sides, 0 tables, 0 text boxes (`txbxContent`), 0 sidebars / multi-column `<w:cols>`.
  - Typography: Arial (clean modern sans-serif, universally available/substituted across OSes and distinct from `ats_classic.docx`'s Calibri).
  - Palette: Deep slate/navy accent (`#1E3A5F`), muted slate secondary (`#475569`), crisp accent border rule (`#1E3A5F`), body text (`#111827`).
  - Header: Left-aligned name (18 pt bold, `#0F172A`), target role (10.5 pt bold, `#1E3A5F`), compact contact/links/languages lines (8.75–9 pt, `#475569`), separated from the body by a slightly heavier bottom accent bar (`w:sz="12"`, `#1E3A5F`).
  - Section headings: Left-aligned bold uppercase (10 pt, `#1E3A5F`) with `space_before=7 pt` and a crisp bottom accent rule (`w:sz="6"`, `#1E3A5F`).
- **Alternatives considered**:
  - *Duplicate the entire builder function for `ats_modern.docx`*: Rejected because duplicated Jinja2 tags risk subtle placeholder divergence over time.
  - *Add a table or vertical sidebar for the accent bar*: Rejected immediately under Constitution Principle V (strict ATS-safe single-column formatting; 0 tables, 0 sidebars).
  - *Require LibreOffice or external fonts*: Rejected under Constitution Principle IV/V and Phase 6 scope (zero external OS binaries).

### 2. Pure-Python PDF Style Presets (`src/resume_forge/pdf.py` & CLI `--style`)

- **Decision**: Introduce a lightweight `PDFStyle` (`Literal["classic", "modern"]`, plus `VALID_PDF_STYLES = ("classic", "modern")`) and a `_PDFTheme` frozen dataclass in `src/resume_forge/pdf.py`. Add an optional `style: PDFStyle = "classic"` parameter to `render_resume_pdf(resume, output_path, *, style="classic")`. Validate `style` strictly (case-insensitive normalization, raising `PDFExportError` on invalid values). Expose `--style classic|modern` (default `"classic"`) on `tailor` and `batch` commands in `src/resume_forge/cli.py`, validating early via a Typer callback / Click `Choice` or explicit normalization so invalid values exit non-zero with a clear error message before invoking the LLM.
- **Rationale**: Matches the clarified requirement (Q1: Option B — explicit `--style classic|modern` flag on `tailor` and `batch`). Using `reportlab` standard built-in fonts (`Helvetica`, `Helvetica-Bold`, `Helvetica-Oblique`) and `HRFlowable` for the left-aligned modern header accent bar keeps PDF rendering 100% pure-Python, single-column, deterministic (`invariant=1`), and zero-dependency.
- **Modern PDF Palette & Layout**: Mirrors `ats_modern.docx` — left-aligned name (`TA_LEFT`), role, and contact lines, subtle navy accent bar (`#1E3A5F`, `thickness=1.6`) directly below the header block, navy section headings (`#1E3A5F`) with matching `HRFlowable` (`thickness=0.9`, `#1E3A5F`), and `#111827` body text. Default `classic` style remains pixel-identical to Phase 4.
- **Alternatives considered**:
  - *Auto-infer PDF style from `--template` filename*: Rejected during `/speckit-clarify` (user selected explicit `--style` flag).
  - *Add `--style` to `render` command*: Out of scope because `render` does not export PDFs (no `--pdf` flag) and Phase 6 avoids architectural/CLI expansion beyond PDF-exporting commands.

### 3. Batch Cache Key Sensitivity for `--style` (`src/resume_forge/cache.py`)

- **Decision**: Add `pdf_style: str = "classic"` to `CacheFlags`. In `compute_cache_key()`, normalize `pdf_style` (`strip().lower()`), and include `"pdf_style": normalized_style` in the canonical JSON payload **only when `flags.pdf` is `True`** (leaving `CACHE_SCHEMA_VERSION = 1` unchanged and preserving existing non-PDF cache keys untouched).
- **Rationale**: When `--pdf` is disabled, `--style` has no effect on generated artifacts, so changing it should not trigger pointless LLM re-runs. When `--pdf` is enabled, switching between `--style classic` and `--style modern` produces a different SHA-256 cache key so stale PDFs are never silently reused. Keeping `CACHE_SCHEMA_VERSION = 1` avoids invalidating existing non-PDF caches.
- **Alternatives considered**:
  - *Bump `CACHE_SCHEMA_VERSION` to `2`*: Unnecessary because existing manifest JSON schema (`CacheEntry` fields) does not change; only the derived hash string changes when `pdf=True`.
  - *Ignore `pdf_style` in cache key*: Rejected because it would serve a `classic` PDF when the user explicitly requests `--pdf --style modern` (violating FR-007 and Edge Cases).

### 4. Root Open-Source `README.md`

- **Decision**: Create `README.md` at repository root structured into concise, copy-paste-ready sections:
  1. Title, tagline, and core design principles (offline-first, deterministic rendering, strict anti-hallucination grounding, zero external OS binaries).
  2. Quickstart with `uv` (`uv sync --dev` / `uv sync`, `uv run resume-forge init`, configuring `.env` for Ollama / LM Studio / Gemini, and quick zero-LLM render smoke test).
  3. Templates showcase (`templates/ats_classic.docx` default vs `templates/ats_modern.docx`, plus regenerating via `templates/build_templates.py`).
  4. Complete CLI command reference (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) with accurate option names grounded directly in `src/resume_forge/cli.py`, including `--pdf`, `--save-json`, `--template`, `--style`, `--strict`, and `--force` ONLY on commands that accept them.
  5. Privacy & Git hygiene section enumerating ignored personal paths (`data/master_profile.json`, `jds/`, `output/`, `.env`) vs committed templates/examples (`*.example.*`, `.gitkeep`).
  6. Development, linting & testing (`uv run ruff check .`, `uv run pytest`).
- **Rationale**: Every command and flag is verified directly against the CLI source, ensuring copy-paste commands never fail with unknown options.

### 5. GitHub Actions CI Workflow (`.github/workflows/ci.yml`)

- **Decision**: Create `.github/workflows/ci.yml` triggered on `push` and `pull_request` to `main`, running a 2×2 matrix (`os: [ubuntu-latest, macos-latest]`, `python-version: ["3.11", "3.12"]`) with `actions/checkout@v4` and `astral-sh/setup-uv@v5` (`enable-cache: true`, `python-version: ${{ matrix.python-version }}`).
  - Steps:
    1. Checkout repository.
    2. Setup `uv` and Python matrix version.
    3. `uv sync --dev --frozen` (uses committed `uv.lock` for reproducibility).
    4. `uv run ruff check .`
    5. `uv run pytest`
    6. `uv run python templates/build_templates.py`
    7. Smoke renders using `data/master_profile.example.json`:
       - `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_classic.docx --output /tmp/example_classic.docx`
       - `uv run resume-forge render --input data/master_profile.example.json --template templates/ats_modern.docx --output /tmp/example_modern.docx`
  - Zero secrets, zero API keys, zero live network LLM calls.
- **Rationale**: Directly implements clarified Q2 (Option C: 2×2 matrix). Using `--frozen` with `uv.lock` ensures deterministic CI installs. Writing smoke renders to `/tmp/` keeps the runner workspace clean on both Ubuntu and macOS.
- **Alternatives considered**:
  - *Single `ubuntu-latest` job*: Rejected during `/speckit-clarify` (user chose 2×2 matrix).
  - *Skip smoke render of `ats_modern.docx`*: Rejected because rendering both templates adds <1s and directly validates both shipped templates end-to-end.

### 6. Testing Strategy & YAML Validation

- **Decision**: Add `pyyaml>=6.0` as a **dev-only** dependency in `pyproject.toml` (`[project.optional-dependencies].dev` and `[dependency-groups].dev`) and update `uv.lock` via `uv sync --dev`. Keep runtime dependencies strictly unchanged. Extend:
  - `tests/test_templates.py`: Verify default multi-template generation, `ats_modern.docx` ATS-safety invariants (0 tables, 0 `txbxContent`, 0 multi-column `<w:cols>`, 0.5 in margins), distinct modern formatting (Arial font, left-aligned header, accent bottom borders, right-aligned date tab stops at 7.5 in, hanging bullet indents, bold skill labels), clean rendering of `data/master_profile.example.json` (zero `{{`, `}}`, `{%`, `%}`, `None`), plus existence/content checks for `README.md` and real `yaml.safe_load` parsing + assertion checks for `.github/workflows/ci.yml`.
  - `tests/test_pdf.py`: Verify `style="modern"` produces deterministic single-page left-aligned accented PDFs, matches all content and XML escaping rules, rejects invalid styles with `PDFExportError`, and preserves `style="classic"` byte-level determinism.
  - `tests/test_cache.py`: Verify `CacheFlags(pdf=True, pdf_style="modern")` produces a distinct cache key from `pdf_style="classic"`, while `pdf=False` ignores `pdf_style`.
  - `tests/test_cli.py`: Verify `--style classic|modern` on `tailor` and `batch`, invalid `--style` exits non-zero before invoking LLM, and `batch` invalidates cache when `--pdf` is enabled and `--style` changes.
- **Rationale**: `pyyaml` is currently absent from the environment; adding it solely to `dev` dependencies enables real, cross-platform YAML validation in `pytest` without touching runtime dependencies or relying on non-portable shell tools like `ruby`.
- **Alternatives considered**:
  - *Parse YAML with regex/string checks*: Fragile — misses real YAML syntax errors (bad indentation, duplicate keys, broken quotes).
  - *Shell out to `ruby -e 'require "yaml"'`*: Non-portable across minimal Linux/Windows environments.

## Open Questions

None. All clarifications and technical decisions are resolved.
