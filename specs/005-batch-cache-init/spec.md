# Feature Specification: Batch Processing, Idempotent Caching & Workspace Initialization

**Feature Branch**: `005-batch-cache-init`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Build Phase 5 of resume-forge: batch processing over `jds/`, SHA-256 idempotent caching, and a first-time user `init` command. No new templates, README overhaul, or GitHub Actions CI yet."

## Clarifications

### Session 2026-12-19

- Q: Where should `resume-forge init` load the starter files (`master_profile.example.json` and `.env.example`) from when run outside a cloned repository or in an empty directory? → A: Read from the current working directory first (`data/master_profile.example.json` and `.env.example`), falling back to starter copies bundled inside the installed package when absent.
- Q: When a job description in `resume-forge batch` fails quality-gate verification after rendering (grounding mismatch, unrendered template marker, or `--strict` page limit), what should happen to its generated output files? → A: Keep the generated files (including `_report.md`) on disk for inspection, mark the JD `FAILED`, and omit its cache entry so the next batch run retries it.
- Q: When `resume-forge batch --pdf` runs without `--strict` and a generated PDF exceeds 1 page, how should that JD appear in the summary table and cache? → A: Mark status `DONE`, highlight the page count as a warning (e.g., `2 (WARN)`), and cache the entry (still exiting `0` unless `--strict` is later passed).
- Q: While `resume-forge batch` runs through multiple job descriptions, should it print each JD's full verification table and panels or keep output limited to the progress bar and final summary table? → A: Show only the live progress bar and the compact final summary table (suppressing per-JD verification tables and panels); full details stay in each `_report.md`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Initialize a Fresh Workspace Safely (Priority: P1)

A first-time user running `resume-forge init` in a freshly cloned or partially set-up repository wants all expected workspace directories and starter configuration files created automatically—without ever risking accidental overwrites of an existing personal profile or environment configuration. Once initialized, the user receives a concise, actionable checklist explaining what to edit next and which command to run.

**Why this priority**: A safe onboarding command eliminates manual directory/file setup errors and immediately protects users from overwriting existing career history or credentials.

**Independent Test**: Can be fully tested in an empty temporary workspace (verifying all required directories and starter files are created and next-steps guidance is printed), in a pre-populated workspace (verifying existing `data/master_profile.json` and `.env` remain untouched by default), and with `--force` (verifying existing starter-derived files are cleanly replaced while unrelated user files remain intact).

**Acceptance Scenarios**:

1. **Given** a fresh workspace missing `data/`, `jds/`, `output/`, `templates/`, `data/master_profile.json`, and `.env`, **When** the user runs `resume-forge init`, **Then** all four directories are created, `data/master_profile.example.json` is copied to `data/master_profile.json`, `.env.example` is copied to `.env`, a clear next-steps checklist is printed (fill in `data/master_profile.json`, configure `.env`, drop JDs into `jds/`, run `resume-forge batch`), and the command exits with code `0`.
2. **Given** a workspace where `data/master_profile.json` and/or `.env` already exist with user data, **When** the user runs `resume-forge init` without `--force`, **Then** existing files are NOT overwritten, the output clearly reports which files were skipped because they already exist, any missing directories or missing starter copies are still created, and the command exits with code `0`.
3. **Given** a workspace where `data/master_profile.json` and/or `.env` already exist, **When** the user runs `resume-forge init --force`, **Then** both files are cleanly overwritten from their `.example` counterparts, the output reports what was overwritten, any other user files inside `jds/`, `output/`, or `templates/` remain untouched, and the command exits with code `0`.
4. **Given** a fresh or empty workspace where `data/master_profile.example.json` and/or `.env.example` are absent from the current working directory, **When** the user runs `resume-forge init`, **Then** missing starter files are populated from the copies bundled with the installed package without error, and the command exits with code `0` (if a bundled starter copy is also unavailable, the command fails with a clear error message and non-zero exit code).

---

### User Story 2 - Process Multiple Job Descriptions in One Batch (Priority: P2)

A candidate applying to several roles drops multiple `.txt` and `.md` job descriptions into `jds/` and runs `resume-forge batch` to tailor, render, optionally export PDFs, and verify every resume in a single command. The user sees live progress as each job description is processed and finishes with a compact summary table showing outcomes, output locations, keyword coverage, page counts, and any error details. If one job description fails, the rest of the batch still finishes.

**Why this priority**: Batch execution turns a single-resume tool into a practical multi-application workflow while isolating per-role failures so one bad file or transient error never wastes the rest of the run.

