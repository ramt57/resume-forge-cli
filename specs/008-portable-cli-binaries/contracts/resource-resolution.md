# Interface Contract: Frozen-Aware Resource Resolution & Release Workflow

## 1. Python Module Contract: `src/resume_forge/resources.py`

### `is_frozen() -> bool`
Returns `True` only when running inside a PyInstaller frozen executable (`bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")`).

### `bundle_root() -> Path | None`
Returns `Path(sys._MEIPASS)` when `is_frozen()` is `True`, otherwise `None`.

### `BUNDLED_ASSET_PATHS`
Canonical set/tuple of known bundled relative paths:
- `templates/ats_classic.docx`
- `templates/ats_modern.docx`
- `data/master_profile.example.json`
- `.env.example`

### `resolve_asset(relative_path: str | Path, *, cwd: Path | None = None) -> Path`
Resolves a starter asset using CWD-first precedence:
1. Check `base / relative_path` (where `base = cwd or Path.cwd()`). If it exists as a file, return it.
2. If `is_frozen()` is `True`, check `Path(sys._MEIPASS) / relative_path`. If it exists as a file, return it.
3. In non-frozen mode, check package/source locations:
   - Repo-root relative path (for editable/source checkouts when parent exists).
   - `importlib.resources.files("resume_forge.starter").joinpath(Path(relative_path).name)` for wheel installs containing starter files.
4. If not found anywhere, raise `FileNotFoundError` with a clear message listing searched locations.

### `resolve_template_path(template_path: Path, *, cwd: Path | None = None) -> Path`
Resolves a template path supplied to `render`, `tailor`, or `batch`:
1. If `template_path.is_file()` (absolute or CWD-relative), return `template_path` immediately (CWD-first override).
2. If `template_path` is a known bundled default template (`templates/ats_classic.docx` or `templates/ats_modern.docx`), resolve via `resolve_asset()` so frozen binaries work in empty working directories.
3. Otherwise (unknown custom path like `custom/missing.docx`), return `template_path` unchanged so existing CLI error handling reports the missing file cleanly.

### `read_starter_bytes(local_src: Path, bundled_name: str, *, cwd: Path | None = None) -> tuple[bytes, str]`
Reads starter file bytes for `init`:
1. Returns `(bytes, "local")` if `local_src` exists in CWD (or absolute path).
2. Returns `(bytes, "bundled")` if found in frozen `sys._MEIPASS` (checking `local_src` relative path and `bundled_name`) or `importlib.resources.files("resume_forge.starter")`.
3. Raises `FileNotFoundError` if unavailable in both local and bundled locations.

## 2. GitHub Actions Workflow Contract: `.github/workflows/release.yml`

- **Triggers**:
  - `push.tags: ["v*"]`
  - `workflow_dispatch: {}`
- **Jobs**:
  - `build`: 3-OS matrix (`ubuntu-latest`, `macos-latest`, `windows-latest`)
    - Output names: `resume-forge-linux`, `resume-forge-macos`, `resume-forge-windows.exe`
    - Must run offline smoke tests (`--help`, `init`, `render` in isolated temp dir) before artifact upload.
    - Must NOT reference secrets or API keys in build/smoke-test steps.
  - `release`:
    - `needs: build`
    - `if: startsWith(github.ref, 'refs/tags/v')`
    - `permissions: contents: write`
    - Downloads all 3 verified artifacts and publishes them to the GitHub Release via `softprops/action-gh-release@v2`.
