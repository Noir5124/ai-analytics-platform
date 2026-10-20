import os
import subprocess
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP_DB = "fyp_migtest"


def _alembic(url: str, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": url}
    subprocess.run(["alembic", *args], cwd=BACKEND_DIR, env=env, check=True, capture_output=True, text=True)


@pytest.fixture
def throwaway_db():
    base = make_url(get_settings().TEST_DATABASE_URL)
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TMP_DB}"))
        c.execute(text(f"CREATE DATABASE {TMP_DB}"))
    try:
        yield base.set(database=TMP_DB).render_as_string(hide_password=False)
    finally:
        with admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {TMP_DB} WITH (FORCE)"))
        admin.dispose()


def test_migration_backfills_niches(throwaway_db):
    _alembic(throwaway_db, "upgrade", "0002")
    engine = create_engine(throwaway_db)
    owner, ds_id = uuid.uuid4(), uuid.uuid4()
    with engine.begin() as c:
        c.execute(
            text("INSERT INTO users (id, email, password_hash, full_name, created_at, failed_login_count) "
                 "VALUES (:id, 'm@x.com', 'h', 'M', now(), 0)"),
            {"id": owner},
        )
        c.execute(
            text("INSERT INTO datasets (id, owner_id, original_name, stored_path, niche, row_count, col_count, "
                 "size_bytes, file_hash, created_at) VALUES (:id, :o, 'f.csv', 'p', 'finance', 1, 1, 1, 'h', now())"),
            {"id": ds_id, "o": owner},
        )
    _alembic(throwaway_db, "upgrade", "head")
    with engine.connect() as c:
        assert c.execute(text("SELECT niches FROM datasets")).scalar_one() == ["finance"]
    _alembic(throwaway_db, "downgrade", "0002")
    with engine.connect() as c:
        assert c.execute(text("SELECT niche FROM datasets")).scalar_one() == "finance"
    engine.dispose()
