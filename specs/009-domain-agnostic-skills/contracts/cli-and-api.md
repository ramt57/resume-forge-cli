# Contracts: CLI & Internal Module Interfaces

**Feature**: `009-domain-agnostic-skills` | **Date**: 2026-12-19

## 1. CLI Contract (`resume-forge`)

The following commands gain one optional flag; all existing flags and behaviors remain unchanged.

| Command | New Option | Type | Default | Description |
|---------|-----------|------|---------|-------------|
| `resume-forge tailor` | `--keywords PATH` | `Path \| None` | `None` | Optional UTF-8 plain-text file with one keyword/phrase per line (`#` comments and blank lines ignored) for offline JD keyword matching. |
| `resume-forge verify` | `--keywords PATH` | `Path \| None` | `None` | Same as above; threaded into `verify_artifacts(...)`. |
| `resume-forge batch` | `--keywords PATH` | `Path \| None` | `None` | Same as above; loaded once and applied consistently to every JD in the batch. |

### Error Behavior
- If `--keywords` points to a missing path, directory, or unreadable/non-UTF-8 file, the command prints a clear error message referencing the path and exits with status code `1` before running tailoring, batch processing, or report generation.
- If `--keywords` is omitted, behavior is identical to `extra_keywords=None`.

## 2. Python Module Contracts

### `src/resume_forge/renderer.py`
- `format_skill_category(key: str) -> str`: Signature unchanged; removes `_SKILL_ACRONYMS`, `_SPECIAL_SKILL_TOKENS`, and `ci_cd` collapsing.
- `format_skill_category` is strictly pure and deterministic.

### `src/resume_forge/verifier.py`
- **New**: `load_keywords_file(path: Path) -> list[str]`
  - Raises `VerificationError` on missing path, directory, `OSError`, or `UnicodeDecodeError`.
- **Removed**: `_CURATED_TECH_KEYWORDS`.
- **Updated** (backward-compatible defaults):
  - `_build_candidate_dictionary(profile: MasterProfile | None, extra_keywords: Sequence[str] | None = None) -> dict[str, str]`
  - `extract_jd_keywords(jd_text: str, profile: MasterProfile | None = None, extra_keywords: Sequence[str] | None = None) -> list[str]`
  - `compute_keyword_coverage(tailored: TailoredResume, jd_text: str, profile: MasterProfile | None = None, extra_keywords: Sequence[str] | None = None) -> KeywordCoverageResult`
  - `verify_artifacts(..., extra_keywords: Sequence[str] | None = None) -> VerificationReport`
