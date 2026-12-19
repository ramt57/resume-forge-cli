# Research & Technical Decisions: Sample DOCX Template Importer

**Feature**: `007-docx-template-importer`
**Date**: 2026-12-19
**Spec**: [spec.md](./spec.md)

## R1. Template Conversion Strategy: Clone-and-Mutate vs Rebuild

- **Decision**: Load the sample `.docx` read-only into memory (`BytesIO(sample_bytes)`) via `python-docx` and mutate paragraphs/runs/control tags directly on the in-memory `Document` clone before saving to an output `BytesIO` buffer.
- **Rationale**: Rebuilding a brand-new `Document()` from extracted style dicts drops subtle OOXML definitions (theme colors, `numbering.xml` bullet glyphs, custom paragraph borders/shading, tab stops, headers/footers, and table/text-box containers). Mutating an in-memory clone preserves visual fidelity verbatim, never touches the input file on disk, and natively satisfies the clarified `--force` requirement to preserve table and text-box containers.
- **Alternatives considered**:
  - *Rebuild fresh `Document()` from style dicts*: Simpler mentally, but loses bullet numbering XML, theme styling, complex borders, and container fidelity inside tables/text boxes.
  - *Raw XML string substitution*: Fragile against Word run splitting, XML namespaces, and escaped entities.

## R2. Unified Block Indexing & Container-Scoped `docxtpl` Tag Safety

- **Decision**: Walk `word/document.xml`'s `<w:body>` in reading order to construct indexed `BlockSnapshot` entries across three container kinds:
  - `body`: top-level `<w:body>/<w:p>` paragraphs (container ID `"body"`).
  - `table`: paragraphs inside unique `<w:tc>` table cells (container ID `"table:{tbl_idx}:r{row_idx}:c{col_idx}"`, deduplicating merged cell XML references).
  - `textbox`: paragraphs inside `<w:txbxContent>` elements within DrawingML (`<w:drawing>`) or VML (`<w:pict>`) containers (container ID `"textbox:{idx}"`).
  - Keep a direct in-memory reference to each `<w:p>` element and its parent container XML element.
  - **Container-scoped loop invariant**: `{%p for ... %}` / `{%p endfor %}` and `{%p if ... %}` / `{%p endif %}` paragraph-control tags MUST open and close inside the exact same parent XML container. If a section's heading sits in a separate table cell from its body content, keep the heading as static text in its cell and scope the conditional/loop tags inside the body cell.
  - **OOXML container non-empty invariant**: OOXML requires every `<w:tc>` table cell—and Word expects every `<w:txbxContent>` text box—to contain at least one `<w:p>`. When stripping unmapped sample paragraphs inside a cell or text box (with `--force`), retain a single empty `<w:p>` if removing them would leave the container without any paragraph.
  - **Single unsplit run for control tags**: Every inserted `{%p ... %}` paragraph contains a single `<w:r><w:t>` run with zero `space_before`/`space_after`, matching `templates/build_templates.py`.
- **Rationale**: `docxtpl` treats `{%p ... %}` by deleting the entire enclosing `<w:p>` element after Jinja2 rendering; mismatched parent containers corrupt OOXML or trigger Jinja2 syntax errors, while run splitting breaks tag parsing.
- **Alternatives considered**:
  - *Top-level paragraphs only*: Violates the clarified requirement (Q2 Option A) to map recognized sections inside tables/text boxes and strip unmapped sample text when `--force` is used.
  - *Inline `{% for %}` tags across paragraphs*: Produces stray empty lines or breaks Word paragraph styles/bullets.

## R3. Deterministic Offline Section & Header Detection Heuristics

