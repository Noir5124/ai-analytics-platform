import json

import httpx
import pytest

from app.chat.llm import LLMError, Message, ToolCall, ToolSpec
from app.chat.providers.gemini import GeminiProvider

KEY = "AIzaSyFAKEKEYFAKEKEYFAKEKEY123456"
TOOL = ToolSpec("get_kpis", "List KPIs", {"type": "object", "properties": {}})


def provider(handler) -> GeminiProvider:
    return GeminiProvider(KEY, "gemini-2.5-flash", 5, httpx.MockTransport(handler))


def ok(parts, finish="STOP"):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}, "finishReason": finish}]})


def test_request_shape():
    seen = {}

    def handler(req: httpx.Request):
        seen["req"] = req
        seen["body"] = json.loads(req.content)
        return ok([{"text": "hi"}])

    messages = [
        Message("user", "q"),
        Message("assistant", "thinking", [ToolCall("call_0", "get_kpis", {"a": 1})]),
        Message("tool", '{"x": 1}', tool_call_id="call_0", name="get_kpis"),
    ]
    provider(handler).chat("SYS", messages, [TOOL])
    req, body = seen["req"], seen["body"]
    assert str(req.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert req.headers["x-goog-api-key"] == KEY
    assert "key=" not in str(req.url) and KEY not in str(req.url)
    assert body["systemInstruction"] == {"parts": [{"text": "SYS"}]}
    assert body["generationConfig"] == {"temperature": 0.2}
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert body["contents"][1]["parts"] == [{"text": "thinking"}, {"functionCall": {"name": "get_kpis", "args": {"a": 1}}}]
    assert body["tools"] == [
        {"functionDeclarations": [{"name": "get_kpis", "description": "List KPIs"}]}
    ]


def test_no_tools_omits_tools_key():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return ok([{"text": "hi"}])

    provider(handler).chat("S", [Message("user", "q")], [])
    assert "tools" not in seen["body"]


def test_parses_text_and_function_calls():
    r = provider(
        lambda req: ok(
            [
                {"text": "Look"},
                {"text": "ing"},
                {"functionCall": {"name": "a", "args": {"x": 1}}},
                {"functionCall": {"name": "b", "args": {}}},
            ]
        )
    ).chat("S", [Message("user", "q")], [TOOL])
    assert r.text == "Looking"
    assert [(c.id, c.name, c.args) for c in r.tool_calls] == [("call_0", "a", {"x": 1}), ("call_1", "b", {})]


def test_tool_result_round_trip():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return ok([{"text": "done"}])

    messages = [
        Message("user", "q"),
        Message("tool", '{"value": 4.5}', tool_call_id="call_0", name="get_kpis"),
        Message("tool", '{"value": 7}', tool_call_id="call_1", name="get_charts"),
    ]
    provider(handler).chat("S", messages, [TOOL])
    last = seen["body"]["contents"][-1]
    assert last["role"] == "user"
    assert last["parts"] == [
        {"functionResponse": {"name": "get_kpis", "response": {"result": {"value": 4.5}}}},
        {"functionResponse": {"name": "get_charts", "response": {"result": {"value": 7}}}},
    ]


@pytest.mark.parametrize("status,kind", [(401, "auth"), (403, "auth"), (429, "rate_limited"), (503, "unavailable")])
def test_status_mapping(status, kind):
    with pytest.raises(LLMError) as e:
        provider(lambda req: httpx.Response(status, json={"error": "x"})).chat("S", [Message("user", "q")], [])
    assert e.value.kind == kind


def test_timeout_is_unavailable():
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    with pytest.raises(LLMError) as e:
        provider(handler).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "unavailable"


def test_connection_error_is_unavailable():
    def handler(req):
        raise httpx.ConnectError("down", request=req)

    with pytest.raises(LLMError) as e:
        provider(handler).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "unavailable"


@pytest.mark.parametrize(
    "resp",
    [
        httpx.Response(200, json={"candidates": []}),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"candidates": [{"finishReason": "SAFETY"}]}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": []}, "finishReason": "RECITATION"}]}),
        httpx.Response(200, content=b"not json"),
    ],
)
def test_blocked_or_empty_is_bad_response(resp):
    with pytest.raises(LLMError) as e:
        provider(lambda req: resp).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "bad_response"


