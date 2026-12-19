# Implementation Plan: Standalone Portable CLI Binaries

**Branch**: `008-portable-cli-binaries` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from [spec.md](./spec.md)

## Summary

Package `resume-forge` as standalone, single-file portable CLI binaries for Linux (`resume-forge-linux`), macOS (`resume-forge-macos`), and Windows (`resume-forge-windows.exe`) using PyInstaller and a gated 3-OS GitHub Actions release workflow. Extract a shared frozen-aware asset resolver (`src/resume_forge/resources.py`) that enforces CWD-first precedence with clean `sys._MEIPASS` / `importlib.resources` fallback for starter assets and default templates, isolate `pyinstaller` in a dedicated `packaging` dependency group, and update `README.md` with three clear installation paths. Zero changes to tailoring, rendering, PDF export, or verification logic.

## Technical Context

**Language/Version**: Python 3.11+ (`src/resume_forge/` layout)

**Primary Dependencies**: Existing runtime stack unchanged (`typer`, `rich`, `pydantic[email]`, `docxtpl`, `python-docx`, `python-dotenv`, `reportlab`, `pypdf`, `openai`, `google-genai`); `pyinstaller>=6.10.0` added exclusively to optional/dev `packaging` dependency group.

**Storage**: Local filesystem only — read-only bundled starter assets in `sys._MEIPASS` (frozen) or package/repo tree (source); user-owned workspace files in CWD (`data/`, `jds/`, `output/`, `templates/`, `.env`).

**Testing**: `pytest` + `pyyaml` (unit tests for frozen-aware asset resolution, mocked `sys.frozen` / `sys._MEIPASS`, release workflow YAML validation) and `ruff check .`.

**Target Platform**: Linux (`ubuntu-latest`, x64), macOS (`macos-latest`, Apple Silicon), Windows (`windows-latest`, x64).

**Project Type**: CLI tool (Python package + PyInstaller standalone single-file binaries).

**Performance Goals**: Offline `init` + `render` completes in under 10 seconds inside an empty directory using the standalone executable.

**Constraints**: Zero live network calls in tests or release smoke tests; zero personal user data or empty workspace folders bundled; no changes to tailoring, rendering, or verification logic; lean runtime dependencies.

**Scale/Scope**: 1 new source module (`resources.py`), minimal wiring in `cli.py`, 2 lightweight packaging files (`packaging/entry.py`, `packaging/resume-forge.spec`), 1 GitHub Actions workflow (`.github/workflows/release.yml`), 1 `pyproject.toml` dependency group addition, `README.md` Installation section update, and 2 focused test files.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Verification |
|---|---|---|
| I. Runtime & Packaging | PASS | Python 3.11+, `src/resume_forge/` layout, Typer/Rich/Pydantic v2 unchanged, `pyinstaller` isolated in `packaging` optional/dev group, tested with `pytest` and `ruff`. |
| II. Privacy & Git Hygiene (NON-NEGOTIABLE) | PASS | PyInstaller `datas` bundles only `templates/ats_classic.docx`, `templates/ats_modern.docx`, `data/master_profile.example.json`, and `.env.example`. Never bundles `data/master_profile.json`, `.env`, `jds/*`, or `output/*`. |
| III. Anti-Hallucination & Factual Integrity (NON-NEGOTIABLE) | PASS | No changes to tailoring or verification logic. |
| IV. Local-First & Pluggable LLMs | PASS | Standalone binaries run `init` and `render` offline with zero LLM setup; smoke tests enforce zero network calls. |
| V. Deterministic ATS-Safe Formatting | PASS | No changes to renderer or `templates/build_templates.py`; workflow regenerates canonical templates before packaging. |
| VI. Small, Verifiable Phases | PASS | Scoped strictly to Phase 8 deliverables; verified via `uv run ruff check .`, `uv run pytest`, and workflow smoke tests. |

Post-design re-check: All 6 Core Principles pass with zero violations.

## Project Structure

### Documentation (this feature)

```text
specs/008-portable-cli-binaries/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── resource-resolution.md
└── checklists/
    └── requirements.md
```

### Source Code (repository root)

```text
src/resume_forge/
├── resources.py         # NEW: shared frozen-aware asset & template resolver
└── cli.py               # UPDATE: use resources.py for init & default template resolution

packaging/
├── entry.py             # NEW: minimal PyInstaller launcher calling resume_forge.cli.app()
└── resume-forge.spec    # NEW: single-file PyInstaller spec bundling 4 read-only starter assets

.github/workflows/
└── release.yml          # NEW: 3-OS build + offline smoke test + tag-gated release job

pyproject.toml           # UPDATE: add pyinstaller>=6.10.0 to `packaging` group
README.md                # UPDATE: reorganize Installation into 3 clear user paths

tests/
├── test_resources.py        # NEW: frozen/normal mode, CWD override, fallback, init tests
└── test_release_workflow.py # NEW: YAML validity, triggers, 3-OS matrix, smoke test, gating
```

**Structure Decision**: Single-project `src` layout preserved. All new packaging artifacts live under `packaging/`, release automation under `.github/workflows/release.yml`, and frozen-aware resolution cleanly isolated in `src/resume_forge/resources.py` so existing `tailor.py`, `renderer.py`, `pdf.py`, `verifier.py`, `cache.py`, and `template_importer.py` stay completely untouched.

## Complexity Tracking

No Constitution violations — no extra complexity exemptions required.
