import numpy as np
import pandas as pd
import pytest

from app.kpis.formula import FormulaError, evaluate, parse_formula

df = pd.DataFrame({
    "revenue": [100.0, 50.0, 30.0, 20.0],
    "cost": [40.0, 30.0, 20.0, 40.0],
    "status": ["Delivered", "Delivered", "Late", "Delivered"],
    "delivery_time": [1.0, 2.0, 7.0, 3.0],
    "promised_time": [2.0, 2.0, 3.0, 4.0],
    "customer_id": ["a", "a", "b", "c"],
    "late_flag": [False, False, True, False],
})
rc = {r: r for r in df.columns}


def ev(text, frame=df, cols=rc):
    return evaluate(parse_formula(text), frame, cols)


def test_sum_and_arithmetic():
    assert ev("sum(revenue) - sum(cost)") == 70.0


def test_where_filter():
    assert ev('count(where=status == "Delivered")') == 3


def test_row_level_inside_aggregate():
    assert ev("mean(delivery_time - promised_time)") == pytest.approx(0.5)


def test_share():
    assert ev("share(delivery_time <= promised_time)") == pytest.approx(0.75)


def test_share_of_boolean_column_and_nan_excluded():
    assert ev("share(late_flag)") == pytest.approx(0.25)
    frame = pd.DataFrame({"late_flag": [True, None, False, False]})
    assert ev("share(late_flag)", frame, {"late_flag": "late_flag"}) == pytest.approx(1 / 3)


def test_share_string_flags():
    frame = pd.DataFrame({"late_flag": ["Yes", "no", "yes", "No"]})
    assert ev("share(late_flag)", frame, {"late_flag": "late_flag"}) == pytest.approx(0.5)


def test_roles_extracted():
    assert parse_formula("sum(revenue)/count_distinct(customer_id)").roles == {"revenue", "customer_id"}


def test_roles_include_where():
    assert parse_formula("sum(revenue, where=status == 'x')").roles == {"revenue", "status"}


@pytest.mark.parametrize("bad", [
    "__import__('os')", "revenue.sum()", "revenue[0]", "lambda: 1", "sum(revenue) if 1 else 0", "open('x')",
    "unknownfn(revenue)", "sum(revenue, foo=1)", "sum(revenue) +", "sum(revenue)**2", "None",
    "revenue", "sum(sum(revenue))", "sum(1)", "1 < revenue < 3",
])
def test_formula_rejects_unsafe_nodes(bad):
    with pytest.raises(FormulaError):
        parse_formula(bad)


def test_division_by_zero():
    with pytest.raises(FormulaError, match="division by zero"):
        ev("sum(revenue)/count(where=status == 'none')")


def test_missing_role():
    with pytest.raises(FormulaError, match="missing role revenue"):
        evaluate(parse_formula("sum(revenue)"), df, {})


def test_nan_excluded():
    frame = pd.DataFrame({"revenue": [1.0, np.nan, 3.0]})
    cols = {"revenue": "revenue"}
    assert ev("mean(revenue)", frame, cols) == 2.0
    assert ev("count(revenue)", frame, cols) == 2
    assert ev("sum(revenue)", frame, cols) == 4.0


def test_other_aggregates():
    assert ev("median(revenue)") == 40.0
    assert ev("min(revenue)") == 20.0
    assert ev("max(revenue)") == 100.0
    assert ev("count()") == 4
    assert ev("count_distinct(customer_id)") == 3
    assert ev("sum(revenue, where=status == 'Delivered' and revenue > 20)") == 150.0
    assert ev("sum(revenue) / sum(cost) * 100") == pytest.approx(200 / 130 * 100)


def test_empty_mean_is_error():
    with pytest.raises(FormulaError):
        ev("mean(revenue, where=status == 'none')")


def test_sum_with_no_values_is_no_data():
    with pytest.raises(FormulaError, match="no data"):
        ev("sum(revenue, where=status == 'none')")
    frame = pd.DataFrame({"revenue": [np.nan, np.nan]})
    with pytest.raises(FormulaError, match="no data"):
        ev("sum(revenue)", frame, {"revenue": "revenue"})
    assert ev("count(where=status == 'none')") == 0  # a count of zero matching rows is real


@pytest.mark.parametrize("text", ["share(revenue < 's')", "sum(revenue) + 'x'", "sum(status)", "mean(status + 1)"])
def test_type_errors_become_formula_errors(text):
    with pytest.raises(FormulaError):
        ev(text)


def test_deeply_chained_formula_rejected_cleanly():
    with pytest.raises(FormulaError, match="too complex"):
        parse_formula(" + ".join(["sum(revenue)"] * 3000))
