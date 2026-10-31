from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.auth.models import User
from app.chat import orchestrator, sessions
from app.chat.llm import LLMProvider
from app.chat.providers import get_provider, provider_status
from app.chat.schemas import MessageIn, MessageOut, SessionOut, StatusOut
from app.core.db import get_db
from app.core.errors import AppError

router = APIRouter(tags=["chat"])


def get_chat_provider() -> LLMProvider | None:
    return get_provider()


def _require(provider: LLMProvider | None) -> LLMProvider:
    if provider is None:
        raise AppError("assistant_not_configured", "The assistant is not set up yet.", 503)
    return provider


@router.get("/api/chat/status", response_model=StatusOut)
def status(_: User = Depends(get_current_user)):
    return provider_status()


@router.post("/api/runs/{run_id}/chat/sessions", response_model=SessionOut, status_code=201)
def create_session(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                   provider: LLMProvider | None = Depends(get_chat_provider)):
    return sessions.create_session(db, user.id, run_id, _require(provider).name)


@router.get("/api/runs/{run_id}/chat/sessions", response_model=list[SessionOut])
def list_sessions(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return sessions.list_sessions(db, user.id, run_id)


@router.get("/api/chat/sessions/{session_id}/messages", response_model=list[MessageOut])
def list_messages(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [MessageOut.from_row(m) for m in sessions.list_messages(db, user.id, session_id)]


@router.post("/api/chat/sessions/{session_id}/messages", response_model=MessageOut)
def post_message(session_id: str, body: MessageIn, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user), provider: LLMProvider | None = Depends(get_chat_provider)):
    chat = sessions.get_owned_session(db, user.id, session_id)  # 404 before the provider check
    reply = orchestrator.answer(db, user.id, chat, body.content, _require(provider))
    return MessageOut.from_row(reply)


@router.delete("/api/chat/sessions/{session_id}", status_code=204)
def delete_session(session_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sessions.delete_session(db, user.id, session_id)