**Independent Test**: Can be fully tested offline with a temporary directory containing multiple `.txt` and `.md` job descriptions (plus unrelated files), verifying deterministic sorted processing order, progress display, generated outputs per JD, summary table accuracy, per-file failure isolation when one JD fails, and exit codes (`0` when all succeed/skip, non-zero when any fail).

**Acceptance Scenarios**:

1. **Given** a directory containing multiple `.txt` and `.md` job description files (and optionally unrelated files such as `.gitkeep`), **When** the user runs `resume-forge batch` (defaulting to `jds/`), **Then** only `.txt` and `.md` files are discovered in deterministic sorted order, each JD runs through the full `tailor` → `render` → optional `pdf` → `verify` pipeline with a live progress bar, a compact summary table is printed at the end (`DONE`, `SKIPPED`, `FAILED`, output path, keyword coverage %, page count when `--pdf` is enabled, error details when failed), and the command exits with code `0`.
2. **Given** an explicit directory argument `resume-forge batch <custom_dir>`, **When** the user runs the command with options (`--input/-i`, `--provider/-p`, `--model/-m`, `--template/-t`, `--output-dir/-o`, `--pdf`, `--save-json`, `--report/--no-report`, `--strict`, `--force`), **Then** those options apply consistently to every JD in `<custom_dir>` and all artifacts are written under `<output_dir>`.
3. **Given** a batch of three job descriptions where the second JD fails (due to an unreadable file, tailoring failure, rendering failure, PDF export failure, or quality-gate verification failure), **When** `resume-forge batch` runs, **Then** the first and third JDs still complete normally, the summary table reports the second JD as `FAILED` with concise error details, and the command exits with a non-zero status code.
4. **Given** a missing directory path, a path pointing to a regular file, or a directory containing zero `.txt` or `.md` files, **When** `resume-forge batch` runs, **Then** it stops immediately with a clear, user-friendly error message and exits with a non-zero status code.

---

### User Story 3 - Skip Unchanged Job Descriptions via Idempotent Caching (Priority: P3)

A candidate who adds a new job description to `jds/` and re-runs `resume-forge batch` does not want to re-run tailoring or pay for redundant model invocations on roles whose inputs, template, provider/model, and output options have not changed—as long as their expected output files are still on disk. When any relevant input changes, an expected output file is missing, or `--force` is specified, the affected JD is regenerated automatically.

**Why this priority**: Content-addressed caching makes iterative multi-JD workflows fast, predictable, and cost-effective while ensuring generated artifacts never go stale when inputs change.

**Independent Test**: Can be fully tested offline by running `batch` twice on unchanged inputs (verifying the second run skips every JD without calling the tailoring provider and completes in under 1 second), then mutating each cache-key input (profile contents, JD contents, template contents, provider/model name, or output flags `--pdf`/`--save-json`/`--report`), deleting an expected output file, and passing `--force` (verifying regeneration occurs only for invalidated entries).

**Acceptance Scenarios**:

1. **Given** a previous successful batch run whose cache metadata is saved at `<output_dir>/.cache.json` (default `output/.cache.json`), **When** the user re-runs `resume-forge batch` with identical master profile, JD file, template file, provider + model, and output flags (`--pdf`, `--save-json`, `--report`), and all expected output files still exist on disk, **Then** the tailoring and rendering steps are skipped, the summary table reports status `SKIPPED` alongside the existing output path, recorded keyword coverage %, and page count (when `--pdf` is enabled), and the command exits with code `0` in under 1 second.
2. **Given** a cached JD where any of the following changed since the last successful run—master profile raw contents, JD file raw contents, template file raw contents, provider name, resolved model name, or any output format flag (`--pdf`, `--save-json`, `--report`)—**When** `resume-forge batch` runs, **Then** only the invalidated JD(s) are regenerated, unchanged JDs remain `SKIPPED`, and `.cache.json` is updated with the new fingerprint and artifact metadata.
3. **Given** a cached JD whose fingerprint matches `.cache.json` but one or more expected output files for the current flags (`.docx`, `.pdf` if `--pdf`, `.json` if `--save-json`, or `_report.md` if `--report`) were deleted or moved from disk, **When** `resume-forge batch` runs, **Then** the missing output triggers full regeneration of that JD.
4. **Given** a fully cached batch directory, **When** the user runs `resume-forge batch --force`, **Then** the cache is bypassed for every discovered JD, all JDs are regenerated, and `.cache.json` is refreshed.
5. **Given** a JD that fails during processing (tailoring, rendering, PDF export, or blocking quality-gate verification), **When** `resume-forge batch` finishes, **Then** any already-generated artifacts for a verification failure (including `_report.md`) remain on disk for inspection, no successful cache entry is recorded for that failed JD (so the next run retries it automatically), and the JD is reported as `FAILED`.

