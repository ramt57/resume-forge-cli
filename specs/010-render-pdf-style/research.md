# Research: Add PDF Export and Style Selection to Render Command

## Decision 1: Reuse existing `normalize_pdf_style` and `render_resume_pdf`

- **Decision**: Import and reuse `normalize_pdf_style` and `render_resume_pdf` from `resume_forge.pdf` inside the `render` command in `src/resume_forge/cli.py`.
- **Rationale**: Both `tailor` and `batch` already validate `--style` using `normalize_pdf_style(style)` (raising `PDFExportError` on invalid values) and export PDFs via `render_resume_pdf(resume, pdf_path, style=resolved_style)`. In `render`, `load_resume_input(input_path)` already returns a normalized `TailoredResume`, so it can be passed straight into `render_resume_pdf` with zero conversion code added.
- **Alternatives considered**:
  - Using `typer.Option(..., case_sensitive=False)` with a `Literal` or `Enum`: rejected because `tailor` and `batch` use `str` + `normalize_pdf_style` so invalid values raise `PDFExportError` and exit with code `1` (rather than Typer's default exit code `2`).
  - Writing a separate PDF export code path for `render`: rejected because it duplicates logic and violates deterministic parity across commands.

## Decision 2: Validate `--style` before rendering `.docx`

- **Decision**: Call `normalize_pdf_style(style)` at the start of `render` before calling `load_resume_input` or `render_resume`, catching `PDFExportError`, printing `[bold red]Render failed:[/bold red] {exc}`, and exiting with code `1`.
- **Rationale**: Matches `tailor` and `batch`, fails fast even when `--pdf` is omitted, and avoids writing a `.docx` file when the user passes an invalid `--style`.
- **Alternatives considered**:
  - Only validating `--style` when `--pdf` is `True`: rejected because `tailor` and `batch` always validate `--style` up front and FR-003 requires matching behavior.

## Decision 3: Output path and confirmation message format

- **Decision**: Compute the PDF destination as `output_path.with_suffix(".pdf")`, call `render_resume_pdf(resume, pdf_target, style=resolved_style)`, and include `PDF: [cyan]{pdf_result.output_path}[/cyan] ({page_label})` in the Rich confirmation line using ASCII `->` (no Unicode `→`).
- **Rationale**: Matches the user request and `tailor`'s confirmation pattern while surfacing the `page_count` returned by `PDFExportResult`. Using `1 page` vs `N pages` keeps output readable.
- **Alternatives considered**:
  - Printing a separate line for PDF output: either works, and appending `(PDF: <path>, <n> page[s])` matches `tailor`'s compact single-line summary format.

## Decision 4: Documentation and offline test coverage

- **Decision**: Add a brief note in `README.md` documenting `--pdf` and `--style classic|modern` on `render`, and add an offline `CliRunner` test in `tests/test_cli.py` invoking `render --input data/master_profile.example.json --output <tmp>/out.docx --pdf --style modern` asserting exit code `0` and existence of both `out.docx` and `out.pdf`.
- **Rationale**: Directly fulfills FR-006 and FR-007 while keeping tests fast and 100% offline.
- **Alternatives considered**:
  - Mocking `render_resume_pdf`: rejected because ReportLab runs locally in milliseconds and an end-to-end offline test verifies actual PDF creation.
