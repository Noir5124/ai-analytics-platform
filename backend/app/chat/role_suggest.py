"""AI role suggestions: the model sees column names and types only (never values) and proposes roles.

Nothing is written here; the user applies a suggestion through the existing PATCH /roles.
"""
from __future__ import annotations

import json
import re
import uuid

from sqlalchemy.orm import Session

from app.chat.llm import LLMError, LLMProvider, Message, log_provider_failure
from app.core.errors import AppError
from app.datasets import service
from app.datasets.models import DatasetProfile, effective_columns
from app.niches.roles import ROLES

MAX_CANDIDATES = 50
MAX_REASON_WORDS = 15
SYSTEM = (
    "You map dataset columns to business roles. You receive JSON with 'columns' (name and type) and 'roles' "
    "(role name and the column type it needs). Suggest a role only when the column name clearly fits it. "
    "Leave a column out when no role fits. Reply with JSON only, no other text, in the shape "
    '{"suggestions": [{"column": "...", "role": "...", "reason": "..."}]}. '
    "Each reason is at most 15 words."
)
_FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL)


def _llm_error(e: LLMError) -> AppError:
    if e.kind == "rate_limited":
        return AppError("llm_rate_limited", "The AI provider is rate limiting requests. Try again shortly.", 429)
    if e.kind == "bad_response":
        return AppError("llm_bad_response", "The AI provider returned an unusable answer.", 502)
    return AppError("llm_unavailable", "The AI provider is unavailable right now.", 502)


def _short(reason: object) -> str:
    return " ".join(reason.split()[:MAX_REASON_WORDS]) if isinstance(reason, str) else ""


def _parse(text: str) -> list:
    body = text.strip()
    m = _FENCE.match(body)
    if m:
        body = m.group(1)
    try:
        data = json.loads(body)
        suggestions = data["suggestions"]
    except (ValueError, TypeError, KeyError):
        raise AppError("llm_bad_response", "The AI provider returned an unusable answer.", 502) from None
    if not isinstance(suggestions, list):
        raise AppError("llm_bad_response", "The AI provider returned an unusable answer.", 502)
    return suggestions


def suggest_roles(db: Session, owner_id: uuid.UUID, dataset_id: uuid.UUID, provider: LLMProvider) -> dict:
    ds = service.get_owned(db, owner_id, dataset_id)
    profile = db.get(DatasetProfile, ds.id)
    columns = effective_columns(profile)
    declined = set(profile.role_overrides or {})  # an override of None is the user's explicit "no role"
    candidates = {
        name: info["type"]
        for name, info in columns.items()
        if info.get("role") is None and name not in declined and info["type"] not in ("id", "text")
    }
    candidates = dict(list(candidates.items())[:MAX_CANDIDATES])
    out = {"suggestions": [], "provider": provider.name}
    if not candidates:
        return out

    held = {info["role"] for info in columns.values() if info.get("role")}
    types = set(candidates.values())
    roles = {
        r: spec.expected_type
        for r, spec in ROLES.items()
        if spec.expected_type in types and (spec.multi or r not in held)
    }
    payload = {"columns": [{"name": n, "type": t} for n, t in candidates.items()], "roles": roles}
    try:
        resp = provider.chat(SYSTEM, [Message("user", json.dumps(payload))], [])
    except LLMError as e:
        log_provider_failure(provider.name, e)
        raise _llm_error(e) from None

    taken: set[str] = set()
    for s in _parse(resp.text):
        if not isinstance(s, dict):
            continue
        col, role, reason = s.get("column"), s.get("role"), s.get("reason")
        if not isinstance(col, str) or not isinstance(role, str) or col not in candidates or role not in ROLES:
            continue
        spec = ROLES[role]
        if spec.expected_type != candidates[col]:
            continue
        if not spec.multi:
            if role in held or role in taken:
                continue
            taken.add(role)
        out["suggestions"].append({"column": col, "role": role, "reason": _short(reason)})
    return out
