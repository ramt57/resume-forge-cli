# Research & Design Decisions: Phase 4 Quality Gate, Verifier & Pure-Python PDF Export

## Decision 1: Pure-Python PDF Generation with ReportLab

- **Decision**: Use `reportlab>=4.2.0` (`SimpleDocTemplate` + `Paragraph` + custom `RightAlignedRowFlowable`) in `src/resume_forge/pdf.py` to render `TailoredResume` directly to a US Letter (`8.5 × 11 in`) single-column ATS-safe PDF with `0.5 in` margins.
- **Rationale**: Eliminates all external OS binary dependencies (no LibreOffice / `soffice`, no wkhtmltopdf, no WeasyPrint GTK/Pango runtime). Works identically on macOS, Linux, Windows, and CI test runners. Mirrors every visual constant from `templates/build_templates.py`:
  - Colors: `#111111` (dark text / name), `#334155` (muted navy headings / target role / dates), `#555555` (subtle gray contact & company context), `#CBD5E1` (heading bottom divider rule, 0.5 pt).
  - Typography: Built-in PDF Type 1 fonts (`Helvetica`, `Helvetica-Bold`, `Helvetica-Oblique`) so zero external font files are needed and PDF output is fully deterministic across machines.
  - Header: Centered name (17 pt bold), optional target role (10.5 pt bold `#334155`), contact line (9 pt `#555555`), links line (9 pt `#555555`), optional languages line (9 pt `#555555`).
  - Skills: Bold formatted labels produced by reusing `resume_forge.renderer.format_skill_category()`, followed by comma-joined skill items.
  - Right-aligned dates (Experience & Education): Custom single-line `Flowable` (`RightAlignedRowFlowable`) that wraps the left-hand role/degree text if needed and draws the date right-aligned at `7.5 in` on the first baseline—replicating a Word tab stop **without** multi-column PDF tables or text boxes (strictly preserving Constitution Principle V and linear ATS text reading order).
  - Bullet hanging indents: `leftIndent=0.22*inch`, `bulletIndent=0.08*inch`, `spaceAfter=2.5` pt, matching `ats_classic.docx`'s `left_indent=0.22 in` and `first_line_indent=-0.14 in`.
  - XML escaping: Always escape dynamic text with `xml.sax.saxutils.escape()` before passing into ReportLab `Paragraph` markup so characters like `&`, `<`, or `>` (e.g., `AT&T`, `<20ms`) never break PDF rendering.
- **Alternatives considered**:
  - LibreOffice headless (`soffice`): Rejected explicitly by user during clarification; requires a large external OS binary and fails on machines without it.
  - WeasyPrint: Requires Cairo/Pango/GLib native libraries on macOS/Windows.
  - ReportLab `Table` for date alignment: Rejected because multi-column table primitives risk breaking strict ATS parsers and violate Constitution Principle V.

## Decision 2: Pure-Python PDF Page Counting with `pypdf`

- **Decision**: Add `pypdf>=5.0.0` (pure Python, zero native deps) and expose `count_pdf_pages(pdf_path: Path) -> int` in `src/resume_forge/pdf.py`. During `render_resume_pdf()`, return the exact page count using `pypdf` (or ReportLab's rendered page counter cross-checked directly—using ReportLab's `doc.page` / `onPage` callback inside `render_resume_pdf()` directly gives the count of generated pages, and `count_pdf_pages()` uses `pypdf.PdfReader` for arbitrary existing PDFs passed to `resume-forge verify --pdf`).
- **Rationale**: `pypdf` handles compressed PDF 1.5+ object streams accurately (unlike brittle regex `/Type /Page` scanning), has zero native dependencies, and also lets unit tests in `test_pdf.py` extract text from generated PDFs to verify content ordering, headers, skills, and dates.
- **Alternatives considered**:
  - Regex counting `/Type\s*/Page\b`: Fails on compressed object streams and PDF comments/metadata strings.
  - `pypdfium2`: Bundles native C++ PDFium binaries; heavier than needed when only page count and test text extraction are required.

## Decision 3: Location-Aware DOCX Template-Tag Inspection

