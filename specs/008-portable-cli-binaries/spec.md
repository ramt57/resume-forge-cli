# Feature Specification: Standalone Portable CLI Binaries

**Feature Branch**: `008-portable-cli-binaries`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "Build Phase 8 of resume-forge: standalone portable CLI binaries (Windows, macOS, Linux) built via GitHub Actions Releases using PyInstaller, frozen-aware bundled asset resolution, and an updated user installation section in `README.md`. No changes to tailoring, rendering, or verification logic."

## Clarifications

### Session 2026-12-19

- Q: Should the updated `README.md` installation commands use the actual repository URL (`https://github.com/ramt57/resume-forge-cli.git`) or keep the generic `<owner>/<repo>` placeholder? → A: Use `https://github.com/ramt57/resume-forge-cli.git` in `README.md`.
- Q: When a `v*` tag triggers the release workflow, should binaries be attached to the GitHub Release only after all three OS builds pass smoke tests, or should each OS job upload its binary independently as soon as it finishes? → A: Gate publishing behind a separate `release` job that runs only after all 3 OS jobs pass smoke tests.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run Portable Binary Without Python Setup (Priority: P1)

A non-developer or end user downloads the standalone `resume-forge` binary for their operating system (Windows, macOS, or Linux) from GitHub Releases, places it on their system (making it executable on macOS/Linux), and runs `resume-forge init` followed by `resume-forge render` inside any empty working folder—without installing Python, `uv`, or cloning the repository.

**Why this priority**: Eliminating Python and toolchain setup is the core user value of Phase 8, making `resume-forge` accessible to job seekers who just want to run a single executable anywhere on their machine.

**Independent Test**: Copy a built single-file executable into an isolated temporary directory with no repository files and no internet access, run `--help`, `init`, and `render` using the initialized starter profile and default template, and verify valid workspace scaffolding and a rendered `.docx` output file are created.

**Acceptance Scenarios**:

1. **Given** a user runs the standalone executable in an empty folder with no Python installed and no network access, **When** they run `resume-forge init`, **Then** the CLI creates `data/`, `jds/`, `output/`, and `templates/` directories and copies the bundled starter files (`data/master_profile.json` and `.env`) into the working directory without overwriting existing files unless `--force` is provided.
2. **Given** a user has run `init` in an isolated folder (and has not copied default `.docx` templates into `templates/`), **When** they run `resume-forge render` using a default template (`ats_classic.docx` or `ats_modern.docx`), **Then** the CLI locates and uses the bundled read-only starter template cleanly without referencing any repository-root path.
3. **Given** a user has placed a customized template or profile in their current working directory (`templates/` or `data/`), **When** they run a CLI command that loads that asset, **Then** the user's working-directory file takes precedence over the bundled default asset.
4. **Given** a user runs the standalone executable with `--help`, **When** the command executes, **Then** all existing commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`, and `import-template`) are listed and exit with status 0.

---

### User Story 2 - Automated Multi-Platform Release Builds (Priority: P2)

A maintainer pushes a version tag (such as `v0.1.0`) or manually triggers the release workflow to automatically build, smoke-test, and publish standalone portable executables for Linux, macOS, and Windows.

**Why this priority**: Automated cross-platform builds and smoke tests ensure every published binary actually works offline on its target OS before reaching users, without requiring maintainers to own all three operating systems.

**Independent Test**: Validate that the release workflow definition parses cleanly as valid YAML, defines a 3-OS build matrix producing platform-named executables, runs offline smoke tests (`--help`, `init`, and `render` in a temp directory) on each built binary, uploads build artifacts, and attaches verified binaries to a GitHub Release on `v*` tag pushes.

**Acceptance Scenarios**:

1. **Given** a maintainer pushes a tag matching `v*`, **When** the release workflow runs, **Then** it builds `resume-forge-linux` on Linux, `resume-forge-macos` on macOS, and `resume-forge-windows.exe` on Windows, verifies each binary via offline smoke tests, uploads workflow artifacts, and attaches all three verified binaries to the corresponding GitHub Release.
2. **Given** a maintainer triggers the release workflow manually via `workflow_dispatch`, **When** the workflow runs, **Then** it builds, smoke-tests, and uploads all three platform binaries as workflow artifacts without requiring a tag or creating a GitHub Release.
3. **Given** a smoke test fails on any platform, **When** the workflow runs, **Then** the gated release job does not run and no partial or unverified GitHub Release is published.

---

### User Story 3 - Clear Installation Options in Documentation (Priority: P3)

A new user reading `README.md` immediately finds the installation path that matches their background: downloading a portable binary (recommended for most users), running a one-line developer install without cloning the repository, or installing from source to contribute.

**Why this priority**: Clear documentation ensures users choose the lowest-friction installation method and know the exact steps to get started on their OS.

**Independent Test**: Review the updated **Installation** section in `README.md` to confirm all three installation paths are clearly presented with accurate platform instructions (including executable permissions on macOS/Linux) and quickstart commands.

**Acceptance Scenarios**:

1. **Given** a non-technical user opens `README.md`, **When** they read the Installation section, **Then** the portable binary download path is presented first as the recommended option with clear steps to download from GitHub Releases, make it executable on macOS/Linux (`chmod +x`), and run `resume-forge init` in any folder.
2. **Given** a developer wants to install the CLI without cloning the repository, **When** they read the Installation section, **Then** they find a one-line install option (`uv tool install git+https://github.com/ramt57/resume-forge-cli.git`) as well as an ephemeral run option (`uvx`).
3. **Given** a contributor wants to develop locally, **When** they read the Installation section, **Then** they find the from-source workflow (`git clone` and `uv sync`).

