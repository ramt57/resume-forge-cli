# Data Model: Phase 4 Quality Gate, Verifier & PDF Export

All verification result structures live as lightweight immutable Python dataclasses (or Pydantic models where serialized) in `src/resume_forge/verifier.py` and `src/resume_forge/pdf.py`. No changes are required to `src/resume_forge/schema.py` (`MasterProfile` and `TailoredResume` remain unchanged).

## Status Vocabulary

`CheckStatus = Literal["PASS", "WARN", "FAIL", "SKIP"]`

| Status | Meaning | Blocking Exit Code? |
|--------|---------|---------------------|
| `PASS` | Check ran and satisfied its requirement | No (`0`) |
| `WARN` | Check ran and flagged a non-blocking concern (e.g., PDF > 1 page without `--strict`) | No (`0`) |
| `FAIL` | Blocking failure (grounding mismatch, unrendered template tag, PDF > 1 page with `--strict`, PDF export failure) | Yes (`1`) |
| `SKIP` | Check did not run (e.g., no `--pdf`, no `--jd`, or standalone `.docx` without sibling `.json`) | No (`0`, even under `--strict`) |

## Entities

### `GroundingIssue` (`verifier.py`)
Single factual mismatch between `TailoredResume` and `MasterProfile`.
- `field_path: str` — Exact dot/index path (e.g., `basics.phone`, `experience[0].dates`, `education[1].degree`, `certifications[0]`).
- `expected: str` — Concise description of the source constraint or expected value from `MasterProfile`.
- `actual: str` — Mismatched value found in `TailoredResume`.

### `TemplateMarkerIssue` (`verifier.py`)
Single unrendered Jinja2 marker detected in a `.docx` archive.
- `part: str` — Archive XML part name (e.g., `word/document.xml`, `word/header1.xml`, `word/footer1.xml`).
- `location: str` — Human-readable region label (`body`, `header`, `footer`, `footnotes`, `endnotes`).
- `marker: str` — Matched marker token (`{{ ... }}`, `{% ... %}`, or stray `{{`, `}}`, `{%`, `%}`).

### `KeywordCoverageResult` (`verifier.py`)
Outcome of offline hybrid JD keyword coverage analysis.
- `jd_keywords: list[str]` — Sorted, deduplicated display-cased keywords extracted from the job description.
- `matched_keywords: list[str]` — Subset present in the `TailoredResume` text (skills, summary, experience bullets/roles, projects).
- `missing_keywords: list[str]` — Subset absent from the `TailoredResume` text.
- `coverage_percent: float | None` — `round(len(matched) / len(jd_keywords) * 100.0, 1)`, or `None` when `jd_keywords` is empty (rendered as `N/A`).

### `PDFExportResult` (`pdf.py`)
Outcome of pure-Python PDF rendering via `reportlab`.
- `output_path: Path` — Destination path of the written `.pdf` file.
- `page_count: int` — Positive integer page count measured directly on the generated PDF.

### `PDFExportError` (`pdf.py`)
Exception raised on invalid destination paths, unwritable directories, corrupt/unreadable PDF files during `count_pdf_pages()`, or ReportLab rendering failures.

### `VerificationReport` (`verifier.py`)
Aggregate outcome of the quality gate consumed by both the Rich CLI summary table and the Markdown report writer.
- `resume_name: str | None` — Candidate name when structured `TailoredResume` is available.
- `target_path: Path` — Primary resume artifact path (`.docx` or `.json`).
- `docx_path: Path | None` — `.docx` inspected for template markers, if any.
- `pdf_path: Path | None` — `.pdf` inspected/generated, if any.
- `jd_path: Path | None` — Job description path analyzed, if any.
- `strict: bool` — Whether `--strict` mode elevated `page_count > 1` to `FAIL`.
- `grounding_status: CheckStatus` — `PASS`, `FAIL`, or `SKIP`.
- `grounding_issues: list[GroundingIssue]` — Empty when `PASS` or `SKIP`.
- `template_status: CheckStatus` — `PASS`, `FAIL`, or `SKIP`.
- `template_issues: list[TemplateMarkerIssue]` — Empty when `PASS` or `SKIP`.
- `keyword_status: CheckStatus` — `"PASS"` whenever a JD was supplied and analyzed (including 0-keyword JDs, which report details `N/A (0 keywords)`), or `"SKIP"` unambiguously when no JD was supplied (or standalone `.docx` had no sibling `.json`).
- `keyword_coverage: KeywordCoverageResult | None` — Present when JD analysis ran.
- `pdf_status: CheckStatus` — `PASS` (1 page), `WARN` (>1 page, non-strict), `FAIL` (>1 page, strict), or `SKIP`.
- `pdf_page_count: int | None` — Positive integer when a PDF was generated or verified.
- `warnings: list[str]` — Human-readable warning messages (e.g., `"PDF is 2 pages (recommended: 1 page)."`).

**Computed properties on `VerificationReport`**:
- `has_failures: bool` — `True` if any of `grounding_status`, `template_status`, or `pdf_status` equals `"FAIL"`.
- `overall_status: CheckStatus` — `"FAIL"` if `has_failures`, else `"WARN"` if any check is `"WARN"`, else `"PASS"`.
- `exit_code: int` — `1` if `has_failures` else `0`.

## Helper Contracts

- `report_path_for(output_path: Path) -> Path`: Returns `output_path.with_name(f"{output_path.stem}_report.md")`.
- `write_markdown_report(report: VerificationReport, report_path: Path) -> Path`: Creates parent directories and writes UTF-8 Markdown report summarizing overall status, check table, grounding issues, template marker findings, PDF page count, and matched/missing JD keywords.
