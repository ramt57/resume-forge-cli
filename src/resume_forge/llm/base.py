"""Abstract LLM provider contract, shared JSON validation helpers, and error types."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from resume_forge.validator import format_pydantic_errors

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_PATTERN = re.compile(
    r"^\s*```(?:json)?\s*\r?\n?(.*?)\r?\n?\s*```\s*$",
    re.DOTALL | re.IGNORECASE,
)


class LLMProviderError(Exception):
    """Base exception for all LLM provider failures."""


class LLMConfigError(LLMProviderError):
    """Raised when provider selection or required configuration is missing or invalid."""


class LLMConnectionError(LLMProviderError):
    """Raised when an LLM endpoint is unreachable, times out, or rejects a request."""


class SchemaValidationError(LLMProviderError):
    """Raised when LLM output is empty, invalid JSON, or fails Pydantic schema validation."""


def strip_json_fences(raw_text: str) -> str:
    """Remove surrounding Markdown code fences (e.g., ```json ... ```) if present."""
    stripped = raw_text.strip()
    match = _CODE_FENCE_PATTERN.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def validate_json_response(raw_text: str | None, response_model: type[T]) -> T:
    """Parse raw model text and validate strictly against a Pydantic response_model."""
    if raw_text is None or not raw_text.strip():
        raise SchemaValidationError(
            f"Model returned an empty response; expected {response_model.__name__} JSON."
        )

    cleaned = strip_json_fences(raw_text)
    try:
        return response_model.model_validate_json(cleaned)
    except ValidationError as exc:
        formatted = format_pydantic_errors(exc)
        details = "\n".join(f"  - {line}" for line in formatted)
        raise SchemaValidationError(
            f"Model output failed {response_model.__name__} validation:\n{details}"
        ) from exc


class LLMProvider(ABC):
    """Abstract interface for pluggable structured-output LLM backends."""

    model_name: str

    @abstractmethod
    def generate_structured(self, prompt: str, response_model: type[T]) -> T:
        """Generate and return a validated instance of response_model for the given prompt."""
