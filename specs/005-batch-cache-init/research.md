# Research & Design Decisions: Phase 5 (`005-batch-cache-init`)

**Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

## Decision 1: Cache Hashing Strategy & Manifest Format

- **Decision**: Add `src/resume_forge/cache.py` using Python stdlib `hashlib.sha256`, `json`, `os`, and `pathlib` only (zero new dependencies). Hash each file input's raw bytes individually (`profile_sha256`, `jd_sha256`, `template_sha256`), assemble a canonical JSON payload (`cache_schema_version`, file hashes, normalized `provider`, resolved `model`, and boolean flags `pdf`, `save_json`, `report`) with `sort_keys=True, separators=(",", ":")`, and compute SHA-256 over the encoded payload. Persist entries in `<output_dir>/.cache.json` using atomic write-and-replace (`tempfile` sibling + `os.replace`).
- **Rationale**: Hashing individual raw files into canonical JSON eliminates delimiter-collision bugs, handles binary `.docx` files cleanly, bounds memory usage via chunked reads, and embeds a schema version so future format changes invalidate cleanly. Atomic writes prevent interrupted batch runs from corrupting `.cache.json`. Placing the manifest inside `<output_dir>/` keeps `output/.cache.json` automatically excluded by `.gitignore` (`output/*`) and isolates runs using custom `--output-dir`.
- **Alternatives considered**:
  - Concatenating raw bytes directly with a separator: rejected due to theoretical boundary ambiguity when inputs contain the separator.
  - Storing cache in `.resume_forge_cache/` at repo root: rejected because the spec places it at `output/.cache.json` and root dot-directories would require `.gitignore` changes.
  - Adding SQLite or `diskcache`: rejected as unnecessary complexity and extra dependency for a flat directory of JD files.

## Decision 2: Provider Identity Resolution for Cache Keys

- **Decision**: Add a `provider_name: str` attribute on `LocalOpenAIProvider` (`"local"`) and `GeminiProvider` (`"gemini"`). In `batch`, resolve the provider once upfront via the existing `create_provider(provider_name=..., model=...)` factory (which performs zero network calls during initialization), then read `provider_name` (falling back to normalized `--provider`, `RESUME_FORGE_PROVIDER`, or provider class name for mocked test doubles) and `model_name`.
- **Rationale**: Reusing `create_provider()` satisfies FR-010 (fail fast on missing/invalid config before iterating over JDs), keeps existing `cli.create_provider` monkeypatching patterns in tests working unchanged, reflects `.env` defaults accurately for real providers, and introduces zero live network calls even on cache-hit runs.
- **Alternatives considered**:
  - Duplicating `.env` parsing logic inside `cache.py` or `cli.py`: rejected because `llm/factory.py` is already the single source of truth for provider and model resolution.
  - Calling `create_provider()` lazily only on cache misses: rejected because changing `RESUME_FORGE_PROVIDER` or `LOCAL_LLM_MODEL` / `GEMINI_MODEL` in `.env` must participate in the cache key before checking for hits.

## Decision 3: Shared Single-JD Pipeline Extraction

- **Decision**: Extract a non-printing internal helper `_execute_tailor_pipeline(...)` in `src/resume_forge/cli.py` returning a structured result (`TailorPipelineResult`) containing the rendered `.docx` path, optional `.json`/`.pdf`/`_report.md` paths, `VerificationReport`, resolved model name, and PDF page count. Both `tailor` and `batch` call this helper; `tailor` prints its existing single-resume summary and exits non-zero on failure, while `batch` suppresses per-JD tables/panels, records `DONE`/`FAILED`, updates the cache only on pass, and renders the final Rich summary table.
- **Rationale**: Guarantees identical tailoring, rendering, PDF export, grounding, template-tag, keyword coverage, and Markdown report semantics between `tailor` and `batch` with zero duplicated logic and zero regressions to `tailor`.
- **Alternatives considered**:
  - Calling `tailor()` CLI command directly via subprocess or Typer invocation: rejected because subprocesses add startup overhead (risking the `<1s` cache-hit target), prevent clean progress-bar integration, and complicate offline mocking.
  - Keeping separate inline pipelines for `tailor` and `batch`: rejected due to drift risk between single and batch quality gates.

## Decision 4: Bundled Starter File Fallback for `resume-forge init`