- **Decision**: Implement a two-stage deterministic heuristic mapper over `BlockSnapshot` sequences:
  1. **Heading recognition**: Normalize short candidate lines (strip trailing `:`, collapse whitespace, normalize `&`/`/`/`-`, ≤ 6 words, boosted by bold, all-caps, bottom border, larger font, or heading style) against curated alias sets for the 6 body section types:
     - `summary`: `summary`, `professional summary`, `executive summary`, `profile`, `about`, `about me`, `objective`, `career summary`, `career objective`, `overview`
     - `skills`: `skills`, `technical skills`, `core competencies`, `competencies`, `technologies`, `tech stack`, `tools & technologies`, `areas of expertise`, `key skills`, `skill set`
     - `experience`: `experience`, `work experience`, `professional experience`, `employment`, `employment history`, `work history`, `career history`, `relevant experience`
     - `projects`: `projects`, `selected projects`, `key projects`, `open source`, `open-source`, `personal projects`, `technical projects`, `side projects`, `portfolio`
     - `education`: `education`, `academic background`, `academics`, `qualifications`, `education & training`
     - `certifications`: `certifications`, `licenses & certifications`, `licenses`, `certificates`, `credentials`, `certifications & licenses`, `awards & certifications`
  2. **Header/contact detection**: Inspect pre-heading blocks (typically at top of `"body"` or contact cell) using regex classifiers and visual cues:
     - Name: first prominent non-contact line → `{{ basics.name }}` (preserving bold, font, size, color, alignment).
     - Target role: optional short non-contact line right after name (≤ 8 words, no sentence period) → wrapped in `{%p if target_role %}` … `{%p endif %}`.
     - Inline contact tokens parsed preserving original delimiter (`|`, `•`, `·`, `/`, `,`, spaces): email → `{{ basics.email }}`, phone → `{{ basics.phone }}`, LinkedIn URL → `{{ basics.linkedin }}`, GitHub URL → `{{ basics.github }}`, Google Play URL → `{% if basics.google_play_dev %}...{% endif %}` (wrapping its delimiter so omitting leaves no dangling separator), location segment → `{{ basics.location }}`.
     - Spoken languages line (`Languages:` / `Spoken Languages:`) → wrapped in `{%p if basics.languages_spoken %}` with `{{ basics.languages_spoken | join(', ') }}` and `{%p endif %}`.
     - **Strict Q4 Option A rule**: Emit placeholders **only** for contact fields actually detected in the sample header, preserving exact line count, separator style, and visual styling.
  3. **Single-prototype replacement for repeating sections**:
     - `summary`: 1 styled paragraph → `{{ summary }}`.
     - `skills`: `{%p if skills %}` + heading + `{%p for category, items in skills.items() %}` + 1 prototype line (`{{ category }}: {{ items | join(', ') }}`, keeping bold category run if present) + `{%p endfor %}` + `{%p endif %}`.
     - `experience`: `{%p if experience %}` + heading + `{%p for exp in experience %}` + 1 role header (`{{ exp.role }}`, `{{ exp.company }}`, optional `{{ exp.location }}`, right-tabbed or inline `{{ exp.dates }}` preserving tab stop/color/bold) + optional `{%p if exp.company_context %}` line + `{%p for bullet in exp.bullets %}` + 1 styled bullet prototype (`{{ bullet }}`, preserving list style/hanging indent/spacing) + `{%p endfor %}` + `{%p endfor %}` + `{%p endif %}`.
     - `projects`: `{%p if projects %}` + heading + `{%p for proj in projects %}` + 1 styled project header (`{{ proj.name }} ({{ proj.type }}){% if proj.link %} | {{ proj.link }}{% endif %}`) + description (`{{ proj.summary }}{% if proj.tech_stack %} (Tech: {{ proj.tech_stack | join(', ') }}){% endif %}`, or merged cleanly if single-paragraph style) + `{%p endfor %}` + `{%p endif %}`.
     - `education`: `{%p if education %}` + heading + `{%p for edu in education %}` + 1 styled entry (`{{ edu.degree }}`, `{{ edu.institution }}`, `{{ edu.location }}`, right-tabbed or inline `{{ edu.dates }}`) + `{%p endfor %}` + `{%p endif %}`.
     - `certifications`: `{%p if certifications %}` + heading + `{%p for cert in certifications %}` + 1 styled bullet/paragraph (`{{ cert }}`) + `{%p endfor %}` + `{%p endif %}`.
  4. **Unmapped & duplicate sections**: Unrecognized section headings (e.g., "Volunteer Work", "Publications", "Interests") are omitted entirely (heading + body removed to avoid leaking sample text) and listed by heading label only in `skipped_sections`. Duplicate occurrences of an already-mapped section type are similarly skipped deterministically so conflicting loops never occur.