---

### Edge Cases

- **Missing local template in CWD**: When the user has not placed `ats_classic.docx` or `ats_modern.docx` in `./templates/`, the CLI falls back seamlessly to the bundled read-only starter template.
- **Custom local override**: When the user creates `./templates/ats_classic.docx` or `./data/master_profile.json`, the CLI MUST use the user's file in the current working directory and NEVER overwrite it with bundled defaults unless `init --force` is explicitly requested.
- **Existing user files during `init`**: Running `init` when `data/master_profile.json` or `.env` already exists leaves those files untouched and reports them as skipped (preserving existing behavior).
- **Read-only bundled environment**: Inside a standalone binary extracted to a temporary read-only directory, user data and outputs (`data/`, `jds/`, `output/`, `templates/`, `.env`) are always created in the user's current working directory, never inside the temporary bundle directory.
- **No empty user directories bundled**: Empty placeholder folders (`data/`, `jds/`, `output/`, `templates/`) are created on demand by `init` and MUST NOT be bundled inside the executable.
- **Non-existent requested custom path**: When a user explicitly passes a path to a missing file (e.g., `--template custom/missing.docx`), the CLI reports a clear error rather than silently substituting a different bundled template.
- **Platform executable naming & permissions**: macOS and Linux binaries require executable permissions (`chmod +x`) after manual download; Windows executable uses `.exe` extension.
- **Zero-network smoke test**: Binary smoke tests during release builds run strictly offline without LLM configuration or API keys.
- **Lean runtime dependencies**: Packaging tooling required only for building standalone binaries is isolated in an optional/dev dependency group so standard runtime installs do not pull in build-only packages.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST provide a single shared asset-resolution mechanism that locates bundled read-only starter assets (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `master_profile.example.json`, `.env.example`) consistently in both standard source/editable execution and frozen standalone-executable execution.
- **FR-002**: Asset resolution MUST enforce **CWD-first precedence**: if a requested file exists in the user's current working directory (e.g., `data/`, `templates/`), that file MUST be preferred over the bundled default asset; otherwise, the resolver MUST fall back to the bundled read-only asset.
- **FR-003**: The `init` command MUST copy bundled starter files (`master_profile.example.json` to `data/master_profile.json` and `.env.example` to `.env`) into the user's current working directory and create `data/`, `jds/`, `output/`, and `templates/` on demand, respecting `--force` semantics and leaving existing files untouched by default.
- **FR-004**: Empty user workspace directories (`data/`, `jds/`, `output/`, `templates/`) MUST NOT be bundled inside the standalone executable.
- **FR-005**: The project MUST include a lightweight packaging configuration producing a single-file standalone CLI binary targeting the main CLI entry point, bundling only the required read-only starter assets (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `data/master_profile.example.json`, `.env.example`).
- **FR-006**: Packaging build dependencies MUST live in a dedicated optional or dev dependency group in `pyproject.toml` so normal runtime installations remain lean.
- **FR-007**: The repository MUST include an automated release workflow (`.github/workflows/release.yml`) triggered by version tags matching `v*` and manual `workflow_dispatch` invocations.
- **FR-008**: The release workflow MUST build standalone binaries across a 3-OS matrix producing:
  - `resume-forge-linux` on Linux (`ubuntu-latest`)
  - `resume-forge-macos` on macOS (`macos-latest`)
  - `resume-forge-windows.exe` on Windows (`windows-latest`)
