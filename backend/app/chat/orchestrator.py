"""One assistant turn: the bounded tool loop, citation parsing, number verification and storage."""
from __future__ import annotations

import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.citations import parse_citations
from app.chat.llm import LLMError, LLMProvider, Message
from app.chat.models import ChatMessage, ChatSession
from app.chat.prompt import SYSTEM_PROMPT
from app.chat.ratelimit import check_rate
from app.chat.tools import TOOL_SPECS, run_tool
from app.chat.verify import verify
from app.core.errors import AppError

HISTORY_LIMIT = 20
MAX_ROUNDS = 5
MAX_CALLS_PER_ROUND = 4
_BARE_CITES = {"run", "quality", "forecast", "whatif"}  # a bare "kpi"/"chart"/"model" is not citable on its own
_ERRORS = {
    "auth": ("llm_unavailable", "The AI provider is unavailable right now.", 502),
    "unavailable": ("llm_unavailable", "The AI provider is unavailable right now.", 502),
    "rate_limited": ("llm_rate_limited", "The AI provider is busy. Please try again shortly.", 429),
    "bad_response": ("llm_bad_response", "The AI provider returned an answer that could not be used.", 502),
}


def _history(db: Session, session: ChatSession) -> list[Message]:
    rows = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(HISTORY_LIMIT)
    )
    return [Message(r.role, r.content) for r in reversed(list(rows))]


def _known_cites(results: list[dict]) -> dict[str, str]:
    """cite id -> label, from every `cite` in the tool results (label = nearest `label`, else the tool name)."""
    known: dict[str, str] = {}

    def walk(node, label: str) -> None:
        if isinstance(node, dict):
            label = node["label"] if isinstance(node.get("label"), str) else label
            cite = node.get("cite")
            if isinstance(cite, str) and (":" in cite or cite in _BARE_CITES):
                known.setdefault(cite, label)
            for value in node.values():
                walk(value, label)
        elif isinstance(node, list):
            for value in node:
                walk(value, label)

    for item in results:
        walk(item["result"], item["name"])
    return known


def _earlier_tool_results(db: Session, session: ChatSession) -> list[dict]:
    rows = db.scalars(select(ChatMessage.tool_calls).where(
        ChatMessage.session_id == session.id, ChatMessage.role == "assistant", ChatMessage.tool_calls.is_not(None)))
    return [item for calls in rows for item in calls]


def _converse(db: Session, owner_id: uuid.UUID, session: ChatSession, msgs: list[Message],
              provider: LLMProvider) -> tuple[str, list[dict]]:
    """Run the tool loop; return the final text and the {name, args, result} of every tool call."""
    records: list[dict] = []
    for _ in range(MAX_ROUNDS):
        response = provider.chat(SYSTEM_PROMPT, msgs, TOOL_SPECS)
        if not response.tool_calls:
            return response.text, records
        calls = response.tool_calls[:MAX_CALLS_PER_ROUND]
        msgs.append(Message("assistant", response.text, tool_calls=calls))
        for call in calls:
            result = run_tool(db, owner_id, str(session.run_id), call.name, call.args)
            records.append({"name": call.name, "args": call.args, "result": result})
            msgs.append(Message("tool", json.dumps(result), tool_call_id=call.id, name=call.name))
    return provider.chat(SYSTEM_PROMPT, msgs, []).text, records


def answer(db: Session, owner_id: uuid.UUID, session: ChatSession, content: str, provider: LLMProvider) -> ChatMessage:
    check_rate(owner_id)
    msgs = _history(db, session)
    msgs.append(Message("user", content))
    try:
        final, records = _converse(db, owner_id, session, msgs, provider)
        if not final.strip():
            raise LLMError("bad_response", "Empty answer")
    except LLMError as exc:
        db.rollback()
        code, message, status = _ERRORS[exc.kind]
        raise AppError(code, message, status) from None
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
