# Feature Specification: Clickable Resume Links and Complete Standalone Workspace Initialization

**Feature Branch**: `013-fix-links-and-init`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Fix three release bugs affecting rendered `.docx` links and standalone portable `init`:

1. Clickable URLs in rendered `.docx` (renderer):
   - In `src/resume_forge/renderer.py`, add a lightweight post-render step that scans paragraphs (including inside table cells) in the rendered `.docx` for plain-text `http://` and `https://` URLs and converts them into clickable OOXML `<w:hyperlink>` elements.
   - Leave email addresses as plain text (do NOT wrap them in `mailto:` hyperlinks).
   - Preserve the run's existing font, size, and styling (or subtle link styling), and avoid double-wrapping already existing hyperlinks.
   - Add unit tests verifying HTTP/HTTPS URLs create `<w:hyperlink>` relationships and email addresses remain plain text.

2. Bundle default templates and copy on `init` (source + portable binary):
   - Include at least the `classic` and `modern` `.docx` templates (e.g., `classic_serif.docx` and `modern` template) as package resources so they work both from `uv`/`pip` installs and standalone portable release builds (PyInstaller/onefile).
   - Update `resume-forge init` to copy the default templates into `templates/` if they do not already exist (never overwrite user-modified templates without `--force`).

3. Bundle `.env.example` and copy on `init` (source + portable binary):
   - Include `.env.example` as a package resource alongside the templates and make sure the portable release build bundles it.
   - Update `resume-forge init` to copy `.env.example` into the workspace root (alongside `.env` if created) if missing.

4. Tests & verification:
   - Add offline tests confirming `init` populates `templates/` (both classic and modern `.docx`) and `.env.example` from bundled resources.
   - Verify the portable build spec/workflow includes these data files (templates + `.env.example`).
   - Run `uv run ruff check .` and `uv run pytest`."

## Clarifications

### Session 2026-12-20

