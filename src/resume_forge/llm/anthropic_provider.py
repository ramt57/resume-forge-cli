"""Native Anthropic SDK provider for structured JSON generation."""

from __future__ import annotations

import json
from typing import Any

import anthropic

from resume_forge.llm.base import (
    LLMConnectionError,
    LLMProvider,
    SchemaValidationError,
    T,
    validate_json_response,
)

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-4-20250514"
DEFAULT_MAX_TOKENS = 4096


class AnthropicProvider(LLMProvider):
    """Structured-output provider backed by the Anthropic Messages API."""

    provider_name: str = "anthropic"

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_ANTHROPIC_MODEL,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        timeout: float = 120.0,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self.model_name = model.strip() or DEFAULT_ANTHROPIC_MODEL
        self.max_tokens = max_tokens
        self.timeout = timeout
        self._client = (
            client
            if client is not None
            else anthropic.Anthropic(api_key=self._api_key, timeout=timeout)
        )

    def _sanitize(self, message: str) -> str:
        if self._api_key and self._api_key in message:
            return message.replace(self._api_key, "***")
        return message

    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        """Call Anthropic Messages API expecting JSON matching response_model."""
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        system_prompt = (
            f"You MUST respond with ONLY a single valid JSON object matching the "
            f"{response_model.__name__} JSON Schema below. Do not include commentary "
            f"or markdown prose outside the JSON object.\n\n{schema_json}"
        )

        try:
            response = self._client.messages.create(
                model=self.model_name,
                max_tokens=self.max_tokens,
                temperature=0.1,
                system=system_prompt,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APIStatusError as exc:
            safe_msg = self._sanitize(str(exc))
            raise LLMConnectionError(
                f"Anthropic API returned HTTP {exc.status_code}: {safe_msg}"
            ) from exc
        except (
            anthropic.APIConnectionError,
            anthropic.APITimeoutError,
            OSError,
            TimeoutError,
        ) as exc:
            safe_msg = self._sanitize(str(exc))
            raise LLMConnectionError(f"Could not reach Anthropic API: {safe_msg}") from exc
        except anthropic.APIError as exc:
            safe_msg = self._sanitize(str(exc))
            raise LLMConnectionError(f"Anthropic API request failed: {safe_msg}") from exc

        blocks = getattr(response, "content", None)
        if not blocks:
            raise SchemaValidationError(
                f"Anthropic API returned no content blocks for {response_model.__name__}."
            )

        text_parts = [
            getattr(block, "text", "")
            for block in blocks
            if getattr(block, "type", "text") == "text"
        ]
        raw_text = "\n".join(part for part in text_parts if part)
        return validate_json_response(raw_text, response_model)