- **Rationale**: Zero external dependencies, deterministic offline output, matches `templates/build_templates.py` placeholder semantics exactly so `render`, `tailor`, `verify`, and `batch` remain 100% compatible.
- **Alternatives considered**:
  - *External NLP/layout libraries*: Violates offline/zero-new-deps simplicity.
  - *Preserving unmapped sections verbatim*: Risks leaking personal sample resume text into reusable templates.

## R4. Optional LLM-Assisted Mapping Integration & Fallback

- **Decision**:
  - Reuse `create_provider(provider_name=provider, model=model)` from `resume_forge.llm` (`SUPPORTED_PROVIDERS = ("local", "gemini")`).
  - Also accept optional `llm_provider: LLMProvider | None = None` on `import_template(...)` for clean offline unit testing without patching globals.
  - Pre-validate CLI arguments before touching the sample or calling any model: reject unsupported `--provider` values and `--model` without `--provider` with exit code `1`.
  - Per clarified Q3 Option B, whenever `--provider` is supplied (or `llm_provider` is injected), **always invoke** `generate_structured(prompt, LLMSectionMappingResponse)` to classify the full document structure.
  - Per clarified Q1 Option C, the prompt includes the full unredacted indexed block list (`index`, `container_id`, `text`, and concise style metadata) for maximum classification context. Never log or persist raw sample text in outputs or warning messages.
  - Keep `LLMSectionMappingResponse` flat and strict (`ConfigDict(extra="forbid")`, plain typed fields, `Literal` section enum, zero arbitrary `dict[str, Any]`) because both `LocalOpenAIProvider` (`strict: True`) and `GeminiProvider` (`response_json_schema`) pass `model_json_schema()` directly.
  - Validate semantic invariants before accepting the LLM result: all block indices in bounds, no duplicate/conflicting assignments across sections, all `body_block_indices` within a mapped section belong to the same container, and at least one canonical section exists.
  - On any `(LLMProviderError, ValidationError, ValueError, OSError)` or semantic validation failure, record a clear fallback warning (redacting any secrets/keys, never printing sample text), set `mapping_mode = "heuristic_fallback"`, and run deterministic offline heuristic mapping instead.
- **Rationale**: Matches `local_provider.py` and `gemini_provider.py` constraints discovered in the codebase, satisfies Q1 Option C and Q3 Option B exactly, and keeps offline resilience airtight.
- **Alternatives considered**:
  - *Heuristic-first LLM fallback*: Rejected by user during clarification (Q3 Option B).
  - *Redacted-only prompts*: Rejected by user during clarification (Q1 Option C).
  - *Allowing the LLM to emit Jinja2 XML directly*: Violates anti-hallucination/safety guarantees and easily breaks OOXML; index-based classification keeps template emission 100% deterministic and safe.

## R5. ATS-Safety Detection Rules

