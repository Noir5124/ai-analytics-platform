import json

import pytest
from sqlalchemy import select

from app.chat import ratelimit
from app.chat.llm import LLMError, LLMResponse
from app.datasets import router as datasets_router
from app.datasets.models import DatasetProfile
from tests.chat.fakes import ScriptedProvider
from tests.datasets.test_datasets_api import auth_headers, upload

CSV = (
    "order_id,revenue,qq_alpha,qq_beta,qq_gamma,qq_when,qq_notes\n"
    + "".join(
        f"{1000 + i},{10 + i},{1.5 * i},{i * 3},g{i % 4},2024-01-{i % 28 + 1:02d},free text number {i} here\n"
        for i in range(60)
    )
).encode()


@pytest.fixture(autouse=True)
def _rate():
    ratelimit.reset()
    yield
    ratelimit.reset()


def _reply(obj):
    return LLMResponse(text=obj if isinstance(obj, str) else json.dumps(obj), tool_calls=[])


def _setup(client, email="a@x.com"):
    h = auth_headers(client, email)
    r = upload(client, h, CSV, "other", name="data.csv")
    assert r.status_code == 201
    return h, r.json()["id"], r.json()["profile"]["columns"]


def _use(app, provider):
    app.dependency_overrides[datasets_router.get_suggest_provider] = lambda: provider


def _post(client, h, ds):
    return client.post(f"/api/datasets/{ds}/roles/suggest", headers=h)


def test_only_unmapped_non_id_columns_are_sent(client, app):
    h, ds, cols = _setup(client)
    unmapped = {n for n, c in cols.items() if c["role"] is None and c["type"] not in ("id", "text")}
    assert unmapped and "revenue" not in unmapped
    p = ScriptedProvider([_reply({"suggestions": []})])
    _use(app, p)
    assert _post(client, h, ds).status_code == 200
    (system, messages, tools), = p.calls
    assert tools == [] and len(messages) == 1 and messages[0].role == "user"
    sent = json.loads(messages[0].content)
    assert {c["name"] for c in sent["columns"]} == unmapped
    assert all(set(c) == {"name", "type"} for c in sent["columns"])
    assert "revenue" not in sent["roles"]  # a held single-column role is left out
    text = messages[0].content
    for value in ("free text number", "2024-01-", "g1"):
        assert value not in text


def test_invalid_suggestions_filtered(client, app):
    h, ds, cols = _setup(client)
    unmapped = [n for n, c in cols.items() if c["role"] is None and c["type"] not in ("id", "text")]
    num = [n for n in unmapped if cols[n]["type"] == "numeric"]
    cat = [n for n in unmapped if cols[n]["type"] == "categorical"]
    assert len(num) >= 2 and cat
    p = ScriptedProvider([_reply({"suggestions": [
        {"column": num[0], "role": "weight", "reason": "looks like weight"},          # ok
        {"column": num[1], "role": "weight", "reason": "duplicate single role"},      # dropped
        {"column": num[1], "role": "region", "reason": "wrong type"},                 # dropped
        {"column": num[1], "role": "not_a_role", "reason": "unknown role"},           # dropped
        {"column": num[1], "role": "revenue", "reason": "role already held"},         # dropped
        {"column": "revenue", "role": "price", "reason": "not a candidate"},          # dropped
        {"column": "nope", "role": "price", "reason": "unknown column"},              # dropped
        {"column": cat[0], "role": "region", "reason": "region names"},               # ok
    ]})])
    _use(app, p)
    r = _post(client, h, ds)
    assert r.status_code == 200
    assert r.json() == {
        "suggestions": [
            {"column": num[0], "role": "weight", "reason": "looks like weight"},
            {"column": cat[0], "role": "region", "reason": "region names"},
        ],
        "provider": "fake",
    }


def test_multi_role_may_repeat(client, app):
    h, ds, cols = _setup(client)
    num = [n for n, c in cols.items() if c["role"] is None and c["type"] == "numeric"]
    p = ScriptedProvider([_reply({"suggestions": [
        {"column": num[0], "role": "cost", "reason": "a"}, {"column": num[1], "role": "cost", "reason": "b"},
    ]})])
    _use(app, p)
    assert len(_post(client, h, ds).json()["suggestions"]) == 2


