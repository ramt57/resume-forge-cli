"""Google GenAI SDK provider for Gemini structured resume tailoring."""

from __future__ import annotations

from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from resume_forge.llm.base import (
    LLMConnectionError,
    LLMProvider,
    T,
    validate_json_response,
)

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


class GeminiProvider(LLMProvider):
    """Structured-output provider backed by the Google GenAI SDK."""

    provider_name: str = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.model_name = model.strip() or DEFAULT_GEMINI_MODEL
        self._client = client if client is not None else genai.Client(api_key=self._api_key)

    def _sanitize(self, message: str) -> str:
        if self._api_key and self._api_key in message:
            return message.replace(self._api_key, "***")
        return message

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        """Call Gemini with response_json_schema and validate against response_model."""
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
            temperature=0.1,
        )

        try:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )
        except genai_errors.APIError as exc:
            safe_msg = self._sanitize(str(exc))
            raise LLMConnectionError(f"Gemini API request failed: {safe_msg}") from exc
        except (OSError, TimeoutError) as exc:
            safe_msg = self._sanitize(str(exc))
            raise LLMConnectionError(f"Could not reach Gemini API: {safe_msg}") from exc

        raw_text = getattr(response, "text", None)
        return validate_json_response(raw_text, response_model)
