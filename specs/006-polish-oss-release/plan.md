# Implementation Plan: Modern ATS Template, Open-Source Documentation & CI Release Readiness

**Branch**: `006-polish-oss-release` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Deliver Phase 6 (final polish & open-source release) of `resume-forge`:
1. Extend `templates/build_templates.py` with a parameterized single-column theme helper so a single default run generates both `templates/ats_classic.docx` (unchanged default) and `templates/ats_modern.docx` (left-aligned header with `#1E3A5F` navy accent bar, Arial typography, slate/navy section headings, right-aligned date tab stops, hanging bullet indents, 0 tables/text boxes/sidebars, exact same Jinja2/`docxtpl` placeholders).
2. Add lightweight pure-Python PDF visual style presets (`classic` default, `modern` left-aligned accented header matching `ats_modern.docx`) to `src/resume_forge/pdf.py`, expose `--style classic|modern` on `tailor` and `batch` in `src/resume_forge/cli.py`, and include normalized `pdf_style` in `src/resume_forge/cache.py`'s cache key when `pdf=True` (preserving `CACHE_SCHEMA_VERSION = 1`).
3. Create a comprehensive, copy-paste-ready root `README.md` documenting design principles, `uv` quickstart, full CLI reference (`init`, `validate`, `render`, `tailor`, `verify`, `batch`), privacy/Git hygiene, and local lint/test commands.
4. Create `.github/workflows/ci.yml` running a 2×2 matrix (`ubuntu-latest`, `macos-latest` × Python `3.11`, `3.12`) with `astral-sh/setup-uv@v5` executing `uv sync --dev --frozen`, `ruff`, `pytest`, template regeneration, and smoke renders to `/tmp/` with zero API keys or live LLM calls.
5. Add dev-only `pyyaml>=6.0` for real YAML validation in tests, and extend `tests/test_templates.py`, `tests/test_pdf.py`, `tests/test_cache.py`, and `tests/test_cli.py`.

## Technical Context

**Language/Version**: Python 3.11+ (CI matrix covers 3.11 and 3.12)

**Primary Dependencies**: `python-docx`, `docxtpl`, `reportlab`, `pypdf`, `typer`, `rich`, `pydantic` (zero new runtime dependencies)

**Dev Dependencies**: `pytest>=8.0.0`, `ruff>=0.6.0`, plus `pyyaml>=6.0` (dev-only for real YAML parsing of `.github/workflows/ci.yml` in tests)

**Storage**: Local filesystem artifacts (`.docx`, `.pdf`, `.json`, `.md`, `.cache.json`)

**Testing**: `pytest` (offline, zero network calls) + `ruff check .`

**Target Platform**: Cross-platform CLI (CI verified on `ubuntu-latest` and `macos-latest`)

**Project Type**: Local-first Python CLI tool (`src/resume_forge/` layout)

**Performance Goals**: Template generation and example render complete in under a few seconds; pure-Python PDF export stays deterministic (`invariant=1`)

**Constraints**: Zero external OS binaries (no LibreOffice), zero live API keys or LLM calls in CI, zero breaking changes to profile schema or existing `classic` outputs, strict ATS-safety invariants (single-column, 0 tables, 0 text boxes, 0 sidebars)

**Scale/Scope**: Final release polish phase — 2 templates, 1 PDF style flag on 2 commands, 1 README, 1 CI workflow, focused test additions

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Design | Post-Design | Evidence |
|-----------|------------|-------------|----------|
| **I. Runtime & Packaging** | PASS | PASS | Targets Python 3.11+ in `src/resume_forge/`, uses Typer/Rich/Pydantic v2, verified by `ruff` and `pytest`. |
| **II. Privacy & Git Hygiene (NON-NEGOTIABLE)** | PASS | PASS | No `.gitignore` weakening; `README.md` documents ignored paths (`data/master_profile.json`, `jds/`, `output/`, `.env`); CI uses only `data/master_profile.example.json` and `/tmp/` outputs. |
| **III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE)** | PASS | PASS | `ats_modern.docx` and `modern` PDF reuse the exact same validated `TailoredResume` schema and placeholder contract; zero changes to tailoring/grounding logic. |
| **IV. Local-First & Pluggable LLMs** | PASS | PASS | Zero new LLM providers; rendering, template generation, tests, and CI run 100% offline with zero API keys. |
| **V. Deterministic ATS-Safe Formatting** | PASS | PASS | `ats_modern.docx` enforces single-column, 0 tables, 0 text boxes, 0 sidebars, 0.5 in margins; `modern` PDF uses `reportlab` single-column flowables with `invariant=1`. |
| **VI. Small, Verifiable Phases** | PASS | PASS | Bounded Phase 6 scope (no rewrites, no new providers), full lint/test/smoke-render gates in both local dev and CI. |

No constitutional violations exist.

## Project Structure

### Documentation (this feature)

```text
specs/006-polish-oss-release/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── cli-and-ci-contract.md
├── checklists/
│   └── requirements.md
└── spec.md
```

### Source Code (repository root)

```text
.github/
└── workflows/
    └── ci.yml                          # New: 2x2 OS/Python offline CI workflow

README.md                               # New: comprehensive open-source README
pyproject.toml                          # Modified: add dev-only pyyaml>=6.0
uv.lock                                 # Modified: lockfile updated for dev-only pyyaml

templates/
├── build_templates.py                  # Modified: _TemplateTheme + classic & modern builders
├── ats_classic.docx                    # Regenerated (unchanged visual output)
└── ats_modern.docx                     # New: committed modern ATS-safe template

src/resume_forge/
├── pdf.py                              # Modified: PDFStyle, _PDFTheme, normalize_pdf_style, style arg
├── cache.py                            # Modified: CacheFlags.pdf_style (hashed only when pdf=True)
└── cli.py                              # Modified: --style flag on tailor & batch + cache wiring

tests/
├── test_templates.py                   # Modified: ats_modern ATS/render tests + README & CI YAML tests
├── test_pdf.py                         # Modified: modern PDF style + invalid style + determinism tests
├── test_cache.py                       # Modified: pdf_style cache-key sensitivity tests
└── test_cli.py                         # Modified: --style flag & batch cache invalidation tests
```

**Structure Decision**: Reuse the existing single-project `src/resume_forge/` layout, `templates/`, and `tests/` directories with minimal, targeted edits. Only `.github/workflows/ci.yml`, `templates/ats_modern.docx`, and root `README.md` are new repository files.

## Complexity Tracking

> No Constitution Check violations to justify.
