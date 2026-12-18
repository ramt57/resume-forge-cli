# Phase 0 Research: Pluggable LLM Resume Tailoring Engine

**Feature**: `003-llm-tailoring-engine` | **Date**: 2026-12-18

## Research Decisions

### 1. Local OpenAI-Compatible Structured Output Strategy (Ollama / LM Studio)

- **Decision**: Use the official `openai` Python SDK (`OpenAI(base_url=..., api_key=...)`) with `client.chat.completions.create(...)` and standard `response_format={"type": "json_schema", "json_schema": {"name": response_model.__name__, "strict": True, "schema": response_model.model_json_schema()}}`, followed by explicit local parsing and validation via `response_model.model_validate_json(...)` (after stripping optional Markdown code fences). If a local server rejects `json_schema` mode with a 400-level unsupported-parameter error, fall back once to `response_format={"type": "json_object"}` (or plain JSON prompt completion) and still enforce strict `response_model.model_validate_json(...)` locally.
- **Rationale**: While `client.beta.chat.completions.parse()` works against hosted OpenAI APIs, Ollama and LM Studio have varying support for OpenAI's beta parsing metadata and `$defs`/`additionalProperties` handling. Explicit `response_format` with local Pydantic `model_validate_json` works reliably across both Ollama (`http://localhost:11434/v1`) and LM Studio (`http://localhost:1234/v1`) while guaranteeing strict `extra="forbid"` enforcement in Python.
- **Alternatives Considered**:
  - `client.beta.chat.completions.parse`: Rejected due to brittle behavior with local OpenAI-compatible servers.
  - Separate `ollama` and `lmstudio` native SDKs: Rejected because the requirement specifies a single OpenAI-compatible `local_provider.py` targeting any local OpenAI-compatible endpoint via `LOCAL_LLM_BASE_URL`.

### 2. Gemini API Structured Output Strategy (`google-genai`)

- **Decision**: Use the official `google-genai` SDK (`google.genai.Client(api_key=...)`) calling `client.models.generate_content(...)` with `types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=response_model.model_json_schema(), temperature=0.1)`, then parse `response.text` locally with `response_model.model_validate_json(...)`.
- **Rationale**: `TailoredResume` contains `skills: dict[StrictStr, list[StrictStr]]` and `model_config = ConfigDict(extra="forbid")`, which emit `"additionalProperties"` in JSON Schema. Gemini's legacy `response_schema` OpenAPI subset rejects `additionalProperties` with `ValueError`, whereas `response_json_schema` accepts standard JSON Schema dictionaries directly from `model_json_schema()`. Always validating `response.text` with Pydantic guarantees `extra="forbid"` enforcement regardless of SDK parsing behavior.
- **Alternatives Considered**:
  - Passing `response_schema=TailoredResume`: Rejected because `dict[StrictStr, list[StrictStr]]` and `extra="forbid"` emit `additionalProperties`, which `response_schema` rejects.
  - Changing `TailoredResume.skills` from a `dict` to a list of key/value models: Rejected because Phase 1/2 contracts (`schema.py`, `renderer.py`, `templates/ats_classic.docx`) already establish `skills: dict[str, list[str]]`.

### 3. `.env` Loading and Configuration Precedence

- **Decision**: Use `python-dotenv` (`load_dotenv(override=False)`) inside the provider factory/config resolver before reading environment variables. Precedence order is: CLI flags (`--provider`, `--model`) > process environment variables > `.env` file values > built-in defaults (`GEMINI_MODEL="gemini-2.5-flash"`, `LOCAL_LLM_API_KEY="local-no-key"`).
- **Rationale**: Aligns directly with Clarification Q2. `override=False` ensures shell exports and `pytest` `monkeypatch.setenv` fixtures are never overwritten by a developer's local `.env` file on disk.
- **Alternatives Considered**:
  - Manual `.env` parser: Rejected to avoid edge-case bugs with quoting, comments, and escaping.
  - `load_dotenv(override=True)`: Rejected because it breaks test isolation and shell overrides.

### 4. Bounded Retry Boundary vs Fail-Fast Errors

- **Decision**: Separate provider errors into non-retryable configuration/connectivity errors (`LLMConfigError`, `LLMConnectionError`) and retryable schema/format errors (`SchemaValidationError`, `pydantic.ValidationError`). `tailor_resume` retries up to `max_attempts=2` total attempts only on validation/JSON-decoding failures, appending the exact validation error summary to the retry prompt so the model can self-correct. Configuration and connectivity/auth errors fail immediately without retrying.
- **Rationale**: Retrying an unreachable local server or missing API key wastes time and masks actionable setup errors; retrying schema validation failures once with error feedback cleanly resolves transient formatting/extra-key mistakes.
- **Alternatives Considered**:
  - Blindly retrying all exceptions: Rejected because unreachable local servers would hang for double the timeout.
  - Retrying inside individual providers only: Rejected because centralizing bounded retry in `tailor.py` ensures mocked `LLMProvider` implementations in unit tests exercise the exact same retry behavior as production providers.

### 5. Offline Testing Strategy Without Live Network Calls

- **Decision**: Test `tailor.py` and `cli.py` using lightweight `MockLLMProvider(LLMProvider)` fakes returning deterministic `TailoredResume` instances or scripted failure sequences, and test `LocalOpenAIProvider` / `GeminiProvider` by injecting mocked SDK client objects (or patching SDK constructors) and verifying payload shape, error translation, and secret redaction.
- **Rationale**: Satisfies Constitution Principles II, IV, and VI—zero live network calls, deterministic CI execution, and 100% coverage of prompt construction, retry logic, error diagnostics, and `.docx`/`.json` output verification.
- **Alternatives Considered**:
  - Running live local HTTP test servers in `pytest`: Rejected as unnecessary complexity when SDK client injection cleanly exercises provider logic.
