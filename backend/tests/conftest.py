import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.audit import models as _audit_models  # noqa: F401
from app.auth import models as _auth_models  # noqa: F401
from app.datasets import models as _dataset_models  # noqa: F401
from app.core.config import get_settings
from app.core.db import Base, get_db
from app.core.errors import AppError
from app.core.ratelimit import limiter
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLES_DIR = Path(os.environ.get("SAMPLES_DIR", "/samples"))


@pytest.fixture(scope="session")
def test_engine():
    engine = create_engine(get_settings().TEST_DATABASE_URL)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def app(db):
    application = create_app()
    application.dependency_overrides[get_db] = lambda: db
    return application


@pytest.fixture
def client(app):
    with TestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def client_with_raising_route(app):
    @app.get("/raise")
    def _raise():
        raise AppError("boom", "Boom", 418)

    with TestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def tmp_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DATA_DIR", str(tmp_path))
    yield tmp_path


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def disable_rate_limit():
    previous = limiter.enabled
    limiter.enabled = False
    try:
        yield
    finally:
        limiter.enabled = previous


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def assert_app_error(fn, code: str):
    with pytest.raises(AppError) as exc:
        fn()
    assert exc.value.code == code
    return exc.value


def sample_path(name: str) -> Path:
    return SAMPLES_DIR / name
