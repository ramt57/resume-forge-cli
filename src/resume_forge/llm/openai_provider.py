"""Native OpenAI SDK provider for structured JSON generation."""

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

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


class OpenAIProvider(LLMProvider):
    """Structured-output provider backed by the OpenAI API (or compatible endpoint)."""

    provider_name: str = "openai"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_OPENAI_MODEL,
        base_url: str | None = None,
        timeout: float = 120.0,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.model_name = model.strip() or DEFAULT_OPENAI_MODEL
        self.base_url = (base_url or "").strip() or None
        self.timeout = timeout
        if client is not None:
            self._client = client
        else:
            client_kwargs: dict[str, Any] = {
                "api_key": self._api_key,
                "timeout": timeout,
            }
            if self.base_url:
                client_kwargs["base_url"] = self.base_url
            self._client = OpenAI(**client_kwargs)

    def _sanitize(self, message: str) -> str:
        if self._api_key and self._api_key in message:
            return message.replace(self._api_key, "***")
        return message

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        """Call OpenAI chat completions in JSON mode and validate against response_model."""
        try:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            f"Respond with ONLY a valid JSON object matching the "
                            f"{response_model.__name__} schema. Do not include markdown prose."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                response_format={"type": "json_object"},
            )
        except openai.APIStatusError as exc:
            safe_msg = self._sanitize(str(exc.message))
            raise LLMConnectionError(
                f"OpenAI API returned HTTP {exc.status_code}: {safe_msg}"
            ) from exc
        except (openai.APIConnectionError, openai.APITimeoutError, OSError, TimeoutError) as exc:
            safe_msg = self._sanitize(str(exc))
            raise LLMConnectionError(f"Could not reach OpenAI API: {safe_msg}") from exc

        choices = getattr(response, "choices", None)
        if not choices:
            raise SchemaValidationError(
                f"OpenAI API returned no completion choices for {response_model.__name__}."
            )

        raw_content = getattr(choices[0].message, "content", None)
        return validate_json_response(raw_content, response_model)
