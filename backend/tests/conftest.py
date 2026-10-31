import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.audit import models as _audit_models  # noqa: F401
from app.auth import models as _auth_models  # noqa: F401
from app.datasets import models as _dataset_models  # noqa: F401
from app.runs import models as _run_models  # noqa: F401
from app.models import records as _model_records  # noqa: F401
from app.chat import models as _chat_models  # noqa: F401
from app.core.config import get_settings
from app.core.db import Base, get_db
from app.core.errors import AppError
from app.core.ratelimit import limiter
from app.main import create_app

@pytest.fixture(autouse=True)
def no_settings_search(request, monkeypatch):
    """The per-model settings search is slow; only tests marked `tuned` run it (others see plain default models)."""
    if request.node.get_closest_marker("tuned") is None:
        from app.models import tuning

        monkeypatch.setattr(tuning, "TUNE_MAX_ROWS", 0)


FIXTURES = Path(__file__).parent / "fixtures"
SAMPLES_DIR = Path(os.environ.get("SAMPLES_DIR", "/samples"))


def assert_test_database(database_url: str):
    """The suite drops every table, so refuse any database whose name does not contain 'test'."""
    url = make_url(database_url)
    if "test" not in (url.database or "").lower():
        raise RuntimeError(
            f"Refusing to run: TEST_DATABASE_URL database {url.database!r} does not look like a test database "
            "(its name must contain 'test'). The suite drops and recreates every table."
        )
    return url


@pytest.fixture(scope="session")
def test_engine():
    url = assert_test_database(get_settings().TEST_DATABASE_URL)
    engine = create_engine(url)
    Base.metadata.drop_all(engine)  # a persistent test DB may hold a stale schema from an older model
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
    application = create_app(use_lifespan=False)  # startup recovery must never touch the real database in tests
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


def read_fixture_lines(name: str) -> list[str]:
    return [line.strip() for line in (FIXTURES / name).read_text(encoding="utf-8").splitlines() if line.strip()]


_BOOLEAN_NAMES = {"delayed", "holiday_season", "return_requested", "weekend_delivery", "rush_hour_delivery"}
_CATEGORY_TOKENS = {
    "region", "city", "type", "mode", "status", "level", "shift", "partner", "condition",
    "location", "zone", "priority", "group", "day", "month", "quarter",
}


def synth_frame_from_names(names: list[str], rows: int = 300, seed: int = 0):
    """A frame whose values type the way each header name suggests (dates, flags, ids, categories, floats)."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed)
    data: dict[str, object] = {}
    for name in names:
        tokens = name.split("_")
        if "latitude" in tokens:
            data[name] = rng.uniform(-60, 60, rows).round(5)
        elif "longitude" in tokens:
            data[name] = rng.uniform(-120, 120, rows).round(5)
        elif tokens[-1] == "date":
            data[name] = pd.date_range("2024-01-01", periods=rows, freq="D").strftime("%Y-%m-%d")
        elif tokens[-1] == "id":
            data[name] = [f"DLV-{i}" for i in range(rows)]
        elif name in _BOOLEAN_NAMES or tokens[-1] == "flag":
            data[name] = rng.choice(["yes", "no"], rows)
        elif _CATEGORY_TOKENS & set(tokens):
            data[name] = rng.choice([f"{tokens[0][:4]}_{k}" for k in range(5)], rows)
        else:
            data[name] = rng.uniform(0.5, 100, rows).round(2)
    return pd.DataFrame(data)


@pytest.fixture
def run_session_factory(db):
    """Sessions for the executor that share the test connection (and so its rollback)."""
    connection = db.get_bind()
    return lambda: Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)


@pytest.fixture
def inline_runs(monkeypatch, run_session_factory):
    """Run submitted runs synchronously instead of on the thread pool."""
    from app.runs import executor, service

    monkeypatch.setattr(
        service.executor, "submit_run", lambda run_id: executor.execute_run(run_id, run_session_factory)
    )
