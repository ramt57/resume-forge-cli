# Quickstart Validation Guide: Standalone Portable CLI Binaries

## Prerequisites

- Python 3.11+ and `uv`
- Repository checked out on branch `008-portable-cli-binaries`

## 1. Verify Quality Gates (Lint & Unit Tests)

```bash
uv run ruff check .
uv run pytest
```

**Expected outcome**: Zero lint errors and 100% passing tests (including new frozen-mode resource resolution tests and `.github/workflows/release.yml` YAML validation tests) with zero live network calls.

## 2. Verify Local PyInstaller Build & Offline Smoke Test (Optional Local Check)

Install the isolated packaging group:

```bash
uv sync --dev --group packaging
```

Build the single-file binary:

```bash
uv run python templates/build_templates.py
uv run pyinstaller packaging/resume-forge.spec --clean --noconfirm
```

Smoke-test the compiled binary in a completely empty temporary directory (zero repo files, zero network):

```bash
TMPDIR_TEST=$(mktemp -d)
cd "$TMPDIR_TEST"
"$OLDPWD/dist/resume-forge" --help
"$OLDPWD/dist/resume-forge" init
"$OLDPWD/dist/resume-forge" render \
  --input data/master_profile.json \
  --template templates/ats_classic.docx \
  --output output/smoke_classic.docx
ls -la data/ jds/ output/ templates/
```

**Expected outcome**:
- `--help` exits 0 and lists all 7 commands (`init`, `validate`, `render`, `tailor`, `verify`, `batch`, `import-template`).
- `init` creates `data/`, `jds/`, `output/`, `templates/`, `data/master_profile.json`, and `.env` inside `$TMPDIR_TEST`.
- `render` locates the bundled `templates/ats_classic.docx` cleanly and writes a valid `output/smoke_classic.docx`.

## 3. Verify `README.md` Installation Section

Open [README.md](../../README.md) and confirm the **Installation** section lists:
1. Portable binary download from GitHub Releases (recommended; includes `chmod +x` for macOS/Linux).
2. One-line install (`uv tool install git+https://github.com/ramt57/resume-forge-cli.git`) and `uvx` option.
3. From-source contributor setup (`git clone` + `uv sync --dev`).
