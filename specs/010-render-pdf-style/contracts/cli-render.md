# CLI Contract: `resume-forge render`

## Command Signature

```text
resume-forge render [OPTIONS]
```

## Options (added / relevant)

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `--input`, `-i` | `Path` | `data/master_profile.json` | Path to a `MasterProfile` or `TailoredResume` JSON file (existing). |
| `--template`, `-t` | `Path` | `templates/base_template.docx` | Path to the `.docx` template file (existing). |
| `--output`, `-o` | `Path` | `output/Resume.docx` | Destination path for the rendered `.docx` resume (existing). |
| `--pdf` | `bool` flag | `False` | Also export an ATS-safe `.pdf` alongside the `.docx` at `output_path.with_suffix(".pdf")`. |
| `--style` | `str` (`classic` \| `modern`) | `"classic"` | Visual style passed to the PDF exporter. Validated up front via `normalize_pdf_style`. |

## Behavior & Exit Codes

- **Exit 0**:
  - Without `--pdf`: writes only the `.docx` file; prints ASCII-safe confirmation (`Rendered <source> for <name> -> <docx_path>`).
  - With `--pdf`: writes both `<output_path>` and `<output_path.with_suffix(".pdf")>`; prints ASCII-safe confirmation including the PDF path and page count (no `→` glyph).
- **Exit 1**:
  - Invalid `--style` value (raises `PDFExportError` before rendering `.docx`).
  - Missing/invalid input or template (`RenderError`).
  - PDF generation/write failure (`PDFExportError`).

## Example Output (with `--pdf`)

```text
Rendered MasterProfile for Alex Rivera -> /tmp/out.docx (PDF: /tmp/out.pdf, 1 page)
```
