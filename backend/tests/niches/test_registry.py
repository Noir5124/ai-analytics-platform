import pytest
import yaml

from app.niches import registry
from app.niches.registry import NICHE_IDS, NICHE_LABELS, TEMPLATES_DIR, load_exact_only, load_synonyms
from app.niches.roles import ROLES
from tests.conftest import assert_app_error


@pytest.mark.parametrize("niche", NICHE_IDS)
def test_every_niche_loads(niche):
    syn = load_synonyms([niche])
    assert syn and niche in NICHE_LABELS


@pytest.mark.parametrize("niche", NICHE_IDS)
def test_yaml_roles_exist_in_roles(niche):
    data = yaml.safe_load((TEMPLATES_DIR / f"{niche}.yaml").read_text(encoding="utf-8"))
    assert data["label"]
    assert set(data["synonyms"]) <= set(ROLES)


def test_niche_ids_order():
    assert NICHE_IDS == (
        "sales_retail", "delivery_logistics", "hr_employee",
        "finance", "marketing", "healthcare_ops", "supply_chain", "other",
    )


def test_logistics_merges_other():
    syn = load_synonyms(["delivery_logistics"])
    assert "delivery_time" in syn and "date" in syn


@pytest.mark.parametrize("bad", [[], ["finance"] * 2, ["finance", "hr_employee", "marketing", "other"], ["nope"],
                                 ["other", "finance"], ["finance", "other"]])
def test_invalid_niches(bad):
    err = assert_app_error(lambda: load_synonyms(bad), "invalid_niches")
    assert err.status_code == 400


@pytest.fixture
def tmp_templates(tmp_path, monkeypatch):
    for name, role in (("a", "revenue"), ("b", "cost")):
        (tmp_path / f"{name}.yaml").write_text(f"label: {name}\nsynonyms:\n  {role}: [amount]\n", encoding="utf-8")
    (tmp_path / "other.yaml").write_text("label: o\nsynonyms:\n  profit: [amount, gain]\n", encoding="utf-8")
    monkeypatch.setattr(registry, "TEMPLATES_DIR", tmp_path)
    monkeypatch.setattr(registry, "NICHE_IDS", ("a", "b", "other"))


def test_primary_niche_wins_synonym_conflict(tmp_templates):
    first = load_synonyms(["a", "b"])
    assert first["revenue"] == ["amount"] and "cost" not in first and first["profit"] == ["gain"]
    second = load_synonyms(["b", "a"])
    assert second["cost"] == ["amount"] and "revenue" not in second


def test_union_of_selected_niches():
    syn = load_synonyms(["delivery_logistics", "finance"])
    assert "fuel_cost" in syn["cost"] and "expense" in syn["cost"] and "balance" in syn


def test_exact_only_words_are_merged_across_niches():
    words = load_exact_only(["marketing"])
    assert {"amount", "rate", "status", "budget"} <= words  # `other` always contributes the generic set
    assert "overtime" in load_exact_only(["hr_employee"]) and "overtime" not in words
