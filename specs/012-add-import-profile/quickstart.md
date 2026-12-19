# Quickstart Validation Guide: `import-profile` & v0.2.0 Updates

## Prerequisites

- Python 3.11+ with `uv`
- Feature branch dependencies synced via `uv sync --dev` (includes `anthropic` once added to `pyproject.toml`)
- No live LLM endpoint or API key required for automated tests

## Offline Automated Verification

1. **Run linter**:
   ```bash
   uv run ruff check .
   ```
   Expected: exit code `0`, zero lint errors.

2. **Run full test suite**:
   ```bash
   uv run pytest
   ```
   Expected: exit code `0`, all existing and new tests pass with zero live network calls, including:
   - `import-profile` valid `.docx` save (mocked LLM) → exit `0`, valid `MasterProfile` JSON, Rich summary with `resume-forge validate` reminder
   - `import-profile` `.pdf` with `pypdf` installed → exit `0`
   - `import-profile` `.pdf` with `pypdf` missing (simulated `ImportError`) → exit `1`, `.docx` hint
   - `import-profile` invalid JSON / schema failure → exit `1`, output file not written
   - `import-profile` existing output without `--force` → exit `1`, original file unchanged, LLM not called
   - `import-profile` existing output with `--force` → exit `0`, file overwritten
   - Relaxed optional contact/metadata fields in `MasterProfile` and `TailoredBasics` (and invalid email/URL rejected when provided)
   - Mocked unit tests for `OpenAIProvider`, `AnthropicProvider`, and `create_provider` for all four providers (`local`, `gemini`, `openai`, `anthropic`)
   - `README.md` contract test (`< 140` lines, `import-profile` right after `init`, both profile-creation methods, no `--pdf`/`--style`, provider-agnostic wording)

## Manual End-to-End Smoke Check (Optional, with Configured Provider)

1. **Help output**:
   ```bash
   uv run resume-forge import-profile --help
   ```
   Verify arguments/options match [contracts/cli-contract.md](./contracts/cli-contract.md) and provider wording lists `local`, `gemini`, `openai`, and `anthropic`.

2. **Import from `.docx` and validate**:
   ```bash
   uv run resume-forge import-profile path/to/resume.docx -o /tmp/test_profile.json
   uv run resume-forge validate --input /tmp/test_profile.json
   ```
   Verify confirmation summary prints `/tmp/test_profile.json` and the `resume-forge validate` reminder, and `validate` exits `0`.

3. **Overwrite guard**:
   Re-run the same `import-profile` command without `--force`; verify exit `1` and unchanged file.

See [data-model.md](./data-model.md) for schema rules and [contracts/cli-contract.md](./contracts/cli-contract.md) for full exit-code and flag specifications.
