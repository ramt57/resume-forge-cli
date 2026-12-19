# Research: Domain-Agnostic Skill Formatting & Keyword Matching

**Feature**: `009-domain-agnostic-skills` | **Date**: 2026-12-19

No unresolved `NEEDS CLARIFICATION` items remain in [spec.md](./spec.md). This document captures the design decisions grounded in the existing codebase and Constitution Principles I–VI.

## 1. Universal Skill Category Formatting (`renderer.py`)

- **Decision**: Remove `_SKILL_ACRONYMS`, `_SPECIAL_SKILL_TOKENS`, `_format_skill_token()`, and `_format_skill_segment()` (including `ci`+`cd` collapsing and acronym comma-joining). Simplify `format_skill_category(key: str) -> str` to:
  1. Strip surrounding whitespace; return as-is if empty.
  2. If `"_"` is not in `stripped` and (`any(ch.isupper() for ch in stripped)` or `" "` in stripped or `"&"` in stripped), return `stripped` verbatim.
  3. Otherwise split on `"_"`, discard empty segments, convert standalone `"and"` (case-insensitive) to `"&"`, and format every other segment with `.capitalize()` (or `.title()`? Note: `"ci/cd".capitalize()` yields `"Ci/cd"`, whereas `"ci/cd".title()` yields `"Ci/Cd"` — wait: let's document both clearly! Using `tok.title()` or `tok.lower().capitalize()` — `"ci/cd".title()` turns `"ci/cd"` into `"Ci/Cd"` while `"patient".title()` gives `"Patient"` and `"o'reilly"` would capitalize after apostrophe, so for word tokens split by `_`: if `/` in token, apply `"/" .join(part.capitalize() for part in token.split("/"))`, else `token.lower().capitalize()`). That cleanly preserves `/` in `"ci/cd"` → `"Ci/Cd"` without apostrophe quirks, and matches the user clarification ("Apply Title Case to any all-lowercase key even if it contains `/`").
  4. Join formatted segments around `" & "` for standalone `"and"` tokens (avoiding leading/trailing `"&"` if `"and"` appears at the boundary).
- **Rationale**: Eliminates 100% of software/Android-specific casing tables while keeping `snake_case` → Title Case deterministic, readable, and consistent with the user's clarification.
- **Alternatives considered**:
  - Passing through lowercase keys containing `/` verbatim (rejected per Q2 clarification: user selected Option B so all-lowercase keys with `/` are Title-Cased).
  - Keeping a smaller "universal" acronym list (rejected: any built-in acronym list reintroduces domain bias and maintenance overhead).

## 2. Offline JD Keyword Extraction & Custom Keywords File (`verifier.py`)

- **Decision**:
  - Remove `_CURATED_TECH_KEYWORDS` entirely.
  - Add a helper `load_keywords_file(path: Path) -> list[str]` that:
    - Raises `VerificationError` if the path does not exist, is a directory, or cannot be read as UTF-8 text.
    - Reads line by line, strips whitespace, skips blank lines and lines starting with `#`.
    - Deduplicates case-insensitively while preserving first-seen casing and order.
  - Update `_build_candidate_dictionary(profile: MasterProfile | None, extra_keywords: Sequence[str] | None = None) -> dict[str, str]` to merge:
    1. Terms from `profile.skills_pool` values (all categories) and `profile.projects_pool[].tech_stack`.
    2. Terms from `extra_keywords` (if supplied), skipping empty strings or 1-char terms consistent with existing length guard (`len(cleaned) >= 2`).
  - Keep `extract_jd_keywords(jd_text: str, profile: MasterProfile | None = None, extra_keywords: Sequence[str] | None = None) -> list[str]` signature backward-compatible (defaulting `extra_keywords=None`).
  - Keep the 3-pass masking order:
    1. Special/slash tokens (`_SPECIAL_TOKEN_PATTERN`), masking matched spans (skipping slash tokens with stopword halves).
    2. Candidate dictionary terms (profile + `extra_keywords`), longest-first with span masking.
    3. Filtered uppercase acronyms (`_ACRONYM_PATTERN`, 2–6 chars) on remaining unmasked text, excluding `_ACRONYM_STOPWORDS` and all-digit tokens.
  - Note on `_SPECIAL_TOKEN_PATTERN`: Keep the generic slash/symbol patterns (`[A-Z]{2,5}/[A-Z]{2,5}`, `C\+\+`, `C#`, `F#`, `\.NET`, `ASP\.NET`, `PL/SQL`, `CI/CD`, `[A-Za-z][A-Za-z0-9]*\.(?:js|ts)`) intact since they are syntactic token shapes matching the user's request ("filtered uppercase acronyms (2–6 chars) and slash/special tokens (like `OSHA`, `CPR`, `HVAC`, `CDL`, `CI/CD`, `C++`)").
  - Keep `_ACRONYM_STOPWORDS` generic and domain-neutral (no profession-specific expansion needed).
  - Thread `extra_keywords: Sequence[str] | None = None` through `compute_keyword_coverage(...)` and `verify_artifacts(...)`.
- **Rationale**: Zero breaking changes for callers that pass only `jd_text` and `profile`, while cleanly enabling user-supplied keyword lists across any profession.
- **Alternatives considered**:
  - Passing `keywords_path: Path | None` directly into `extract_jd_keywords` (rejected: keeping file I/O in `load_keywords_file` keeps `extract_jd_keywords` and `compute_keyword_coverage` pure and easier to unit test).

## 3. CLI `--keywords` Option Threading (`cli.py`)

- **Decision**:
  - Add `--keywords` (`keywords: Annotated[Path | None, typer.Option("--keywords", help="...")] = None`) to `tailor`, `verify`, and `batch`.
  - Load `extra_keywords = load_keywords_file(keywords) if keywords is not None else None` once at command start (failing cleanly with `typer.Exit(code=1)` and a Rich error message referencing the path if missing/unreadable — before any LLM calls or batch loop).
  - Pass `extra_keywords=extra_keywords` to `verify_artifacts(...)` in `tailor`, `verify`, and `batch` (including every JD processed in `batch`).
- **Rationale**: Fail-fast validation before slow LLM or batch operations prevents wasted work and satisfies FR-008/FR-009.
- **Alternatives considered**:
  - Silently ignoring missing `--keywords` files (rejected: FR-009 explicitly requires failing with a clear error referencing the path).
