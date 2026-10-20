import pytest
import yaml

from app.niches.registry import NICHE_IDS, NICHE_LABELS, TEMPLATES_DIR, load_synonyms
from app.niches.roles import ROLES
from tests.conftest import assert_app_error


@pytest.mark.parametrize("niche", NICHE_IDS)
def test_every_niche_loads(niche):
    syn = load_synonyms(niche)
    assert syn and niche in NICHE_LABELS


@pytest.mark.parametrize("niche", NICHE_IDS)
def test_yaml_roles_exist_in_roles(niche):
    data = yaml.safe_load((TEMPLATES_DIR / f"{niche}.yaml").read_text(encoding="utf-8"))
    assert data["label"]
    assert set(data["synonyms"]) <= set(ROLES)


def test_niche_ids_order():
    assert NICHE_IDS == (
        "sales_retail", "delivery_logistics", "hr_employee",
        "finance", "marketing", "healthcare_ops", "other",
    )


def test_logistics_merges_other():
    syn = load_synonyms("delivery_logistics")
    assert "delivery_time" in syn and "date" in syn


def test_unknown_niche():
    err = assert_app_error(lambda: load_synonyms("nope"), "unknown_niche")
    assert err.status_code == 400