- **FR-009**: For each platform, the release workflow MUST install project dependencies (including build dependencies), ensure templates are up to date, build the standalone binary, run offline smoke tests executing the compiled binary (`--help`, plus `init` and `render` inside a temporary directory with zero network calls), and upload the built binary as a workflow artifact.
- **FR-010**: When triggered by a `v*` tag, the release workflow MUST use a separate gated `release` job that waits for all 3 OS build/smoke-test jobs to succeed, downloads the verified artifacts, and attaches all three platform binaries to the corresponding GitHub Release (preventing partial releases if any platform fails).
- **FR-011**: `README.md` MUST contain an updated **Installation** section clearly presenting three user paths:
  1. Portable binary download from GitHub Releases (recommended for most users; includes `chmod +x` instructions for macOS/Linux and running `resume-forge init` in any folder).
  2. One-line developer install without cloning (`uv tool install git+https://github.com/ramt57/resume-forge-cli.git`) plus ephemeral `uvx` usage.
  3. From-source contributor setup (`git clone` + `uv sync`).
- **FR-012**: Automated tests MUST verify frozen-mode and normal-mode asset resolution (simulating frozen execution and temporary bundle path), confirming CWD-first override, bundled fallback, and `init`/default template loading without relying on repository-root paths.
- **FR-013**: Automated tests MUST verify that `.github/workflows/release.yml` is valid YAML with the expected triggers, 3-OS matrix, binary artifact names, smoke tests, and tag-gated release publishing.
- **FR-014**: Existing CLI commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`, and `import-template`) and all tailoring, rendering, and verification logic MUST remain unchanged in behavior.

### Key Entities

- **Bundled Starter Asset**: Read-only default files shipped with the CLI (`templates/ats_classic.docx`, `templates/ats_modern.docx`, `master_profile.example.json`, `.env.example`) used to scaffold new workspaces or serve as default templates.
- **User Workspace**: Any directory where the user invokes `resume-forge`, containing optional user-owned overrides (`data/master_profile.json`, `templates/*.docx`, `.env`) and generated folders (`data/`, `jds/`, `output/`, `templates/`).
- **Release Binary Artifact**: A platform-specific standalone single-file executable (`resume-forge-linux`, `resume-forge-macos`, `resume-forge-windows.exe`) produced and smoke-tested by the release workflow.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user on Windows, macOS, or Linux can download a single executable, run `init` and `render` in an empty directory with zero Python installation and zero network access, and obtain a valid starter workspace and rendered `.docx` resume in under 10 seconds of command execution.
- **SC-002**: 100% of bundled starter assets resolve correctly in both standard source mode and simulated frozen-executable mode without referencing repository-root paths.
- **SC-003**: 100% of user-provided files present in the current working directory override bundled defaults without being overwritten unless explicitly forced.
- **SC-004**: The release workflow produces and smoke-tests 3 platform executables (Linux, macOS, Windows) from a single tag push or manual dispatch, publishing them to the GitHub Release only when triggered by a `v*` tag and all smoke tests pass.
- **SC-005**: The full automated lint and test suite passes with zero errors, zero regressions across all 7 existing CLI commands, and zero live network calls.
- **SC-006**: All 3 installation paths (portable binary, one-line developer install, and from-source setup) are documented cleanly and unambiguously in `README.md`.

## Assumptions

- Target platforms are the standard GitHub Actions hosted runners: `ubuntu-latest` (Linux x64), `macos-latest` (macOS Apple Silicon), and `windows-latest` (Windows x64).
- Code signing / notarization for macOS and Windows binaries is out of scope for Phase 8; users may need to allow unsigned binaries via OS prompts if applicable.
- Only starter read-only assets needed for offline `init` and default `render` are bundled; personal user files (`data/master_profile.json`, `.env`, `jds/*`, `output/*`) are never bundled (per Constitution Principle II).
- Existing `templates/build_templates.py` remains the single source of truth for generating `ats_classic.docx` and `ats_modern.docx`.
- `README.md` uses the repository's configured GitHub URL (`https://github.com/ramt57/resume-forge-cli.git`) for the `uv tool install` and `uvx` commands.
- No changes are made to LLM tailoring, document rendering, PDF export, or ATS verification logic.
