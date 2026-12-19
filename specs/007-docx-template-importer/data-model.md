# Data Model: Sample DOCX Template Importer

**Feature**: `007-docx-template-importer`
**Date**: 2026-12-19
**Spec**: [spec.md](./spec.md)

## Overview

All importer structures are transient in-memory data contracts (stdlib frozen dataclasses for deterministic internal pipelines and Pydantic v2 strict models for optional LLM structured output). No persistent database or cache manifest is introduced; the only persisted artifact on success is the validated `.docx` template file.

## Entities

### 1. Canonical Section & Container Literals

- `SectionType = Literal["summary", "skills", "experience", "projects", "education", "certifications"]`
- `LLMSectionType = Literal["summary", "skills", "experience", "projects", "education", "certifications", "unknown"]`
- `ContainerKind = Literal["body", "table", "textbox"]`
- `MappingMode = Literal["heuristic", "llm", "heuristic_fallback"]`
- `ATSWarningCode = Literal["table", "multi_column_table", "textbox", "sidebar", "multi_column_layout"]`
- `CANONICAL_PLACEHOLDERS: tuple[str, ...] = ("basics", "target_role", "summary", "skills", "experience", "projects", "education", "certifications")`

### 2. `BlockStyle` (frozen dataclass)

Extracted visual formatting metadata for a single paragraph in the sample `.docx`:

| Field | Type | Description |
|-------|------|-------------|
| `style_name` | `str \| None` | Word paragraph style name (e.g., `"Normal"`, `"List Bullet"`, `"Heading 1"`) |
| `alignment` | `str \| None` | Paragraph alignment label (`"left"`, `"center"`, `"right"`, `"justify"`) |
| `font_name` | `str \| None` | Dominant run or style font family |
| `font_size_pt` | `float \| None` | Dominant run or style font size in points |
| `font_color_hex` | `str \| None` | Dominant run RGB hex color (e.g., `"1E3A5F"`) |
| `is_bold` | `bool` | Whether the paragraph's text is predominantly bold |
| `is_italic` | `bool` | Whether the paragraph's text is predominantly italic |
| `is_list_item` | `bool` | True if Word numbering/list style or leading bullet marker detected |
| `has_bottom_border` | `bool` | True if `<w:pBdr><w:bottom>` is defined |
| `has_right_tab_stop` | `bool` | True if a right-aligned tab stop is defined |
| `space_before_pt` | `float \| None` | Paragraph top spacing in points |
| `space_after_pt` | `float \| None` | Paragraph bottom spacing in points |
| `line_spacing` | `float \| None` | Line spacing multiplier or points |
| `left_indent_pt` | `float \| None` | Left indentation in points |
| `first_line_indent_pt` | `float \| None` | First-line / hanging indentation in points |

*Note*: Run-level underline styling (`<w:u>`) is preserved directly via `<w:rPr>` XML cloning during template mutation rather than extracted into `BlockStyle`.

### 3. `BlockSnapshot` (frozen dataclass)

Indexed representation of one paragraph extracted from the sample document (read-only view):

| Field | Type | Description |
|-------|------|-------------|
| `index` | `int` | Stable sequential zero-based index (`0..N-1`) |
| `container_id` | `str` | Parent XML container identifier (e.g., `"body"`, `"table:0:r0:c1"`, `"textbox:0"`) |
| `container_kind` | `ContainerKind` | `"body"`, `"table"`, or `"textbox"` |
| `text` | `str` | Concatenated paragraph text (may be empty for spacer lines) |
| `is_empty` | `bool` | True when `text.strip() == ""` |
| `style` | `BlockStyle` | Extracted paragraph/run visual cues |

*Note*: Live OOXML `<w:p>` element references are stored separately in a transient index-to-element lookup table inside the importer session so snapshots remain immutable and free of XML state.

### 4. `DetectedHeaderFields` (frozen dataclass)

Exact subset of contact fields detected in the sample header (per Q4 Option A — undetected fields are omitted):

| Field | Type | Description |
|-------|------|-------------|
| `name_block_index` | `int \| None` | Block holding candidate name (`{{ basics.name }}`) |
| `target_role_block_index` | `int \| None` | Optional block holding target title (`{{ target_role }}`) |
| `languages_block_index` | `int \| None` | Optional block holding spoken languages (`{{ basics.languages_spoken \| join(', ') }}`) |
| `inline_contact_block_indices` | `tuple[int, ...]` | Blocks containing inline contact tokens (email/phone/location/links) |
| `mapped_tags` | `tuple[str, ...]` | Exact header placeholder tags emitted (e.g., `basics.name`, `basics.email`, `basics.phone`, `basics.location`, `basics.linkedin`, `basics.github`, `basics.google_play_dev`, `basics.languages_spoken`, `target_role`) |

