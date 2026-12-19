# Feature Specification: Domain-Agnostic Skill Formatting & Keyword Matching

**Feature Branch**: `009-domain-agnostic-skills`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Refactor `src/resume_forge/renderer.py` and `src/resume_forge/verifier.py` to remove software-specific hardcoded skill lists and make `resume-forge` domain-agnostic for any profession (IT, healthcare, trades, finance, hospitality, etc.)."

## Clarifications

### Session 2026-12-19

- Q: Should a custom `--keywords` file ignore lines starting with `#` as comments, or treat every non-empty line literally as a keyword? → A: Trim whitespace, ignore blank lines and `#` comment lines, and deduplicate case-insensitively.
- Q: How should a skill category key containing `/` without underscores or uppercase letters (such as `"ci/cd"` or `"ac/dc"`) be formatted? → A: Apply Title Case to any all-lowercase key even if it contains `/` (users must write `"CI/CD"` or `"AC/DC"` to preserve casing).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Display Skill Categories for Any Profession (Priority: P1)

A job seeker in any industry (such as healthcare, skilled trades, finance, hospitality, or software engineering) defines skill categories in their master profile using either simple `snake_case` keys or exact custom casing (for example, `"HVAC"`, `"iOS"`, `"OSHA Compliance"`, or `"patient_care_and_triage"`). When they generate a resume, category labels appear cleanly formatted without software-specific casing assumptions or hidden word lists altering their intent.

**Why this priority**: Every user relies on accurate, predictable skill category headings regardless of their profession. Removing software-only display rules is foundational to making the product genuinely multi-industry.

**Independent Test**: Can be fully tested by rendering resumes with both `snake_case` and pre-cased category keys across multiple professions (e.g., electrician, nurse, accountant, developer) and confirming the displayed category labels match the universal formatting rules.

**Acceptance Scenarios**:

1. **Given** a master profile with a `snake_case` skill category key such as `patient_care_and_triage` or `electrical_systems`, **When** the resume is rendered, **Then** the label is formatted in clean Title Case (converting standalone `and` to `&`, e.g., `Patient Care & Triage`, `Electrical Systems`).
2. **Given** a master profile with an already-cased skill category key such as `HVAC`, `iOS`, or `OSHA Compliance`, **When** the resume is rendered, **Then** the label is preserved verbatim without altering its capitalization or punctuation.
3. **Given** a master profile with a category key containing a slash already present in the input (such as `CI/CD` or `AC/DC`), **When** the resume is rendered, **Then** the slash and casing are preserved verbatim; an all-lowercase key with `/` (such as `ci/cd`) is Title-Cased (preserving `/`) unless the user provides the desired uppercase/mixed casing.
4. **Given** a `snake_case` key containing common software words such as `sql_and_apis` or `mobile_sdk`, **When** the resume is rendered, **Then** formatting applies only the universal `snake_case`-to-Title-Case rule (no built-in software acronym or brand-casing overrides). Users who want exact acronyms write them directly as pre-cased keys (e.g., `SQL & APIs`, `Mobile SDK`).

---

### User Story 2 - Offline Job Description Keyword Matching Without Software Bias (Priority: P1)

A candidate in a non-software field (or any field) runs offline verification against a job description. The verifier identifies relevant job description keywords using only the candidate's own profile terms, general uppercase acronyms/special tokens from the job description, and generic stopwords—never an opaque, built-in list of software engineering buzzwords.

**Why this priority**: Relying on a hardcoded software keyword list skews keyword coverage scores for everyone outside software engineering and silently omits critical domain terms while falsely highlighting unrelated tech vocabulary.

**Independent Test**: Can be fully tested by running offline keyword extraction and coverage checks against a non-tech job description (such as an electrician or registered nurse role) using a matching master profile, and verifying that domain terms (e.g., `OSHA`, `CPR`, `HVAC`, `CDL`) are detected and matched while non-present software terms are not sourced from any built-in list.

**Acceptance Scenarios**:

