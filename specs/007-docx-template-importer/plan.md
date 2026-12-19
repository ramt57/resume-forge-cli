# Implementation Plan: Sample DOCX Template Importer

**Branch**: `007-docx-template-importer` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Note**: Filled by `/speckit-plan`. See [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-and-importer-contract.md](./contracts/cli-and-importer-contract.md), and [quickstart.md](./quickstart.md) for detailed design decisions and contracts.

## Summary

Add Phase 7 (`import-template`) to convert a user-supplied sample resume `.docx` into a reusable, ATS-validated `docxtpl` template with Jinja2 placeholders matching `TailoredResume`. The implementation clones the sample `.docx` read-only in memory, extracts paragraph/run styling and container-aware structure across body paragraphs, tables, and text boxes, maps sections deterministically offline (or via optional `--provider local|gemini` with full unredacted text and heuristic fallback on any error/invalid mapping), enforces single-prototype repeating loops and detected-only header placeholders, strips unmapped sample text (including inside tables/text boxes when `--force` is used), runs an in-memory self-check against `data/master_profile.example.json` plus a minimal-optional variant checking zero unrendered Jinja2 markers, blocks on ATS warnings or existing files unless `--force` is passed, commits output atomically, updates `README.md`, and adds 100% offline `pytest` coverage. No PDF auto-conversion, no external OS binaries, and no changes to existing bundled templates or existing CLI commands.

## Technical Context

**Language/Version**: Python 3.11+ (`requires-python = ">=3.11"`, Ruff target `py311`)

**Primary Dependencies**: Existing installed dependencies only (zero new packages): `python-docx>=1.1.2`, `docxtpl>=0.18.0` (with `jinja2`), `pydantic[email]>=2.7.0`, `typer>=0.12.0`, `rich>=13.7.0`, plus stdlib (`zipfile`, `xml.etree.ElementTree`, `io.BytesIO`, `tempfile`, `os`, `re`, `importlib.resources`). Reuses `resume_forge.renderer`, `resume_forge.schema`, `resume_forge.llm`, and `resume_forge.starter`.

**Storage**: Local filesystem only — reads sample `.docx` read-only and resolves `data/master_profile.example.json` (local CWD first, bundled `resume_forge.starter` fallback); writes validated `.docx` template atomically via sibling temp file + `os.fsync` + `os.replace`.

**Testing**: `pytest>=8.0.0` (100% offline using synthetic `python-docx` fixtures and mocked `LLMProvider`) and `ruff>=0.6.0`.

**Target Platform**: Cross-platform desktop CLI (macOS, Linux, Windows).

**Project Type**: CLI tool (`src/resume_forge/` package layout via `pyproject.toml`).

**Performance Goals**: Sub-second offline import for standard 1–3 page sample `.docx` files; LLM-assisted mode latency bounded only by the selected provider.

**Constraints**: Offline-first default (zero LLM/network calls), zero external OS binaries, zero PDF auto-conversion, zero modifications to existing bundled templates (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `templates/build_templates.py`), zero regressions to `init`, `validate`, `render`, `tailor`, `verify`, `batch`.

**Scale/Scope**: Single-user local CLI processing individual sample resume `.docx` files (1 new module, 1 new CLI command, concise `README.md` addition, offline unit + CLI tests).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Evidence / Notes |
|-----------|--------|------------------|
| **I. Runtime & Packaging** | PASS | Python 3.11+, `src/resume_forge/template_importer.py`, Typer command in `src/resume_forge/cli.py`, Rich summary output, Pydantic v2 strict schema (`LLMSectionMappingResponse`), `pytest` + `ruff`. |
| **II. Privacy & Git Hygiene (NON-NEGOTIABLE)** | PASS (see note) | No personal files committed; unmapped extra sections and unmapped table/text-box content are stripped from generated templates; raw sample text is never logged or displayed in CLI summaries; README/CLI note warns about tracked `templates/*.docx`. **Explicit user-clarified trade-off (Q1 Option C)**: when a user *explicitly* passes `--provider local` or `--provider gemini`, full unredacted sample paragraph text may be sent to that selected provider for classification accuracy; default offline mode sends nothing anywhere. |
| **III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE)** | PASS | Optional LLM mapping only classifies existing block indices (`0..N-1`) into canonical `TailoredResume` section enums (`extra="forbid"`, bounds + conflict validation). Never fabricates resume facts or alters user profile content. |
| **IV. Local-First & Pluggable LLMs** | PASS | Default offline heuristic mode makes zero LLM calls. Optional `--provider local\|gemini` reuses `resume_forge.llm.create_provider` and falls back cleanly with a warning to offline heuristic mapping if unavailable or invalid. |
| **V. Deterministic ATS-Safe Formatting** | PASS | Deterministic offline heuristics, explicit ATS-safety detection (tables, multi-column tables, text boxes, sidebars, multi-column layouts), blocking write without `--force` (and warning clearly with `--force`), atomic write only after in-memory self-check passes, zero external binaries, zero PDF auto-conversion, existing templates untouched. |
| **VI. Small, Verifiable Phases** | PASS | Strictly scoped Phase 7 additions verified with `uv run ruff check .` and `uv run pytest` offline. |

*Post-Phase 1 re-check*: All 6 principles remain PASS with zero unjustified violations. Container-scoped `docxtpl` tag invariants, OOXML non-empty `<w:tc>` cell invariants, minimal-optional self-check rendering, and atomic writes strengthen Principles III and V.

## Project Structure

### Documentation (this feature)

```text
specs/007-docx-template-importer/
├── spec.md                               # Feature specification (clarified)
├── checklists/
│   └── requirements.md                   # Spec quality checklist (16/16 passing)
├── plan.md                               # This implementation plan
├── research.md                           # Phase 0 architectural decisions
├── data-model.md                         # Phase 1 entities, invariants, state flow
├── quickstart.md                         # Phase 1 runnable validation guide
└── contracts/
    └── cli-and-importer-contract.md      # Phase 1 CLI & Python API contracts
```

### Source Code (repository root)

```text
src/resume_forge/
├── template_importer.py   # NEW: inspection, ATS checks, heuristic + LLM mapping, DOCX mutation, self-check, atomic write
└── cli.py                 # EDIT: add `import-template` Typer command + concise Rich summary renderer

README.md                  # EDIT: add `import-template` CLI reference entry & "Create Your Own Template" section

tests/
├── test_template_importer.py  # NEW: unit tests for inspection, mapping, formatting preservation, ATS warnings, self-check, LLM mock/fallback, atomic writes
└── test_cli.py                # EDIT: CLI integration tests for `import-template` (flags, exit codes, overwrite, ATS warnings, mocked `--provider`, invalid inputs)
```

**Structure Decision**: Single-project `src/resume_forge/` layout matching Phases 1–6. Keeping all importer logic in `src/resume_forge/template_importer.py` isolates XML/OOXML manipulation, heuristics, LLM mapping, and self-checking cleanly from `cli.py`, which only handles Typer option binding, Rich rendering, and exit codes. Zero changes to `pyproject.toml`, `renderer.py`, `verifier.py`, `tailor.py`, `cache.py`, `pdf.py`, `llm/`, or `templates/`.

## Complexity Tracking

No Constitution violations requiring justification.
