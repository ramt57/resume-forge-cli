# Implementation Plan: Rewrite README for Clarity and Conciseness

**Branch**: `011-rewrite-readme` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

## Summary

Rewrite `README.md` from 259 lines down to a concise, scannable document (target <140 lines) structured strictly into five sections: ASCII art header + 1–2 sentence description, collapsible `<details>` install blocks for all 5 platforms (`uv`, Linux, macOS, Windows, Android Termux), concise Quickstart & Commands for all 7 CLI commands (`init`, `validate`, `import-template`, `render`, `tailor`, `batch`, `verify`) with zero mentions of `--pdf` or `--style`, brief Important Notes (content vs. layout, PDF export, custom template safety, and one-line local privacy), and a brief Contributing section (with one-line `ruff`/`pytest` verification). Reconcile `tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests` to enforce the new contract and verify both `uv run ruff check .` and `uv run pytest` pass.

## Technical Context

**Language/Version**: Markdown (GitHub-Flavored Markdown with HTML `<details>`/`<summary>`) + Python 3.11+ (pytest contract test)

**Primary Dependencies**: No new dependencies; existing `pytest>=8.0.0` and `ruff>=0.6.0` for verification

**Storage**: N/A (repository root `README.md` and `tests/test_templates.py`)

**Testing**: `uv run ruff check .` and `uv run pytest` (offline, zero API keys)

**Target Platform**: GitHub / GFM Markdown renderers + cross-platform CLI users (`uv`, Linux, macOS Apple Silicon & Intel note, Windows, Android Termux)

**Project Type**: CLI documentation update + existing contract test alignment

**Performance Goals**: N/A (documentation change; target length <140 lines for fast visual scanning)

**Constraints**:
- Zero mentions of `--pdf` or `--style` anywhere in `README.md` (case-insensitive)
- Strictly 5 top-level sections (Header, Install, Quickstart & Commands, Important Notes, Contributing)
- No CLI source code modifications (`src/resume_forge/` untouched)
- Offline verification only; no personal data paths or secrets

**Scale/Scope**: 2 files modified (`README.md`, `tests/test_templates.py`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
| --- | --- | --- |
| I. Runtime & Packaging | PASS | Uses existing `pyproject.toml`, `uv`, `pytest`, and `ruff`; no packaging changes. |
| II. Privacy & Git Hygiene (NON-NEGOTIABLE) | PASS | `README.md` includes a one-line reminder that `data/master_profile.json`, `jds/`, `output/`, and `.env` are gitignored; zero personal data added. |
| III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE) | PASS | No tailoring logic touched; Important Notes clarifies LLM only tailors content, not layout. |
| IV. Local-First & Pluggable LLMs | PASS | Documents offline defaults (`init`, `validate`, `import-template`, `render`, `verify`) and optional local Ollama/LM Studio or Gemini tailoring. |
| V. Deterministic ATS-Safe Formatting | PASS | Explicitly highlights deterministic Jinja2/`docxtpl` rendering and single-column `.docx` template control. |
| VI. Small, Verifiable Phases | PASS | Single focused change to 2 files, verified by `uv run ruff check .` and `uv run pytest`. |

**Post-Design Re-Check**: All 6 gates remain PASS. No complexity violations.

## Project Structure

### Documentation (this feature)

```text
specs/011-rewrite-readme/
├── spec.md                       # Feature specification (clarified)
├── plan.md                       # This implementation plan
├── research.md                   # Phase 0 design decisions
├── data-model.md                 # Phase 1 document structure schema
├── quickstart.md                 # Phase 1 validation guide
├── contracts/
│   └── readme-contract.md        # Exact README contract & test assertions
└── checklists/
    └── requirements.md           # Spec quality checklist (16/16 passing)
```

### Source Code (repository root)

```text
README.md                         # Rewritten concise user-facing documentation
tests/
└── test_templates.py             # Update test_readme_documents_principles_cli_privacy_and_tests
```

**Structure Decision**: Documentation-only change scoped to the existing `README.md` and its existing contract test in `tests/test_templates.py`. No `src/` files or new modules are created.

## Complexity Tracking

No constitution violations. Table omitted intentionally.
