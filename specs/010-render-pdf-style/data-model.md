# Data Model: Add PDF Export and Style Selection to Render Command

This feature introduces no new persistent schemas or data models. It reuses existing domain types directly.

## Reused Entities

- **`TailoredResume`** (`src/resume_forge/schema.py`): Normalized resume structure already returned by `load_resume_input(input_path)` in `src/resume_forge/renderer.py`. Accepted directly by both `render_resume` and `render_resume_pdf`.
- **`PDFStyle`** (`src/resume_forge/pdf.py`): Literal type accepting `"classic"` or `"modern"`. Validated by `normalize_pdf_style(style: str) -> PDFStyle`, which raises `PDFExportError` on unsupported values.
- **`PDFExportResult`** (`src/resume_forge/pdf.py`): Returned by `render_resume_pdf(...)` with:
  - `output_path: Path` — path of the generated `.pdf` file.
  - `page_count: int` — number of rendered pages (`>= 1`).
- **`PDFExportError`** (`src/resume_forge/pdf.py`): Raised on invalid `--style` or PDF generation/write failures; mapped to CLI exit code `1`.

## Validation Rules

- `--style` MUST normalize to `"classic"` or `"modern"` (default `"classic"`). Any other value MUST fail cleanly with exit code `1`.
- `--pdf` is a boolean flag defaulting to `False`.
- PDF destination path is derived deterministically as `output_path.with_suffix(".pdf")`.