- **Decision**: Store canonical bundled copies of the starter templates under `src/resume_forge/starter/` (`master_profile.example.json` and `.env.example`), read via `importlib.resources.files("resume_forge.starter")`. Resolve each starter source from the current working directory first (`data/master_profile.example.json`, `.env.example`), falling back to the bundled package copy when absent, copying bytes with `read_bytes()`/`write_bytes()`. Add a unit test verifying byte-for-byte parity between the repo-root `.example` files and `src/resume_forge/starter/`.
- **Rationale**: Satisfies the clarified Q1 requirement cleanly in *every* execution mode: cloned repo, editable install (`uv run`), built wheel, and isolated empty `tmp_path` directories during tests. Using `read_bytes()`/`write_bytes()` also avoids filesystem path assumptions if installed from a zipped wheel. Both files contain synthetic template data only (compliant with Constitution II).
- **Alternatives considered**:
  - Hatchling `force-include` only: rejected because editable installs do not reliably place `force-include` targets inside `src/resume_forge/` for `importlib.resources` lookups in empty working directories.
  - CWD-only lookup: rejected in clarification Q1.

## Decision 5: Batch Progress Bar, Summary Table & Failure Isolation

- **Decision**: Use `rich.progress.Progress` (transient or clean completed bar with `TextColumn`, `BarColumn`, `MofNCompleteColumn`, `TimeElapsedColumn`) wrapping the sorted JD loop, and print a single compact `rich.table.Table` (`Batch Summary`) after completion with columns: `JD`, `Status`, `Output`, `Keywords`, `Pages`, `Error`. Capture `TailoringError`, `LLMProviderError`, `RenderError`, `PDFExportError`, `VerificationError`, `OSError`, `UnicodeDecodeError`, and output-path collision errors per JD so one bad file never aborts the batch. For post-render verification failures (grounding mismatch, template markers, or `--strict` >1 page), keep all generated files (including `_report.md`) on disk per Q2, mark `FAILED`, and omit the cache entry. For non-strict PDFs >1 page, mark `DONE`, render `Pages` as `[bold yellow]<n> (WARN)[/bold yellow]`, and cache the entry per Q3.
- **Rationale**: Directly implements Q2, Q3, and Q4, keeps multi-JD output scannable, preserves `_report.md` for debugging failures, and guarantees deterministic exit codes (`0` iff zero `FAILED` items).
- **Alternatives considered**:
  - Printing full per-JD verification tables during the loop: rejected in clarification Q4.
  - Rolling back artifacts on post-render verification failure: rejected in clarification Q2.
  - Introducing a 4th `WARN` row status: rejected in clarification Q3.

## Decision 6: Duplicate-Stem Collision & Cache-Hit Strict Check

- **Decision**: Key `.cache.json` entries by the JD filename (`jd_path.name`). During batch iteration, track normalized output `.docx` paths (`os.path.normcase(str(resolved_output.resolve()))`) in a `seen_outputs` set; the sorted-first JD proceeds normally, and any subsequent colliding JD (e.g., `role.md` after `role.txt`) is marked `FAILED` with an explicit collision error without touching disk or cache. On cache hits when `--pdf` and `--strict` are both enabled, inspect the cached `pdf_page_count`: if `pdf_page_count > 1`, report status `FAILED` with error `"PDF exceeds 1 page (<n> pages) under --strict."` (without re-running the LLM) and exit non-zero.
- **Rationale**: Prevents silent overwriting and cache masking across same-stem files on both case-sensitive and case-insensitive filesystems, and guarantees `--strict` produces consistent exit codes across cached and uncached runs without wasted inference.
- **Alternatives considered**:
  - Keying cache by bare stem (`jd_path.stem`): rejected because `role.txt` and `role.md` would overwrite each other's cache entry silently.
  - Re-running the LLM whenever `--strict` is toggled: rejected because `--strict` does not change generated document bytes.

## Decision 7: No New Dependencies & Zero Live Network Calls

- **Decision**: Keep `pyproject.toml` dependencies unchanged. All Phase 5 unit and CLI tests live offline using `tmp_path`, `monkeypatch`, Typer `CliRunner`, and a `FakeProvider` subclass of `LLMProvider` (with zero network calls).
- **Rationale**: Minimizes install footprint and strictly obeys Constitution I, IV, and VI.
- **Alternatives considered**: None needed; stdlib + existing dependencies (`typer`, `rich`, `pydantic`) cover every requirement cleanly.