### 5. `MappedSection` (frozen dataclass)

Resolved mapping for one canonical body section:

| Field | Type | Description |
|-------|------|-------------|
| `section_type` | `SectionType` | One of the 6 canonical body section types |
| `heading_label` | `str` | Normalized heading text preserved from the sample |
| `heading_block_index` | `int \| None` | Optional block index of the section heading (may reside in a separate container from `body_block_indices` in multi-column tables) |
| `body_block_indices` | `tuple[int, ...]` | Non-empty ordered block indices belonging to this section (MUST share one `container_id` so loop/conditional tags open and close inside the same XML parent) |
| `body_container_id` | `str` | Shared parent container ID for `body_block_indices` |

### 6. `SectionMapping` (frozen dataclass)

Complete validated structural mapping consumed by the template mutator:

| Field | Type | Description |
|-------|------|-------------|
| `header` | `DetectedHeaderFields` | Detected header block assignments |
| `sections` | `tuple[MappedSection, ...]` | Unique canonical body sections in document order (at most one per `SectionType`) |
| `skipped_sections` | `tuple[str, ...]` | Unrecognized or duplicate section heading labels omitted from the generated template |
| `stripped_unmapped_blocks` | `int` | Exact count of unmapped/duplicate sample paragraphs removed by `build_template_bytes()` (initialized to `0` or pre-count during mapping and finalized from `build_template_bytes()`, including unmapped table/text-box paragraphs when `--force` is used) |
| `mapping_mode` | `MappingMode` | `"heuristic"`, `"llm"`, or `"heuristic_fallback"` |
| `warnings` | `tuple[str, ...]` | Mapping/fallback/privacy-strip warnings |

**Validation rules**:
- Every index referenced in `header` and `sections` MUST satisfy `0 <= idx < len(blocks)`.
- No block index may be assigned to more than one section or conflicting header slot.
- Each `MappedSection.section_type` MUST appear at most once in `sections`.
- All `body_block_indices` within a `MappedSection` MUST share the same `container_id`.
- At least one canonical `MappedSection` MUST exist (`len(sections) >= 1`); otherwise import fails cleanly with exit code `1`.

### 7. LLM Structured Output Models (Pydantic v2, strict)

Designed explicitly for compatibility with both Gemini `response_json_schema` and OpenAI-compatible `json_schema` (`strict: True`). All fields omit Python default values (`= None` / `= Field(default_factory=...)`) so every key remains in JSON schema `required` under `strict: True`:

```text
LLMMappedSection(BaseModel):  # extra="forbid"
  section_type: LLMSectionType
  heading_label: str
  heading_block_index: int | None
  body_block_indices: list[int]

LLMSectionMappingResponse(BaseModel):  # extra="forbid"
  header_block_indices: list[int]
  name_block_index: int | None
  target_role_block_index: int | None
  languages_block_index: int | None
  sections: list[LLMMappedSection]
```

### 8. `ATSWarning` (frozen dataclass)

| Field | Type | Description |
|-------|------|-------------|
| `code` | `ATSWarningCode` | Category (`table`, `multi_column_table`, `textbox`, `sidebar`, `multi_column_layout`) |
| `location` | `str` | Document part label (e.g., `"body"`, `"header"`, `"footer"`) |
| `message` | `str` | Specific actionable warning description |

### 9. `DocumentInspection` (frozen dataclass)

| Field | Type | Description |
|-------|------|-------------|
| `sample_path` | `Path` | Source sample `.docx` path |
| `blocks` | `tuple[BlockSnapshot, ...]` | Ordered paragraph snapshots across body, tables, and text boxes |
| `ats_warnings` | `tuple[ATSWarning, ...]` | Blocking ATS-safety warnings (bypassable only with `--force`) |
| `info_notices` | `tuple[str, ...]` | Non-blocking informational notices (e.g., static footer page-number text) |
| `page_margins_inches` | `dict[str, float]` | Extracted `top`, `bottom`, `left`, `right` margin summary (primary section) |
| `dominant_font` | `str \| None` | Most common font family across non-empty runs/styles |

### 10. `TemplateImportResult` (frozen dataclass)

Returned by `import_template(...)` on success (and attached to `TemplateATSBlockedError` when blocked by ATS warnings so CLI can print the full summary):

