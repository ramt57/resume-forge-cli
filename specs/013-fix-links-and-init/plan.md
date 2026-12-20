# Implementation Plan: Clickable Resume Links and Complete Standalone Workspace Initialization

**Branch**: `013-fix-links-and-init` | **Date**: 2026-12-20 | **Spec**: [spec.md](./spec.md)

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

## Summary

Fix three release bugs affecting rendered `.docx` hyperlinks and standalone/portable `init`:

1. Add a deterministic post-render OOXML hyperlink pass in `src/resume_forge/renderer.py` that scans body paragraphs, table cells (including nested tables), and all existing header/footer parts for plain-text `http://` and `https://` URLs, wrapping them in `<w:hyperlink r:id="...">` elements with external OPC relationships while preserving exact original `<w:rPr>` formatting, excluding emails/`mailto:` and non-web schemes, trimming trailing sentence punctuation (preserving balanced parentheses), handling split runs, and avoiding double-wrapping existing hyperlinks.
2. Bundle the two canonical templates (`ats_classic.docx`, `ats_modern.docx`) into `src/resume_forge/starter/` (alongside existing `.env.example` and `master_profile.example.json`) so they ship inside both `uv`/`pip` wheel installs and PyInstaller portable binaries.
3. Extend `initialize_workspace()` / `init` in `src/resume_forge/cli.py` and `read_starter_bytes()` in `src/resume_forge/resources.py` to copy `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `.env.example` into the workspace when missing, skip them without `--force`, and restore them from **bundled** defaults under `--force` (preventing CWD self-overwrite via `prefer_local=False`).
4. Verify portable build bundling (`packaging/resume-forge.spec`), strengthen release workflow smoke assertions (`.github/workflows/release.yml`), add offline tests covering all behaviors, and confirm `uv run ruff check .` and `uv run pytest` pass cleanly.

## Technical Context

**Language/Version**: Python 3.11+ (`target-version = "py311"`, CI uses Python 3.12)

**Primary Dependencies**: `python-docx>=1.1.2` (OOXML manipulation & OPC external hyperlink relationships), `docxtpl>=0.18.0`, `typer>=0.12.0`, `rich>=13.7.0`, `pydantic[email]>=2.7.0`; `pyinstaller>=6.10.0` (packaging group) — **no new dependencies required**

**Storage**: Local filesystem (`.docx` templates/output, `.env`, `.env.example`, JSON profile)

**Testing**: `pytest>=8.0.0` (100% offline unit & contract tests), `ruff>=0.6.0` (linting)

**Target Platform**: Cross-platform CLI (Linux, macOS, Windows) installed via `uv`/`pip` or standalone PyInstaller onefile executable

**Project Type**: CLI tool & Python package (`src/` layout)

**Performance Goals**: Post-render hyperlink pass adds negligible overhead (milliseconds per single resume document); `init` copies 5 small local files instantaneously

**Constraints**: 100% offline operation; deterministic output; zero personal data bundled or committed; zero added link styling (exact `<w:rPr>` preservation); zero regressions to existing `init` local-first precedence for `.env` and `data/master_profile.json`

**Scale/Scope**: Single-resume `.docx` rendering; 4 bundled starter assets (`ats_classic.docx`, `ats_modern.docx`, `master_profile.example.json`, `.env.example`); 5 files provisioned by `init`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

### Pre-Design Gate

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Runtime & Packaging | PASS | Uses Python 3.11+, `src/resume_forge/` layout, Typer, Rich, `pytest`, `ruff`. No new dependencies. |
| II. Privacy & Git Hygiene | PASS | Only read-only, secret-free starter assets (`ats_classic.docx`, `ats_modern.docx`, `master_profile.example.json`, `.env.example`) are bundled; `.env` and `data/master_profile.json` remain strictly ignored and unbundled. |
| III. Anti-Hallucination & Factual Integrity | PASS | Post-render pass only wraps already-rendered `http://`/`https://` URLs verbatim; never alters facts, adds links, or synthesizes emails. |
| IV. Local-First & Pluggable LLMs | PASS | Both rendering hyperlinks and `init` operate completely offline without any LLM configured. |
| V. Deterministic ATS-Safe Formatting | PASS | Preserves single-column layout and exact `<w:rPr>` styling unchanged; deterministic XML traversal and relationship creation. |
| VI. Small, Verifiable Phases | PASS | Split cleanly into hyperlink helper + tests, starter bundling + `init` update + tests, portable spec/workflow checks, and final lint/test verification. |

