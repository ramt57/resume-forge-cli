# Interface Contracts: `import-template` CLI & Importer API

**Feature**: `007-docx-template-importer`
**Date**: 2026-12-19
**Spec**: [spec.md](./spec.md)

## 1. CLI Contract: `resume-forge import-template`

```text
resume-forge import-template <sample_docx> [OPTIONS]
```

### Positional Argument

| Argument | Type | Required | Rules |
|----------|------|----------|-------|
| `sample_docx` | `Path` | Yes | Must exist, be a regular file, have `.docx` extension (case-insensitive), be readable, non-empty, unencrypted, and a valid `.docx` ZIP archive with valid `word/document.xml`. Otherwise exit code `1`. |

### Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `-o`, `--output` | `Path \| None` | `templates/<sample_stem>.docx` | Destination path for the validated template `.docx`. Parent directories are created only when committing the validated output atomically. |
| `-p`, `--provider` | `str \| None` | `None` | Optional LLM provider (`local` or `gemini`, case-insensitive). When omitted, runs deterministic offline heuristic mode with zero LLM calls. When provided, always invokes the selected provider to classify full document structure, falling back cleanly to heuristic mapping on error/invalid output. |
| `-m`, `--model` | `str \| None` | `None` | Optional model override passed to `create_provider` when `--provider` is set. Passing `--model` without `--provider` exits with code `1`. |
| `--force` | `bool` | `False` | Allows overwriting an existing output file and writing despite ATS-safety warnings. Does NOT bypass invalid input files, zero-section detection failure, or failing render/unrendered-marker self-checks. |

### Exit Codes

| Code | Meaning |
|------|---------|
| `0` | Template generated, passed in-memory self-check (full example + minimal-optional + zero unrendered markers), and written atomically. (ATS warnings may still be printed if `--force` was used.) |
| `1` | Validation error (invalid `--provider`, `--model` without `--provider`, missing/directory/non-`.docx`/encrypted/corrupt sample), existing output without `--force`, zero recognizable sections, failing render/unrendered-marker self-check (even with `--force`), missing example profile, or ATS-safety warnings without `--force`. |

### Terminal Output Contract (Rich)

On success (exit `0`), prints a concise Rich summary containing:
1. Input path, output path, and mapping mode (`Offline Heuristic`, `LLM-Assisted`, or `Offline Heuristic (LLM fallback)`).
2. Detected sections (ordered labels only — never raw personal sample text).
3. Mapped Jinja2 placeholders/tags.
4. Skipped/unrecognized section labels (if any).
5. ATS-safety warnings panel (if any, prominently highlighted when `--force` permitted writing) plus any fallback or stripped-content warnings / informational notices.
6. Self-check status (`PASS` — example profile + minimal-optional render, `0` unrendered markers).
7. Exact next-step test command:
   ```text
   uv run resume-forge render --template <output>
   ```
   (Plus a brief note reminding users not to commit templates containing personal info to tracked `templates/` paths if they overrode warnings.)

On ATS-blocked failure (exit `1`, without `--force`):
- Displays detected sections, mapped tags, skipped sections (if any), and the ATS-safety warnings panel explaining why nothing was written and that `--force` can override ATS warnings (while keeping existing output untouched).

On all other errors (exit `1`):
- Prints a concise `[bold red]Import failed:[/bold red] <reason>` message with actionable guidance and leaves zero stray temp files or empty output directories.

---

## 2. Python Module Contract: `src/resume_forge/template_importer.py`

### Exceptions

- `TemplateImportError(Exception)`: Base error for invalid inputs, overwrite refusal, zero recognizable sections, missing example profile, or failed self-check.
- `TemplateATSBlockedError(TemplateImportError)`: Raised when self-check passes but blocking ATS warnings exist and `force=False`; exposes `.result: TemplateImportResult` so the CLI can render the full summary and warnings.

### Primary Entrypoints

```python
def inspect_sample_docx(sample_path: Path) -> DocumentInspection: ...
def detect_section_mapping(inspection: DocumentInspection) -> SectionMapping: ...
def detect_section_mapping_with_llm(
    inspection: DocumentInspection,
    provider: LLMProvider,
) -> tuple[SectionMapping, str | None]: ...
def build_template_bytes(
    sample_path: Path,
    mapping: SectionMapping,
    inspection: DocumentInspection,
) -> tuple[bytes, tuple[str, ...], tuple[str, ...], int]: ...
# Returns: (template_bytes, detected_sections, mapped_tags, stripped_unmapped_blocks)
# where `stripped_unmapped_blocks` is the exact count of unmapped/duplicate blocks removed.
def self_check_template_bytes(
    template_bytes: bytes,
    example_profile: MasterProfile | None = None,
) -> None: ...
def import_template(
    sample_path: Path,
    output_path: Path | None = None,
    *,
    provider: str | None = None,
    model: str | None = None,
    force: bool = False,
    llm_provider: LLMProvider | None = None,
    example_profile_path: Path | None = None,
) -> TemplateImportResult: ...
```

### Key Behavioral Guarantees

- **Read-only sample handling**: `sample_path` is never modified.
- **No external binaries & no PDF auto-conversion**: Pure Python + installed dependencies (`python-docx`, `docxtpl`, `jinja2`, `pydantic`, stdlib).
- **Zero live calls by default**: When `provider is None` and `llm_provider is None`, zero calls to `create_provider` or network occur.
- **Optional `--provider` normalization**: Trimmed lowercase, validated strictly against `SUPPORTED_PROVIDERS` (`"local"`, `"gemini"`). `model` without `provider` (and without `llm_provider`) raises `TemplateImportError`.
- **Fail-safe atomic commit**: Output is written via sibling temp file + `flush` + `os.fsync` + `os.replace`, only after self-check passes and policy checks allow writing.
- **Backward compatibility**: Zero modifications to `templates/ats_classic.docx`, `templates/ats_modern.docx`, `templates/build_templates.py`, or existing CLI commands.

---

## 3. README Documentation Contract

Updates to root `README.md`:
1. Under `## CLI Command Reference`, add `### import-template` covering:
   - Positional `<sample_docx>` argument
   - Key flags: `--output/-o`, `--provider/-p`, `--model/-m`, `--force`
   - Copy-paste offline and `--output` usage examples
   - Brief note that default mode is offline heuristic, `--provider` sends sample text to the chosen backend (`local` or `gemini`) with heuristic fallback, and `--force` allows overwriting existing files or writing despite ATS warnings.
2. Under `## Templates`, add `### Create Your Own Template` listing all 8 top-level Jinja2 placeholders:
   - `basics`, `target_role`, `summary`, `skills`, `experience`, `projects`, `education`, `certifications`
   - Pointing users to `uv run resume-forge import-template <sample_docx>`.
