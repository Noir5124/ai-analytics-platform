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
    if p == "none":
        return "No assistant provider is selected (LLM_PROVIDER=none)"
    return f"Unknown provider {p}"


def _model(s: Settings) -> str | None:
    return {"gemini": s.GEMINI_MODEL}.get(s.LLM_PROVIDER)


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
    return None