### Post-Design Re-Check

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Runtime & Packaging | PASS | `hatchling` bundles `src/resume_forge/starter/*` automatically inside `packages = ["src/resume_forge"]`; `python-docx` handles OPC relationships natively. |
| II. Privacy & Git Hygiene | PASS | Parity test verifies bundled starter files match only non-PII repo examples and templates; `.gitignore` rules untouched. |
| III. Anti-Hallucination & Factual Integrity | PASS | Exact URL text preserved as both display text and relationship target; trailing punctuation stripped outside the link. |
| IV. Local-First & Pluggable LLMs | PASS | `prefer_local=False` ensures `init --force` restores bundled defaults offline even in isolated/frozen directories. |
| V. Deterministic ATS-Safe Formatting | PASS | `HeaderPart`/`FooterPart` enumerated via `doc.part.related_parts` without creating phantom parts; merged cells deduplicated by `id(p_elm)`. |
| VI. Small, Verifiable Phases | PASS | Zero Constitution violations; all changes scoped tightly to the three release bugs. |

## Project Structure

### Documentation (this feature)

```text
specs/013-fix-links-and-init/
├── plan.md                                  # This file
├── research.md                              # Phase 0 research decisions
├── data-model.md                            # Phase 1 data/entity model & state transitions
├── quickstart.md                            # Phase 1 offline validation guide
├── contracts/
│   └── hyperlink-and-init-contracts.md      # Renderer, resource loader, CLI, & packaging contracts
└── checklists/
    └── requirements.md                      # Spec quality checklist (16/16 passing)
```

### Source Code (repository root)

```text
src/resume_forge/
├── renderer.py                              # Add post-render add_hyperlinks_to_docx_bytes() & invoke in render_resume()
├── resources.py                             # Add prefer_local: bool = True param to read_starter_bytes()
├── cli.py                                   # Extend _STARTER_TARGETS with .env.example & both templates; use prefer_local=False for self-named targets; update --force help text
└── starter/
    ├── __init__.py                          # Existing package marker
    ├── .env.example                         # Existing bundled copy (matches repo .env.example)
    ├── master_profile.example.json          # Existing bundled copy (matches data/master_profile.example.json)
    ├── ats_classic.docx                     # NEW: bundled copy of templates/ats_classic.docx
    └── ats_modern.docx                      # NEW: bundled copy of templates/ats_modern.docx

packaging/
└── resume-forge.spec                        # Verified: already bundles both templates, master_profile.example.json, and .env.example

.github/workflows/
└── release.yml                              # Strengthen Unix & Windows smoke tests to assert templates/*.docx & .env.example exist after `init`

tests/
├── test_renderer.py                         # Add hyperlink conversion unit tests (body, table, nested table, header/footer, split runs, styling, trailing punct, existing links, emails, non-HTTP schemes)
├── test_resources.py                        # Add tests for prefer_local=False, frozen init creating templates + .env.example, and packaging/resume-forge.spec asset assertions
├── test_cli.py                              # Extend starter parity test (4 assets), update init tests for templates + .env.example creation/skip/force-restore (incl. wheel/importlib.resources simulation)
└── test_release_workflow.py                 # Assert release smoke tests verify ats_classic.docx, ats_modern.docx, and .env.example after `init`
```

**Structure Decision**: Single-project Python package using the existing `src/resume_forge/` and `tests/` layout. No new modules or external dependencies are introduced; every change lands directly in the module owning that responsibility.

## Complexity Tracking

No Constitution Check violations. No unjustified complexity introduced.