- **Decision**: Scan `word/document.xml` plus any `word/header*.xml` and `word/footer*.xml` parts inside the sample `.docx` ZIP archive for:
  - `table` / `multi_column_table`: `<w:tbl>` elements (reports count, dimensions, and differentiates single-column vs multi-column tables).
  - `textbox`: `<w:txbxContent>` elements (covers DrawingML `<wps:txbx>` and VML `<v:textbox>`).
  - `sidebar`: `<w:framePr>` framed paragraphs, `<wp:anchor>` floating anchored shapes/text boxes, or layout tables with narrow side columns paired with wide content columns (note: simple inline `<wp:inline>` icons don't trigger sidebar false positives).
  - `multi_column_layout`: `<w:cols>` elements where `w:num` parses to an integer `> 1`.
  - Non-empty static text inside `word/header*.xml` / `word/footer*.xml` (without tables/text boxes) surfaces as a non-blocking informational notice (not a blocking ATS failure), so clean resumes with subtle page numbers still import smoothly without requiring `--force`.
- **Rationale**: Reuses stdlib `zipfile` + `xml.etree.ElementTree`, mirrors `tests/test_templates.py` invariants (`len(doc.tables) == 0`, no `txbxContent`, no `<w:cols w:num="2">`), and distinguishes blocking layout hazards from harmless footer page numbers.
- **Alternatives considered**:
  - *Flagging every non-empty footer as blocking*: Too noisy on standard resumes with page numbers.

## R6. In-Memory Self-Check & Atomic Write

- **Decision**:
  - Resolve example profile matching `cli._read_starter_bytes`: prefer local `data/master_profile.example.json`, fall back to `importlib.resources.files("resume_forge.starter").joinpath("master_profile.example.json")`. Validate via `MasterProfile.model_validate_json(...)` and convert via `master_profile_to_tailored` + `build_render_context` from `resume_forge.renderer`.
  - Render `template_bytes` strictly in memory via `DocxTemplate(BytesIO(template_bytes))` with `jinja2.Environment(autoescape=True, undefined=jinja2.StrictUndefined)` against:
    1. Full `data/master_profile.example.json` context.
    2. A minimal-optional variant (clearing `target_role`, `google_play_dev`, `languages_spoken`, `company_context`, `link`, `tech_stack`, `projects`, `certifications`) to guarantee conditional guards omit cleanly without Jinja2 errors or literal `"None"` text.
  - Scan rendered bytes with `find_unrendered_marker_locations(...)` from `resume_forge.renderer` (the same engine backing `verifier.check_template_tags`) across `word/document*.xml`, `header*.xml`, `footer*.xml`, `footnotes*.xml`, and `endnotes*.xml`.
  - Reject write (even with `--force`) if either render fails or any unrendered marker (`{{`, `}}`, `{%`, `%}`) is found.
  - Write output atomically following `cache.save_cache_manifest`: create parent directories only after all gates pass, write to a sibling `tempfile.NamedTemporaryFile(dir=output_path.parent, prefix=".import-", suffix=".tmp", delete=False)`, `flush()` + `os.fsync()`, then `os.replace(tmp_path, output_path)`. Delete `tmp_path` on error.
- **Rationale**: Zero disk side effects on failure, zero new dependencies, reuses battle-tested Phase 2/4/5 helpers directly.
- **Alternatives considered**:
  - *Writing directly to `output_path` and deleting on error*: Risk of partial/corrupt files or clobbering an existing file on `--force` if an exception occurs mid-write.

## R7. Sample File Validation & Encrypted/Corrupt Detection

- **Decision**: Before running conversion or invoking an LLM:
  1. Verify path exists and is not a directory.
  2. Verify suffix matches `.docx` (case-insensitive).
  3. Verify file is readable, non-empty, and opens as a valid ZIP archive containing `word/document.xml` and `[Content_Types].xml`. (Specifically detect OLE2 compound-file magic bytes `D0 CF 11 E0 A1 B1 1A E1` to give a clear "password-protected/encrypted or legacy .doc file" error message instead of generic "bad zip".)
  4. Verify `word/document.xml` parses as valid XML via `ET.fromstring` and loads via `python-docx` `Document(BytesIO(raw_bytes))`.
  5. Check `output_path.exists() and not force` before invoking any LLM or performing conversion.
- **Rationale**: Fast, informative failure with exit code `1` and zero wasted model calls or temp files.

## R8. Existing Repository Compatibility & Minimal Footprint

- **Decision**:
  - Add zero new dependencies to `pyproject.toml`.
  - Add one new module (`src/resume_forge/template_importer.py`), one new Typer command (`import-template`) in `src/resume_forge/cli.py`, concise `README.md` additions, and offline tests (`tests/test_template_importer.py` plus CLI integration tests in `tests/test_cli.py`).
  - Leave `templates/ats_classic.docx`, `templates/ats_modern.docx`, `templates/build_templates.py`, and all existing commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`) completely untouched.
- **Rationale**: Preserves small, verifiable phase boundaries (Constitution Principle VI).
