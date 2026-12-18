# Implementation Plan: ATS-Safe DOCX Template Generation and Deterministic Rendering

**Branch**: `002-docx-template-render` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `specs/002-docx-template-render/spec.md`

## Summary

Phase 2 adds programmatic, ATS-safe single-column `.docx` template generation (`templates/build_templates.py` producing `templates/ats_classic.docx`) using `python-docx`, a deterministic rendering module (`src/resume_forge/renderer.py`) powered by `docxtpl`, and the `resume-forge render` CLI command in `src/resume_forge/cli.py`. Direct rendering supports both `TailoredResume` JSON and `MasterProfile` JSON (deterministically picking the first summary angle, all skill categories formatted as human-readable Title Case labels, all experience entries/bullets, and `include_by_default` projects and education) with zero LLM calls and zero PDF export. Every rendered `.docx` is validated in memory before disk write to ensure zero unrendered `{{` or `{%` markers remain.

## Technical Context

**Language/Version**: Python 3.11+ (`src/resume_forge/` package layout)
**Primary Dependencies**: `python-docx>=1.1.2`, `docxtpl>=0.18.0`, `pydantic[email]>=2.7.0`, `typer>=0.12.0`, `rich>=13.7.0`
**Storage**: Local filesystem JSON inputs (`data/*.json`), generated `.docx` template (`templates/ats_classic.docx`), and output `.docx` files (`output/*.docx`)
**Testing**: `pytest>=8.0.0`, `ruff>=0.6.0`
**Target Platform**: Cross-platform local CLI (Windows / macOS / Linux)
**Project Type**: CLI application & Python library (`src` layout)
**Performance Goals**: Template generation and single-resume rendering each complete in under 2 seconds (well within the 5-second SC-001 target)
**Constraints**: Strictly offline (no LLM or network calls), no PDF export in Phase 2, single-column ATS-safe `.docx` only (zero multi-column tables, text boxes, or sidebars), pre-write verification preventing `--output` writes when unrendered Jinja2 tags exist
**Scale/Scope**: Single-candidate resume documents (typically 1–3 pages, dozens of paragraphs/bullets)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate Requirement | Status | Design Compliance |
|---|---|---|---|
| **I. Runtime & Packaging** | Python 3.11+, `src/resume_forge/` layout, `pyproject.toml`, Typer CLI, Rich output, Pydantic v2 schemas, `pytest` & `ruff` | PASS | Adds `python-docx` and `docxtpl` to `pyproject.toml`; extends `cli.py` (Typer + Rich) and reuses `schema.py` / `validator.py` helpers. |
| **II. Privacy & Git Hygiene** | Never commit `data/master_profile.json`, `jds/*`, `output/*`, `.env`; track only `.gitkeep` and `*.example.*` | PASS | Existing `.gitignore` protects `output/*`, `data/master_profile.json`; `templates/ats_classic.docx` contains only generic template placeholders, zero PII. |
| **III. Anti-Hallucination & Factual Integrity** | Never invent experience, titles, dates, companies, degrees, links, or metrics; only select/reorder/format provided facts | PASS | `master_profile_to_tailored()` deterministically selects/formats only fields explicitly present in `MasterProfile`; skill items and underlying JSON keys remain unchanged. |
| **IV. Local-First & Pluggable LLMs** | Rendering decoupled from LLM inference; works offline with zero LLM configured | PASS | Phase 2 performs zero LLM calls and renders purely offline from JSON + `.docx` template. |
| **V. Deterministic ATS-Safe Formatting** | Programmatic single-column `.docx` templates without multi-column tables or text boxes; deterministic formatting | PASS | `templates/build_templates.py` builds `templates/ats_classic.docx` with 0.5 in margins, Calibri 10–10.5 pt, bottom-bordered headings, zero tables/text boxes. |
| **VI. Small, Verifiable Phases** | Incremental phase scoped cleanly; `ruff` and `pytest` pass cleanly | PASS | Strictly scoped to `.docx` template + renderer + `render` CLI + unit tests; no LLM or PDF scope creep. |

**Post-Design Re-Check**: All Phase 1 artifacts (`data-model.md`, `contracts/cli-and-template-contract.md`, `quickstart.md`) preserve 100% compliance with Principles I–VI. No violations or complexity waivers needed.

## Project Structure

### Documentation (this feature)

```text
specs/002-docx-template-render/
├── plan.md                                  # This file
├── research.md                              # Phase 0 design decisions
├── data-model.md                            # Phase 1 contracts & conversion mapping
├── quickstart.md                            # Phase 1 validation guide
├── contracts/
│   └── cli-and-template-contract.md         # CLI, module, and template placeholder contract
├── checklists/
│   └── requirements.md                      # Spec quality checklist (16/16 passing)
└── spec.md                                  # Clarified feature specification
```

### Source Code (repository root)

```text
pyproject.toml                               # Add python-docx and docxtpl dependencies
templates/
├── build_templates.py                       # Programmatic ATS-safe template builder
└── ats_classic.docx                         # Generated single-column docxtpl template
src/resume_forge/
├── __init__.py
├── schema.py                                # Existing Phase 1 MasterProfile & TailoredResume models
├── validator.py                             # Existing Phase 1 JSON & Pydantic error formatting helpers
├── renderer.py                              # NEW: MasterProfile->TailoredResume conversion, docxtpl render, tag check
└── cli.py                                   # UPDATED: Add `resume-forge render` command
tests/
├── test_schema.py                           # Existing Phase 1 tests
├── test_validator.py                        # Existing Phase 1 tests
├── test_cli.py                              # UPDATED: Add CLI tests for `resume-forge render`
├── test_templates.py                        # NEW: Tests for build_templates.py & ats_classic.docx layout invariants
└── test_renderer.py                         # NEW: Tests for rendering, conversion, unrendered tags, error cases
```

**Structure Decision**: Extends the existing single-package `src/resume_forge/` layout established in Phase 1, keeping template generation in `templates/build_templates.py` (generating `templates/ats_classic.docx`) as requested, core rendering logic in `src/resume_forge/renderer.py`, CLI wiring in `src/resume_forge/cli.py`, and dedicated `pytest` suites under `tests/`.

## Complexity Tracking

No Constitution Check violations; no complexity justifications required.
