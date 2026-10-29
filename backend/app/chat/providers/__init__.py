"""Provider factory: the only place a vendor is chosen (by LLM_PROVIDER)."""
from __future__ import annotations

import httpx

from app.chat.llm import LLMProvider
from app.core.config import Settings, get_settings


def _problem(s: Settings) -> str | None:
    """Why the selected provider cannot be used, or None when it is ready."""
    p = s.LLM_PROVIDER
    if p == "gemini":
        return None if s.GEMINI_API_KEY else "GEMINI_API_KEY is not set"
    if p == "claude":
        return None if s.ANTHROPIC_API_KEY else "ANTHROPIC_API_KEY is not set"
    if p == "openai":
        if not s.OPENAI_API_KEY:
            return "OPENAI_API_KEY is not set"
        return None if s.OPENAI_MODEL else "OPENAI_MODEL is not set"
    if p == "ollama":
        if not s.OLLAMA_BASE_URL:
            return "OLLAMA_BASE_URL is not set"
        return None if s.OLLAMA_MODEL else "OLLAMA_MODEL is not set"
    if p == "none":
        return "No assistant provider is selected (LLM_PROVIDER=none)"
    return f"Unknown provider {p}"


def _model(s: Settings) -> str | None:
    return {
        "gemini": s.GEMINI_MODEL,
        "claude": s.ANTHROPIC_MODEL,
        "openai": s.OPENAI_MODEL,
        "ollama": s.OLLAMA_MODEL,
    }.get(s.LLM_PROVIDER)


def provider_status(settings: Settings | None = None) -> dict:
    s = settings or get_settings()
    reason = _problem(s)
    if reason is None:
        return {"configured": True, "provider": s.LLM_PROVIDER, "model": _model(s), "reason": None}
    selected = s.LLM_PROVIDER != "none"
    return {"configured": False, "provider": s.LLM_PROVIDER if selected else None, "model": None, "reason": reason}


def get_provider(
    settings: Settings | None = None, transport: httpx.BaseTransport | None = None
) -> LLMProvider | None:
    s = settings or get_settings()
    if _problem(s) is not None:
        return None
    if s.LLM_PROVIDER == "gemini":
        from app.chat.providers.gemini import GeminiProvider

        return GeminiProvider(s.GEMINI_API_KEY, s.GEMINI_MODEL, s.LLM_TIMEOUT_S, transport)
    if s.LLM_PROVIDER == "claude":
        from app.chat.providers.claude import ClaudeProvider

        return ClaudeProvider(s.ANTHROPIC_API_KEY, s.ANTHROPIC_MODEL, s.LLM_TIMEOUT_S, transport)
    if s.LLM_PROVIDER == "openai":
        from app.chat.providers.openai import OpenAIProvider

        return OpenAIProvider(s.OPENAI_API_KEY, s.OPENAI_MODEL, s.LLM_TIMEOUT_S, transport)
    if s.LLM_PROVIDER == "ollama":
        from app.chat.providers.ollama import OllamaProvider

        return OllamaProvider(s.OLLAMA_BASE_URL, s.OLLAMA_MODEL, s.LLM_TIMEOUT_S, transport)
    return None
