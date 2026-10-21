import pytest

from app.kpis import templates
from app.kpis.templates import KpiTemplateError, load_kpis
from app.niches.registry import NICHE_IDS


@pytest.mark.parametrize("niche", [n for n in NICHE_IDS if n != "other"])
def test_every_niche_template_loads_and_validates(niche):
    kpis = load_kpis([niche])
    own = [k for k in kpis if k.id != "row_count"]
    assert 6 <= len(own) <= 10
    assert len({k.id for k in kpis}) == len(kpis)


def test_other_has_only_row_count():
    assert [k.id for k in load_kpis(["other"])] == ["row_count"]


def test_union_dedupes_primary_wins():
    kpis = load_kpis(["supply_chain", "delivery_logistics"])
    ids = [k.id for k in kpis]
    assert len(ids) == len(set(ids)) and "row_count" in ids and "cost_per_km" in ids
    on_time = next(k for k in kpis if k.id == "on_time_rate")
    assert on_time.label == "On-time rate"  # supply chain's wording, not logistics'
    flipped = next(k for k in load_kpis(["delivery_logistics", "supply_chain"]) if k.id == "on_time_rate")
    assert flipped.label == "On-time delivery rate"


def _entry(**over):
    base = {"id": "x", "label": "X", "description": "d", "formula": "sum(revenue)", "unit": "currency",
            "direction": "neutral"}
    return {**base, **over}


@pytest.mark.parametrize("over,needle", [
    ({"formula": "__import__('os')"}, "invalid formula"),
    ({"formula": "sum(not_a_role)"}, "unknown role"),
    ({"unit": "bananas"}, "unit"),
    ({"direction": "sideways"}, "direction"),
    ({"group_by": "nope"}, "group_by"),
    ({"target": "high"}, "target"),
])
def test_invalid_entry_names_the_kpi(monkeypatch, over, needle):
    monkeypatch.setattr(templates, "load_kpi_entries", lambda niche: [_entry(**over)])
    templates._niche_kpis.cache_clear()
    try:
        with pytest.raises(KpiTemplateError, match=r"KPI .*/x") as exc:
            load_kpis(["finance"])
        assert needle in str(exc.value)
    finally:
        templates._niche_kpis.cache_clear()


def test_duplicate_id_in_a_niche_rejected(monkeypatch):
    monkeypatch.setattr(templates, "load_kpi_entries", lambda niche: [_entry(), _entry()])
    templates._niche_kpis.cache_clear()
    try:
        with pytest.raises(KpiTemplateError, match="duplicate"):
            load_kpis(["finance"])
    finally:
        templates._niche_kpis.cache_clear()
