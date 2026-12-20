# Phase 1 Data Model: Clickable Resume Links and Complete Standalone Workspace Initialization

**Feature**: `013-fix-links-and-init`
**Date**: 2026-12-20

This feature does not modify `MasterProfile` or `TailoredResume` JSON schemas. It introduces lightweight internal structures and extends the existing `init` starter-asset configuration.

## Entities & Structures

### 1. Rendered DOCX Hyperlink Pass (Internal)

- **Input**: Valid rendered `.docx` bytes (`bytes`) produced by `docxtpl` after passing unrendered-marker verification.
- **Scanned Scopes**:
  - Main document body paragraphs and table cells (recursively including nested tables) via `doc.part`.
  - All existing header and footer parts (`HeaderPart`, `FooterPart`) attached to the document, deduplicated by `part.partname`.
  - All `<w:p>` elements deduplicated by XML node identity (`id(p_elm)`) to guard against merged table cells.
- **Skipped Elements**:
  - Existing `<w:hyperlink>` child elements inside `<w:p>` (never double-wrapped or modified).
  - Non-text inline run elements (e.g., `<w:tab/>`, `<w:br/>`, `<w:drawing>`, `<w:fldChar>`) act as run-group boundaries and are preserved verbatim.
- **Matched URL Token**:
  - **Allowed schemes**: `http://` and `https://` only.
  - **Excluded content**: Email addresses (`user@domain`), `mailto:`, `ftp:`, `javascript:`, bare domains.
  - **Trailing punctuation rule**: Trailing `.`, `,`, `;`, `:`, `!`, `?` and unmatched closing `)` / `]` are excluded from the hyperlink target and remain plain text immediately following the hyperlink. Balanced parentheses inside a URL are retained.
- **Hyperlink Output**:
  - External OPC relationship registered on the owning part (`part.relate_to(url, RT.HYPERLINK, is_external=True)`).
  - `<w:hyperlink r:id="{rId}">` wrapping one or more `<w:r>` runs carrying the matched URL text.
  - Each run retains a deep copy of its original `<w:rPr>` unchanged (font family, size, color, bold, italic, underline untouched).
  - `xml:space="preserve"` set on `<w:t>` elements with leading/trailing whitespace.
- **Output**: Updated `.docx` bytes (`bytes`), written deterministically to `output_path`.

### 2. Starter Asset Mapping (`_STARTER_TARGETS` in `src/resume_forge/cli.py`)

Each entry describes a file provisioned by `initialize_workspace(force: bool = False)`:

| Destination (`dest`) | Local Source (`local_src`) | Bundled Name (`bundled_name`) | Lookup Strategy |
|----------------------|----------------------------|-------------------------------|-----------------|
| `data/master_profile.json` | `data/master_profile.example.json` | `master_profile.example.json` | Local-first (`prefer_local=True`), fallback to bundled |
| `.env` | `.env.example` | `.env.example` | Local-first (`prefer_local=True`), fallback to bundled |
| `.env.example` | `.env.example` | `.env.example` | Bundled-only (`prefer_local=False`) when created or overwritten via `--force` |
| `templates/ats_classic.docx` | `templates/ats_classic.docx` | `ats_classic.docx` | Bundled-only (`prefer_local=False`) when created or overwritten via `--force` |
| `templates/ats_modern.docx` | `templates/ats_modern.docx` | `ats_modern.docx` | Bundled-only (`prefer_local=False`) when created or overwritten via `--force` |

**State Transitions per Target**:

1. `dest` does not exist → Read bytes (per lookup strategy), write `dest`, record in `created_files` and `sources_used[dest]`.
2. `dest` exists and `force=False` → Do not read or modify `dest`, record in `skipped_files`.
3. `dest` exists and `force=True` → Read bytes (per lookup strategy; for self-named targets always bundled), overwrite `dest`, record in `overwritten_files` and `sources_used[dest]`.
4. Directory path collision or I/O / missing-asset error → Raise `InitError` / `OSError`; CLI exits with code `1` and a clean message.

### 3. Bundled Package Assets (`src/resume_forge/starter/` & `packaging/resume-forge.spec`)

| Asset | Repo Source | Wheel Location (`resume_forge.starter`) | PyInstaller Bundle Path (`_MEIPASS`) |
|-------|-------------|-----------------------------------------|--------------------------------------|
| `master_profile.example.json` | `data/master_profile.example.json` | `src/resume_forge/starter/master_profile.example.json` | `data/master_profile.example.json` |
| `.env.example` | `.env.example` | `src/resume_forge/starter/.env.example` | `.env.example` |
| `ats_classic.docx` | `templates/ats_classic.docx` | `src/resume_forge/starter/ats_classic.docx` | `templates/ats_classic.docx` |
| `ats_modern.docx` | `templates/ats_modern.docx` | `src/resume_forge/starter/ats_modern.docx` | `templates/ats_modern.docx` |

**Invariant**: Only read-only, secret-free starter assets are bundled. Personal files (`.env`, `data/master_profile.json`, `jds/*`, `output/*`) are never bundled or tracked in Git.
