import json

import httpx
import pytest

from app.chat.llm import LLMError, Message, ToolCall, ToolSpec
from app.chat.providers import get_provider, provider_status
from app.chat.providers.claude import ClaudeProvider
from app.chat.providers.ollama import OllamaProvider
from app.chat.providers.openai import OpenAIProvider
from app.core.config import Settings

KEY = "sk-FAKEKEYFAKEKEYFAKEKEY1234567890"
TOOL = ToolSpec("get_kpis", "List KPIs", {"type": "object", "properties": {"n": {"type": "integer"}}})


def build(name, handler):
    t = httpx.MockTransport(handler)
    if name == "claude":
        return ClaudeProvider(KEY, "claude-x", 5, t)
    if name == "openai":
        return OpenAIProvider(KEY, "gpt-x", 5, t)
    return OllamaProvider("http://ollama.test:11434/", "llama-x", 5, t)


def text_response(name, text):
    if name == "claude":
        return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})
    if name == "openai":
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": text}}]})
    return httpx.Response(200, json={"message": {"role": "assistant", "content": text}})


def tool_response(name):
    if name == "claude":
        return httpx.Response(200, json={"content": [
            {"type": "text", "text": "Checking"},
            {"type": "tool_use", "id": "toolu_1", "name": "get_kpis", "input": {"n": 2}},
        ]})
    if name == "openai":
        return httpx.Response(200, json={"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "call_a", "type": "function", "function": {"name": "get_kpis", "arguments": '{"n": 2}'}}]}}]})
    return httpx.Response(200, json={"message": {"content": "", "tool_calls": [
        {"function": {"name": "get_kpis", "arguments": {"n": 2}}}]}})


PROVIDERS = ["claude", "openai", "ollama"]
HISTORY = [
    Message("user", "q"),
    Message("assistant", "", [ToolCall("t1", "get_kpis", {"n": 1}), ToolCall("t2", "get_kpis", {"n": 2})]),
    Message("tool", '{"a": 1}', tool_call_id="t1", name="get_kpis"),
    Message("tool", '{"b": 2}', tool_call_id="t2", name="get_kpis"),
]


@pytest.mark.parametrize("name", PROVIDERS)
def test_request_shape(name):
    seen = {}

    def handler(req):
        seen["req"], seen["body"] = req, json.loads(req.content)
        return text_response(name, "hi")

    build(name, handler).chat("SYS", [Message("user", "q")], [TOOL])
    req, body = seen["req"], seen["body"]
    if name == "claude":
        assert str(req.url) == "https://api.anthropic.com/v1/messages"
        assert req.headers["x-api-key"] == KEY and req.headers["anthropic-version"] == "2023-06-01"
        assert body["system"] == "SYS" and body["max_tokens"] == 1024 and body["model"] == "claude-x"
        assert body["messages"] == [{"role": "user", "content": "q"}]
        assert body["tools"] == [{"name": "get_kpis", "description": "List KPIs", "input_schema": TOOL.parameters}]
    elif name == "openai":
        assert str(req.url) == "https://api.openai.com/v1/chat/completions"
        assert req.headers["authorization"] == f"Bearer {KEY}"
        assert body["messages"][0] == {"role": "system", "content": "SYS"}
        assert body["tools"] == [{"type": "function", "function": {
            "name": "get_kpis", "description": "List KPIs", "parameters": TOOL.parameters}}]
    else:
        assert str(req.url) == "http://ollama.test:11434/api/chat"
        assert "authorization" not in req.headers
        assert body["stream"] is False and body["model"] == "llama-x"
        assert body["messages"][0] == {"role": "system", "content": "SYS"}
        assert body["tools"][0]["function"]["name"] == "get_kpis"
    if name != "claude":
        assert KEY not in str(req.url)


@pytest.mark.parametrize("name", PROVIDERS)
def test_no_tools_omits_tools_key(name):
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return text_response(name, "hi")

    build(name, handler).chat("S", [Message("user", "q")], [])
    assert "tools" not in seen["body"]


@pytest.mark.parametrize("name", PROVIDERS)
def test_parses_tool_calls(name):
    r = build(name, lambda req: tool_response(name)).chat("S", [Message("user", "q")], [TOOL])
    assert len(r.tool_calls) == 1
    assert r.tool_calls[0].name == "get_kpis" and r.tool_calls[0].args == {"n": 2}
    assert r.tool_calls[0].id
    assert r.text == ("Checking" if name == "claude" else "")


@pytest.mark.parametrize("name", PROVIDERS)
def test_tool_results(name):
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return text_response(name, "done")

    build(name, handler).chat("S", HISTORY, [TOOL])
    msgs = seen["body"]["messages"]
    if name == "claude":
        assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
        assert msgs[1]["content"] == [
            {"type": "tool_use", "id": "t1", "name": "get_kpis", "input": {"n": 1}},
            {"type": "tool_use", "id": "t2", "name": "get_kpis", "input": {"n": 2}},
        ]
        assert msgs[2]["content"] == [
            {"type": "tool_result", "tool_use_id": "t1", "content": '{"a": 1}'},
            {"type": "tool_result", "tool_use_id": "t2", "content": '{"b": 2}'},
        ]
    elif name == "openai":
        assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "tool"]
        assert msgs[2]["tool_calls"][0]["function"]["arguments"] == '{"n": 1}'
        assert msgs[3] == {"role": "tool", "tool_call_id": "t1", "content": '{"a": 1}'}
    else:
        assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "tool"]
        assert msgs[2]["tool_calls"][0]["function"]["arguments"] == {"n": 1}
        assert msgs[3]["content"] == '{"a": 1}'


