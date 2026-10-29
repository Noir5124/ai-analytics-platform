"""Provider-neutral LLM types, errors and the shared HTTP helper."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

import httpx


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON Schema object


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class Message:
    role: Literal["user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)  # assistant turns that called tools
    tool_call_id: str | None = None  # tool turns
    name: str | None = None  # tool turns: the tool name


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall]


class LLMError(Exception):
    def __init__(self, kind: Literal["auth", "rate_limited", "unavailable", "bad_response"], message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


class LLMProvider(Protocol):
    name: str
    model: str

    def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMResponse: ...


_QUERY = re.compile(r"\?\S*")
_KEYLIKE = re.compile(r"[A-Za-z0-9_-]{20,}")


def _safe_error(text: str) -> str:
    """Remove anything that looks like a key or a URL query string; at most 200 characters."""
    text = _QUERY.sub("", str(text))
    text = _KEYLIKE.sub("[redacted]", text)
    return text[:200]


def post_json(
    url: str,
    headers: dict,
    body: dict,
    timeout: float,
    transport: httpx.BaseTransport | None,
    unreachable: str = "Could not reach the AI provider",
) -> dict:
    """POST JSON and return the parsed object; every failure becomes an LLMError without echoing the key."""
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            resp = client.post(url, headers=headers, json=body)
    except httpx.TimeoutException:
        raise LLMError("unavailable", "The AI provider timed out") from None
    except httpx.TransportError:
        raise LLMError("unavailable", unreachable) from None
    code = resp.status_code
    if code in (401, 403):
        raise LLMError("auth", "The AI provider rejected the credentials")
    if code == 429:
        raise LLMError("rate_limited", "The AI provider is rate limiting requests")
    if code >= 500:
        raise LLMError("unavailable", "The AI provider is unavailable")
    if code >= 400:
        raise LLMError("bad_response", f"The AI provider rejected the request ({code})")
    try:
        data = resp.json()
    except ValueError:
        raise LLMError("bad_response", "The AI provider returned an unreadable response") from None
    if not isinstance(data, dict):
        raise LLMError("bad_response", "The AI provider returned an unreadable response")
    return data
