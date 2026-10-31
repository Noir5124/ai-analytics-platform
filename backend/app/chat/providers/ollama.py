"""Ollama adapter (local /api/chat, no key)."""
from __future__ import annotations

import json

import httpx

from app.chat.llm import LLMError, LLMResponse, Message, ToolCall, ToolSpec, post_json


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 60, transport: httpx.BaseTransport | None = None):
        self._base = base_url.rstrip("/")
        self.model = model
        self._timeout = timeout
        self._transport = transport

    @staticmethod
    def _messages(system: str, messages: list[Message]) -> list[dict]:
        out: list[dict] = [{"role": "system", "content": system}]
        for m in messages:
            if m.role == "user":
                out.append({"role": "user", "content": m.content})
            elif m.role == "assistant":
                msg: dict = {"role": "assistant", "content": m.content}
                if m.tool_calls:
                    msg["tool_calls"] = [{"function": {"name": c.name, "arguments": c.args}} for c in m.tool_calls]
                out.append(msg)
            else:
                out.append({"role": "tool", "tool_name": m.name or "", "content": m.content})
        return out

    def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMResponse:
        body: dict = {"model": self.model, "messages": self._messages(system, messages), "stream": False}
        if tools:
            body["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
                for t in tools
            ]
        data = post_json(
            f"{self._base}/api/chat", {}, body, self._timeout, self._transport,
            unreachable="Could not reach Ollama at the configured address",
        )
        message = data.get("message")
        if not isinstance(message, dict):
            raise LLMError("bad_response", "The AI provider returned no answer")
        text = message.get("content") if isinstance(message.get("content"), str) else ""
        calls: list[ToolCall] = []
        for i, tc in enumerate(message.get("tool_calls") or []):
            fn = tc.get("function") if isinstance(tc, dict) else None
            if not isinstance(fn, dict) or not fn.get("name"):
                raise LLMError("bad_response", "The AI provider returned a malformed tool call")
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    raise LLMError("bad_response", "The AI provider returned invalid tool arguments") from None
            calls.append(ToolCall(id=f"call_{i}", name=fn["name"], args=args if isinstance(args, dict) else {}))
        if not text and not calls:
            raise LLMError("bad_response", "The AI provider returned an empty answer")
        return LLMResponse(text=text, tool_calls=calls)
