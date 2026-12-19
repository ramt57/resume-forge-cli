"""OpenAI-compatible LLM provider targeting local endpoints (Ollama / LM Studio)."""

from __future__ import annotations

from typing import Any

import openai
from openai import OpenAI

from resume_forge.llm.base import (
    LLMConnectionError,
    LLMProvider,
    SchemaValidationError,
    T,
    validate_json_response,
)


class LocalOpenAIProvider(LLMProvider):
    """Structured-output provider backed by a local OpenAI-compatible HTTP endpoint."""

    provider_name: str = "local"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = 120.0,
        client: Any | None = None,
    ) -> None:
        self.base_url = base_url.strip()
        self.model_name = model.strip()
        self.timeout = timeout
        resolved_key = (api_key or "").strip() or "local-no-key"
        self._client = (
            client
            if client is not None
            else OpenAI(base_url=self.base_url, api_key=resolved_key, timeout=timeout)
        )

    def _create_completion(self, prompt: str, response_format: dict[str, Any]) -> Any:
        return self._client.chat.completions.create(
            model=self.model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            response_format=response_format,
        )

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        """Request structured JSON from the local server and validate against response_model."""
        json_schema_format: dict[str, Any] = {
            "type": "json_schema",
            "json_schema": {
                "name": response_model.__name__,
                "strict": True,
                "schema": response_model.model_json_schema(),
            },
        }

        try:
            response = self._create_completion(prompt, json_schema_format)
        except openai.APIStatusError as exc:
            if exc.status_code == 400:
                try:
                    response = self._create_completion(prompt, {"type": "json_object"})
                except (
                    openai.APIConnectionError,
                    openai.APITimeoutError,
                    openai.APIStatusError,
                    OSError,
                ) as fallback_exc:
                    raise LLMConnectionError(
                        f"Local LLM endpoint at {self.base_url} failed: {fallback_exc}"
                    ) from fallback_exc
            else:
                raise LLMConnectionError(
                    f"Local LLM endpoint at {self.base_url} returned HTTP "
                    f"{exc.status_code}: {exc.message}"
                ) from exc
        except (openai.APIConnectionError, openai.APITimeoutError, OSError) as exc:
            raise LLMConnectionError(
                f"Could not reach local LLM endpoint at {self.base_url}. "
                "Ensure Ollama or LM Studio is running and LOCAL_LLM_BASE_URL is correct."
            ) from exc

        choices = getattr(response, "choices", None)
        if not choices:
            raise SchemaValidationError(
                f"Local LLM returned no completion choices for {response_model.__name__}."
            )

        raw_content = getattr(choices[0].message, "content", None)
        return validate_json_response(raw_content, response_model)
