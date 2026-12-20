# Phase 0 Research: Clickable Resume Links and Complete Standalone Workspace Initialization

**Feature**: `013-fix-links-and-init`
**Date**: 2026-12-20

## Research Decisions

### 1. Post-Render OOXML Hyperlink Conversion Approach

- **Decision**: Implement a lightweight post-render helper (`add_hyperlinks_to_docx_bytes(doc_bytes: bytes) -> bytes`) inside `src/resume_forge/renderer.py` using the already-installed `python-docx` (`Document`, `RELATIONSHIP_TYPE.HYPERLINK`, `part.relate_to`, `docx.oxml.OxmlElement`, `docx.oxml.ns.qn`) and `copy.deepcopy`. Run it inside `render_resume()` after `doc.render(...)` and unrendered-marker validation, right before writing `output_path`.
- **Rationale**:
  - Uses existing core dependency `python-docx>=1.1.2` with zero new packages.
  - `part.relate_to(url, RT.HYPERLINK, is_external=True)` works identically on the main document part and on every header/footer part, automatically registering external relationships in the owning `.rels` XML (`word/_rels/document.xml.rels`, `word/_rels/header*.xml.rels`, `word/_rels/footer*.xml.rels`).
  - Operating on `doc_bytes` after `find_unrendered_markers()` ensures template errors still fail early and cleanly before post-processing.
  - Preserves exact deterministic output for identical inputs and templates (Constitution Principle V).
- **Alternatives considered**:
  - *Raw `zipfile` + `xml.etree.ElementTree` rewriting*: Avoids loading `Document`, but requires manually parsing/updating `[Content_Types].xml`, `.rels` files per part, generating unique `rId` values without colliding with existing relationships, and risking prefix rewriting across namespaces. Error-prone compared to `python-docx`'s OPC relationship manager.
  - *`docxtpl` `RichText.add_url()` inside Jinja context*: Requires modifying templates and schema context; does not work with arbitrary custom/imported templates or plain-text URLs embedded inside summary/bullet text.

### 2. Document Part Traversal & Deduplication

- **Decision**: Traverse:
  1. `doc.paragraphs` and `doc.tables` (using `doc.part`)
  2. For each `section` in `doc.sections`: `header`, `first_page_header`, `even_page_header`, `footer`, `first_page_footer`, `even_page_footer` (skipping parts that are linked-to-previous or whose `part.partname` was already visited, and checking `not hf.is_linked_to_previous` or deduplicating strictly by `part.partname`).
  3. Recursively traverse nested tables (`cell.tables`).
  4. Deduplicate visited `<w:p>` XML elements by object identity (`id(p_elm)`) so merged table cells (which `python-docx` exposes multiple times across grid spans) are never processed twice.
- **Rationale**: Satisfies the clarified FR-001 requirement (body paragraphs, table cells incl. nested tables, and all headers/footers) while guaranteeing zero duplicate processing or broken relationships on merged cells or linked headers/footers.
- **Alternatives considered**:
  - *Scanning only `doc.paragraphs` and top-level `doc.tables`*: Misses nested tables and header/footer contact links.
  - *Using `hf.is_linked_to_previous` check alone*: Still fragile if a header has non-default state or custom XML references; deduplicating by `part.partname` handles all part-sharing safely. Note: skip reading `even_page_header`/`first_page_header` only if their XML part is unused? Better: check if the section actually has that part without mutating the document — wait! In `python-docx`, accessing `section.header`, `section.even_page_header`, or `section.first_page_header` on a document without one can **create/materialize** an empty part if not careful! Instead, we should iterate `doc.part.related_parts.values()` matching header/footer part types (e.g., `isinstance(part, (HeaderPart, FooterPart))`), OR check `section.header._has_definition` / `section._sectPr` references. Iterating `doc.part.package.parts` or `doc.part.related_parts` for `HeaderPart` / `FooterPart` (Wait: `doc.part.related_parts` contains only actually-attached headers/footers!) guarantees we scan **every existing header and footer part** without creating phantom empty header/footer XML parts on documents that don't have them!
