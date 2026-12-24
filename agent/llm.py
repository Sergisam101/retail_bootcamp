"""LLM factory: every provider is reached through its OpenAI-compatible API."""
from __future__ import annotations

import os

from langchain_openai import ChatOpenAI

from agent import config


def get_llm(provider: str | None = None, model: str | None = None, temperature: float = 0.0,
            reasoning_effort: str | None = None) -> ChatOpenAI:
    provider = provider or config.DEFAULT_PROVIDER
    if provider not in config.PROVIDERS:
        raise ValueError(f"Unknown provider '{provider}'. Options: {', '.join(config.PROVIDERS)}")
    spec = config.PROVIDERS[provider]
    api_key = os.getenv(spec["api_key_env"])
    if not api_key:
        raise RuntimeError(f"Set {spec['api_key_env']} in .env to use provider '{provider}'.")
    llm = ChatOpenAI(
        model=model or spec["default_model"],
        base_url=spec["base_url"],
        api_key=api_key,
        temperature=temperature,
        max_retries=4,
        timeout=120,
        # "thinking" models: less reasoning = much lower latency and cost for text-to-SQL
        reasoning_effort=reasoning_effort or spec.get("reasoning_effort"),
    )
    llm.metadata = {"provider": provider}
    return llm
