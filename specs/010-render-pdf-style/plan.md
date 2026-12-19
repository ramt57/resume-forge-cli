# Implementation Plan: Add PDF Export and Style Selection to Render Command

**Branch**: `010-render-pdf-style` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

Add `--pdf` (boolean flag, default `False`) and `--style` (`"classic"` or `"modern"`, default `"classic"`) options to the `render` command in `src/resume_forge/cli.py`, reusing the existing `normalize_pdf_style` and `render_resume_pdf` helpers from `src/resume_forge/pdf.py` so behavior matches `tailor` and `batch`. Print the generated PDF path and page count using ASCII-safe text (no `→`), document the options briefly in `README.md`, and add an offline regression test in `tests/test_cli.py`.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: Typer, Rich, Pydantic v2, ReportLab (`resume_forge.pdf`, already installed)

**Storage**: Local filesystem (`.docx` and sibling `.pdf` files)

**Testing**: `pytest` (offline via Typer `CliRunner`) + `ruff`

**Target Platform**: Cross-platform local CLI (macOS / Linux / Windows)

**Project Type**: Single Python package CLI (`src/resume_forge/`)

**Performance Goals**: Instant offline local rendering (no network / no LLM)

**Constraints**: ASCII-safe confirmation output (no `→`); exit code `1` on invalid `--style`; preserve existing default `.docx`-only behavior when `--pdf` is omitted.

**Scale/Scope**: 3 files modified (`src/resume_forge/cli.py`, `README.md`, `tests/test_cli.py`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Runtime & Packaging**: PASS — Uses Python 3.11+, Typer, Rich, Pydantic v2, `src/resume_forge/` layout, `ruff`, and `pytest`.
- **II. Privacy & Git Hygiene**: PASS — Offline test uses `data/master_profile.example.json` and `tmp_path`; no personal data tracked.
- **III. Anti-Hallucination & Factual Integrity**: PASS — Deterministic rendering only; no LLM or fabricated content.
- **IV. Local-First & Pluggable LLMs**: PASS — Completely decoupled from LLM inference; works 100% offline.
- **V. Deterministic ATS-Safe Formatting**: PASS — Reuses existing deterministic ATS-safe ReportLab PDF exporter.
- **VI. Small, Verifiable Phases**: PASS — Scoped to 3 targeted edits verified by `uv run ruff check .` and `uv run pytest`.

Post-design re-check: All 6 principles continue to PASS with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/010-render-pdf-style/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── cli-render.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/
└── resume_forge/
    ├── cli.py          # Update `render` command with --pdf, --style, validation, ASCII output
    ├── pdf.py          # Reused as-is (`normalize_pdf_style`, `render_resume_pdf`, `PDFExportError`)
    └── renderer.py     # Reused as-is (`load_resume_input`, `render_resume`)

tests/
└── test_cli.py         # Add offline test for `render --pdf --style modern`

README.md               # Briefly document `--pdf` and `--style classic|modern` on `render`
```

**Structure Decision**: Single existing package structure (`src/resume_forge/`). No new modules, abstractions, or dependencies are needed.

## Complexity Tracking

No constitution violations; table not required.