- **Decision**: Reuse the existing XML scanning constants and paragraph `<w:t>`-concatenation logic in `src/resume_forge/renderer.py` by extracting a small helper `find_unrendered_marker_locations(doc_bytes: bytes) -> list[tuple[str, str]]` (returning `(part_name, marker_token)` pairs for `word/(document\d*|header\d*|footer\d*|footnotes\d*|endnotes\d*).xml`), while keeping `find_unrendered_markers(doc_bytes) -> list[str]` intact with unchanged behavior.
- **Rationale**: Guarantees split-run detection across body paragraphs, table cells, headers, footers, footnotes, and endnotes with zero duplicated XML-parsing code. `verifier.py` adds a clean file-path wrapper `check_template_tags(docx_path: Path)` that converts XML part names into readable location labels (e.g., `body (word/document.xml)`, `header (word/header1.xml)`, `footer (word/footer1.xml)`).
- **Alternatives considered**:
  - Using `python-docx` `doc.paragraphs` only: Misses headers, footers, nested tables, and split XML runs inside complex documents.
  - Duplicating XML zip parsing inside `verifier.py`: Creates unnecessary drift from `renderer.py`.

## Decision 4: Anti-Hallucination Grounding Semantics

- **Decision**: Implement `check_grounding(tailored: TailoredResume, profile: MasterProfile) -> list[GroundingIssue]` enforcing:
  1. `basics`: Compare every canonical field defined on `TailoredBasics.model_fields` verbatim against `MasterProfile.basics` (normalized URL/string values as Pydantic parses them; ignoring any extra keys allowed on `MasterProfile.basics`). Emit exact path `basics.<field>` on mismatch.
  2. `experience`: Build the set of valid `(company.strip(), role.strip(), dates.strip())` tuples from `MasterProfile.experience_pool`. For each `tailored.experience[i]`, assert its trimmed tuple is in that set. On failure, emit specific diagnostic path(s)—if the company matches a source entry, pinpoint which of `role` or `dates` drifted (e.g., `experience[0].dates`); otherwise report `experience[0].company` (along with the full tuple found).
  3. `education`: Build the set of valid `(degree.strip(), institution.strip())` tuples from `MasterProfile.education`. For each `tailored.education[i]`, verify exact tuple membership; report `education[i].degree` or `education[i].institution` with mismatched value.
  4. `certifications`: Build the set of trimmed certification strings from `MasterProfile.certifications`. For each `tailored.certifications[i]`, verify membership; report `certifications[i]` with mismatched value.
- **Rationale**: Tuple-level matching guarantees a tailored experience entry cannot mix `company` from Role A with `dates` or `role` from Role B, while exact field-path diagnostics immediately pinpoint what drifted. Trimming avoids false failures from stray whitespace while rejecting any altered text, dates, titles, or credentials.
- **Alternatives considered**:
  - Fuzzy matching (Levenshtein / similarity ratio): Rejected because minor date changes (`2022–2024` vs `2021–2024`) or altered job titles would silently pass, violating Constitution Principle III.
  - Checking each field (`company`, `role`, `dates`) against independent sets: Rejected because it allows cross-role mixing.

## Decision 5: Hybrid Offline JD Keyword Extraction & Matching

- **Decision**: Implement deterministic, offline keyword extraction in `src/resume_forge/verifier.py`:
  1. **Sources combined (deduplicated case-insensitively)**:
     - A curated offline dictionary of common software/data/cloud/mobile/architecture/methodology skills and technologies (including multi-word terms like `Jetpack Compose`, `Clean Architecture`, `System Design`, `Unit Testing`, `Machine Learning`, `REST API`, `CI/CD`).
     - All skill items from `MasterProfile.skills_pool` values and `MasterProfile.projects_pool` `tech_stack` items (when a `MasterProfile` is available).
     - Targeted regex token patterns capturing technical identifiers not in the dictionary: symbols (`C++`, `C#`, `.NET`, `F#`, `PL/SQL`), dotted/hyphenated tech names (`Node.js`, `Next.js`, `React.js`, `CI/CD`, `gRPC`, `k8s`, `v2`-style identifiers excluded via filters), and uppercase acronyms (2–6 chars filtered against a compact English non-tech stopword set like `US`, `UK`, `OR`, `AND`, `THE`, `FOR`, `NOT`, `ALL`, `ARE`, `WHO`, `YOU`, `OUR`, `ITS`, `WITH`, `FROM`, `MUST`, `WILL`, `REQ`, `GPA`, `E.G`, `I.E`, `AM`, `PM`, `EST`, `PST`, `UTC`, `B.S`, `M.S`, `PH.D`, `HR`, `CEO`, `CTO`, `VP`).
  2. **Boundary-safe matching**: Use punctuation-aware lookaround boundaries `(?<![A-Za-z0-9_+#])...(?![A-Za-z0-9_+#])` (allowing `.` only inside tokens like `.NET` or `Node.js`, and rejecting `Go` inside `good` or `Java` inside `JavaScript`, and normalizing whitespace/hyphens for multi-word terms).
  3. **Canonical resume haystack**: Concatenate `tailored.summary`, all `tailored.skills` items (and category names), all `tailored.experience` `bullets` (and `role`), and all `tailored.projects` (`name`, `summary`, `tech_stack`).
  4. **Coverage calculation**: `round((len(matched) / len(jd_keywords)) * 100.0, 1)` when `jd_keywords` is non-empty; `None` (displayed as `N/A`) when `jd_keywords` is empty.
