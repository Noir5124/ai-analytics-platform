import uuid

import pytest
from sqlalchemy import func, select

from app.auth.models import User
from app.chat import sessions
from app.chat.models import ChatMessage, ChatSession
from app.core.errors import AppError
from app.datasets import service as dataset_service
from app.datasets.models import Dataset
from app.pipeline import stages
from app.runs.models import AnalysisRun
from tests.runs.helpers import make_dataset, ok_stage


@pytest.fixture(autouse=True)
def _pipeline(monkeypatch, tmp_data_dir, inline_runs):
    monkeypatch.setattr(stages, "PIPELINE", [("quality", ok_stage("q"), "Data quality")])


def _user_id(db, email):
    return db.scalar(select(User.id).where(User.email == email))


def _setup(client, db, email="a@x.com"):
    h, ds = make_dataset(client, email)
    r = client.post("/api/runs", json={"dataset_id": ds, "features": ["data_quality"]}, headers=h)
    assert r.status_code == 201
    return _user_id(db, email), r.json()["id"], ds


def _add_message(db, session, role="user", content="hi"):
    msg = ChatMessage(session_id=session.id, role=role, content=content)
    db.add(msg)
    db.commit()
    return msg


def test_create_and_list_sessions(client, db):
    owner, rid, _ = _setup(client, db)
    first = sessions.create_session(db, owner, rid, "gemini")
    second = sessions.create_session(db, owner, rid, "gemini")
    assert first.provider == "gemini" and first.run_id == uuid.UUID(rid)
    assert [s.id for s in sessions.list_sessions(db, owner, rid)] == [second.id, first.id]
    assert sessions.get_owned_session(db, owner, str(first.id)).id == first.id
    m1 = _add_message(db, first, "user", "q")
    m2 = _add_message(db, first, "assistant", "a")
    assert [m.id for m in sessions.list_messages(db, owner, str(first.id))] == [m1.id, m2.id]
    sessions.delete_session(db, owner, str(first.id))
    assert [s.id for s in sessions.list_sessions(db, owner, rid)] == [second.id]
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 0


def test_other_users_run_and_session_are_404(client, db):
    owner, rid, _ = _setup(client, db)
    make_dataset(client, "b@x.com")
    other = _user_id(db, "b@x.com")
    mine = sessions.create_session(db, owner, rid, "gemini")
    sid = str(mine.id)
    calls = [
        lambda: sessions.create_session(db, other, rid, "gemini"),
        lambda: sessions.list_sessions(db, other, rid),
        lambda: sessions.get_owned_session(db, other, sid),
        lambda: sessions.list_messages(db, other, sid),
        lambda: sessions.delete_session(db, other, sid),
    ]
    for call in calls:
        with pytest.raises(AppError) as exc:
            call()
        assert exc.value.status_code == 404
    assert sessions.get_owned_session(db, owner, sid).id == mine.id


@pytest.mark.parametrize("status", ["queued", "running"])
def test_unfinished_run_is_409(client, db, status):
    owner, rid, _ = _setup(client, db)
    run = db.get(AnalysisRun, uuid.UUID(rid))
    run.status = status
    db.commit()
    with pytest.raises(AppError) as exc:
        sessions.create_session(db, owner, rid, "gemini")
    assert exc.value.status_code == 409 and exc.value.code == "run_not_finished"


def test_malformed_session_id_is_404(client, db):
    owner, _rid, _ = _setup(client, db)
    for call in (sessions.get_owned_session, sessions.list_messages, sessions.delete_session):
        with pytest.raises(AppError) as exc:
            call(db, owner, "not-a-uuid")
        assert exc.value.status_code == 404
    with pytest.raises(AppError) as exc:
        sessions.get_owned_session(db, owner, str(uuid.uuid4()))
    assert exc.value.status_code == 404


def test_deleting_run_cascades_chat(client, db):
    owner, rid, ds = _setup(client, db)
    s = sessions.create_session(db, owner, rid, "gemini")
    _add_message(db, s)
    assert db.scalar(select(func.count()).select_from(ChatSession)) == 1
    dataset_service.delete_dataset(db, owner, uuid.UUID(ds), None)
    assert db.scalar(select(func.count()).select_from(ChatSession).where(ChatSession.run_id == uuid.UUID(rid))) == 0
    assert db.scalar(select(func.count()).select_from(ChatMessage)) == 0
