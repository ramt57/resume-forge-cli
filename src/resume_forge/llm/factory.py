"""Environment loading and factory selection for pluggable LLM providers."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from resume_forge.llm.base import LLMConfigError, LLMProvider
from resume_forge.llm.gemini_provider import DEFAULT_GEMINI_MODEL, GeminiProvider
from resume_forge.llm.local_provider import LocalOpenAIProvider

SUPPORTED_PROVIDERS = ("local", "gemini")


def create_provider(
    provider_name: str | None = None,
    model: str | None = None,
    dotenv_path: Path | None = None,
) -> LLMProvider:
    """Resolve configuration from CLI args, OS env, and .env (without overriding OS env)."""
    if dotenv_path is not None:
        load_dotenv(dotenv_path=dotenv_path, override=False)
    else:
        discovered = find_dotenv(usecwd=True)
        if discovered:
            load_dotenv(dotenv_path=discovered, override=False)

    raw_provider = (
        provider_name if provider_name is not None else os.getenv("RESUME_FORGE_PROVIDER")
    )
    normalized = (raw_provider or "").strip().lower()

    if not normalized:
        supported = ", ".join(SUPPORTED_PROVIDERS)
        raise LLMConfigError(
            "No LLM provider configured. Pass --provider/-p "
            f"({supported}) or set RESUME_FORGE_PROVIDER in .env / environment variables."
        )

    if normalized not in SUPPORTED_PROVIDERS:
        supported = ", ".join(SUPPORTED_PROVIDERS)
        raise LLMConfigError(
            f"Unsupported provider '{raw_provider}'. Choose one of: {supported}."
        )

    if normalized == "local":
        base_url = (os.getenv("LOCAL_LLM_BASE_URL") or "").strip()
        resolved_model = (
            model if model is not None else os.getenv("LOCAL_LLM_MODEL") or ""
        ).strip()
        api_key = os.getenv("LOCAL_LLM_API_KEY")

        missing: list[str] = []
        if not base_url:
            missing.append("LOCAL_LLM_BASE_URL")
        if not resolved_model:
            missing.append("LOCAL_LLM_MODEL (or --model)")
        if missing:
            raise LLMConfigError(
                "Missing local LLM configuration: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and configure your local endpoint."
            )

        return LocalOpenAIProvider(base_url=base_url, model=resolved_model, api_key=api_key)

    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gemini_key:
        raise LLMConfigError(
            "Missing GEMINI_API_KEY for the 'gemini' provider. "
            "Set GEMINI_API_KEY in your environment or .env file."
        )

    resolved_gemini_model = (
        model if model is not None else os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    ).strip() or DEFAULT_GEMINI_MODEL

    return GeminiProvider(api_key=gemini_key, model=resolved_gemini_model)
