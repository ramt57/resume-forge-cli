# Contract: README.md Documentation & Test Contract

**Feature**: `011-rewrite-readme` | **Date**: 2026-12-20

## Positive Requirements (MUST appear in `README.md`)

1. **Header**:
   - ASCII art banner spelling `resume-forge` inside a fenced code block
   - 1–2 sentence description mentioning: local-first, offline-capable CLI, ATS-safe `.docx`, `master_profile.json`, deterministic Jinja2 / `docxtpl`
2. **Install** (`<details>` collapsible blocks, 5 total):
   - `uv` (recommended): `uv tool install git+https://github.com/ramt57/resume-forge-cli.git`
   - Linux: `resume-forge-linux`
   - macOS: `resume-forge-macos` + note to use `uv` on older Intel Macs
   - Windows: `resume-forge-windows.exe`
   - Android Termux: `pkg install` dependencies + `pip install git+https://github.com/ramt57/resume-forge-cli.git`
3. **Quickstart & Commands** (7 commands in order):
   - `init` (`data/`, `jds/`, `output/`, `templates/`, `.env`)
   - `validate` (`data/master_profile.json`)
   - `import-template` (offline default + optional `--provider local|gemini`)
   - `render` (`--input`, `--template`, `--output`)
   - `tailor` (local Ollama/LM Studio or Gemini)
   - `batch` (SHA-256 caching)
   - `verify` (broken or leftover Jinja tags)
4. **Important Notes** (4 concise bullets):
   - **Content vs. Layout**: LLM only tailors content; `.docx` template controls layout deterministically
   - **Getting a PDF**: Word, Google Docs, or LibreOffice export (or `soffice --headless --convert-to pdf`)
   - **Custom templates**: safe `.get()` lookups and `{%p ... %}` paragraph tags
   - **Privacy**: one-line note that `data/master_profile.json`, `jds/`, `output/`, and `.env` are gitignored
5. **Contributing**:
   - Brief invitation for contributions, issues, and forks
   - One compact line referencing `uv run ruff check .` and `uv run pytest`

## Negative Requirements (MUST NOT appear in `README.md`)

- `--pdf` (0 case-insensitive matches)
- `--style` (0 case-insensitive matches)

## Target Metrics

- Total line count: **< 140 lines**
- Collapsible `<details>` count: **5** (each with a blank line after `</summary>`)
- Existing contract test: `tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests` updated to assert all positive and negative requirements above.