def test_code_fenced_json_parsed(client, app):
    h, ds, cols = _setup(client)
    num = next(n for n, c in cols.items() if c["role"] is None and c["type"] == "numeric")
    body = json.dumps({"suggestions": [{"column": num, "role": "weight", "reason": "ok"}]})
    _use(app, ScriptedProvider([_reply(f"```json\n{body}\n```")]))
    assert _post(client, h, ds).json()["suggestions"][0]["column"] == num


def test_bad_json_is_502(client, app):
    h, ds, _ = _setup(client)
    _use(app, ScriptedProvider([_reply("sure, here you go")]))
    r = _post(client, h, ds)
    assert r.status_code == 502 and r.json()["code"] == "llm_bad_response"


def test_provider_errors_mapped(client, app):
    h, ds, _ = _setup(client)

    class Boom(ScriptedProvider):
        def __init__(self, kind):
            super().__init__()
            self.kind = kind

        def chat(self, system, messages, tools):
            raise LLMError(self.kind, "x")

    _use(app, Boom("rate_limited"))
    assert _post(client, h, ds).status_code == 429
    _use(app, Boom("unavailable"))
    r = _post(client, h, ds)
    assert r.status_code == 502 and r.json()["code"] == "llm_unavailable"


def test_no_candidates_skips_provider(client, app):
    h = auth_headers(client, "a@x.com")
    r = upload(client, h, b"order_id,notes\n" + b"".join(f"{i},some long text {i} here\n".encode() for i in range(60)),
               "other", name="d.csv")
    cols = r.json()["profile"]["columns"]
    assert all(c["role"] is not None or c["type"] in ("id", "text") for c in cols.values())
    p = ScriptedProvider()
    _use(app, p)
    r2 = _post(client, h, r.json()["id"])
    assert r2.status_code == 200 and r2.json() == {"suggestions": [], "provider": "fake"} and p.calls == []


def test_other_users_dataset_404(client, app):
    _, ds, _ = _setup(client)
    other = auth_headers(client, "b@x.com")
    p = ScriptedProvider()
    _use(app, p)
    r = _post(client, other, ds)
    assert r.status_code == 404 and p.calls == []


def test_not_configured_503(client, app):
    h, ds, _ = _setup(client)
    _use(app, None)
    r = _post(client, h, ds)
    assert r.status_code == 503 and r.json()["code"] == "assistant_not_configured"


def test_rate_limited(client, app):
    h, ds, _ = _setup(client)
    _use(app, ScriptedProvider([_reply({"suggestions": []}) for _ in range(21)]))
    codes = [_post(client, h, ds).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429


def test_never_applies_overrides(client, app, db):
    h, ds, cols = _setup(client)
    num = next(n for n, c in cols.items() if c["role"] is None and c["type"] == "numeric")
    before = db.scalar(select(DatasetProfile.role_overrides))
    _use(app, ScriptedProvider([_reply({"suggestions": [{"column": num, "role": "weight", "reason": "x"}]})]))
    assert len(_post(client, h, ds).json()["suggestions"]) == 1
    db.expire_all()
    assert db.scalar(select(DatasetProfile.role_overrides)) == before
    after = client.get(f"/api/datasets/{ds}", headers=h).json()["profile"]["columns"]
    assert after == cols


def test_columns_explicitly_set_to_no_role_are_not_sent(client, app):
    h, ds, cols = _setup(client)
    num = [n for n, c in cols.items() if c["role"] is None and c["type"] == "numeric"]
    assert len(num) >= 2
    r = client.patch(f"/api/datasets/{ds}/roles", json={"overrides": {num[0]: None}}, headers=h)
    assert r.status_code == 200, r.text
    p = ScriptedProvider([_reply({"suggestions": []})])
    _use(app, p)
    assert _post(client, h, ds).status_code == 200
    sent = {c["name"] for c in json.loads(p.calls[0][1][0].content)["columns"]}
    assert num[0] not in sent and num[1] in sent


def test_reason_is_cut_to_15_words(client, app):
    h, ds, cols = _setup(client)
    num = next(n for n, c in cols.items() if c["role"] is None and c["type"] == "numeric")
    long = " ".join(f"w{i}" for i in range(40))
    _use(app, ScriptedProvider([_reply({"suggestions": [{"column": num, "role": "weight", "reason": long}]})]))
    reason = _post(client, h, ds).json()["suggestions"][0]["reason"]
    assert reason == " ".join(f"w{i}" for i in range(15))
