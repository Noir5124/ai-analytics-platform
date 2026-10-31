import uuid

import pytest

from app.chat import ratelimit
from app.chat.llm import LLMResponse, ToolCall
from app.chat.router import get_chat_provider
from app.core.config import get_settings
from app.runs.models import AnalysisRun
from tests.chat.fakes import ScriptedProvider
from tests.simulate.helpers import dataset, run


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    ratelimit.reset()
    yield
    ratelimit.reset()


@pytest.fixture(autouse=True)
def _no_real_provider(monkeypatch):
    """The developer's .env may configure a real provider; these tests assume none unless they override it."""
    monkeypatch.setenv("LLM_PROVIDER", "none")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def setup(client, tmp_data_dir, inline_runs):
    h, ds = dataset(client, "api@x.com")
    return h, run(client, h, ds, ["kpis"])


def use(app, provider):
    app.dependency_overrides[get_chat_provider] = lambda: provider


def test_status_not_configured(client, setup):
    h, _ = setup
    r = client.get("/api/chat/status", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["configured"] is False and body["reason"] and set(body) == {"configured", "provider", "model", "reason"}
    assert client.get("/api/chat/status").status_code == 401


def test_create_session_without_provider_is_503(client, setup):
    h, rid = setup
    r = client.post(f"/api/runs/{rid}/chat/sessions", headers=h)
    assert r.status_code == 503 and r.json()["code"] == "assistant_not_configured"


def test_full_round_trip(client, app, setup):
    h, rid = setup
    use(app, ScriptedProvider([
        LLMResponse("", [ToolCall("c0", "get_run_overview", {})]),
        LLMResponse("The dataset is described [run].", []),
    ]))
    r = client.post(f"/api/runs/{rid}/chat/sessions", headers=h)
    assert r.status_code == 201
    session = r.json()
    assert set(session) == {"id", "run_id", "provider", "created_at"} and session["provider"] == "fake"
    assert client.get(f"/api/runs/{rid}/chat/sessions", headers=h).json()[0]["id"] == session["id"]
    r = client.post(f"/api/chat/sessions/{session['id']}/messages", json={"content": "Tell me"}, headers=h)
    assert r.status_code == 200, r.text
    reply = r.json()
    assert set(reply) == {"id", "role", "content", "citations", "unverified", "created_at"}
    assert reply["role"] == "assistant" and reply["content"] == "The dataset is described."
    assert reply["citations"] == [{"id": "run", "label": "Run overview", "tab": "overview"}]
    assert reply["unverified"] == []
    msgs = client.get(f"/api/chat/sessions/{session['id']}/messages", headers=h).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[0]["content"] == "Tell me"
    assert msgs[0]["citations"] == [] and msgs[0]["unverified"] == []
    assert client.delete(f"/api/chat/sessions/{session['id']}", headers=h).status_code == 204
    assert client.get(f"/api/chat/sessions/{session['id']}/messages", headers=h).status_code == 404


def test_cross_user_404_on_every_endpoint(client, app, setup):
    h, rid = setup
    use(app, ScriptedProvider([]))
    sid = client.post(f"/api/runs/{rid}/chat/sessions", headers=h).json()["id"]
    other, _ = dataset(client, "other@x.com")
    for method, url, body in [
        ("post", f"/api/runs/{rid}/chat/sessions", None),
        ("get", f"/api/runs/{rid}/chat/sessions", None),
        ("get", f"/api/chat/sessions/{sid}/messages", None),
        ("post", f"/api/chat/sessions/{sid}/messages", {"content": "hi"}),
        ("delete", f"/api/chat/sessions/{sid}", None),
    ]:
        r = getattr(client, method)(url, headers=other, **({"json": body} if body else {}))
        assert r.status_code == 404, (method, url, r.status_code)
    assert client.get(f"/api/chat/sessions/{sid}/messages", headers=h).status_code == 200


def test_unfinished_run_409(client, app, db, setup):
    h, rid = setup
    use(app, ScriptedProvider([]))
    row = db.get(AnalysisRun, uuid.UUID(rid))
    row.status = "running"
    db.commit()
    r = client.post(f"/api/runs/{rid}/chat/sessions", headers=h)
    assert r.status_code == 409 and r.json()["code"] == "run_not_finished"


def test_post_without_provider_is_503(client, app, setup):
    h, rid = setup
    use(app, ScriptedProvider([]))
    sid = client.post(f"/api/runs/{rid}/chat/sessions", headers=h).json()["id"]
    use(app, None)
    r = client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}, headers=h)
    assert r.status_code == 503 and r.json()["code"] == "assistant_not_configured"


@pytest.mark.parametrize("content", ["", "x" * 2001])
def test_content_length_validation(client, app, setup, content):
    h, rid = setup
    use(app, ScriptedProvider([]))
    sid = client.post(f"/api/runs/{rid}/chat/sessions", headers=h).json()["id"]
    r = client.post(f"/api/chat/sessions/{sid}/messages", json={"content": content}, headers=h)
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


def test_rate_limit_21st_message_is_429(client, app, setup):
    h, rid = setup
    provider = ScriptedProvider([LLMResponse("ok", []) for _ in range(21)])
    use(app, provider)
    sid = client.post(f"/api/runs/{rid}/chat/sessions", headers=h).json()["id"]
    for _ in range(20):
        assert client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}, headers=h).status_code == 200
    r = client.post(f"/api/chat/sessions/{sid}/messages", json={"content": "hi"}, headers=h)
    assert r.status_code == 429 and r.json()["code"] == "rate_limited"
    assert len(provider.calls) == 20
