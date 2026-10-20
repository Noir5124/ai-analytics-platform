import pytest

from app.datasets.reader import read_dataframe
from app.pipeline.profile import profile_dataframe
from tests.conftest import sample_path

NICHES = ["sales_retail", "delivery_logistics", "hr_employee", "finance", "marketing", "healthcare_ops", "supply_chain"]


@pytest.mark.parametrize("niche", NICHES)
def test_sample_profiles_cleanly(niche):
    df = read_dataframe(sample_path(f"{niche}.csv").read_bytes(), "csv")
    assert 500 <= len(df) <= 2100
    profile = profile_dataframe(df, [niche])
    confident = [c for c in profile["columns"].values() if c["role"] and c["confidence"] >= 0.6]
    assert len(confident) >= 3
    assert profile["capabilities"]["has_datetime"] is True
    assert profile["capabilities"]["min_rows_for_ml"] is True


@pytest.mark.parametrize("niche", NICHES)
def test_sample_has_mess_for_cleaning(niche):
    df = read_dataframe(sample_path(f"{niche}.csv").read_bytes(), "csv")
    assert df.duplicated().sum() >= 3
    assert 0.01 < df.isna().mean().mean() < 0.06
