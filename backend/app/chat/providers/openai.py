"""OpenAI adapter (Chat Completions)."""
from __future__ import annotations

import json

import httpx

from app.chat.llm import LLMError, LLMResponse, Message, ToolCall, ToolSpec, post_json

_URL = "https://api.openai.com/v1/chat/completions"


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, model: str, timeout: float = 60, transport: httpx.BaseTransport | None = None):
        self._key = api_key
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
                msg: dict = {"role": "assistant", "content": m.content or None}
                if m.tool_calls:
                    msg["tool_calls"] = [
                        {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.args)}}
                        for c in m.tool_calls
                    ]
                out.append(msg)
            else:
                out.append({"role": "tool", "tool_call_id": m.tool_call_id or "", "content": m.content})
        return out

    def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMResponse:
        body: dict = {"model": self.model, "messages": self._messages(system, messages)}
        if tools:
            body["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
                for t in tools
            ]
        data = post_json(_URL, {"Authorization": f"Bearer {self._key}"}, body, self._timeout, self._transport)
        choices = data.get("choices")
        message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
        if not isinstance(message, dict):
            raise LLMError("bad_response", "The AI provider returned no answer")
        text = message.get("content") if isinstance(message.get("content"), str) else ""
        calls: list[ToolCall] = []
        for i, tc in enumerate(message.get("tool_calls") or []):
            fn = tc.get("function") if isinstance(tc, dict) else None
            if not isinstance(fn, dict) or not fn.get("name"):
                raise LLMError("bad_response", "The AI provider returned a malformed tool call")
            raw = fn.get("arguments")
            try:
                args = json.loads(raw) if isinstance(raw, str) and raw.strip() else {}
            except ValueError:
                raise LLMError("bad_response", "The AI provider returned invalid tool arguments") from None
            if not isinstance(args, dict):
                raise LLMError("bad_response", "The AI provider returned invalid tool arguments")
            calls.append(ToolCall(id=str(tc.get("id") or f"call_{i}"), name=fn["name"], args=args))
        if not text and not calls:
            raise LLMError("bad_response", "The AI provider returned an empty answer")
        return LLMResponse(text=text, tool_calls=calls)