---

### User Story 4 - Preserve Existing Single-Resume Commands (Priority: P4)

A user accustomed to running `validate`, `render`, `tailor`, and `verify` individually continues to use all four commands without any behavioral regressions or breaking option changes.

**Why this priority**: Backward compatibility guarantees Phase 5 adds batch and onboarding ergonomics without disrupting established workflows.

**Independent Test**: Can be fully tested by executing existing automated tests and CLI smoke checks for `validate`, `render`, `tailor`, and `verify`, verifying identical contracts and passing outcomes.

**Acceptance Scenarios**:

1. **Given** existing workflows using `resume-forge validate`, `resume-forge render`, `resume-forge tailor`, and `resume-forge verify`, **When** Phase 5 is installed, **Then** all four commands remain available with their existing flags, outputs, and exit codes intact.

---

### Edge Cases

- **Unrecognized files in `jd_dir`**: Non-`.txt`/`.md` files (e.g., `.gitkeep`, `.DS_Store`, `.pdf`, `.docx`, subdirectories) MUST be ignored during JD discovery. Extension matching MUST be case-insensitive (`.txt`, `.TXT`, `.md`, `.MD`).
- **Deterministic JD ordering**: Discovered JD files MUST be processed in deterministic sorted order (lexicographical by filename/path) regardless of filesystem directory entry ordering.
- **Duplicate JD base names**: If both `senior_android.txt` and `senior_android.md` exist in the same directory, cache entries MUST be keyed uniquely by the JD filename (not bare stem). The second colliding JD MUST fail cleanly with a clear output-path collision error rather than silently overwriting the first JD's generated resume or masking its cache entry.
- **Corrupt or unreadable `.cache.json`**: If `<output_dir>/.cache.json` exists but is empty, malformed, or has an unexpected structure, the system MUST emit a brief warning, treat it as an empty cache (no crash), and rebuild valid cache metadata as JDs complete.
- **Missing profile or template before batch starts**: If `--input` fails master profile validation, `--template` does not exist, or provider configuration cannot be resolved, `resume-forge batch` MUST fail cleanly before starting per-JD processing (with a clear user-friendly message and non-zero exit code).
- **Strict mode vs. warning with cached multi-page PDF**: When `--pdf` is enabled without `--strict` and a PDF exceeds 1 page, the JD MUST stay `DONE` (with its page count highlighted as a warning, e.g., `2 (WARN)`), be cached normally, and exit `0`. If a previously generated JD is a cache hit (`--pdf` enabled) whose recorded PDF page count exceeds 1 page and the user passes `--strict`, the strict check MUST still be enforced (reporting status `FAILED` for exceeding 1 page and exiting non-zero) without needing to re-run tailoring.
- **Output directory creation**: If `--output-dir` points to a directory that does not yet exist, `batch` MUST create it before writing outputs or `.cache.json`.
- **Partial `init` state**: If `data/master_profile.json` exists but `.env` does not (or vice versa), `init` without `--force` MUST skip the existing file while creating the missing file and any missing directories.
- **Git hygiene for cache metadata**: `.cache.json` lives inside `<output_dir>/` (default `output/.cache.json`), keeping it automatically excluded from version control under existing `output/*` ignore rules.
- **Multi-dot JD filenames**: A JD such as `acme.sr.android.v2.txt` MUST produce consistent sibling artifact paths (`acme.sr.android.v2_Resume.docx`, `.pdf`, `.json`, and `_Resume_report.md`) matching `tailor`'s naming convention.
- **No-report flag and cache validity**: Switching from `--report` to `--no-report` (or vice versa), or toggling `--pdf` or `--save-json`, MUST change the cache key so regeneration runs for the new output set.
- **Out-of-scope features**: New resume templates, README overhauls, and GitHub Actions CI workflows are explicitly excluded from this phase.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a `resume-forge init` command accepting an optional `--force` flag (default `False`).
- **FR-002**: `resume-forge init` MUST create workspace directories `data/`, `jds/`, `output/`, and `templates/` if they do not already exist, without modifying or removing existing contents inside them.
- **FR-003**: `resume-forge init` MUST copy `data/master_profile.example.json` to `data/master_profile.json` and `.env.example` to `.env` only when the destination file does not already exist, unless `--force` is supplied, in which case existing destination files are overwritten. Each starter source MUST be resolved from the current working directory first, falling back to a starter copy bundled inside the installed package when absent; if neither source exists, `init` MUST report a clear error and exit non-zero.
- **FR-004**: After completing setup, `resume-forge init` MUST print a concise next-steps checklist guiding the user to: (1) fill in `data/master_profile.json`, (2) configure `.env`, (3) place job descriptions in `jds/`, and (4) run `resume-forge batch`.
- **FR-005**: System MUST provide a deterministic SHA-256 content-based caching capability that computes each cache key from:
  - raw bytes of the master profile file,
  - raw bytes of the job description file,
  - raw bytes of the selected `.docx` template file,
  - active provider name and resolved model name, and
  - output format flags (`--pdf`, `--save-json`, `--report`).
