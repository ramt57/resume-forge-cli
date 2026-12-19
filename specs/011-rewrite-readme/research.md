# Research & Design Decisions: Rewrite README

**Feature**: `011-rewrite-readme` | **Date**: 2026-12-20

## Decision 1: Collapsible `<details>` Blocks for Install Methods

- **Decision**: Use standard HTML `<details><summary>...</summary>` blocks with a blank line immediately after `</summary>` for each of the 5 install methods (`uv`, Linux, macOS, Windows, Android Termux).
- **Rationale**: GitHub-Flavored Markdown supports `<details>` natively while keeping default vertical height minimal (5 collapsed lines). A blank line after `</summary>` guarantees fenced code blocks inside each `<details>` block render properly on GitHub and VS Code.
- **Alternatives considered**:
  - Open subsections (`### Linux`, `### macOS`, etc.): rejected because it adds excessive vertical space for users who only need one platform.
  - Multi-tab syntax: unsupported in standard GitHub README Markdown.

## Decision 2: Termux Installation Dependencies

- **Decision**: Provide the standard Android Termux `pkg install` command for building native Python wheels (`python`, `libxml2`, `libxslt`, `libjpeg-turbo`, `zlib`, `rust`, `binutils`, `clang`) followed by `pip install git+https://github.com/ramt57/resume-forge-cli.git`.
- **Rationale**: `resume-forge` depends on `python-docx`/`docxtpl` (`lxml` needs `libxml2`/`libxslt`), `reportlab` (`pillow` needs `libjpeg-turbo`/`zlib`), and `pydantic` (`pydantic-core` may compile via `rust`/`clang` when prebuilt Termux wheels aren't available).
- **Alternatives considered**:
  - `pip install` alone: fails on fresh Termux environments due to missing C/XML/Rust headers.

## Decision 3: Existing README Contract Test Strategy

- **Decision**: Update `tests/test_templates.py::test_readme_documents_principles_cli_privacy_and_tests` to validate the new concise README contract:
  - ASCII banner + core description (`local-first`, `offline`, `master_profile.json`, `docxtpl`)
  - All 5 collapsible `<details>` install methods (`uv`, `resume-forge-linux`, `resume-forge-macos` + Intel Mac note, `resume-forge-windows.exe`, Termux `pkg install` + `pip install git+`)
  - All 7 commands (`init`, `validate`, `import-template`, `render`, `tailor`, `batch`, `verify`) and key flags (`--input`, `--template`, `--output`, `--provider`)
  - All Important Notes bullets (Content vs. Layout, Getting a PDF / `soffice --headless --convert-to pdf`, Custom templates `.get()` & `{%p`, local gitignored paths)
  - Contributing section with `uv run ruff check .` and `uv run pytest`
  - **Negative assertions**: assert `"--pdf" not in content.lower()` and `"--style" not in content.lower()`
- **Rationale**: Keeps automated regression protection aligned with the clarified specification (Option A) and guarantees `--pdf` and `--style` cannot creep back into `README.md`.
- **Alternatives considered**:
  - Deleting the test: loses regression protection against accidental reintroduction of `--pdf`/`--style` or missing sections.
  - Keeping old assertions: fails on intentional omissions (`--pdf`, `--style`, verbose headings).

## Decision 4: ASCII Art Banner Choice

- **Decision**: Use a compact, clean monospace ASCII banner spelling `resume-forge` in a plain fenced code block (width <= 80 chars so it never wraps on mobile or split panes).
- **Rationale**: Reads crisply on both light and dark themes without external image hosting or broken links offline.
- **Alternatives considered**:
  - External SVG/PNG logo: breaks offline viewing and adds extra repo assets.