1. **Given** a master profile for an electrician or nurse containing domain skills and tools, **When** a job description for that profession is verified offline, **Then** all matching profile skills and project/tool stack terms appearing in the job description are extracted and reported as matched.
2. **Given** a job description containing uppercase industry acronyms (2–6 characters) such as `OSHA`, `CPR`, `HVAC`, or `CDL` or slash/special tokens such as `CI/CD`, `AC/DC`, or `C++` that are not in the candidate's profile, **When** offline verification runs, **Then** those tokens are still extracted as uncovered job description keywords unless filtered by the generic stopword list.
3. **Given** a job description containing generic English, location, degree, or business-boilerplate abbreviations (e.g., `AND`, `FOR`, `USA`, `HR`, `CEO`, `REQ`), **When** offline verification runs, **Then** those stopwords are excluded from extracted keywords regardless of industry.
4. **Given** a job description containing software words that are neither in the candidate's profile nor in an optional keyword file nor uppercase 2–6 character acronyms/special tokens (e.g., `Kubernetes`, `FastAPI`, `Jetpack Compose`), **When** offline verification runs, **Then** they are NOT injected from a hardcoded built-in software dictionary.

---

### User Story 3 - Custom Profession Keyword List via Optional File (Priority: P2)

A user (or career coach) working in a specialized profession wants offline keyword coverage to track a curated list of industry terms—including multi-word or mixed-case terms like `Blueprint Reading`, `Patient Assessment`, `GAAP Compliance`, or `ServSafe`—even when those terms are absent from the candidate's profile. They pass a plain-text keyword file (one term per line) via an optional `--keywords` flag on `tailor`, `verify`, or `batch`.

**Why this priority**: While profile-based matching and acronym extraction cover many cases, an optional user-supplied keyword file restores curated-list power for any industry without hardcoding domain lists into the tool.

**Independent Test**: Can be fully tested by creating a plain-text keyword file with mixed-case and multi-word domain terms, running `verify` (as well as invoking `tailor` and `batch` with the flag), and confirming the supplied terms are detected in the job description and reflected in keyword coverage.

**Acceptance Scenarios**:

1. **Given** a plain-text file containing one keyword or phrase per line (ignoring blank lines and optional leading/trailing whitespace), **When** the user runs `verify`, `tailor`, or `batch` with `--keywords <path>`, **Then** those terms are added to the candidate dictionary for offline job description keyword matching.
2. **Given** the user omits `--keywords`, **When** they run `verify`, `tailor`, or `batch`, **Then** verification continues normally using only the master profile terms and filtered acronym/special-token extraction.
3. **Given** a user supplies a `--keywords` path that does not exist or cannot be read, **When** they run `verify`, `tailor`, or `batch`, **Then** the command fails gracefully with a clear error message referencing the path.

---

### Edge Cases

- What happens when a skill category key is empty or whitespace-only? It is returned unchanged after trimming, matching existing safe behavior.
- What happens when a custom keyword file is empty or contains only blank lines and whitespace? It is accepted gracefully with zero extra keywords added.
- What happens when a custom keyword file contains comment lines or duplicate terms? Leading/trailing whitespace is trimmed, blank lines and lines starting with `#` are ignored as comments, and duplicate entries are deduplicated case-insensitively.
- What happens when a skill category key contains multiple underscores or leading/trailing underscores (e.g., `core__competencies_`)? Empty segments are ignored and the remaining words are formatted in clean Title Case.
- What happens when a term in the job description matches a multi-word keyword from the master profile or custom keyword file AND also contains an uppercase acronym (e.g., `"OSHA Safety Audit"` containing `"OSHA"`)? Masking matched spans ensures the acronym inside the already-matched phrase is not double-counted as a separate keyword.
- What happens when a user runs `tailor`, `verify`, or `batch` with a `--keywords` file on a batch of multiple job descriptions? The same custom keyword list is applied consistently to every job description in the batch.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST remove all built-in software/Android-specific skill acronym and special-casing lookup lists from skill category label formatting.
- **FR-002**: Skill category label formatting MUST convert `snake_case` (and all-lowercase single-segment keys without spaces, `&`, or uppercase letters, even if they contain `/`) into clean Title Case, turning standalone `and` tokens into `&` and preserving any `/` already present in the input text.
- **FR-003**: Skill category label formatting MUST pass through already-cased strings verbatim (keys without underscores containing uppercase letters, spaces, or `&`, for example, `"HVAC"`, `"iOS"`, `"OSHA Compliance"`, `"CI/CD"`) without altering capitalization or punctuation.
- **FR-004**: System MUST remove the built-in hardcoded software/technology keyword dictionary from offline job description keyword extraction.
- **FR-005**: Offline job description keyword extraction MUST source candidate dictionary terms from: (a) the user's master profile skills pool and project tool/tech stack entries, and (b) an optional user-supplied plain-text keyword file (one term per line).
- **FR-006**: After masking spans already matched by candidate dictionary terms, offline keyword extraction MUST continue to detect remaining filtered uppercase acronyms (2–6 characters) and slash/special tokens (such as `OSHA`, `CPR`, `HVAC`, `CDL`, `CI/CD`, `AC/DC`, `C++`).
- **FR-007**: The acronym stopword list MUST remain generic and domain-neutral, filtering common English words, abbreviations, locations, and general business boilerplate without favoring or penalizing any single profession.
- **FR-008**: The `tailor`, `verify`, and `batch` CLI commands MUST each accept an optional `--keywords PATH` option (defaulting to unset/none) and forward it consistently to offline verification.
- **FR-009**: When `--keywords PATH` points to a valid plain-text file, the system MUST read one term per line (trimming whitespace, ignoring empty lines and `#` comment lines, and deduplicating case-insensitively) and fail with a clear, actionable error if the path is missing or unreadable.
- **FR-010**: Existing and new automated tests MUST cover domain-agnostic formatting, keyword extraction without the hardcoded software dictionary, the optional `--keywords` flag on `tailor`, `verify`, and `batch`, and at least one complete non-software profession example (such as electrician or nurse with terms like `OSHA`, `HVAC`, `CPR`, and a custom keyword file).