@pytest.mark.parametrize("status", [400, 401, 429, 500])
def test_error_message_never_contains_key(status):
    body = {"error": {"message": f"API key {KEY} invalid for https://x.test/v1?key={KEY}"}}
    with pytest.raises(LLMError) as e:
        provider(lambda req: httpx.Response(status, json=body)).chat("S", [Message("user", "q")], [])
    assert KEY not in e.value.message and KEY not in str(e.value) and "key=" not in e.value.message


def test_gemini_tool_history_without_tools_has_no_function_parts():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return ok([{"text": "final"}])

    messages = [
        Message("user", "q"),
        Message("assistant", "", [ToolCall("call_0", "get_kpis", {"a": 1})]),
        Message("tool", '{"x": 1}', tool_call_id="call_0", name="get_kpis"),
    ]
    provider(handler).chat("S", messages, [])
    text = json.dumps(seen["body"])
    assert "tools" not in seen["body"] and "functionCall" not in text and "functionResponse" not in text
    assert "get_kpis" in text and '{\\"x\\": 1}' in text


def test_invalid_key_400_is_auth_and_never_echoed():
    body = {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": f"API key not valid {KEY}",
                      "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "API_KEY_INVALID"}]}}
    with pytest.raises(LLMError) as e:
        provider(lambda req: httpx.Response(400, json=body)).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "auth"
    assert KEY not in e.value.message


def test_other_400_is_not_auth():
    body = {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad schema"}}
    with pytest.raises(LLMError) as e:
        provider(lambda req: httpx.Response(400, json=body)).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "bad_response"


def test_payload_has_no_empty_object_schemas():
    from app.chat.tools import TOOL_SPECS
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return ok([{"text": "hi"}])

    provider(handler).chat("S", [Message("user", "q")], TOOL_SPECS)
    decls = seen["body"]["tools"][0]["functionDeclarations"]
    assert len(decls) == len(TOOL_SPECS)

    def walk(node):
        if isinstance(node, dict):
            if str(node.get("type", "")).lower() == "object":
                assert node.get("properties"), node
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for d in decls:
        walk(d.get("parameters", {}))
        if d["name"] in ("get_kpis", "get_run_overview", "get_forecast"):
            assert "parameters" not in d
    by = {d["name"]: d for d in decls}
    assert by["get_trend"]["parameters"]["required"] == ["metric"]
    assert by["suggest_changes"]["parameters"]["properties"]["goal"]["properties"]["change_pct"] == {
        "type": "number", "description": by["suggest_changes"]["parameters"]["properties"]["goal"]["properties"]["change_pct"]["description"]}


def test_thought_signature_is_echoed_back_with_the_function_call():
    """Gemini 3 rejects a tool round-trip whose functionCall part lost its thoughtSignature."""
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        if len(bodies) == 1:
            return ok([{"functionCall": {"name": "get_kpis", "args": {}}, "thoughtSignature": "sig-abc"}])
        return ok([{"text": "done"}])

    p = provider(handler)
    first = p.chat("sys", [Message("user", "q")], [TOOL])
    call = first.tool_calls[0]
    history = [
        Message("user", "q"),
        Message("assistant", "", tool_calls=[call]),
        Message("tool", '{"kpis": []}', tool_call_id=call.id, name="get_kpis"),
    ]
    p.chat("sys", history, [TOOL])
    model_turn = bodies[1]["contents"][1]
    assert model_turn["role"] == "model"
    assert model_turn["parts"][0] == {"functionCall": {"name": "get_kpis", "args": {}}, "thoughtSignature": "sig-abc"}


def test_function_call_without_signature_sends_none():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return ok([{"text": "done"}])

    history = [Message("user", "q"), Message("assistant", "", tool_calls=[ToolCall("call_0", "get_kpis", {})]),
               Message("tool", "{}", tool_call_id="call_0", name="get_kpis")]
    provider(handler).chat("sys", history, [TOOL])
    assert seen["body"]["contents"][1]["parts"][0] == {"functionCall": {"name": "get_kpis", "args": {}}}
