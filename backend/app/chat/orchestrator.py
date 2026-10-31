"""One assistant turn: the bounded tool loop, citation parsing, number verification and storage."""
from __future__ import annotations

import json
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.citations import parse_citations
from app.chat.llm import (FINAL_ANSWER_LINE, LLMError, LLMProvider, Message, log_provider_failure,
                          strip_tool_echo, turn_deadline)
from app.chat.models import ChatMessage, ChatSession
from app.chat.prompt import SYSTEM_PROMPT
from app.chat.ratelimit import check_rate
from app.chat.tools import TOOL_SPECS, run_tool
from app.chat.verify import verify
from app.core.config import get_settings
from app.core.errors import AppError

HISTORY_LIMIT = 20
MAX_ROUNDS = 3
MAX_CALLS_PER_ROUND = 4
TURN_BUDGET_FACTOR = 3  # a whole turn may take at most this many provider timeouts
_BARE_CITES = {"run", "quality", "forecast", "whatif"}  # a bare "kpi"/"chart"/"model" is not citable on its own
_ERRORS = {
    "auth": ("llm_unavailable", "The AI provider is unavailable right now.", 502),
    "unavailable": ("llm_unavailable", "The AI provider is unavailable right now.", 502),
    "rate_limited": ("llm_rate_limited", "The AI provider is busy. Please try again shortly.", 429),
    "bad_response": ("llm_bad_response", "The AI provider returned an answer that could not be used.", 502),
}


def _turn_budget() -> float:
    return TURN_BUDGET_FACTOR * get_settings().LLM_TIMEOUT_S


def _history(db: Session, session: ChatSession) -> list[Message]:
    rows = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(HISTORY_LIMIT)
    )
    return [Message(r.role, r.content) for r in reversed(list(rows))]


_FIXED_LABELS = {"run": "Run overview", "quality": "Data quality", "model:prediction": "Prediction model",
                 "forecast": "Forecast", "whatif": "What-if"}


def _known_cites(results: list[dict]) -> dict[str, str]:
    """cite id -> business label, from every `cite` in the tool results (their `cite_label`, else a fixed label,
    else the id after the colon). A tool name is never a label."""
    known: dict[str, str] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            cite = node.get("cite")
            if isinstance(cite, str) and (":" in cite or cite in _BARE_CITES):
                label = node.get("cite_label")
                known.setdefault(cite, label if isinstance(label, str) and label
                                 else _FIXED_LABELS.get(cite) or cite.split(":", 1)[-1])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for item in results:
        walk(item["result"])
    return known


def _earlier_tool_results(db: Session, session: ChatSession) -> list[dict]:
    rows = db.scalars(select(ChatMessage.tool_calls).where(
        ChatMessage.session_id == session.id, ChatMessage.role == "assistant", ChatMessage.tool_calls.is_not(None)))
    return [item for calls in rows for item in calls]


def _call_provider(db: Session, provider: LLMProvider, deadline: float, msgs: list[Message], tools: list):
    """One provider call with no database transaction held open and the turn deadline enforced."""
    if time.monotonic() >= deadline:
        raise LLMError("unavailable", "The turn took too long")
    db.commit()  # nothing is pending before the final write; this only ends the read transaction
    system = SYSTEM_PROMPT if tools else SYSTEM_PROMPT + "\n" + FINAL_ANSWER_LINE
    return provider.chat(system, msgs, tools)


def _converse(db: Session, owner_id: uuid.UUID, run_id: str, msgs: list[Message], provider: LLMProvider,
              deadline: float) -> tuple[str, list[dict]]:
    """Run the tool loop; return the final text and the {name, args, result} of every tool call."""
    records: list[dict] = []
    for _ in range(MAX_ROUNDS):
        response = _call_provider(db, provider, deadline, msgs, TOOL_SPECS)
        if not response.tool_calls:
            return response.text, records
        calls = response.tool_calls[:MAX_CALLS_PER_ROUND]
        msgs.append(Message("assistant", response.text, tool_calls=calls))
        for call in calls:
            result = run_tool(db, owner_id, run_id, call.name, call.args)
            records.append({"name": call.name, "args": call.args, "result": result})
            msgs.append(Message("tool", json.dumps(result), tool_call_id=call.id, name=call.name))
    return _call_provider(db, provider, deadline, msgs, []).text, records


def answer(db: Session, owner_id: uuid.UUID, session: ChatSession, content: str, provider: LLMProvider) -> ChatMessage:
    check_rate(owner_id)
    deadline = time.monotonic() + _turn_budget()
    msgs = _history(db, session)
    msgs.append(Message("user", content))
    run_id = str(session.run_id)
    token = turn_deadline.set(deadline)
    try:
        final, records = _converse(db, owner_id, run_id, msgs, provider, deadline)
        final = strip_tool_echo(final)
        if not final:
            raise LLMError("bad_response", "Empty answer")
    except LLMError as exc:
        db.rollback()
        log_provider_failure(provider.name, exc)
        code, message, status = _ERRORS[exc.kind]
        raise AppError(code, message, status) from None
    finally:
        turn_deadline.reset(token)
    results = _earlier_tool_results(db, session) + records
    text, citations = parse_citations(final, _known_cites(results))
    verification = verify(text, [r["result"] for r in results])
    db.add(ChatMessage(session_id=session.id, role="user", content=content))
    db.flush()
    reply = ChatMessage(session_id=session.id, role="assistant", content=text, tool_calls=records,
                        citations=citations, verification=verification)
    db.add(reply)
    db.commit()
    return reply
