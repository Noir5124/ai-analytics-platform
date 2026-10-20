import pytest

from tests.conftest import assert_test_database


def test_test_database_guard_accepts_test_names():
    assert assert_test_database("postgresql+psycopg://u:p@db:5432/fyp_test").database == "fyp_test"


@pytest.mark.parametrize("url", ["postgresql+psycopg://u:p@db:5432/fyp", "postgresql+psycopg://u:p@db:5432/"])
def test_test_database_guard_refuses_real_databases(url):
    with pytest.raises(RuntimeError, match="does not look like a test database"):
        assert_test_database(url)
