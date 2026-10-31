import json

import pytest
from sqlalchemy import func, select

from app.auth.models import User
from app.chat import orchestrator, ratelimit, sessions
from app.chat.llm import FINAL_ANSWER_LINE, LLMError, LLMResponse, ToolCall
from app.chat.models import ChatMessage
from app.chat.prompt import SYSTEM_PROMPT
from app.chat.tools import TOOL_SPECS, run_tool
from app.core.errors import AppError
from tests.chat.fakes import ScriptedProvider
from tests.simulate.helpers import dataset, run


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    ratelimit.reset()
    yield
    ratelimit.reset()


@pytest.fixture
def chat(client, db, tmp_data_dir, inline_runs):
    h, ds = dataset(client, "orch@x.com")
    rid = run(client, h, ds, ["kpis"])
    owner = db.scalar(select(User.id).where(User.email == "orch@x.com"))
    return owner, sessions.create_session(db, owner, rid, "fake")


def tool(name="get_kpis", args=None, i=0):
    return LLMResponse("", [ToolCall(f"c{i}", name, args or {})])


def text(t):
    return LLMResponse(t, [])


def first_kpi(db, owner, session):
    out = run_tool(db, owner, str(session.run_id), "get_kpis", {})
    return next(k for k in out["kpis"] if k["status"] == "ok")


def test_tool_loop_then_answer_with_citation_and_verification(db, chat):
    owner, session = chat
    kpi = first_kpi(db, owner, session)
    provider = ScriptedProvider([
        tool(),
        text(f"{kpi['label']} is {kpi['value']} [{kpi['cite']}] and the gap is 987654.321 [kpi]."),
    ])
    msg = orchestrator.answer(db, owner, session, "How are KPIs?", provider)
    assert msg.role == "assistant"
    assert [c["id"] for c in msg.citations] == [kpi["cite"]]
    assert msg.citations[0]["tab"] == "kpis" and msg.citations[0]["label"] == kpi["label"]
    assert "[" not in msg.content
    assert msg.verification["unverified"] == ["987654.321"]
    assert msg.tool_calls[0]["name"] == "get_kpis" and "kpis" in msg.tool_calls[0]["result"]
    assert provider.calls[0][0] == SYSTEM_PROMPT and provider.calls[0][2] == TOOL_SPECS
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 2


def test_stops_after_three_rounds_and_forces_answer(db, chat):
    owner, session = chat
    provider = ScriptedProvider([tool(i=i) for i in range(3)] + [text("Done.")])
    msg = orchestrator.answer(db, owner, session, "q", provider)
    assert len(provider.calls) == 4
    assert all(c[2] == TOOL_SPECS for c in provider.calls[:3])
    assert provider.calls[3][2] == []
    assert msg.content == "Done."
    assert len(msg.tool_calls) == 3


def test_only_first_four_calls_per_round_run(db, chat):
    owner, session = chat
    many = LLMResponse("", [ToolCall(f"c{i}", "get_run_overview", {}) for i in range(6)])
    provider = ScriptedProvider([many, text("ok")])
    msg = orchestrator.answer(db, owner, session, "q", provider)
    assert len(msg.tool_calls) == 4
    followup = provider.calls[1][1]
    assert [m.role for m in followup] == ["user", "assistant", "tool", "tool", "tool", "tool"]
    assert len(followup[1].tool_calls) == 4


def test_bad_tool_args_reach_model_as_error(db, chat):
    owner, session = chat
    provider = ScriptedProvider([tool("get_trend", {"metric": 5}), tool("nope", i=1), text("Sorry.")])
    orchestrator.answer(db, owner, session, "q", provider)
    first_round = [m for m in provider.calls[1][1] if m.role == "tool"]
    assert len(first_round) == 1 and "error" in json.loads(first_round[0].content)
    assert first_round[0].name == "get_trend" and first_round[0].tool_call_id == "c0"
    second_round = [m for m in provider.calls[2][1] if m.role == "tool"]
    assert len(second_round) == 2 and "error" in json.loads(second_round[1].content)


def test_history_is_last_20_text_messages(db, chat):
    owner, session = chat
    for i in range(30):
        db.add(ChatMessage(session_id=session.id, role="user" if i % 2 == 0 else "assistant", content=f"m{i}",
                           tool_calls=[{"name": "x", "args": {}, "result": {}}] if i % 2 else None))
        db.flush()
    db.commit()
    provider = ScriptedProvider([text("Fine.")])
    orchestrator.answer(db, owner, session, "new question", provider)
    msgs = provider.calls[0][1]
    assert len(msgs) == 21
    assert [m.content for m in msgs[:2]] == ["m10", "m11"]
    assert msgs[-1].role == "user" and msgs[-1].content == "new question"
    assert all(not m.tool_calls and m.tool_call_id is None for m in msgs)


