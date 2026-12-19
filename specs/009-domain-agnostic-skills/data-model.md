# Data Model: Domain-Agnostic Skill Formatting & Keyword Matching

**Feature**: `009-domain-agnostic-skills` | **Date**: 2026-12-19

This feature does **not** modify `MasterProfile`, `TailoredResume`, or any persisted JSON schema. All changes operate on transient in-memory structures and an optional plain-text input file.

## Entities & Value Objects

### 1. Skill Category Label (Derived Display String)
- **Source**: Key in `MasterProfile.skills_pool` or `TailoredResume.skills` (`dict[str, list[str]]`).
- **Rules**:
  - Whitespace trimmed; empty string returned unchanged.
  - Pre-cased passthrough: if key has no `_` AND contains at least one uppercase letter, space, or `&`, return verbatim.
  - Otherwise (`snake_case` or all-lowercase single segment, including keys with `/`): split on `_`, ignore empty parts, replace standalone `and` (case-insensitive) with `&`, capitalize each word segment (for `/` inside a segment, capitalize each slash-separated part while preserving `/`), join adjacent non-`and` tokens with spaces and `&`-separated groups with `" & "`.
- **Examples**:
  - `"electrical_systems"` → `"Electrical Systems"`
  - `"patient_care_and_triage"` → `"Patient Care & Triage"`
  - `"HVAC"` → `"HVAC"`
  - `"iOS"` → `"iOS"`
  - `"OSHA Compliance"` → `"OSHA Compliance"`
  - `"CI/CD"` → `"CI/CD"`
  - `"ci/cd"` → `"Ci/Cd"`
  - `"sql_and_apis"` → `"Sql & Apis"`

### 2. Custom Keywords File (Optional Plain-Text Input)
- **Format**: UTF-8 encoded text file, one keyword or phrase per line.
- **Parsing Rules** (`load_keywords_file(path: Path) -> list[str]`):
  - Must exist, be a regular file (not a directory), and decode as UTF-8.
  - Each line is stripped of leading/trailing whitespace.
  - Empty lines and lines starting with `#` are skipped.
  - Terms are deduplicated case-insensitively while preserving first-seen display casing and order.
  - An empty or comment-only file returns `[]` without error.
- **Error Handling**: Missing file, directory path, `OSError`, or `UnicodeDecodeError` raises `VerificationError` with a message containing the path.

### 3. Candidate Keyword Dictionary (`dict[str, str]`)
- **Shape**: Maps `term.lower()` → display casing string.
- **Sources** (in precedence order via `setdefault`):
  1. `profile.skills_pool` values (all categories), trimmed, `len >= 2`.
  2. `profile.projects_pool[].tech_stack` items, trimmed, `len >= 2`.
  3. `extra_keywords` (from optional `--keywords` file), trimmed, `len >= 2`.
- **Removed Source**: `_CURATED_TECH_KEYWORDS` is deleted.

### 4. Acronym Stopword Set (`frozenset[str]`)
- Domain-neutral uppercase filler words, business boilerplate, degree/location abbreviations, and short English stopwords filtered out during fallback acronym extraction (`_ACRONYM_PATTERN`, 2–6 chars) and slash-token checks.
