"""Anthropic Claude adapter (Messages API)."""
from __future__ import annotations

import httpx

from app.chat.llm import LLMError, LLMResponse, Message, ToolCall, ToolSpec, flatten_tool_history, post_json

_URL = "https://api.anthropic.com/v1/messages"


class ClaudeProvider:
    name = "claude"

    def __init__(self, api_key: str, model: str, timeout: float = 60, transport: httpx.BaseTransport | None = None):
        self._key = api_key
        self.model = model
        self._timeout = timeout
        self._transport = transport

    @staticmethod
    def _messages(messages: list[Message]) -> list[dict]:
        out: list[dict] = []
        prev_tool = False
        for m in messages:
            if m.role == "user":
                out.append({"role": "user", "content": m.content})
                prev_tool = False
            elif m.role == "assistant":
                blocks: list[dict] = [{"type": "text", "text": m.content}] if m.content else []
                blocks += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.args} for c in m.tool_calls]
                out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "."}]})
                prev_tool = False
            else:
                block = {"type": "tool_result", "tool_use_id": m.tool_call_id or "", "content": m.content}
                if prev_tool:
                    out[-1]["content"].append(block)  # consecutive tool results share one user message
                else:
                    out.append({"role": "user", "content": [block]})
                prev_tool = True
        return out

    def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMResponse:
        body: dict = {"model": self.model, "max_tokens": 1024, "system": system, "messages": self._messages(messages if tools else flatten_tool_history(messages))}
        if tools:
            body["tools"] = [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]
        headers = {"x-api-key": self._key, "anthropic-version": "2023-06-01"}
        data = post_json(_URL, headers, body, self._timeout, self._transport)
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise LLMError("bad_response", "The AI provider returned no answer")
        texts: list[str] = []
        calls: list[ToolCall] = []
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and isinstance(b.get("text"), str):
                texts.append(b["text"])
            elif b.get("type") == "tool_use" and b.get("name"):
                args = b.get("input")
                calls.append(ToolCall(id=str(b.get("id") or f"call_{len(calls)}"), name=b["name"], args=args if isinstance(args, dict) else {}))
        text = "".join(texts)
        if not text and not calls:
            raise LLMError("bad_response", "The AI provider returned an empty answer")
        return LLMResponse(text=text, tool_calls=calls)
