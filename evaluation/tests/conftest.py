"""Shared test setup. Tests are offline and need no database."""
import pytest


@pytest.fixture(autouse=True)
def no_settings_search(monkeypatch):
    """The per-model settings search is slow; harness tests exercise the plumbing, not the tuning."""
    from app.models import tuning

    monkeypatch.setattr(tuning, "TUNE_MAX_ROWS", 0)
