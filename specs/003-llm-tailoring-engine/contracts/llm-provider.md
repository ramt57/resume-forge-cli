# Interface Contract: LLM Provider Layer (`src/resume_forge/llm/`)

**Feature**: `003-llm-tailoring-engine` | **Date**: 2026-12-18

## 1. Abstract Provider Interface (`llm/base.py`)

```python
T = TypeVar("T", bound=BaseModel)

class LLMProvider(ABC):
    """Abstract contract for structured LLM generation backends."""

    model_name: str

    @abstractmethod
    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        """Send prompt to backend and return a strictly validated response_model instance."""
```

### Contract Guarantees
- Returns an instance of `response_model` validated via Pydantic (`model_validate` / `model_validate_json`).
- Raises `SchemaValidationError` when the backend returns empty content, invalid JSON, or JSON that fails `response_model` validation (including `extra="forbid"` extra keys).
- Raises `LLMConnectionError` when the backend is unreachable, times out, rejects authentication, or returns an unexpected HTTP/API error.
- MUST NOT expose secrets (such as `GEMINI_API_KEY` or `LOCAL_LLM_API_KEY`) in exception messages.

## 2. Local OpenAI-Compatible Provider (`llm/local_provider.py`)

```python
class LocalOpenAIProvider(LLMProvider):
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = 120.0,
        client: Any | None = None,  # Dependency-injection hook for offline unit tests
    ) -> None: ...
```

- Uses `openai.OpenAI(base_url=base_url, api_key=api_key or "local-no-key", timeout=timeout)` unless an injected `client` is provided.
- Sends `chat.completions.create` with `temperature=0.1` and `response_format={"type": "json_schema", "json_schema": {"name": response_model.__name__, "strict": True, "schema": response_model.model_json_schema()}}`.
- If the local endpoint rejects `json_schema` with a 400 unsupported-parameter error, retries once within the call using `response_format={"type": "json_object"}` before parsing locally.
- Strips optional Markdown ```json code fences before `response_model.model_validate_json(...)`.

## 3. Gemini Provider (`llm/gemini_provider.py`)

```python
class GeminiProvider(LLMProvider):
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        client: Any | None = None,  # Dependency-injection hook for offline unit tests
    ) -> None: ...
```

- Uses `google.genai.Client(api_key=api_key)` unless an injected `client` is provided.
- Calls `client.models.generate_content(...)` with `types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=response_model.model_json_schema(), temperature=0.1)`.
- Strips optional Markdown code fences from `response.text` and validates via `response_model.model_validate_json(...)`.

## 4. Provider Factory (`llm/factory.py`)

```python
def create_provider(
    provider_name: str | None = None,
    model: str | None = None,
    dotenv_path: Path | None = None,
) -> LLMProvider:
```

- Calls `load_dotenv(dotenv_path=dotenv_path, override=False)` so `.env` provides defaults without overriding existing shell/test environment variables.
- Resolves provider from `provider_name` (CLI `--provider`) or `os.getenv("RESUME_FORGE_PROVIDER")` (normalized lowercase/trimmed).
- Raises `LLMConfigError` with actionable setup guidance if:
  - Provider is missing or not in `{"local", "gemini"}`.
  - `local` is missing `LOCAL_LLM_BASE_URL` or missing both `--model` and `LOCAL_LLM_MODEL`.
  - `gemini` is missing `GEMINI_API_KEY`.
