# Interface & Template Contracts: Phase 2 (`resume-forge render`)

**Feature**: [spec.md](../spec.md) | **Date**: 2026-12-18

## 1. CLI Contract: `resume-forge render`

```text
resume-forge render [--input PATH] [--template PATH] [--output PATH]
```

### Options & Defaults

| Option | Default | Description |
|---|---|---|
| `--input`, `-i` | `data/master_profile.json` | Path to a `MasterProfile` or `TailoredResume` JSON file |
| `--template`, `-t` | `templates/ats_classic.docx` | Path to the `.docx` `docxtpl` template file |
| `--output`, `-o` | `output/resume.docx` | Destination path for the rendered `.docx` file |

### Exit Codes & Output Guarantees

- **Exit `0`**:
  - Input JSON parsed and validated cleanly as either `MasterProfile` (converted deterministically to `TailoredResume`) or `TailoredResume`.
  - Template rendered in memory and verified to contain **zero** unrendered `{{`, `}}`, `{%`, or `%}` markers across paragraphs, tables, headers, and footers.
  - Parent directories of `--output` created if absent; valid `.docx` written to `--output`.
  - Rich confirmation message printed showing source type and output path.
- **Exit `1` (Non-zero)**:
  - Missing, unreadable, or malformed JSON input, or schema validation failure (including empty `summary_pool` on `MasterProfile`).
  - Missing, directory, unreadable, or corrupted/non-DOCX template file.
  - Template evaluation error (e.g., Jinja2 syntax or undefined-variable error).
  - Unrendered template markers (`{{` / `}}` / `{%` / `%}`) detected in rendered document buffer — `--output` is **never** created or overwritten.

## 2. Module Contract: `src/resume_forge/renderer.py`

### Public Symbols

- `class RenderError(Exception)`: Raised on conversion, template, rendering, or unrendered-marker verification failures.
- `master_profile_to_tailored(profile: MasterProfile) -> TailoredResume`:
  - Pure deterministic mapping; raises `RenderError` if `profile.summary_pool` is empty.
- `load_resume_input(path: Path) -> tuple[TailoredResume, Literal["master_profile", "tailored_resume"]]`:
  - Reads UTF-8 JSON from `path`, detects `MasterProfile` vs. `TailoredResume`, validates strictly with Pydantic v2, converts if needed, and raises `RenderError` with formatted field-level diagnostics on failure.
- `find_unrendered_markers(doc_bytes: bytes) -> list[str]`:
  - Scans rendered `.docx` XML content (paragraphs, tables, headers, footers) for `{{`, `}}`, `{%`, `%}` substrings/tags and returns any matched marker snippets.
- `render_resume(resume: TailoredResume, template_path: Path, output_path: Path) -> Path`:
  - Validates `template_path`, renders `resume` using `docxtpl.DocxTemplate` into an in-memory `BytesIO` buffer, verifies `find_unrendered_markers(...)` is empty (raising `RenderError` before touching `output_path`), creates `output_path.parent`, writes bytes, and returns `output_path`.

## 3. Template Contract: `templates/build_templates.py` → `templates/ats_classic.docx`

### Layout & Typography Invariants (ATS-Safe)

- **Layout**: Single-column flow only. Zero tables (`len(doc.tables) == 0`), zero floating text boxes (`w:txbxContent`), zero drawing shapes/sidebars.
- **Page Margins**: `0.5` inches on top, bottom, left, and right (`Inches(0.5)`).
- **Typography**: `Calibri` sans-serif family; body text `10 pt` or `10.5 pt`; candidate name prominent bold header (`16–18 pt`), optional `target_role` subtitle (`11 pt`), bold uppercase/title section headings (`10.5–11 pt`) with subtle XML bottom border (`w:pBdr` `w:bottom`).

### Section & Placeholder Bindings (`TailoredResume`)

1. **Header Block**:
   - `{{ basics.name }}`
   - Optional subtitle when `target_role`: `{%p if target_role %}{{ target_role }}{%p endif %}`
   - Contact line: `{{ basics.location }}` | `{{ basics.email }}` | `{{ basics.phone }}`
   - Links line: `{{ basics.linkedin }}` | `{{ basics.github }}`{% if basics.google_play_dev %} | `{{ basics.google_play_dev }}`{% endif %}
   - Optional languages line: `{%p if basics.languages_spoken %}Languages: {{ basics.languages_spoken | join(', ') }}{%p endif %}`
2. **Summary**:
   - Bold heading (`SUMMARY`) + `{{ summary }}`
3. **Skills** (`{%p if skills %}`):
   - Bold heading (`SKILLS`)
   - `{%p for category, items in skills.items() %}` → **{{ category }}**: `{{ items | join(', ') }}`
4. **Experience** (`{%p if experience %}`):
   - Bold heading (`EXPERIENCE`)
   - `{%p for exp in experience %}` → Role, Company (with optional `({{ exp.company_context }})`), Location, Dates + bullet list (`{%p for bullet in exp.bullets %}` → `List Bullet` paragraph `{{ bullet }}`)
5. **Projects** (`{%p if projects %}`):
   - Bold heading (`PROJECTS`)
   - `{%p for proj in projects %}` → `{{ proj.name }}` (`{{ proj.type }}`){% if proj.link %} | `{{ proj.link }}`{% endif %}, `{{ proj.summary }}`, optional `Tech: {{ proj.tech_stack | join(', ') }}`
6. **Education** (`{%p if education %}`):
   - Bold heading (`EDUCATION`)
   - `{%p for edu in education %}` → `{{ edu.degree }}` — `{{ edu.institution }}`, `{{ edu.location }}` (`{{ edu.dates }}`)
7. **Certifications** (`{%p if certifications %}`):
   - Bold heading (`CERTIFICATIONS`)
   - `{%p for cert in certifications %}` → `List Bullet` paragraph `{{ cert }}`
