"""Google Gemini adapter (REST generateContent)."""
from __future__ import annotations

import json

import httpx

from app.chat.llm import LLMError, LLMResponse, Message, ToolCall, ToolSpec, flatten_tool_history, post_json

_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _parse_content(content: str):
    try:
        return json.loads(content)
    except ValueError:
        return content


def _declaration(tool: ToolSpec) -> dict:
    """Gemini rejects OBJECT schemas without properties, so a tool with no arguments declares no parameters."""
    decl = {"name": tool.name, "description": tool.description}
    if tool.parameters.get("properties"):
        decl["parameters"] = tool.parameters
    return decl


def _call_part(call: ToolCall) -> dict:
    """Gemini 3 requires each functionCall to come back with the thoughtSignature it was issued with."""
    part: dict = {"functionCall": {"name": call.name, "args": call.args}}
    if call.meta.get("thought_signature"):
        part["thoughtSignature"] = call.meta["thought_signature"]
    return part


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float = 60, transport: httpx.BaseTransport | None = None):
        self._key = api_key
        self.model = model
        self._timeout = timeout
        self._transport = transport

    @staticmethod
    def _contents(messages: list[Message]) -> list[dict]:
        out: list[dict] = []
        prev_tool = False
        for m in messages:
            if m.role == "user":
                out.append({"role": "user", "parts": [{"text": m.content}]})
                prev_tool = False
            elif m.role == "assistant":
                parts: list[dict] = [{"text": m.content}] if m.content else []
                parts += [_call_part(c) for c in m.tool_calls]
                out.append({"role": "model", "parts": parts or [{"text": ""}]})
                prev_tool = False
            else:
                part = {"functionResponse": {"name": m.name or "", "response": {"result": _parse_content(m.content)}}}
                if prev_tool:
                    out[-1]["parts"].append(part)  # consecutive tool results share one user turn
                else:
                    out.append({"role": "user", "parts": [part]})
                prev_tool = True
        return out

    def chat(self, system: str, messages: list[Message], tools: list[ToolSpec]) -> LLMResponse:
        body: dict = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": self._contents(messages if tools else flatten_tool_history(messages)),
            "generationConfig": {"temperature": 0.2},
        }
        if tools:
            body["tools"] = [
                {"functionDeclarations": [_declaration(t) for t in tools]}
            ]
        data = post_json(
            _URL.format(model=self.model), {"x-goog-api-key": self._key}, body, self._timeout, self._transport
        )
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
            raise LLMError("bad_response", "The AI provider returned no answer")
        cand = candidates[0]
        content = cand.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        texts: list[str] = []
        calls: list[ToolCall] = []
        for part in parts or []:
            if not isinstance(part, dict):
                continue
            if isinstance(part.get("text"), str):
                texts.append(part["text"])
            fc = part.get("functionCall")
            if isinstance(fc, dict) and fc.get("name"):
                args = fc.get("args")
                sig = part.get("thoughtSignature")
                calls.append(ToolCall(id=f"call_{len(calls)}", name=fc["name"], args=args if isinstance(args, dict) else {},
                                      meta={"thought_signature": sig} if isinstance(sig, str) and sig else {}))
        text = "".join(texts)
        if not text and not calls:
            if cand.get("finishReason") in ("SAFETY", "RECITATION"):
                raise LLMError("bad_response", "The AI provider blocked this answer")
            raise LLMError("bad_response", "The AI provider returned an empty answer")
        return LLMResponse(text=text, tool_calls=calls)