- **Rationale**: Zero external NLP model or network dependency; catches both profile-known skills and JD-required skills absent from the candidate's profile; handles `C++`, `C#`, `.NET`, `Node.js`, `CI/CD`, and multi-word frameworks cleanly without substring false positives.
- **Alternatives considered**:
  - LLM-based keyword extraction: Rejected because it violates offline determinism, adds latency/cost, and would break `verify` without an LLM.
  - Pure `MasterProfile`-only matching: Rejected because it can never surface JD technologies missing from the candidate's profile.

## Decision 6: Report Path Derivation & Atomic Summary Behavior

- **Decision**: Compute the Markdown report path cleanly for multi-dot filenames using:
  `output_path.with_name(f"{output_path.stem}_report.md")`
  (Note: `Path("output/acme.sr.android.resume.docx").stem` is `"acme.sr.android.resume"`, so `.with_name(f"{path.stem}_report.md")` produces `output/acme.sr.android.resume_report.md`—never truncating at the first dot!)
- **Rationale**: Cleanly handles single-dot and multi-dot filenames across macOS/Linux/Windows using standard `pathlib.Path`.
- **Execution order in `tailor`**:
  1. Validate profile, load JD, create LLM provider, tailor resume, render `.docx`.
  2. If `--save-json`, write `<output_stem>.json`.
  3. If `--pdf`, render `<output_stem>.pdf` via `src/resume_forge/pdf.py` (catching `PDFExportError` gracefully, reporting error, exiting non-zero).
  4. Run quality gate (`verify_artifacts(...)`) on `tailored`, `profile`, `rendered_path`, `jd_text`, optional `pdf_path`.
  5. If `--report` (default `True`), write `<output_stem>_report.md`.
  6. Print compact Rich pass/fail summary table.
  7. Exit non-zero if grounding failed, template-tag check failed, PDF export errored, or (`--strict` and `pdf_page_count > 1`).

## Decision 7: Standalone `verify` Behavior & Sibling Discovery

- **Decision**:
  - Input `.json` → load as `TailoredResume` (rejecting raw `MasterProfile` with a clear message or validating via `TailoredResume.model_validate`). Check for sibling `<stem>.docx` in the same directory to automatically run template-tag inspection; otherwise mark template tags as `SKIP`. Load `MasterProfile` from `--profile/-i` (default `data/master_profile.json`) for grounding.
  - Input `.docx` → run template-tag inspection directly on the file. Check for sibling `<stem>.json` in the same directory; if found, load as `TailoredResume` and run grounding (using `--profile/-i`) and optional `--jd` keyword coverage; if no sibling `.json` exists, mark grounding and keyword coverage as `SKIP` (explicitly NOT silently passed).
  - Optional `--pdf <pdf_path>` → verify file exists and is readable, call `count_pdf_pages()`, emit `PASS` (`== 1` page) or `WARN` (`> 1` page, elevated to `FAIL` under `--strict`).
  - Optional `--report/--no-report` (default `False` on `verify`) → when enabled, writes `<input_stem>_report.md` alongside the verified input.
  - Never imports or calls any LLM provider or network client.