@pytest.mark.parametrize("name", PROVIDERS)
@pytest.mark.parametrize("status,kind", [(401, "auth"), (403, "auth"), (429, "rate_limited"), (503, "unavailable")])
def test_status_mapping(name, status, kind):
    body = {"error": {"message": f"bad key {KEY} at https://x.test?key={KEY}"}}
    with pytest.raises(LLMError) as e:
        build(name, lambda req: httpx.Response(status, json=body)).chat("S", [Message("user", "q")], [])
    assert e.value.kind == kind
    assert KEY not in e.value.message and "key=" not in e.value.message


@pytest.mark.parametrize("name", PROVIDERS)
def test_timeout_is_unavailable(name):
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    with pytest.raises(LLMError) as e:
        build(name, handler).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "unavailable"


@pytest.mark.parametrize("name", PROVIDERS)
def test_empty_response_is_bad_response(name):
    empty = {
        "claude": {"content": []},
        "openai": {"choices": []},
        "ollama": {"message": {"content": ""}},
    }[name]
    with pytest.raises(LLMError) as e:
        build(name, lambda req: httpx.Response(200, json=empty)).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "bad_response"


def test_ollama_connection_error_message():
    def handler(req):
        raise httpx.ConnectError("refused", request=req)

    with pytest.raises(LLMError) as e:
        build("ollama", handler).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "unavailable"
    assert e.value.message == "Could not reach Ollama at the configured address"


def test_openai_invalid_arguments_json_is_bad_response():
    resp = httpx.Response(200, json={"choices": [{"message": {"content": None, "tool_calls": [
        {"id": "c", "type": "function", "function": {"name": "get_kpis", "arguments": "{not json"}}]}}]})
    with pytest.raises(LLMError) as e:
        build("openai", lambda req: resp).chat("S", [Message("user", "q")], [TOOL])
    assert e.value.kind == "bad_response"


BASE = dict(
    DATABASE_URL="postgresql://x",
    JWT_SECRET="x" * 40,
    FILE_ENCRYPTION_KEY="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa=",
)


def test_factory_selects_each_provider():
    cases = [
        (dict(LLM_PROVIDER="gemini", GEMINI_API_KEY="k"), "gemini"),
        (dict(LLM_PROVIDER="claude", ANTHROPIC_API_KEY="k"), "claude"),
        (dict(LLM_PROVIDER="openai", OPENAI_API_KEY="k", OPENAI_MODEL="gpt-x"), "openai"),
        (dict(LLM_PROVIDER="ollama"), "ollama"),
    ]
    for kw, expected in cases:
        s = Settings(**BASE, **kw)
        assert get_provider(s).name == expected
        assert provider_status(s)["configured"] is True