- Q: How should converted clickable web URLs be styled inside rendered `.docx` resumes? → A: Preserve the original run's exact font, size, color, bold/italic, and underline state unchanged (no added link styling).
- Q: Should automatic URL-to-hyperlink conversion also scan document headers and footers, or only body paragraphs and table cells? → A: Scan body paragraphs, table cells (including nested tables), and all document headers and footers.
- Q: Which default `.docx` templates should be bundled and copied into `templates/` by `init`? → A: Bundle and copy only the two existing templates (`ats_classic.docx` and `ats_modern.docx`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Clickable Web Links in Rendered Resumes (Priority: P1)

A candidate renders a resume into a `.docx` document that contains web URLs (such as a portfolio, LinkedIn profile, GitHub profile, or project link) alongside their email address and surrounding text. When a recruiter or hiring manager opens the rendered `.docx` file, every plain-text `http://` and `https://` web URL—whether in body paragraphs, table cells, headers, or footers—is directly clickable and opens the intended web destination, while email addresses stay plain text and existing visual formatting remains intact.

**Why this priority**: Non-clickable URLs degrade the recruiter experience and force manual copy-pasting, undermining a core deliverable of the tool (ready-to-send `.docx` resumes).

**Independent Test**: Render a resume containing plain-text `http://` URLs, `https://` URLs, an email address, and an existing hyperlink across body paragraphs, table cells, headers, and footers; open and inspect the resulting `.docx` to confirm every plain-text web URL is a valid clickable link preserving surrounding text and formatting, the email address remains plain text, and existing links are not duplicated or broken.

**Acceptance Scenarios**:

1. **Given** a resume containing plain-text `http://` and `https://` URLs in body paragraphs, **When** the resume is rendered to `.docx`, **Then** each URL is converted into a clickable external link pointing to that exact URL while keeping surrounding prose intact.
2. **Given** a resume containing plain-text `http://` and `https://` URLs inside table cells (or nested tables), headers, or footers, **When** the resume is rendered to `.docx`, **Then** those URLs are also converted into clickable external links pointing to their exact destinations.
3. **Given** a resume containing one or more email addresses (such as `alex@example.com` or `mailto:alex@example.com`), **When** the resume is rendered to `.docx`, **Then** the email addresses remain plain text and are NOT converted into clickable email links.
4. **Given** a rendered paragraph where a web URL already exists inside a styled text segment (specific font family, size, color, bold, italic, or underline state), **When** link conversion runs, **Then** the visible link text preserves that exact font, size, color, bold/italic, and underline state unchanged (no added link styling).
5. **Given** a template or rendered paragraph that already contains a clickable hyperlink, **When** link conversion runs, **Then** the existing hyperlink is preserved as-is without wrapping it in a second nested hyperlink or creating duplicate link targets.
6. **Given** a paragraph containing multiple web URLs or a URL followed by trailing sentence punctuation (such as a period, comma, semicolon, colon, or closing parenthesis not paired inside the URL), **When** link conversion runs, **Then** each URL becomes its own clickable link and trailing sentence punctuation stays outside the clickable link target.

---

### User Story 2 - Bundled Default Templates Provisioned During Initialization (Priority: P2)

A user installs the CLI as a standard package or downloads the standalone portable executable and runs `init` inside an empty workspace directory. Without cloning the repository or having internet access, the user immediately receives usable classic and modern `.docx` resume templates inside `templates/` so they can inspect, customize, or render resumes right away. If the user later modifies those templates and re-runs `init`, their customizations are preserved unless they explicitly request an overwrite with `--force`.

**Why this priority**: Standalone users currently receive an empty `templates/` directory on initialization, leaving them unable to discover, customize, or inspect the default layouts.

**Independent Test**: Run `init` from a clean, empty temporary directory without repository files present; confirm both the classic and modern default `.docx` templates are created in `templates/` and are valid, readable documents. Modify one template and re-run `init` without `--force` to confirm the edit is preserved; re-run with `--force` to confirm the default template is restored.

**Acceptance Scenarios**:

1. **Given** an empty workspace directory with no local repository files, **When** the user runs `init` (via either an installed package or the standalone portable executable), **Then** both the classic and modern default `.docx` templates are created inside `templates/` from bundled package assets.
2. **Given** a workspace where `templates/` already contains a user-modified default template, **When** the user runs `init` without `--force`, **Then** the existing template is skipped and left unmodified, and the command summary reports it as skipped.
3. **Given** a workspace where `templates/` already contains a user-modified default template, **When** the user runs `init --force`, **Then** the template is overwritten with the bundled default version, and the command summary reports it as overwritten.
4. **Given** a standalone portable release build is produced, **When** its bundled assets are inspected and exercised offline in an isolated directory, **Then** both default `.docx` templates are present inside the bundle and copied into `templates/` by `init`.

---

### User Story 3 - Bundled `.env.example` Provisioned During Initialization (Priority: P3)

A user runs `init` in an empty workspace directory from either an installed package or the standalone portable executable. Alongside the starter profile and `.env` file, `.env.example` is copied into the workspace root so the user has an up-to-date, safe-to-commit reference of supported configuration keys even if they delete, edit, or regenerate `.env`.

**Why this priority**: Having `.env.example` present in the workspace gives users a clean, shareable configuration reference that never contains secrets and supports recreating `.env` later without consulting external documentation.

**Independent Test**: Run `init` in a clean, empty temporary directory without repository files present; verify `.env.example` is created in the workspace root alongside `.env` with the bundled example contents. Modify `.env.example` and re-run `init` without `--force` to confirm it is skipped; re-run with `--force` to confirm it is restored.

**Acceptance Scenarios**:

1. **Given** an empty workspace directory with no local `.env.example`, **When** the user runs `init` (via either an installed package or the standalone portable executable), **Then** `.env.example` is created in the workspace root alongside `.env` using the bundled template.
2. **Given** a workspace where `.env.example` already exists, **When** the user runs `init` without `--force`, **Then** the existing `.env.example` is skipped and left untouched.
3. **Given** a workspace where `.env.example` already exists, **When** the user runs `init --force`, **Then** `.env.example` is overwritten with the bundled template.
4. **Given** a standalone portable release build is produced, **When** its bundled assets are inspected and exercised offline in an isolated directory, **Then** `.env.example` is included in the bundle and copied to the workspace root by `init`.

---

### Edge Cases

- **URL split across multiple formatted runs**: What if a single `http://` or `https://` URL is split across adjacent text segments inside the same paragraph? The link detection must recognize the full URL across paragraph text without corrupting unrelated surrounding segments or dropping formatting.
- **Trailing punctuation vs. URL characters**: A URL ending a sentence (e.g., `https://example.com/profile.`) or wrapped in parentheses (e.g., `(https://example.com/demo)`) must exclude the trailing sentence punctuation from the clickable target, while keeping balanced parentheses that belong to the URL (e.g., Wikipedia links) intact.
- **Multiple identical URLs in one document**: Two occurrences of the same URL in the same or different paragraphs must both remain clickable without broken or conflicting link targets.
- **URLs alongside email addresses in the same paragraph**: A contact header line such as `alex@example.com | https://github.com/alex | https://linkedin.com/in/alex` must convert both web URLs to clickable links while leaving `alex@example.com` as plain text.
- **Invalid or non-web schemes**: Plain-text strings like `ftp://example.com`, `javascript:alert(1)`, `mailto:alex@example.com`, or bare domain names without an `http://` or `https://` scheme must NOT be converted into clickable links.
- **Empty paragraphs or whitespace-only paragraphs**: Must be left untouched without errors.
- **Already-linked URL in a paragraph containing another plain-text URL**: The existing link must remain intact and unnested while the separate plain-text URL becomes clickable.
- **Template destination occupied by a directory or read-only/unwritable path**: `init` must fail cleanly with a clear error message rather than silently ignoring the failure or partially corrupting existing files.
- **Offline execution**: Both rendering with clickable links and workspace initialization must work completely offline with zero network access and without requiring any configured LLM provider.
- **Deterministic output**: Rendering identical input and template twice must produce consistent hyperlink behavior and targets every time.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: When rendering a resume to `.docx`, the system MUST scan all paragraphs in the document body, table cells (including nested tables), and all document headers and footers for plain-text `http://` and `https://` URLs and convert each discovered URL into a clickable external hyperlink whose target matches the exact URL text.
- **FR-002**: The system MUST leave email addresses as plain text and MUST NOT wrap email addresses in clickable `mailto:` hyperlinks.
- **FR-003**: The system MUST only auto-link `http://` and `https://` URLs; it MUST NOT auto-link non-web schemes (such as `mailto:`, `ftp:`, or `javascript:`) or bare words/domains lacking an `http://` or `https://` prefix.
- **FR-004**: When converting a plain-text URL into a clickable hyperlink, the system MUST preserve the original text run's exact font family, size, color, bold/italic, and underline state unchanged (no added link color or underline styling) and MUST preserve all surrounding text and formatting in the paragraph.
- **FR-005**: The system MUST avoid double-wrapping or corrupting hyperlinks that already exist in the rendered `.docx` document.
- **FR-006**: When a plain-text URL is immediately followed by trailing sentence punctuation (`.`, `,`, `;`, `:`, `!`, `?`, or an unmatched closing bracket/parenthesis), the system MUST exclude that trailing punctuation from the clickable link target and keep it as plain text following the link.
- **FR-007**: The two existing default `.docx` resume templates (`ats_classic.docx` and `ats_modern.docx`) MUST be bundled as package assets so they are available in standard package installations and standalone portable release builds without requiring a repository checkout or internet access.
- **FR-008**: Running `init` MUST populate `templates/` with both `ats_classic.docx` and `ats_modern.docx` from bundled assets whenever those destination files do not already exist.
- **FR-009**: `.env.example` MUST be bundled as a package asset alongside the default templates and included in standalone portable release builds.
- **FR-010**: Running `init` MUST copy `.env.example` into the workspace root (alongside `.env`) from bundled assets whenever `.env.example` does not already exist.
- **FR-011**: Running `init` without `--force` MUST NOT overwrite any existing template files in `templates/` or an existing `.env.example` file; running `init --force` MUST overwrite them with the bundled versions and clearly report which files were created, skipped, or overwritten.
- **FR-012**: Portable release build configuration and release verification workflows MUST include and verify the bundled default templates and `.env.example` asset offline.
- **FR-013**: All automated verification for clickable URL conversion, email exclusion, template provisioning, `.env.example` provisioning, overwrite protection, and portable build asset inclusion MUST run offline without external network or LLM calls.

### Key Entities

- **Rendered Resume Document (`.docx`)**: The output document generated from a candidate profile/tailored resume and a template, containing body paragraphs, optional table cells, text formatting, and external hyperlink relationships.
- **Plain-Text Web URL**: An `http://` or `https://` web address appearing as unlinked text inside a rendered resume paragraph or table cell.
- **Default Resume Templates**: The bundled classic (`ats_classic.docx`) and modern (`ats_modern.docx`) `.docx` templates shipped with the application and copied into the user's `templates/` folder during initialization.
- **Environment Configuration Template (`.env.example`)**: The bundled, secret-free example configuration file documenting supported provider and model settings, copied into the user's workspace root during initialization.
- **Workspace Initialization Outcome**: The summary reported by `init` distinguishing directories created and files created, overwritten (with `--force`), or skipped (without `--force`), along with whether bundled assets were used.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of plain-text `http://` and `https://` URLs appearing in rendered `.docx` body paragraphs, table cells, headers, and footers become clickable external links pointing to their exact target URLs, with zero double-wrapped or broken hyperlinks.
- **SC-002**: 0% of email addresses in rendered `.docx` documents are converted into clickable `mailto:` links; all remain plain text.
- **SC-003**: A user running `init` in an empty directory with no repository checkout or network access receives 100% of the expected starter artifacts—both default templates (classic and modern `.docx`) inside `templates/`, `.env.example`, `.env`, and `data/master_profile.json`—in a single command execution.
- **SC-004**: Re-running `init` without `--force` preserves 100% of existing user-modified templates and `.env.example` files unchanged, while re-running with `--force` restores 100% of bundled defaults.
- **SC-005**: The portable release packaging definition and automated verification checks confirm inclusion of both default templates and `.env.example`, and the entire automated lint and test suite passes offline with zero failures.

## Assumptions

- Only the repository's two existing canonical templates (`templates/ats_classic.docx` and `templates/ats_modern.docx`, generated from the repository's template builder) are bundled and copied by `init`; no additional `classic_serif.docx` template is created as part of this feature.
- Existing local-first precedence during `init` remains intact: if a user already has starter source files in their working directory, those continue to work cleanly; otherwise `init` falls back seamlessly to bundled package assets in both installed-package and portable-executable modes.
- Link conversion runs as a deterministic post-render pass on the rendered `.docx` content before writing the final output file, ensuring zero change to candidate data and strict compliance with factual integrity and deterministic ATS-safe formatting principles.
- Link styling strictly preserves the original run's exact font family, size, color, bold/italic, and underline state without adding default hyperlink blue or underline formatting, keeping resumes visually faithful to each template and ATS-safe.
- Link scanning covers body paragraphs, table cells (including nested tables), and all document headers and footers, registering external hyperlink relationships in the owning document part so every link resolves properly.
- Privacy hygiene remains strictly enforced: only `.env.example` (never `.env` or personal profiles) is ever bundled or committed to version control.
- Existing `init` output messages and `--force` behavior extend naturally to cover the newly provisioned template files and `.env.example` without breaking existing CLI flags or exit codes.
