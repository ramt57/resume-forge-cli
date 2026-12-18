# Phase 0 Research: ATS-Safe DOCX Template Generation and Deterministic Rendering

**Feature**: [spec.md](./spec.md) | **Date**: 2026-12-18

## Research Decisions

### 1. Programmatic DOCX Template Authoring (`python-docx`)

- **Decision**: Use `python-docx` in `templates/build_templates.py` to generate `templates/ats_classic.docx` deterministically from Python code, setting 0.5-inch margins on all four sides, `Calibri` 10–10.5 pt body styling, `List Bullet` paragraphs for achievements, and XML bottom borders (`<w:pBdr><w:bottom .../></w:pBdr>`) on bold section headings.
- **Rationale**: Generating the template programmatically avoids hidden Word XML formatting drift, guarantees zero multi-column tables, text boxes, or sidebars, and makes template layout reproducible and testable in CI.
- **Alternatives considered**:
  - Hand-editing `ats_classic.docx` in Microsoft Word or LibreOffice Writer: rejected because manual edits introduce split XML runs that break template tags, non-deterministic metadata, and hard-to-review binary diffs.
  - Using raw OOXML/zip assembly without `python-docx`: rejected as unnecessarily low-level and error-prone for paragraph styles, list numbering, and borders.

### 2. Template Rendering Engine (`docxtpl`)

- **Decision**: Use `docxtpl` (`DocxTemplate`) to render a `TailoredResume`-shaped context dictionary into `templates/ats_classic.docx` (or a user-specified `.docx` template), keeping each Jinja2 tag (`{{ ... }}`, `{%p ... %}`) inside a single unsplit `python-docx` run.
- **Rationale**: `docxtpl` preserves all Word styles, margins, borders, and bullet list formatting from the `.docx` template while supporting Jinja2 conditionals (`{%p if ... %}`) and loops (`{%p for ... %}`) that strip wrapper paragraphs cleanly without leaving blank lines.
- **Alternatives considered**:
  - Building the final resume directly with `python-docx` without a template file: rejected because it bypasses user-replaceable `.docx` templates (`--template`), diverges from the requested `docxtpl` architecture, and couples layout tightly to rendering logic.
  - Markdown/HTML-to-DOCX conversion (e.g., Pandoc): rejected due to external binary dependencies and poor control over exact ATS-safe typography and borders.

### 3. In-Memory Rendering & Unrendered Marker Verification

- **Decision**: Render the document into an in-memory `io.BytesIO` buffer first, inspect all rendered XML text surfaces (document body paragraphs, tables, headers, and footers) for any residual `{{`, `}}`, `{%`, or `%}` markers, and write bytes to `--output` (creating parent directories if needed) only after verification passes.
- **Rationale**: Inspecting an in-memory buffer before writing `--output` satisfies FR-007 and guarantees that a failed render never creates a broken artifact or overwrites an existing valid resume at `--output`.
- **Alternatives considered**:
  - Writing directly to `--output` then deleting on error: rejected because it destroys any prior valid file at `--output` if rendering fails.
  - Checking only top-level `Document.paragraphs` via `python-docx`: rejected because custom templates could place unrendered tags inside headers, footers, or table cells.

### 4. Input Disambiguation (`MasterProfile` vs. `TailoredResume`) & Deterministic Mapping

- **Decision**: Detect input payload type from top-level JSON structure: payloads containing `MasterProfile`-specific keys (`meta`, `summary_pool`, `skills_pool`, `experience_pool`) validate as `MasterProfile` and convert deterministically to `TailoredResume`; otherwise validate strictly as `TailoredResume`.
- **Rationale**: Both schemas share top-level sections (`basics`, `education`, `certifications`) while differing cleanly on pool vs. selected keys (`summary_pool` vs. `summary`, `skills_pool` vs. `skills`, `experience_pool` vs. `experience`, `projects_pool` vs. `projects`). Explicit structural dispatch produces clear schema-specific error messages rather than confusing union errors.
- **Alternatives considered**:
  - Blind `TailoredResume` → fallback `MasterProfile` try/except validation: rejected because invalid `MasterProfile` files would emit misleading `TailoredResume` missing-field errors unless handled carefully.

### 5. Human-Readable Skill Category Formatting & Empty Section Handling

- **Decision**: Format `snake_case` skill category keys into clean Title Case display labels via `format_skill_category()` (preserving acronyms such as `UI`, `QA`, `API`, `KMP`, `AI`, `LLM`, `CI/CD`, `AWS`, `SDK`, and `AAOS` uppercase, converting `_and_` to `&`, and leaving pre-formatted keys intact) in `master_profile_to_tailored()` and `build_render_context()` without mutating source JSON files, and wrap optional sections (`projects`, `education`, `certifications`) and optional fields (`target_role`, `google_play_dev`, `company_context`, `link`, `languages_spoken`) in `{%p if ... %}` / `{% if ... %}` guards.
- **Rationale**: Ensures direct `MasterProfile` and `TailoredResume` renders display polished category headings (e.g., `Android Core & UI`, `AI, LLM & Pipelines`) while keeping underlying JSON keys untouched and cleanly omitting empty/null fields without literal `"None"` or orphan headers.
- **Alternatives considered**:
  - Rendering raw `snake_case` keys verbatim (e.g., `frameworks_and_libraries`): rejected because raw underscored identifiers look unpolished on rendered resumes.

### 6. Packaging & Dependency Management

- **Decision**: Add `python-docx` and `docxtpl` to runtime dependencies in `pyproject.toml`. Keep Phase 2 strictly offline with zero LLM dependencies and zero PDF export tools.
- **Rationale**: Both template building (`templates/build_templates.py`) and rendering (`src/resume_forge/renderer.py`) require `python-docx` and `docxtpl` under `uv run`.
- **Alternatives considered**:
  - Keeping `python-docx` only in dev dependencies: rejected because `src/resume_forge/renderer.py` needs `python-docx` (or zip/XML inspection) alongside `docxtpl` at runtime, and `uv run python templates/build_templates.py` uses the project environment.