def test_factory_reports_missing_pieces():
    assert provider_status(Settings(**BASE, LLM_PROVIDER="claude"))["reason"] == "ANTHROPIC_API_KEY is not set"
    s = Settings(**BASE, LLM_PROVIDER="openai", OPENAI_API_KEY="k")
    assert get_provider(s) is None and provider_status(s)["reason"] == "OPENAI_MODEL is not set"
    s = Settings(**BASE, LLM_PROVIDER="openai", OPENAI_MODEL="gpt-x")
    assert get_provider(s) is None and provider_status(s)["reason"] == "OPENAI_API_KEY is not set"


TOOL_HISTORY = [
    Message("user", "q"),
    Message("assistant", "", [ToolCall("t1", "get_kpis", {"n": 1})]),
    Message("tool", '{"a": 1}', tool_call_id="t1", name="get_kpis"),
]


@pytest.mark.parametrize("name", PROVIDERS)
def test_tool_history_without_tools_is_acceptable(name):
    """The forced final call has tools == [] but the history holds tool turns."""
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return text_response(name, "final")

    r = build(name, handler).chat("S", TOOL_HISTORY, [])
    assert r.text == "final"
    body = seen["body"]
    assert "tools" not in body
    text = json.dumps(body["messages"])
    assert "get_kpis" in text and '{\\"a\\": 1}' in text  # the evidence is still in the history
    if name in ("claude", "gemini"):  # flattened providers: tool data only, no call transcript to imitate
        assert "get_kpis returned" in text and "Called tool" not in text
    if name == "claude":
        # Anthropic rejects tool_use/tool_result blocks when no tools are defined: history must be plain text.
        assert "tool_use" not in text and "tool_result" not in text
        assert all(isinstance(m["content"], (str, list)) for m in body["messages"])
        roles = [m["role"] for m in body["messages"]]
        assert roles == ["user"]


def test_claude_flattened_history_is_text_blocks_only():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return text_response("claude", "x")

    build("claude", handler).chat("S", TOOL_HISTORY, [])
    for m in seen["body"]["messages"]:
        if isinstance(m["content"], list):
            assert all(b["type"] == "text" for b in m["content"])


def test_claude_with_tools_keeps_native_blocks():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return text_response("claude", "x")

    build("claude", handler).chat("S", TOOL_HISTORY, [TOOL])
    assert "tool_use" in json.dumps(seen["body"]["messages"])


@pytest.mark.parametrize("name", PROVIDERS)
def test_decoding_error_is_bad_response(name):
    def handler(req):
        raise httpx.DecodingError("bad gzip", request=req)

    with pytest.raises(LLMError) as e:
        build(name, handler).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "bad_response"


@pytest.mark.parametrize("name", PROVIDERS)
def test_non_json_200_is_bad_response(name):
    with pytest.raises(LLMError) as e:
        build(name, lambda req: httpx.Response(200, content=b"<html>")).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "bad_response"


def test_malformed_ollama_url_is_unavailable():
    p = OllamaProvider("http://host:notaport", "m", 5, httpx.MockTransport(lambda req: httpx.Response(200, json={})))
    with pytest.raises(LLMError) as e:
        p.chat("S", [Message("user", "q")], [])
    assert e.value.kind == "unavailable"


@pytest.mark.parametrize("name", PROVIDERS)
def test_unmapped_4xx_is_bad_response_with_safe_detail(name):
    body = {"error": {"message": f"model not found {KEY} see https://x.test/v1?key={KEY}"}}
    with pytest.raises(LLMError) as e:
        build(name, lambda req: httpx.Response(404, json=body)).chat("S", [Message("user", "q")], [])
    assert e.value.kind == "bad_response"
    assert "404" in e.value.message and "model not found" in e.value.message
    assert KEY not in e.value.message and "key=" not in e.value.message