### Key Entities

- **Skill Category Label**: The display heading rendered for a group of skills on a resume, derived from either a `snake_case` key (formatted universally to Title Case) or a pre-cased custom string (preserved verbatim).
- **Candidate Keyword Dictionary**: The combined set of domain terms used during offline job description analysis, built from the candidate's master profile skills and project tool stacks plus any terms loaded from an optional user-supplied keyword file.
- **Custom Keywords File**: An optional user-provided plain-text file containing one domain keyword or phrase per line (blank lines and `#` comments ignored) for supplementing offline keyword matching in any industry.
- **Acronym Stopword Set**: A domain-neutral exclusion list of common non-skill uppercase abbreviations and filler words ignored during fallback acronym extraction.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 software-specific hardcoded skill-casing lists or built-in tech keyword dictionaries remain in the renderer or verifier.
- **SC-002**: 100% of pre-cased skill category keys (across any profession, e.g., `"HVAC"`, `"iOS"`, `"OSHA Compliance"`) render identically to their input strings, and 100% of `snake_case` keys render in universal Title Case with standalone `and` displayed as `&`.
- **SC-003**: Non-software profiles and job descriptions (e.g., electrician or nurse) achieve accurate offline keyword matching for both profile-defined skills and custom-file keywords, as well as fallback extraction of industry acronyms (e.g., `OSHA`, `CPR`, `HVAC`, `CDL`).
- **SC-004**: Users can supply `--keywords PATH` on all three relevant CLI workflows (`tailor`, `verify`, and `batch`) with identical keyword-matching behavior and clear error reporting for missing/unreadable files.
- **SC-005**: All linting and automated test checks pass cleanly with zero failures after the refactor and test updates.

## Assumptions

- Users who want specific brand or acronym casing in skill category headings (such as `iOS`, `SQL`, `APIs`, `CI/CD`, `HVAC`, or `OSHA Compliance`) will provide that exact casing directly in their `master_profile.json` category keys rather than relying on built-in software overrides.
- The existing `master_profile.json` schema (`skills_pool` and `projects_pool[].tech_stack`) remains unchanged; no breaking schema migration is required.
- Custom `--keywords` files are UTF-8 encoded plain text with one term per line. Blank lines and lines starting with `#` (after optional leading whitespace) are ignored, and whitespace around each term is trimmed.
- Existing `ci/cd` special-case collapsing from `ci_cd` is removed unless `/` is already present in the input string (e.g., `"CI/CD"`), keeping formatting rules strictly universal; users who want uppercase acronyms with `/` write `"CI/CD"` or `"AC/DC"`.
- The generic `_ACRONYM_STOPWORDS` set is already mostly domain-neutral and will be kept generic; no domain-specific stopwords need to be added for non-tech industries.
- No LLM or network connectivity is required for any part of this feature (preserves offline-first verification and deterministic rendering per the project constitution).