@pytest.mark.parametrize("kind,code,status", [
    ("auth", "llm_unavailable", 502),
    ("unavailable", "llm_unavailable", 502),
    ("rate_limited", "llm_rate_limited", 429),
    ("bad_response", "llm_bad_response", 502),
])
def test_llm_error_rolls_back_user_message(db, chat, kind, code, status):
    owner, session = chat

    class Boom(ScriptedProvider):
        def chat(self, system, messages, tools):
            raise LLMError(kind, "nope")

    with pytest.raises(AppError) as exc:
        orchestrator.answer(db, owner, session, "q", Boom())
    assert exc.value.code == code and exc.value.status_code == status
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 0


def test_empty_final_text_is_bad_response(db, chat):
    owner, session = chat
    with pytest.raises(AppError) as exc:
        orchestrator.answer(db, owner, session, "q", ScriptedProvider([text("   ")]))
    assert exc.value.code == "llm_bad_response"
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 0


def test_numbers_from_earlier_turn_tools_still_verify(db, chat):
    owner, session = chat
    kpi = first_kpi(db, owner, session)
    orchestrator.answer(db, owner, session, "q1", ScriptedProvider([tool(), text("Noted.")]))
    second = ScriptedProvider([text(f"{kpi['label']} is {kpi['value']} [{kpi['cite']}].")])
    msg = orchestrator.answer(db, owner, session, "q2", second)
    assert msg.verification["unverified"] == []
    assert [c["id"] for c in msg.citations] == [kpi["cite"]]


def test_provider_failure_is_logged_without_key_or_content(db, chat, caplog):
    owner, session = chat
    secret = "AIzaSyFAKEKEYFAKEKEYFAKEKEY123456"

    class Boom(ScriptedProvider):
        name = "gemini"

        def chat(self, system, messages, tools):
            raise LLMError("bad_response", f"rejected (400): bad schema {secret}?key={secret}")

    with caplog.at_level("WARNING", logger="app.chat.orchestrator"), pytest.raises(AppError):
        orchestrator.answer(db, owner, session, "private question text", Boom())
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "gemini" in logged and "bad_response" in logged and "bad schema" in logged
    assert secret not in logged and "private question text" not in logged


def test_no_transaction_is_open_during_provider_calls(db, chat):
    owner, session = chat
    states = []

    class Watch(ScriptedProvider):
        def chat(self, system, messages, tools):
            states.append(db.in_transaction())
            return super().chat(system, messages, tools)

    orchestrator.answer(db, owner, session, "q", Watch([tool(), text("Done.")]))
    assert states == [False, False]


def test_turn_deadline_becomes_llm_unavailable_and_stores_nothing(db, chat, monkeypatch):
    owner, session = chat
    monkeypatch.setattr(orchestrator, "_turn_budget", lambda: 0.0)
    provider = ScriptedProvider([text("never")])
    with pytest.raises(AppError) as exc:
        orchestrator.answer(db, owner, session, "q", provider)
    assert exc.value.code == "llm_unavailable" and provider.calls == []
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 0


def test_turn_budget_is_three_times_the_timeout(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(orchestrator, "get_settings", lambda: SimpleNamespace(LLM_TIMEOUT_S=20))
    assert orchestrator._turn_budget() == 60


def test_forced_final_call_adds_plain_answer_line(db, chat):
    owner, session = chat
    provider = ScriptedProvider([tool(i=i) for i in range(3)] + [text("Done.")])
    orchestrator.answer(db, owner, session, "q", provider)
    assert provider.calls[3][0] == SYSTEM_PROMPT + "\n" + FINAL_ANSWER_LINE
    assert all(c[0] == SYSTEM_PROMPT for c in provider.calls[:3])


def test_tool_echo_lines_are_stripped_from_the_reply(db, chat):
    owner, session = chat
    provider = ScriptedProvider([text("[Called tool get_drivers with arguments {}]\nSales are steady.")])
    msg = orchestrator.answer(db, owner, session, "q", provider)
    assert msg.content == "Sales are steady."


def test_reply_that_is_only_tool_echo_is_a_bad_response(db, chat):
    owner, session = chat
    provider = ScriptedProvider([text("[Called tool get_drivers with arguments {}]\n[Result of tool x]: {}")])
    with pytest.raises(AppError) as err:
        orchestrator.answer(db, owner, session, "q", provider)
    assert err.value.status_code == 502 and err.value.code == "llm_bad_response"
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 0
