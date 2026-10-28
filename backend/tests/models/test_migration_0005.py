import uuid

from sqlalchemy import create_engine, text

from tests.datasets.test_migration_niches import _alembic, throwaway_db  # noqa: F401


def test_upgrade_downgrade_and_check(throwaway_db):  # noqa: F811
    _alembic(throwaway_db, "upgrade", "0004")
    engine = create_engine(throwaway_db)
    owner, ds_id, run_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with engine.begin() as c:
        c.execute(text("INSERT INTO users (id, email, password_hash, full_name, created_at, failed_login_count) "
                       "VALUES (:id, 'm@x.com', 'h', 'M', now(), 0)"), {"id": owner})
        c.execute(text("INSERT INTO datasets (id, owner_id, original_name, stored_path, niches, row_count, col_count, "
                       "size_bytes, file_hash, created_at) "
                       "VALUES (:id, :o, 'f.csv', 'p', '{finance}', 1, 1, 1, 'h', now())"),
                  {"id": ds_id, "o": owner})
        c.execute(text("INSERT INTO analysis_runs (id, owner_id, dataset_id, features, status, progress, stage_errors, "
                       "created_at) VALUES (:id, :o, :d, '{kpis}', 'done', 100, '{}', now())"),
                  {"id": run_id, "o": owner, "d": ds_id})
    _alembic(throwaway_db, "upgrade", "head")
    with engine.connect() as c:
        assert c.execute(text("SELECT options FROM analysis_runs")).scalar_one() == {}
        assert c.execute(text("SELECT count(*) FROM trained_models")).scalar_one() == 0
        assert c.execute(text("SELECT count(*) FROM whatif_scenarios")).scalar_one() == 0
    _alembic(throwaway_db, "check")
    _alembic(throwaway_db, "downgrade", "0004")
    with engine.connect() as c:
        cols = {r[0] for r in c.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name='analysis_runs'"))}
        assert "options" not in cols
        assert c.execute(text("SELECT to_regclass('trained_models')")).scalar_one() is None
    engine.dispose()
