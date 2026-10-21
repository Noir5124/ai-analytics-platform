from app.runs.features import evaluate_features

CAPS = {"has_datetime": False, "has_time_axis": False, "has_measures": True, "min_rows_for_ml": True, "has_numeric_target": True,
        "has_categorical_target": False, "has_segments": True}


def test_features_reflect_capabilities():
    out = {f["id"]: f for f in evaluate_features(CAPS)}
    assert out["data_quality"]["supported"] and out["data_quality"]["available"] and out["data_quality"]["reason"] is None
    assert out["trends"]["supported"] is False and out["trends"]["reason"] == "Needs a date column"
    assert out["kpis"]["available"] is True and out["kpis"]["reason"] is None
    assert out["distributions"]["available"] is True and out["distributions"]["reason"] is None
    assert out["prediction"]["available"] is True and out["forecast"]["reason"] == "Needs a date column"


def test_feature_ids_and_groups():
    out = evaluate_features(CAPS)
    assert [f["id"] for f in out] == [
        "data_quality", "kpis", "distributions", "correlations", "segments", "trends",
        "top_bottom", "prediction", "forecast", "whatif",
    ]
    assert {f["group"] for f in out} == {"quality", "kpis", "descriptive", "predictive"}
    assert [f["id"] for f in out if f["available"]] == [
        "data_quality", "kpis", "distributions", "correlations", "segments", "trends", "top_bottom", "prediction", "forecast", "whatif",
    ]


def test_requirements():
    caps = {**CAPS, "min_rows_for_ml": False, "has_numeric_target": False, "has_segments": False}
    out = {f["id"]: f for f in evaluate_features(caps)}
    assert out["whatif"]["supported"] is False
    assert out["prediction"]["supported"] is False
    assert out["segments"]["supported"] is False
    assert out["forecast"]["supported"] is False
    ok = {f["id"]: f for f in evaluate_features({**CAPS, "has_numeric_target": False, "has_categorical_target": True})}
    assert ok["prediction"]["supported"] is True


def test_descriptive_features_need_what_they_analyse():
    out = {f["id"]: f for f in evaluate_features({**CAPS, "has_segments": False, "has_measures": False})}
    assert out["top_bottom"]["supported"] is False and out["top_bottom"]["reason"] == "Needs a categorical column to group by"
    for fid in ("distributions", "correlations"):
        assert out[fid]["supported"] is False and out[fid]["reason"] == "Needs a numeric column to analyse"
    assert out["kpis"]["supported"] is True and out["data_quality"]["supported"] is True


def test_trends_need_a_usable_time_axis_not_just_a_datetime_column():
    out = {f["id"]: f for f in evaluate_features({**CAPS, "has_datetime": True, "has_time_axis": False})}
    assert out["trends"]["supported"] is False and out["trends"]["reason"] == "Needs a date column"
    assert out["forecast"]["supported"] is True
    assert {f["id"]: f for f in evaluate_features({**CAPS, "has_time_axis": True})}["trends"]["supported"] is True