- **FR-006**: System MUST persist cache metadata in `<output_dir>/.cache.json` (default `output/.cache.json`), inside the gitignored output directory. Each entry MUST record the JD identifier, computed SHA-256 cache key, expected output file paths, and summary metadata (output path, keyword coverage percentage, and optional PDF page count).
- **FR-007**: On repeated runs, the cache MUST report a hit only when the computed cache key matches the stored entry AND every expected output file for the active flags exists on disk. Passing `--force` or missing any expected output file MUST bypass the hit and trigger regeneration. Corrupt or malformed cache files MUST be treated as empty with a warning rather than crashing.
- **FR-008**: System MUST provide a `resume-forge batch [jd_dir]` command where `jd_dir` defaults to `jds/`, accepting `--input/-i` (default `data/master_profile.json`), `--provider/-p`, `--model/-m`, `--template/-t` (default `templates/ats_classic.docx`), `--output-dir/-o` (default `output/`), `--pdf` (default `False`), `--save-json` (default `False`), `--report/--no-report` (default `True`), `--strict` (default `False`), and `--force` (default `False`).
- **FR-009**: `resume-forge batch` MUST discover all `.txt` and `.md` files (case-insensitive) directly in `jd_dir` in deterministic sorted order, ignore unrelated files, and fail with a clear error message and non-zero exit code if `jd_dir` is missing, is not a directory, or contains zero JD files.
- **FR-010**: Before running per-JD tailoring, `resume-forge batch` MUST validate the master profile, verify the template file exists, resolve provider + model configuration, and ensure `<output_dir>` exists.
- **FR-011**: For each non-cached JD, `resume-forge batch` MUST execute the existing `tailor` → `render` → optional `pdf` → `verify` pipeline (writing `<output_dir>/<jd_stem>_Resume.docx` plus any requested `.json`, `.pdf`, and `_report.md` artifacts) while displaying a live progress bar across all discovered JDs. Per-JD verification tables and warning panels MUST be suppressed during batch execution so terminal output stays limited to the progress bar and final summary table (with full per-JD details available in each `_report.md` when reporting is enabled).
- **FR-012**: `resume-forge batch` MUST isolate per-JD failures: if a JD fails during reading, tailoring, rendering, PDF export, or blocking quality-gate verification (including >1 page under `--strict`), the error MUST be captured for that JD, any artifacts already produced during a post-render verification failure (including `_report.md`) MUST remain on disk for inspection, no successful cache entry may be saved for it, and remaining JDs MUST continue processing.
- **FR-013**: At the end of a batch run, `resume-forge batch` MUST display a compact summary table showing, for every discovered JD: JD file name, status (`DONE`, `SKIPPED`, or `FAILED`), output path, keyword coverage %, page count (when `--pdf` is enabled, flagging counts > 1 as a warning such as `2 (WARN)` while keeping status `DONE` and caching the entry when `--strict` is not set), and concise error details for any failed JD.
- **FR-014**: `resume-forge batch` MUST exit with code `0` if every discovered JD has status `DONE` or `SKIPPED`, and MUST exit non-zero if one or more JDs have status `FAILED`.
- **FR-015**: Existing `validate`, `render`, `tailor`, and `verify` CLI commands MUST remain intact with no breaking changes.
- **FR-016**: All automated tests and quality checks for `init`, caching, and `batch` MUST run 100% offline with zero live network calls (using mocked tailoring providers).
- **FR-017**: This phase MUST keep all personal data, job descriptions, credentials, generated resumes, reports, and cache metadata excluded from Git, and MUST NOT introduce new templates, a README overhaul, or GitHub Actions CI workflows.