| Field | Type | Description |
|-------|------|-------------|
| `sample_path` | `Path` | Input sample path |
| `output_path` | `Path` | Target output template path |
| `mapping_mode` | `MappingMode` | `"heuristic"`, `"llm"`, or `"heuristic_fallback"` |
| `detected_sections` | `tuple[str, ...]` | Ordered labels of mapped sections (e.g., `("header", "summary", "skills", "experience", "education")`) |
| `mapped_tags` | `tuple[str, ...]` | Deduplicated ordered placeholder tag names emitted (e.g., `basics.name`, `basics.email`, `summary`, `skills`, `experience`, `education`) |
| `skipped_sections` | `tuple[str, ...]` | Unrecognized or duplicate section headings omitted |
| `ats_warnings` | `tuple[ATSWarning, ...]` | ATS-safety warnings detected |
| `warnings` | `tuple[str, ...]` | Fallback warnings, stripped-content warnings, and non-blocking notices |
| `self_check_passed` | `bool` | True when in-memory render + zero-unrendered-marker checks passed for both full example profile and minimal-optional profile |
| `wrote_output` | `bool` | True when template was atomically committed to `output_path` |
| `test_command` | `str` | Exact hint command: `uv run resume-forge render --template <output_path>` |

## State Transitions (Import Pipeline)

```mermaid
flowchart TD
    A["Validate CLI flags (--provider, --model)"] --> B["Validate sample_docx (exists, file, .docx, valid unencrypted ZIP + XML)"]
    B --> C["Resolve output_path & check overwrite (exists && !force -> exit 1)"]
    C --> D["Inspect sample in memory: extract BlockSnapshots + ATS warnings"]
    D --> E{"--provider set?"}
    E -->|No| F["Run deterministic offline heuristic mapper"]
    E -->|Yes| G["Invoke LLM provider on full unredacted blocks"]
    G -->|Valid mapping| H["Validate LLM mapping invariants"]
    G -->|Error / invalid| I["Warn + fallback to heuristic mapper"]
    H -->|Pass| J["SectionMapping ready"]
    H -->|Fail| I
    F --> J
    I --> J
    J --> K{"At least 1 canonical section?"}
    K -->|No| L["Fail exit 1 (no output written)"]
    K -->|Yes| M["Mutate cloned DOCX in memory (1 prototype per loop, strip unmapped text)"]
    M --> N["In-memory self-check: full example + minimal-optional + zero unrendered markers"]
    N -->|Fail| L
    N -->|Pass| O{"ATS warnings && !force?"}
    O -->|Yes| P["Report summary + ATS warnings, exit 1 (no output written)"]
    O -->|No| Q["Atomic write via sibling temp file + os.replace; print summary + test command; exit 0"]
```

## Placeholder Mapping Reference

Exact template tags emitted to match `TailoredResume` and `templates/build_templates.py`:

- **Header** (only detected fields emitted): `{{ basics.name }}`, `{%p if target_role %}{{ target_role }}{%p endif %}`, `{{ basics.location }}`, `{{ basics.email }}`, `{{ basics.phone }}`, `{{ basics.linkedin }}`, `{{ basics.github }}`, `{% if basics.google_play_dev %}{{ basics.google_play_dev }}{% endif %}`, `{%p if basics.languages_spoken %}Languages: {{ basics.languages_spoken | join(', ') }}{%p endif %}`
- **Summary**: `{{ summary }}`
- **Skills**: `{%p if skills %}` … `{%p for category, items in skills.items() %}` `{{ category }}: {{ items | join(', ') }}` `{%p endfor %}` … `{%p endif %}`
- **Experience**: `{%p if experience %}` … `{%p for exp in experience %}` `{{ exp.role }}`, `{{ exp.company }}`, `{{ exp.location }}`, `{{ exp.dates }}`, `{%p if exp.company_context %}{{ exp.company_context }}{%p endif %}`, `{%p for bullet in exp.bullets %}{{ bullet }}{%p endfor %}` `{%p endfor %}` … `{%p endif %}`
- **Projects**: `{%p if projects %}` … `{%p for proj in projects %}` `{{ proj.name }}`, `{{ proj.type }}`, `{% if proj.link %}{{ proj.link }}{% endif %}`, `{{ proj.summary }}`, `{% if proj.tech_stack %}{{ proj.tech_stack | join(', ') }}{% endif %}` `{%p endfor %}` … `{%p endif %}`
- **Education**: `{%p if education %}` … `{%p for edu in education %}` `{{ edu.degree }}`, `{{ edu.institution }}`, `{{ edu.location }}`, `{{ edu.dates }}` `{%p endfor %}` … `{%p endif %}`
- **Certifications**: `{%p if certifications %}` … `{%p for cert in certifications %}` `{{ cert }}` `{%p endfor %}` … `{%p endif %}`
