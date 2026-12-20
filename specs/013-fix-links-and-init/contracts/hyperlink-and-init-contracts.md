# Interface Contracts: Hyperlink Post-Processor & `init` CLI

**Feature**: `013-fix-links-and-init`
**Date**: 2026-12-20

## 1. Renderer Post-Process Helper Contract (`src/resume_forge/renderer.py`)

### Function: `add_hyperlinks_to_docx_bytes(doc_bytes: bytes) -> bytes`

- **Purpose**: Convert plain-text `http://` and `https://` URLs in rendered `.docx` bytes into clickable OOXML `<w:hyperlink>` elements with external OPC relationships.
- **Inputs**: `doc_bytes` — valid `.docx` ZIP archive bytes.
- **Outputs**: Modified `.docx` ZIP archive bytes (or unchanged semantics when no eligible URLs exist).
- **Guarantees**:
  - Scans body paragraphs, table cells (including nested tables), and all existing header/footer parts.
  - Creates external hyperlink relationships (`RELATIONSHIP_TYPE.HYPERLINK`, `is_external=True`) in the owning part's `.rels`.
  - Does NOT wrap email addresses or non-HTTP(S) schemes (`mailto:`, `ftp:`, `javascript:`, bare domains).
  - Does NOT double-wrap or modify existing `<w:hyperlink>` elements.
  - Preserves exact original `<w:rPr>` formatting on every run (no added blue color or underline).
  - Excludes trailing sentence punctuation (`.`, `,`, `;`, `:`, `!`, `?`, unmatched `)`/`]`) from the link target while keeping balanced parentheses inside URLs.
  - Handles URLs split across consecutive plain-text `<w:r>` runs without losing per-run formatting.
  - Deterministic given identical input bytes.
- **Integration**: Called automatically inside `render_resume(resume, template_path, output_path)` after `find_unrendered_markers(rendered_bytes)` succeeds and before writing `output_path`.

## 2. Resource Loader Contract (`src/resume_forge/resources.py`)

### Function: `read_starter_bytes(local_src: Path, bundled_name: str, *, cwd: Path | None = None, prefer_local: bool = True) -> tuple[bytes, str]`

- **Parameters**:
  - `local_src`: Relative path to the asset within the workspace/bundle/repo (e.g., `Path("templates/ats_classic.docx")` or `Path(".env.example")`).
  - `bundled_name`: Flat filename inside `resume_forge.starter` (or fallback flat path in `_MEIPASS`).
  - `cwd`: Optional working directory override (defaults to `Path.cwd()`).
  - `prefer_local`: When `True` (default, preserving backward compatibility), checks `cwd / local_src` first and returns origin `"local"` if found. When `False`, skips `cwd / local_src` and reads exclusively from bundled sources (PyInstaller `_MEIPASS`, `importlib.resources` in `resume_forge.starter`, or `_REPO_ROOT` in non-frozen source checkouts), returning origin `"bundled"`.
- **Returns**: `(content_bytes, origin)` where `origin` is `"local"` or `"bundled"`.
- **Errors**: Raises `FileNotFoundError` if neither local (when allowed) nor bundled asset exists.

## 3. CLI Contract: `resume-forge init [--force]`

- **Synopsis**: `resume-forge init [--force]`
- **Exit codes**:
  - `0` — Workspace directories ensured and all starter targets created, skipped, or overwritten successfully.
  - `1` — Missing starter asset, directory-path collision, or I/O error (prints clear error message, no unhandled traceback).
- **Directories ensured**: `data/`, `jds/`, `output/`, `templates/`.
- **Files provisioned**:
  - `data/master_profile.json`
  - `.env`
  - `.env.example`
  - `templates/ats_classic.docx`
  - `templates/ats_modern.docx`
- **Overwrite behavior**:
  - Without `--force`: Existing files are skipped untouched and listed as `Skipped existing <path> (use --force to overwrite)`.
  - With `--force`: Existing files are overwritten (with self-named targets `.env.example`, `templates/ats_classic.docx`, and `templates/ats_modern.docx` restored from bundled defaults) and listed as `Overwrote <path>`.
- **Output format**: Rich status lines per directory/file (indicating `(from bundled starter)` when origin is `"bundled"`) followed by the existing `Next Steps` panel.

## 4. Packaging & Release Workflow Contract

- **`packaging/resume-forge.spec`**: `datas` MUST include:
  - `templates/ats_classic.docx` → `templates`
  - `templates/ats_modern.docx` → `templates`
  - `data/master_profile.example.json` → `data`
  - `.env.example` → `.`
- **`.github/workflows/release.yml`**: Both Unix and Windows offline smoke-test steps MUST verify after `$BIN init` that:
  - `templates/ats_classic.docx` exists and is non-empty
  - `templates/ats_modern.docx` exists and is non-empty
  - `.env.example` exists and is non-empty
  before running `$BIN render`.
