# Implementation Plan: Domain-Agnostic Skill Formatting & Keyword Matching

**Branch**: `009-domain-agnostic-skills` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Summary

Remove software-specific hardcoded skill-casing lists from `src/resume_forge/renderer.py` and the hardcoded `_CURATED_TECH_KEYWORDS` dictionary from `src/resume_forge/verifier.py` so `resume-forge` works identically for any profession (IT, healthcare, trades, finance, hospitality, etc.). Simplify `format_skill_category()` to universal `snake_case`-to-Title-Case conversion with verbatim passthrough for pre-cased keys, source offline JD keyword matching from `MasterProfile` plus an optional user-supplied `--keywords PATH` file plus filtered acronyms/special tokens, thread `--keywords` through `tailor`, `verify`, and `batch`, and update/add tests including a non-software profession test.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: Typer, Rich, Pydantic v2, docxtpl, Jinja2 (no new dependencies)

**Storage**: Local filesystem only (existing JSON profiles/resumes, optional UTF-8 plain-text `--keywords` file)

**Testing**: `pytest` + `ruff` via `uv run`

**Target Platform**: Cross-platform CLI (macOS, Linux, Windows)

**Project Type**: CLI tool & Python library (`src/` layout)

**Performance Goals**: Instant offline keyword extraction and category formatting (unchanged sub-second local execution)

**Constraints**: Fully offline-capable (no LLM or network calls); zero breaking changes to `MasterProfile` or `TailoredResume` schemas; backward-compatible Python function signatures via default `extra_keywords=None`

**Scale/Scope**: 3 source modules (`renderer.py`, `verifier.py`, `cli.py`) and 3 test modules (`test_renderer.py`, `test_verifier.py`, `test_cli.py`)

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. Runtime & Packaging**: PASS — Python 3.11+, `src/resume_forge/` layout, Typer, Rich, Pydantic v2, `pytest`, `ruff`; no new dependencies.
- **II. Privacy & Git Hygiene (NON-NEGOTIABLE)**: PASS — No personal data paths tracked; `--keywords` accepts any user-chosen path without writing user data into the repo.
- **III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE)**: PASS — Grounding checks are untouched; `--keywords` only affects offline JD keyword coverage extraction, never resume content generation.
- **IV. Local-First & Pluggable LLMs**: PASS — All changes are 100% offline and deterministic; rendering remains decoupled from LLM inference.
- **V. Deterministic ATS-Safe Formatting**: PASS — Removing hidden acronym/brand tables makes `format_skill_category()` strictly simpler and more deterministic.
- **VI. Small, Verifiable Phases**: PASS — Scoped cleanly to 3 source files + 3 test files, verified by `uv run ruff check .` and `uv run pytest`.

Re-check after Phase 1 design: All gates PASS with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/009-domain-agnostic-skills/
├── plan.md              # This file
├── research.md          # Phase 0 design decisions
├── data-model.md        # Phase 1 transient entities & rules
├── quickstart.md        # Phase 1 validation guide
├── contracts/
│   └── cli-and-api.md   # Phase 1 CLI & Python interface contracts
└── checklists/
    └── requirements.md  # Spec quality checklist
```

### Source Code (repository root)

```text
src/resume_forge/
├── renderer.py          # Remove _SKILL_ACRONYMS / _SPECIAL_SKILL_TOKENS; simplify format_skill_category()
├── verifier.py          # Remove _CURATED_TECH_KEYWORDS; add load_keywords_file(); thread extra_keywords
└── cli.py               # Add optional --keywords PATH to tailor, verify, batch

tests/
├── test_renderer.py     # Update category formatting tests; add non-tech & verbatim passthrough tests
├── test_verifier.py     # Remove curated-dict expectations; add load_keywords_file() & non-tech JD tests
└── test_cli.py          # Test --keywords on tailor, verify, batch + missing-file error handling
```

**Structure Decision**: Single-package `src/` layout matching existing repository structure. No new modules or packages needed.

## Complexity Tracking

No constitution violations — section not applicable.
