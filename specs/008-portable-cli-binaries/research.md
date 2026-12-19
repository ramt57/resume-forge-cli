# Phase 0 Research: Standalone Portable CLI Binaries

## 1. Frozen-Aware Bundled Asset Resolution

- **Decision**: Add a small shared helper module `src/resume_forge/resources.py` that resolves bundled read-only starter assets (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `master_profile.example.json`, `.env.example`) with strict **CWD-first precedence**, falling back to `sys._MEIPASS` when running inside a PyInstaller frozen executable (`getattr(sys, "frozen", False)` and `hasattr(sys, "_MEIPASS")`), and finally to `importlib.resources` / source-tree paths during normal editable or installed runs.
- **Rationale**:
  - Centralizing resolution avoids scattering `sys._MEIPASS` checks across `cli.py` and ensures `init`, `render`, `tailor`, and `batch` all share one tested path-resolution rule.
  - CWD-first precedence preserves existing user workflows where customized `templates/` or `data/` files override defaults.
  - Returning unknown custom paths unchanged (e.g., `--template custom/missing.docx`) ensures explicit errors fire instead of silently substituting a bundled template.
- **Alternatives considered**:
  - *Keep resolution inline in `cli.py`*: Rejected because both `init` and default template loading (`render`, `tailor`, `batch`) need identical frozen-aware fallback logic, and extracting `resources.py` makes unit testing straightforward.
  - *Bundle empty `data/`, `jds/`, `output/`, `templates/` folders*: Rejected because executables extract read-only temporary directories (`_MEIPASS`); user workspace folders belong exclusively in CWD and are created on demand by `init`.

## 2. PyInstaller Packaging Configuration

- **Decision**: Add `packaging/resume-forge.spec` (plus a minimal `packaging/entry.py` calling `resume_forge.cli:app`) configured as a single-file console executable (`onefile` style via `EXE(..., a.binaries, a.zipfiles, a.datas, ...)`), bundling only the four read-only starter assets via `datas`:
  - `templates/ats_classic.docx` → `templates`
  - `templates/ats_modern.docx` → `templates`
  - `data/master_profile.example.json` → `data`
  - `.env.example` → `.`
- **Rationale**:
  - A spec file is version-controlled, deterministic, readable, and works identically across Linux, macOS, and Windows without fragile long CLI flag strings.
  - A tiny `packaging/entry.py` avoids PyInstaller's quirk with resolving module-attribute targets (`package.module:callable`) directly.
  - Bundling `data/master_profile.example.json` and `.env.example` at their relative paths mirrors the repository layout inside `_MEIPASS`, keeping `resolve_asset()` completely uniform across source and frozen modes.
- **Alternatives considered**:
  - *Onedir bundle*: Rejected because the spec calls for standalone portable single-file executables (`resume-forge-linux`, `resume-forge-macos`, `resume-forge-windows.exe`).
  - *Nuitka / PyOxidizer*: Rejected as heavier build toolchains outside the requested PyInstaller scope.

## 3. Dependency Isolation in `pyproject.toml`

- **Decision**: Add `pyinstaller>=6.10.0` to a dedicated `packaging` dependency group in `[project.optional-dependencies]` and `[dependency-groups]` in `pyproject.toml`. Leave `[project].dependencies` completely untouched.
- **Rationale**:
  - Normal runtime installs (`pip install` / `uv tool install`) stay lean without PyInstaller and its binary-building sub-dependencies.
  - Mirrors the existing `pyproject.toml` convention where `dev` is declared in both `[project.optional-dependencies]` and `[dependency-groups]`.
  - Release CI installs explicitly via `uv sync --dev --group packaging`.
- **Alternatives considered**:
  - *Add `pyinstaller` to runtime `dependencies`*: Rejected — violates lean runtime installs.

## 4. GitHub Actions Multi-Platform Release Workflow

- **Decision**: Create `.github/workflows/release.yml` with two jobs:
  1. `build` (matrix: `ubuntu-latest` → `resume-forge-linux`, `macos-latest` → `resume-forge-macos`, `windows-latest` → `resume-forge-windows.exe`): checkout, `astral-sh/setup-uv@v5`, `uv sync --dev --group packaging`, `uv run python templates/build_templates.py`, `uv run pyinstaller packaging/resume-forge.spec --clean --noconfirm`, rename built binary, run offline smoke tests (`--help`, `init`, `render` in a temp directory with zero network calls), upload artifact (`actions/upload-artifact@v4`).
  2. `release` (`needs: build`, `if: startsWith(github.ref, 'refs/tags/v')`, `runs-on: ubuntu-latest`, `permissions: contents: write`): download all three artifacts (`actions/download-artifact@v4`, `merge-multiple: true`), publish GitHub Release via `softprops/action-gh-release@v2`.
- **Rationale**:
  - Matches the clarification decision (fan-in gated `release` job) so a partial or broken release is never published if any OS fails smoke tests.
  - Follows least-privilege permissions (`contents: write` only on the `release` job).
  - Reuses the exact `astral-sh/setup-uv@v5` and `templates/build_templates.py` patterns from `.github/workflows/ci.yml`.
- **Alternatives considered**:
  - *Per-matrix-job release upload*: Rejected during clarification (risks partial releases if one platform fails).
  - *Shelling out to `gh release upload`*: `softprops/action-gh-release@v2` handles both creating the release for a new tag and uploading assets idempotently in one declarative step.

## 5. `README.md` Installation Structure

- **Decision**: Reorganize the top installation/quickstart area of `README.md` into a dedicated **Installation** section presenting three paths in order:
  1. **Portable Binary (Recommended for most users — no Python or `uv` needed)**
  2. **One-line install for developers (no repo clone)** using `uv tool install git+https://github.com/ramt57/resume-forge-cli.git` and `uvx --from git+https://github.com/ramt57/resume-forge-cli.git resume-forge`
  3. **From source (contributors)** using `git clone` and `uv sync --dev`
- **Rationale**:
  - Matches the clarification decision to use the real repository URL (`https://github.com/ramt57/resume-forge-cli.git`) for immediate copy-paste usability.
  - Preserves existing Quickstart / LLM Configuration / Templates / CLI Command Reference sections intact below.
- **Alternatives considered**:
  - *Keep `<owner>/<repo>` placeholder*: Rejected during clarification.
