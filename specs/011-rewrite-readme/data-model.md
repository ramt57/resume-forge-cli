# Data Model: README Document Structure

**Feature**: `011-rewrite-readme` | **Date**: 2026-12-20

This feature modifies documentation only (no runtime schemas or Pydantic models change). The logical structure of `README.md` consists of five ordered sections:

| Section | Order | Required Elements | Constraints |
| --- | --- | --- | --- |
| Header | 1 | ASCII art banner for `resume-forge`; 1–2 sentence description covering local-first, offline-capable CLI, ATS-safe `.docx` tailoring from `master_profile.json`, deterministic Jinja2/`docxtpl` rendering | Width <= 80 chars; no external images |
| Install | 2 | Five `<details>`/`<summary>` blocks: `uv` (recommended, one-liner from GitHub), Linux (`resume-forge-linux`), macOS (`resume-forge-macos` + Intel Mac `uv` note), Windows (`resume-forge-windows.exe`), Android Termux (`pkg install` build deps + `pip install git+...`) | Collapsed by default; blank line after each `</summary>` |
| Quickstart & Commands | 3 | Concise ordered workflow covering: `init`, `validate`, `import-template` (offline default + optional `--provider local|gemini`), `render` (`--input`, `--template`, `--output`), `tailor` (local Ollama/LM Studio or Gemini), `batch` (SHA-256 caching), `verify` (broken/leftover Jinja tags) | Zero occurrences of `--pdf` or `--style` anywhere in the file |
| Important Notes | 4 | Brief bullets: **Content vs. Layout**, **Getting a PDF** (Word / Google Docs / LibreOffice or `soffice --headless --convert-to pdf`), **Custom templates** (`.get()` lookups + `{%p ... %}` tags), and one-line **Privacy** note (`data/master_profile.json`, `jds/`, `output/`, `.env` gitignored) | Concise single-bullet wording |
| Contributing | 5 | 1–2 lines inviting contributions, issues, and forks, plus one compact line mentioning `uv run ruff check .` and `uv run pytest` | Total `README.md` target < 140 lines |