- **Updated Decision Detail**: Enumerate existing header/footer parts via `doc.part.related_parts.values()` checking `HeaderPart`/`FooterPart` (using each part's `part.element` XML tree with `qn("w:p")`), and only call `part.relate_to(...)` on that exact owning part! That is both cleaner AND avoids mutating documents that have no headers/footers.

### 3. URL Matching, Trailing Punctuation, and Email Exclusion

- **Decision**:
  - Match only `http://` and `https://` URLs using a compiled regex anchored against preceding word/scheme characters: `(?<![A-Za-z0-9+@.-])https?://[^\s<>"'{}|\\^\[\]`]+`.
  - Strip trailing sentence punctuation (`.`, `,`, `;`, `:`, `!`, `?`) iteratively from each matched URL.
  - Strip unmatched trailing closing brackets/parentheses (`)`, `]`) while preserving balanced pairs (e.g., `https://en.wikipedia.org/wiki/Python_(programming_language)` keeps its trailing `)`).
  - Never match email addresses (`alex@example.com`), `mailto:...`, `ftp://...`, `javascript:...`, or bare domains (`github.com/user`).
- **Rationale**: Covers standard resume URLs (GitHub, LinkedIn, portfolios, query strings, fragments, parentheses in URLs), avoids false positives on emails and non-web schemes, and leaves trailing punctuation as plain text outside the hyperlink.
- **Alternatives considered**:
  - *Matching bare domains (`www.` or `*.com`)*: Explicitly forbidden by FR-003 and risks turning filenames or stray text into bogus links.
  - *Wrapping emails in `mailto:`*: Explicitly forbidden by FR-002.

### 4. Exact Run Formatting Preservation & Split-Run Handling

- **Decision**:
  - Inspect only direct child elements of each `<w:p>`, explicitly skipping any existing `<w:hyperlink>` element (prevents double-wrapping per FR-005).
  - Partition consecutive direct `<w:r>` siblings into contiguous "plain-text run groups"; a run breaks a group if it contains non-text inline elements (other than `<w:rPr>` and `<w:t>`, e.g., `<w:tab/>`, `<w:br/>`, `<w:drawing>`, `<w:fldChar>`). Any non-`<w:r>` sibling (like `<w:hyperlink>`, `<w:bookmarkStart>`, `<w:proofErr>`) also breaks the group (note: `<w:proofErr>` only appears if Word spell-check markers exist, rarely in docxtpl output).
  - Concatenate text across the run group, find all URL spans `(start, end)`. If none match, leave the entire group untouched.
  - When at least one URL matches, rebuild that run group's XML nodes in place:
    - Split each source run at URL boundaries into plain-text segments and hyperlink-segment chunks.
    - For each cloned `<w:r>`, copy `<w:rPr>` verbatim with `copy.deepcopy` (preserving exact font family, size, color, bold, italic, underline, etc. — zero added blue/underline per Clarifications Q1 / FR-004).
    - Wrap matched URL chunks in `<w:hyperlink r:id="{rId}">...</w:hyperlink>` (grouping contiguous URL characters from one or more runs into a single `<w:hyperlink>` element so split-run URLs become one clickable link!).
    - Set `xml:space="preserve"` on any `<w:t>` whose text starts or ends with whitespace.
- **Rationale**: Handles both single-run and split-run URLs, preserves exact styling on every character, preserves tabs/breaks/bookmarks/existing hyperlinks, and produces clean, valid OOXML.
- **Alternatives considered**:
  - *Regex replacement per individual `<w:r>` only*: Breaks if `docxtpl` or Word splits `https://example.com` across two runs.
  - *Collapsing entire paragraph text into one run*: Destroys mixed bold/italic/color formatting (e.g., bold role title followed by URL).

### 5. Bundling Default Templates and `.env.example` (Source/Wheel + Portable Binary)

