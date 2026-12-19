# Data Model: Standalone Portable CLI Binaries

This phase introduces no database, no new user profile schema fields, and no changes to tailoring, rendering, or verification schemas. The entities below describe the filesystem and release artifacts governed by Phase 8.

## 1. Bundled Starter Asset

Read-only default files shipped inside the standalone executable (`sys._MEIPASS`) and mirrored in normal source/package installs.

| Asset Logical Name | Bundle Relative Path | Source Path (Repo) | Purpose |
|---|---|---|---|
| Classic ATS Template | `templates/ats_classic.docx` | `templates/ats_classic.docx` | Default single-column template for `render`, `tailor`, `batch` |
| Modern ATS Template | `templates/ats_modern.docx` | `templates/ats_modern.docx` | Alternate single-column template for `render`, `tailor`, `batch` |
| Example Master Profile | `data/master_profile.example.json` | `data/master_profile.example.json` | Copied by `init` to `data/master_profile.json` |
| Example Env Config | `.env.example` | `.env.example` | Copied by `init` to `.env` |

**Validation & Privacy Rules**:
- Personal user files (`data/master_profile.json`, `.env`, `jds/*`, `output/*`) MUST NEVER be bundled.
- Empty workspace directories (`data/`, `jds/`, `output/`, `templates/`) MUST NEVER be bundled.

## 2. User Workspace (CWD)

Any working directory where the user invokes `resume-forge`.

| Path | Created By | Overwrite Rule | Precedence |
|---|---|---|---|
| `data/` | `init` (on demand) | Kept if existing | — |
| `jds/` | `init` (on demand) | Kept if existing | — |
| `output/` | `init` (on demand) | Kept if existing | — |
| `templates/` | `init` (on demand) | Kept if existing | — |
| `data/master_profile.json` | `init` | Skipped unless `--force` | Always overrides bundled example |
| `.env` | `init` | Skipped unless `--force` | Always overrides bundled example |
| `templates/ats_classic.docx` | User (optional) | Never modified by `init` | Overrides bundled default when present |
| `templates/ats_modern.docx` | User (optional) | Never modified by `init` | Overrides bundled default when present |

## 3. Release Binary Artifact

Platform-specific single-file executable produced by `.github/workflows/release.yml`.

| Runner OS | Artifact Filename | Release Condition | Smoke Test Required |
|---|---|---|---|
| `ubuntu-latest` | `resume-forge-linux` | `refs/tags/v*` + all 3 jobs pass | `--help`, `init`, `render` (offline temp dir) |
| `macos-latest` | `resume-forge-macos` | `refs/tags/v*` + all 3 jobs pass | `--help`, `init`, `render` (offline temp dir) |
| `windows-latest` | `resume-forge-windows.exe` | `refs/tags/v*` + all 3 jobs pass | `--help`, `init`, `render` (offline temp dir) |
