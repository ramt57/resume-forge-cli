# Phase 1 Data Model: Modern ATS Template, Open-Source Documentation & CI Release Readiness

**Feature**: `006-polish-oss-release`  
**Date**: 2026-12-19  
**Spec**: [spec.md](./spec.md)

This phase makes **zero changes** to the core career profile schemas (`MasterProfile`, `TailoredResume` in `src/resume_forge/schema.py`). It introduces lightweight internal presentation/configuration models and extends `CacheFlags` backward-compatibly.

## Entities & Value Objects

### 1. `_TemplateTheme` (in `templates/build_templates.py`)

Immutable configuration describing visual presentation for a single-column ATS-safe `.docx` template variant while sharing the exact same Jinja2 / `docxtpl` placeholder contract.

| Field | Type | `classic` Value | `modern` Value |
|-------|------|-----------------|----------------|
| `name` | `str` | `"classic"` | `"modern"` |
| `font_name` | `str` | `"Calibri"` | `"Arial"` |
| `header_alignment` | `WD_ALIGN_PARAGRAPH` | `CENTER` | `LEFT` |
| `name_size_pt` | `float` | `17.0` | `18.0` |
| `name_color` | `RGBColor` | `#111111` | `#0F172A` |
| `accent_color` | `RGBColor` | `#334155` | `#1E3A5F` |
| `accent_hex` | `str` | `"CBD5E1"` | `"1E3A5F"` |
| `subtle_text_color` | `RGBColor` | `#555555` | `#475569` |
| `body_text_color` | `RGBColor` | `#111111` | `#111827` |
| `header_bottom_border_hex` | `str \| None` | `None` | `"1E3A5F"` |
| `header_bottom_border_sz` | `str` | `"0"` | `"12"` |
| `heading_size_pt` | `float` | `10.5` | `10.0` |
| `heading_border_sz` | `str` | `"4"` | `"6"` |

**Invariants**:
- Both themes use US Letter (`8.5 × 11.0 in`), `0.5 in` margins on all four sides, right-aligned date tab stop at `7.5 in`, and bullet hanging indent (`left_indent=0.22 in`, `first_line_indent=-0.14 in`).
- Zero tables, zero floating text boxes (`txbxContent`), zero multi-column sections (`<w:cols>` with `num > 1`).
- Identical Jinja2 / `docxtpl` placeholder and conditional tag structure across both themes.

### 2. `PDFStyle` & `_PDFTheme` (in `src/resume_forge/pdf.py`)

```python
PDFStyle = Literal["classic", "modern"]
VALID_PDF_STYLES: tuple[PDFStyle, ...] = ("classic", "modern")
```

| Field | Type | `classic` Value | `modern` Value |
|-------|------|-----------------|----------------|
| `name` | `PDFStyle` | `"classic"` | `"modern"` |
| `header_alignment` | `int` | `TA_CENTER` | `TA_LEFT` |
| `name_color` | `colors.Color` | `#111111` | `#0F172A` |
| `accent_color` | `colors.Color` | `#334155` | `#1E3A5F` |
| `divider_color` | `colors.Color` | `#CBD5E1` | `#1E3A5F` |
| `divider_thickness` | `float` | `0.6` | `0.9` |
| `subtle_text_color` | `colors.Color` | `#555555` | `#475569` |
| `body_text_color` | `colors.Color` | `#111111` | `#111827` |
| `header_rule_color` | `colors.Color \| None` | `None` | `#1E3A5F` |
| `header_rule_thickness` | `float` | `0.0` | `1.6` |

**Validation rules**:
- `normalize_pdf_style(value: str) -> PDFStyle`: strips whitespace, lowercases, and raises `PDFExportError` (or CLI usage error) if not in `VALID_PDF_STYLES`.
- Default value everywhere is `"classic"`.

### 3. `CacheFlags` Extension (in `src/resume_forge/cache.py`)

Existing dataclass extended backward-compatibly with a defaulted field:

| Field | Type | Default | Included in Cache Key? |
|-------|------|---------|------------------------|
| `pdf` | `bool` | `False` | Always |
| `save_json` | `bool` | `False` | Always |
| `report` | `bool` | `True` | Always |
| `pdf_style` | `str` | `"classic"` | Only when `pdf=True` (normalized lowercase, stripped) |

**Cache Key Rule**:
- When `flags.pdf` is `False`, the canonical JSON payload is unchanged (`{"pdf": false, "save_json": ..., "report": ...}`), so existing non-PDF cache keys remain identical.
- When `flags.pdf` is `True`, `"pdf_style": flags.pdf_style.strip().lower()` is added to `payload["flags"]`, so toggling between `classic` and `modern` invalidates stale cached PDFs.
- `CACHE_SCHEMA_VERSION` stays `1`; `CacheEntry` JSON structure in `.cache.json` is unchanged.

### 4. Committed Artifacts & External Contracts

| Artifact | Role | Tracked in Git? |
|----------|------|-----------------|
| `templates/ats_classic.docx` | Default single-column classic ATS template | Yes |
| `templates/ats_modern.docx` | Modern single-column accented ATS template | Yes |
| `README.md` | Open-source landing doc & CLI reference | Yes |
| `.github/workflows/ci.yml` | 2×2 OS/Python CI verification workflow | Yes |
| `data/master_profile.json`, `jds/*` (non-example), `output/*` (non-`.gitkeep`), `.env` | Personal data & secrets | No (strictly gitignored) |
