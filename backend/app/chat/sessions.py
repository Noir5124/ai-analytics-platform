import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.models import ChatMessage, ChatSession
from app.core.errors import AppError
from app.runs.service import get_owned_run


def _not_found() -> AppError:
    return AppError("not_found", "Chat session not found.", 404)


def create_session(db: Session, owner_id: uuid.UUID, run_id: str, provider: str) -> ChatSession:
    run = get_owned_run(db, owner_id, run_id)
    if run.status not in ("done", "partial"):
        raise AppError("run_not_finished", "The run has not finished yet.", 409)
    chat = ChatSession(owner_id=owner_id, run_id=run.id, provider=provider)
    db.add(chat)
    db.commit()
    return chat


def list_sessions(db: Session, owner_id: uuid.UUID, run_id: str) -> list[ChatSession]:
    run = get_owned_run(db, owner_id, run_id)
    return list(db.scalars(
        select(ChatSession)
        .where(ChatSession.owner_id == owner_id, ChatSession.run_id == run.id)
        .order_by(ChatSession.created_at.desc())
    ))


def get_owned_session(db: Session, owner_id: uuid.UUID, session_id: str) -> ChatSession:
    try:
        sid = uuid.UUID(session_id)
    except ValueError:
        raise _not_found() from None
    chat = db.scalar(select(ChatSession).where(ChatSession.id == sid, ChatSession.owner_id == owner_id))
    if chat is None:
        raise _not_found()
    return chat


def list_messages(db: Session, owner_id: uuid.UUID, session_id: str) -> list[ChatMessage]:
    chat = get_owned_session(db, owner_id, session_id)
    return list(db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == chat.id).order_by(ChatMessage.created_at, ChatMessage.id)
    ))


def delete_session(db: Session, owner_id: uuid.UUID, session_id: str) -> None:
    chat = get_owned_session(db, owner_id, session_id)
    db.delete(chat)
    db.commit()
