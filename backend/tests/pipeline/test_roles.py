import pandas as pd
import pytest

from app.niches.registry import load_synonyms
from app.pipeline.profile import infer_column_type
from app.pipeline.roles import detect_roles


def test_detects_logistics_roles():
    df = pd.DataFrame({"Delivery Hours": [5, 7], "SLA Hours": [6, 6], "Status": ["delivered", "late"]})
    types = {c: infer_column_type(df[c]) for c in df}
    roles = detect_roles(df, types, load_synonyms(["delivery_logistics"]))
    assert roles["Delivery Hours"]["role"] == "delivery_time" and roles["SLA Hours"]["role"] == "promised_time"
    assert roles["Status"]["role"] == "status"


def test_negative_values_reduce_confidence_below_threshold():
    df = pd.DataFrame({"revenue_total": [-5, 10, 20]})  # contained match 0.7 - 0.3 = 0.4
    r = detect_roles(df, {"revenue_total": "numeric"}, load_synonyms(["sales_retail"]))
    assert r["revenue_total"]["role"] is None and r["revenue_total"]["confidence"] == pytest.approx(0.4)


def test_exact_match_with_plausible_values_scores_one():
    df = pd.DataFrame({"Revenue": [1, 2]})
    r = detect_roles(df, {"Revenue": "numeric"}, load_synonyms(["sales_retail"]))
    assert r["Revenue"] == {"role": "revenue", "confidence": 1.0}


def test_type_incompatible_rejected():
    df = pd.DataFrame({"date": ["x", "y"]})
    assert detect_roles(df, {"date": "text"}, load_synonyms(["other"]))["date"]["role"] is None


def test_role_goes_to_highest_confidence_column_ties_leftmost():
    df = pd.DataFrame({"revenue_a": [1, 2], "revenue": [1, 2], "revenue_b": [1, 2]})
    types = dict.fromkeys(df, "numeric")
    r = detect_roles(df, types, load_synonyms(["sales_retail"]))
    assert r["revenue"]["role"] == "revenue"
    assert r["revenue_a"]["role"] is None and r["revenue_b"]["role"] is None

    tied = pd.DataFrame({"revenue_a": [1, 2], "revenue_b": [1, 2]})
    r = detect_roles(tied, dict.fromkeys(tied, "numeric"), load_synonyms(["sales_retail"]))
    assert r["revenue_a"]["role"] == "revenue" and r["revenue_b"]["role"] is None


def test_unmatched_column_has_zero_confidence():
    df = pd.DataFrame({"zzz": [1, 2]})
    assert detect_roles(df, {"zzz": "numeric"}, load_synonyms(["other"]))["zzz"] == {"role": None, "confidence": 0.0}


def test_currency_strings_are_checked_for_negatives():
    df = pd.DataFrame({"revenue_total": ["-$5", "$10"]})
    r = detect_roles(df, {"revenue_total": "numeric"}, load_synonyms(["sales_retail"]))
    assert r["revenue_total"]["role"] is None


def test_plausibility_bonus_applies_to_signed_roles():
    df = pd.DataFrame({"profit": [-5, 10], "profit_total": [1, 2]})
    types = dict.fromkeys(df, "numeric")
    r = detect_roles(df, types, load_synonyms(["sales_retail"]))
    assert r["profit"] == {"role": "profit", "confidence": 1.0}
    assert r["profit_total"]["confidence"] == pytest.approx(0.8)


@pytest.mark.parametrize("name,niche,role", [
    ("percentage", "hr_employee", "age"),
    ("delta_hours", "delivery_logistics", "promised_time"),
    ("loss", "healthcare_ops", "length_of_stay"),
    ("discount", "other", "quantity"),
])
def test_containment_is_token_aware(name, niche, role):
    df = pd.DataFrame({name: [1, 2]})
    r = detect_roles(df, {name: "numeric"}, load_synonyms([niche]))
    assert r[name]["role"] != role


def test_token_containment_still_matches_revenue_total():
    df = pd.DataFrame({"revenue_total": [1, 2]})
    r = detect_roles(df, {"revenue_total": "numeric"}, load_synonyms(["sales_retail"]))
    assert r["revenue_total"] == {"role": "revenue", "confidence": pytest.approx(0.8)}


def test_integer_customer_id_maps_to_role():
    df = pd.DataFrame({"customer_id": list(range(200))})
    t = infer_column_type(df["customer_id"])
    assert t == "id"
    r = detect_roles(df, {"customer_id": t}, load_synonyms(["sales_retail"]))
    assert r["customer_id"]["role"] == "customer_id"


def test_generic_fragment_names_never_get_confident_roles():
    df = pd.DataFrame({"total": [1, 2], "net": [1, 2], "unit": [1, 2], "store": ["a", "b"]})
    types = {"total": "numeric", "net": "numeric", "unit": "numeric", "store": "categorical"}
    r = detect_roles(df, types, load_synonyms(["sales_retail"]))
    for column in df:
        assert r[column]["role"] is None
        assert r[column]["confidence"] < 0.6


def test_multi_role_assigns_all_confident_columns():
    df = pd.DataFrame({"fuel_cost": [1.0, 2.0], "delivery_cost": [1.0, 2.0], "weather": ["a", "b"]})
    types = {"fuel_cost": "numeric", "delivery_cost": "numeric", "weather": "categorical"}
    r = detect_roles(df, types, load_synonyms(["delivery_logistics"]))
    assert r["fuel_cost"]["role"] == "cost" and r["delivery_cost"]["role"] == "cost"


def test_non_multi_role_still_single():
    df = pd.DataFrame({"revenue": [1, 2], "total_sales": [1, 2]})
    r = detect_roles(df, dict.fromkeys(df, "numeric"), load_synonyms(["sales_retail"]))
    assert r["revenue"]["role"] == "revenue" and r["total_sales"]["role"] is None


def test_bare_lat_lon_long_tokens_do_not_map():
    df = pd.DataFrame({
        "long_term_debt": [5000.0, 6000.0], "lat_fee": [5000.0, 6000.0], "lon_x": [5000.0, 6000.0],
        "pickup_lat": [10.0, 20.0], "pickup_latitude": [10.0, 20.0], "dest_longitude": [500.0, 600.0],
    })
    r = detect_roles(df, dict.fromkeys(df, "numeric"), load_synonyms(["delivery_logistics"]))
    for col in ("long_term_debt", "lat_fee", "lon_x", "pickup_lat", "dest_longitude"):
        assert r[col]["role"] is None, col
    assert r["pickup_latitude"]["role"] == "latitude"


def test_every_role_group_is_known():
    from app.niches.roles import ROLE_GROUPS, ROLES

    assert all(spec.group in ROLE_GROUPS for spec in ROLES.values())