### Key Entities *(include if feature involves data)*

- **Cache Manifest (`output/.cache.json`)**: Persistent mapping from each job description file identifier to its cached build entry, stored inside `<output_dir>/`.
- **Cache Entry**: Record for a single completed JD build containing the deterministic SHA-256 cache key, primary `.docx` output path, list of expected output files produced for that flag set, recorded keyword coverage percentage (or `N/A`), and recorded PDF page count (when PDF export was enabled).
- **Batch Item Result**: Per-JD outcome displayed in the summary table, containing JD filename, final status (`DONE`, `SKIPPED`, or `FAILED`), output path (if produced or cached), keyword coverage percentage (if available), optional PDF page count, and concise error message (when `FAILED`).
- **Workspace Initialization Result**: Summary of directories created, starter files created, existing files preserved/skipped, existing files overwritten (with `--force`), and the user-facing next-steps checklist.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Running `resume-forge init` in a fresh workspace creates all 4 required directories and copies both starter files in a single command without manual steps, and running it again without `--force` leaves 100% of existing user file bytes unchanged.
- **SC-002**: Running `resume-forge init --force` cleanly overwrites both target starter-derived files while leaving unrelated files in `jds/`, `output/`, and `templates/` untouched.
- **SC-003**: Running `resume-forge batch` over multiple `.txt` and `.md` JDs processes them in deterministic sorted order with a visible progress bar and ends with a summary table accurately reflecting `DONE`, `SKIPPED`, and `FAILED` statuses, output paths, keyword coverage %, page counts (with `--pdf`), and error details.
- **SC-004**: Re-running `resume-forge batch` on unchanged inputs skips 100% of previously successful JDs with zero tailoring provider calls and completes in under 1 second.
- **SC-005**: 100% of tested invalidation triggers (modified profile, modified JD, modified template, changed provider/model, changed `--pdf`/`--save-json`/`--report` flag, deleted expected output file, and `--force`) cause regeneration of the affected JD.
- **SC-006**: When 1 JD in a multi-JD batch fails, 100% of remaining valid JDs still complete, the failed JD is reported with its error and no cache entry is saved for it, and the batch exits non-zero.
- **SC-007**: 100% of automated lint and test suites pass offline with zero live network calls, and existing `validate`, `render`, `tailor`, and `verify` workflows remain fully intact.

## Assumptions

- **Cache file location**: Cache metadata is stored at `<output_dir>/.cache.json`, which resolves to `output/.cache.json` when using the default output directory, so alternate `--output-dir` targets remain isolated and `output/.cache.json` stays automatically gitignored.
- **Cache key inputs**: Provider name is normalized (trimmed lowercase) and paired with the resolved model name from the active provider configuration so changing either `--provider`, `--model`, or environment defaults invalidates affected cache entries without making network calls.
- **JD discovery scope**: Discovery scans directly inside `jd_dir` (non-recursive) for `.txt` and `.md` files (case-insensitive), matching the flat `jds/` workspace convention.
- **Artifact naming convention**: Batch outputs follow the exact `tailor` naming convention: `<output_dir>/<jd_stem>_Resume.docx` (plus `<jd_stem>_Resume.json`, `<jd_stem>_Resume.pdf`, and `<jd_stem>_Resume_report.md` when enabled).
- **Duplicate stem handling**: If two files share the same stem with different extensions (e.g., `role.txt` and `role.md`), cache keys track each full filename distinctly; the first file in sorted order is processed normally and any subsequent file resolving to the same output resume path is marked `FAILED` with an output-path collision error rather than silently clobbering the earlier output.
- **Strict mode caching behavior**: `--strict` controls failure enforcement for PDFs exceeding 1 page rather than changing generated document bytes; if a cached entry is skipped with `--pdf` and `--strict` enabled and its recorded page count exceeds 1, the batch flags that item as `FAILED` due to the strict page-count limit without incurring an unnecessary regeneration call.
- **Failed JD caching**: Failed JDs never write or overwrite a valid cache entry, guaranteeing retries on the next batch invocation.
- **Starter file resolution**: `resume-forge init` operates relative to the current working directory, preferring local `data/master_profile.example.json` and `.env.example` when present and falling back to starter copies bundled inside the installed package when run outside a cloned repository or in an empty directory.
- **Performance scope**: The under-1-second re-run target applies to cache-hit runs with no regeneration work (local hashing and disk existence checks only).
- **Deferred scope**: Additional resume templates, README overhaul, and GitHub Actions CI are explicitly deferred to subsequent phases.
