# Interface Contracts: `import-profile`, LLM Providers & README v0.2.0

## 1. CLI Contract: `resume-forge import-profile`

### Command Signature

```text
resume-forge import-profile <input_file> [OPTIONS]
```

### Arguments & Options

| Flag / Argument | Type | Default | Description |
|-----------------|------|---------|-------------|
| `input_file` | `Path` (positional, required) | — | Path to an existing `.docx` resume (or `.pdf` if `pypdf` is available) |
| `-o`, `--output` | `Path` | `data/master_profile.json` | Destination path for validated `MasterProfile` JSON |
| `-p`, `--provider` | `str \| None` | `None` (falls back to `RESUME_FORGE_PROVIDER`) | LLM provider (`local`, `gemini`, `openai`, `anthropic`) |
| `-m`, `--model` | `str \| None` | `None` (falls back to provider env default) | Model identifier override |
| `--force` | `bool` flag | `False` | Allow overwriting an existing file at `--output` |

### Exit Codes & Side Effects

| Condition | Exit Code | Output File Side Effect | Message Requirement |
|-----------|-----------|--------------------------|---------------------|
| Valid `.docx` / `.pdf` + valid `MasterProfile` JSON | `0` | Parent dirs created; JSON written (UTF-8, `indent=2`, trailing newline) | Rich summary with output path + reminder to review and run `resume-forge validate` |
| Output exists without `--force` | `1` | Unchanged (checked **before** calling LLM) | Clear error instructing user to pass `--force` |
| Output exists with `--force` + valid import | `0` | Overwritten with validated JSON | Rich summary |
| `.pdf` passed when `pypdf` unavailable | `1` | Not created/modified | Clean error with hint to pass `.docx` |
| Missing file / directory / unsupported extension | `1` | Not created/modified | Error listing supported formats (`.docx`, `.pdf`) |
| Empty or whitespace-only extracted text | `1` | Not created/modified | Clear error explaining no text was extracted |
| LLM config error / connection error | `1` | Not created/modified | Sanitized actionable error (never prints API keys) |
| Malformed JSON or `MasterProfile` validation failure | `1` | Not created/modified | Clear error listing validation failure details |

## 2. LLM Provider Factory Contract (`src/resume_forge/llm/factory.py`)

- `SUPPORTED_PROVIDERS = ("local", "gemini", "openai", "anthropic")`
- `create_provider(provider_name: str | None = None, model: str | None = None, dotenv_path: Path | None = None) -> LLMProvider`
- Resolution precedence: CLI argument > OS environment variable > `.env` file (`override=False`).
- Missing required credentials (e.g., `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `LOCAL_LLM_BASE_URL`) raise `LLMConfigError` with actionable remediation text.
- Unsupported provider names raise `LLMConfigError` listing all four supported providers.
- All providers expose `generate_structured(prompt: str, response_model: type[T]) -> T` and validate output via `validate_json_response`.

## 3. Documentation Contract (`README.md` & `.env.example`)

- `README.md`:
  - Total line count strictly `< 140` lines.
  - Zero occurrences of `--pdf` or `--style` (case-insensitive).
  - Keeps 5 collapsible `<details>` install blocks.
  - Lists `import-profile` immediately after `init` in `Quickstart & Commands`.
  - Shows both ways to create `data/master_profile.json`:
    1. `resume-forge import-profile path/to/resume.docx -o data/master_profile.json`
    2. Paste existing resume text + `data/master_profile.example.json` into any LLM of choice, save to `data/master_profile.json`, and run `resume-forge validate`.
  - Uses provider-agnostic wording: local models (Ollama/LM Studio) or cloud providers (Gemini, OpenAI, Anthropic, or OpenAI-compatible API) — no Gemini-only wording such as "Gemini key".
- `.env.example` and `src/resume_forge/starter/.env.example`:
  - Document `local`, `gemini`, `openai`, and `anthropic` configuration blocks clearly with provider-agnostic header comments.
  - Keep existing `RESUME_FORGE_PROVIDER`, `LOCAL_LLM_*`, and `GEMINI_*` variable names intact for backward compatibility.
