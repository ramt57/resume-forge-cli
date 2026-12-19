"""Unit tests for LLM providers and provider factory resolution (offline, mocked SDKs)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx2
import openai
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel, ConfigDict

from resume_forge.llm.base import LLMConfigError, LLMConnectionError, SchemaValidationError
from resume_forge.llm.factory import create_provider
from resume_forge.llm.gemini_provider import DEFAULT_GEMINI_MODEL, GeminiProvider
from resume_forge.llm.local_provider import LocalOpenAIProvider


class _StrictSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    score: int


def _dummy_request() -> httpx2.Request:
    return httpx2.Request("POST", "http://localhost:11434/v1/chat/completions")


def _dummy_response(status_code: int, body: dict[str, Any] | None = None) -> httpx2.Response:
    return httpx2.Response(status_code=status_code, json=body or {}, request=_dummy_request())


class _FakeLocalCompletions:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        next_item = self._outcomes.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return next_item


def _make_local_client(outcomes: list[Any]) -> tuple[Any, _FakeLocalCompletions]:
    completions = _FakeLocalCompletions(outcomes)
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return client, completions


def test_local_provider_parses_structured_json_with_fences() -> None:
    msg = SimpleNamespace(content='```json\n{"title": "Staff Engineer", "score": 95}\n```')
    resp = SimpleNamespace(choices=[SimpleNamespace(message=msg)])
    client, completions = _make_local_client([resp])

    provider = LocalOpenAIProvider(
        base_url="http://localhost:11434/v1",
        model="qwen2.5:14b",
        api_key=None,
        client=client,
    )
    result = provider.generate_structured("prompt", _StrictSample)

    assert result == _StrictSample(title="Staff Engineer", score=95)
    assert len(completions.calls) == 1
    assert completions.calls[0]["response_format"]["type"] == "json_schema"
    assert completions.calls[0]["model"] == "qwen2.5:14b"


def test_local_provider_falls_back_to_json_object_on_400() -> None:
    err_400 = openai.BadRequestError(
        message="json_schema unsupported",
        response=_dummy_response(400, {"error": {"message": "json_schema unsupported"}}),
        body=None,
    )
    msg = SimpleNamespace(content='{"title": "Platform Lead", "score": 88}')
    resp = SimpleNamespace(choices=[SimpleNamespace(message=msg)])
    client, completions = _make_local_client([err_400, resp])

    provider = LocalOpenAIProvider(
        base_url="http://localhost:1234/v1",
        model="local-model",
        client=client,
    )
    result = provider.generate_structured("prompt", _StrictSample)

    assert result == _StrictSample(title="Platform Lead", score=88)
    assert [c["response_format"]["type"] for c in completions.calls] == [
        "json_schema",
        "json_object",
    ]


def test_local_provider_raises_connection_error_when_unreachable() -> None:
    conn_err = openai.APIConnectionError(request=_dummy_request())
    client, _ = _make_local_client([conn_err])

    provider = LocalOpenAIProvider(
        base_url="http://localhost:11434/v1",
        model="qwen2.5:14b",
        client=client,
    )

    with pytest.raises(LLMConnectionError, match=r"http://localhost:11434/v1"):
        provider.generate_structured("prompt", _StrictSample)


def test_local_provider_raises_schema_validation_error_on_extra_keys() -> None:
    msg = SimpleNamespace(content='{"title": "Dev", "score": 10, "invented": "bad"}')
    resp = SimpleNamespace(choices=[SimpleNamespace(message=msg)])
    client, _ = _make_local_client([resp])

    provider = LocalOpenAIProvider(
        base_url="http://localhost:11434/v1",
        model="qwen2.5:14b",
        client=client,
    )

    with pytest.raises(SchemaValidationError, match="invented"):
        provider.generate_structured("prompt", _StrictSample)


class _FakeGeminiModels:
    def __init__(self, outcomes: list[Any]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        next_item = self._outcomes.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return next_item


def test_gemini_provider_uses_response_json_schema_and_default_model() -> None:
    models = _FakeGeminiModels([SimpleNamespace(text='{"title": "ML Engineer", "score": 99}')])
    client = SimpleNamespace(models=models)

    provider = GeminiProvider(api_key="test-secret-key", client=client)
    result = provider.generate_structured("prompt", _StrictSample)

    assert provider.model_name == DEFAULT_GEMINI_MODEL == "gemini-2.5-flash"
    assert result == _StrictSample(title="ML Engineer", score=99)
    call_cfg = models.calls[0]["config"]
    assert call_cfg.response_mime_type == "application/json"
    assert call_cfg.response_json_schema == _StrictSample.model_json_schema()


def test_gemini_provider_redacts_api_key_in_connection_errors() -> None:
    secret = "AIza-super-secret-value-123"
    api_err = genai_errors.APIError(
        401,
        {"error": {"message": f"Invalid key {secret}"}},
        None,
    )
    models = _FakeGeminiModels([api_err])
    client = SimpleNamespace(models=models)

    provider = GeminiProvider(api_key=secret, model="gemini-2.5-flash", client=client)

    with pytest.raises(LLMConnectionError) as exc_info:
        provider.generate_structured("prompt", _StrictSample)

    assert secret not in str(exc_info.value)


def test_create_provider_selects_local_and_gemini_with_env_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "RESUME_FORGE_PROVIDER",
        "LOCAL_LLM_BASE_URL",
        "LOCAL_LLM_MODEL",
        "LOCAL_LLM_API_KEY",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        "\n".join(
            [
                "RESUME_FORGE_PROVIDER=local",
                "LOCAL_LLM_BASE_URL=http://localhost:11434/v1",
                "LOCAL_LLM_MODEL=qwen2.5:14b",
                "GEMINI_API_KEY=dotenv-gemini-key",
            ]
        ),
        encoding="utf-8",
    )

    # OS env takes precedence over .env, and CLI flags take precedence over OS env
    monkeypatch.setenv("LOCAL_LLM_MODEL", "llama3.1:8b")

    local_from_dotenv = create_provider(dotenv_path=dotenv_file)
    assert isinstance(local_from_dotenv, LocalOpenAIProvider)
    assert local_from_dotenv.model_name == "llama3.1:8b"

    local_cli_override = create_provider(
        provider_name="local",
        model="mistral-nemo",
        dotenv_path=dotenv_file,
    )
    assert isinstance(local_cli_override, LocalOpenAIProvider)
    assert local_cli_override.model_name == "mistral-nemo"

    gemini_cli_override = create_provider(provider_name="gemini", dotenv_path=dotenv_file)
    assert isinstance(gemini_cli_override, GeminiProvider)
    assert gemini_cli_override.model_name == "gemini-2.5-flash"


def test_create_provider_missing_or_invalid_config_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in (
        "RESUME_FORGE_PROVIDER",
        "LOCAL_LLM_BASE_URL",
        "LOCAL_LLM_MODEL",
        "LOCAL_LLM_API_KEY",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    empty_env = tmp_path / ".env"
    empty_env.write_text("", encoding="utf-8")

    with pytest.raises(LLMConfigError, match="RESUME_FORGE_PROVIDER"):
        create_provider(dotenv_path=empty_env)

    with pytest.raises(LLMConfigError, match="Unsupported provider"):
        create_provider(provider_name="anthropic", dotenv_path=empty_env)

    with pytest.raises(LLMConfigError, match="LOCAL_LLM_BASE_URL"):
        create_provider(provider_name="local", dotenv_path=empty_env)

    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://localhost:11434/v1")
    with pytest.raises(LLMConfigError, match="LOCAL_LLM_MODEL"):
        create_provider(provider_name="local", dotenv_path=empty_env)

    with pytest.raises(LLMConfigError, match="GEMINI_API_KEY"):
        create_provider(provider_name="gemini", dotenv_path=empty_env)


def test_create_provider_uses_cwd_dotenv_and_ignores_repo_dotenv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in (
        "RESUME_FORGE_PROVIDER",
        "LOCAL_LLM_BASE_URL",
        "LOCAL_LLM_MODEL",
        "LOCAL_LLM_API_KEY",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    monkeypatch.chdir(tmp_path)
    with pytest.raises(LLMConfigError, match="RESUME_FORGE_PROVIDER"):
        create_provider()