- **Decision**:
  - Keep `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `.env.example` at repo root (already tracked and listed in `packaging/resume-forge.spec`).
  - Copy `templates/ats_classic.docx` and `templates/ats_modern.docx` into `src/resume_forge/starter/` (alongside existing `.env.example` and `master_profile.example.json`) so `hatchling` (`packages = ["src/resume_forge"]`) automatically bundles them into wheels for `uv`/`pip` installs.
  - Update `tests/test_cli.py`'s `test_starter_fallback_files_match_repo_root_examples` to verify byte parity for all 4 starter assets (`master_profile.example.json`, `.env.example`, `ats_classic.docx`, `ats_modern.docx`).
  - Update `templates/build_templates.py`? Check whether `release.yml` regenerates templates into `templates/` — if `build_templates.py` runs in CI before PyInstaller, PyInstaller reads `templates/ats_classic.docx` and `templates/ats_modern.docx` directly from `ROOT / "templates"`. Adding a parity check in tests keeps repo copies synced cleanly without coupling `build_templates.py` unnecessarily (Wait: we should verify `templates/build_templates.py` outputs deterministic bytes so running it in CI won't drift from committed `src/resume_forge/starter/*.docx`).
- **Rationale**: Ensures identical bundled assets exist in all three execution environments:
  1. Editable/source checkout (`_REPO_ROOT` fallback)
  2. Standard `uv`/`pip` wheel install (`importlib.resources` -> `resume_forge.starter`)
  3. Standalone PyInstaller onefile binary (`sys._MEIPASS`)
- **Alternatives considered**:
  - *Using `pyproject.toml` `force-include` only*: Works for wheels, but `resources.py` already looks up `resume_forge.starter`, so placing files directly in `src/resume_forge/starter/` matches the established repository convention (`master_profile.example.json` and `.env.example` are already there!).

### 6. `init` Provisioning & `--force` Safety Semantics for Self-Named Targets

- **Decision**:
  - Extend `_STARTER_TARGETS` in `src/resume_forge/cli.py` to include:
    1. `(Path("data/master_profile.json"), Path("data/master_profile.example.json"), "master_profile.example.json")`
    2. `(Path(".env"), Path(".env.example"), ".env.example")`
    3. `(Path(".env.example"), Path(".env.example"), ".env.example")`
    4. `(Path("templates/ats_classic.docx"), Path("templates/ats_classic.docx"), "ats_classic.docx")`
    5. `(Path("templates/ats_modern.docx"), Path("templates/ats_modern.docx"), "ats_modern.docx")`
  - Add an optional `prefer_local: bool = True` parameter to `read_starter_bytes(...)` in `src/resume_forge/resources.py` (defaulting to `True` for backwards compatibility).
  - In `initialize_workspace(force=...)`:
    - When `dest == local_src` (self-named starter targets: `.env.example`, `templates/ats_classic.docx`, `templates/ats_modern.docx`):
      - If `dest.exists()` and not `force`: skip (never overwrite user edits).
      - Otherwise (missing OR `force=True`): call `read_starter_bytes(local_src, bundled_name, prefer_local=False)` so `--force` genuinely restores the **bundled** default instead of reading the user's modified file from CWD and overwriting it with itself!
    - When `dest != local_src` (`data/master_profile.json`, `.env`): keep `prefer_local=True` so existing local-first precedence is preserved.
    - Ordering `.env` before `.env.example` preserves existing `test_cli_init_prefers_local_examples_skips_existing_and_force_overwrites` behavior (where a local `.env.example` in CWD seeds `.env`).
  - Update the `init` command `--force` help text to mention starter files, default templates, and `.env.example`.
- **Rationale**: Fixes the subtle self-overwrite bug under `init --force` for `.env.example` and `templates/*.docx`, preserves 100% backward compatibility for existing `init` tests and local-first overrides on `.env` / `data/master_profile.json`, and keeps the implementation minimal and clean.
- **Alternatives considered**:
  - *Leaving `prefer_local=True` for self-named targets*: Would silently turn `init --force` into a no-op for modified `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `.env.example`! Rejected.
  - *Putting `.env.example` before `.env`*: Would change behavior when a user deliberately placed a custom `.env.example` in CWD and ran `init --force`. Keeping `.env` before `.env.example` is safer and backwards compatible.

### 7. Portable Release Spec & Workflow Verification

- **Decision**:
  - Keep `packaging/resume-forge.spec` bundling `templates/ats_classic.docx`, `templates/ats_modern.docx`, `data/master_profile.example.json`, and `.env.example` (verified already present!).
  - Enhance `.github/workflows/release.yml` offline smoke test (both Unix and Windows steps) to explicitly assert that `$BIN init` creates `templates/ats_classic.docx`, `templates/ats_modern.docx`, and `.env.example` (non-empty) before running `render`.
  - Add offline unit tests in `tests/test_resources.py` and `tests/test_release_workflow.py` confirming `packaging/resume-forge.spec` and `.github/workflows/release.yml` include and verify all bundled assets (both templates + `.env.example`).
- **Rationale**: Satisfies FR-012 and SC-005 without needing network access or running PyInstaller during unit tests.
- **Alternatives considered**:
  - *Running full PyInstaller build inside pytest*: Too slow and platform-specific for unit tests; covered by CI release workflow plus static spec/workflow contract tests and frozen-mode `monkeypatch` tests.
