from app.runs.features import evaluate_features

CAPS = {"has_datetime": False, "min_rows_for_ml": True, "has_numeric_target": True,
        "has_categorical_target": False, "has_segments": True}


def test_features_reflect_capabilities():
    out = {f["id"]: f for f in evaluate_features(CAPS)}
    assert out["data_quality"]["supported"] and out["data_quality"]["available"] and out["data_quality"]["reason"] is None
    assert out["trends"]["supported"] is False and out["trends"]["reason"] == "Needs a date column"
    assert out["kpis"]["available"] is True and out["kpis"]["reason"] is None
    assert out["distributions"]["available"] is True and out["distributions"]["reason"] is None
    assert out["prediction"]["available"] is False and out["forecast"]["reason"] == "Needs a date column"


def test_feature_ids_and_groups():
    out = evaluate_features(CAPS)
    assert [f["id"] for f in out] == [
        "data_quality", "kpis", "distributions", "correlations", "segments", "trends",
        "top_bottom", "prediction", "forecast", "whatif",
    ]
    assert {f["group"] for f in out} == {"quality", "kpis", "descriptive", "predictive"}
    assert [f["id"] for f in out if f["available"]] == [
        "data_quality", "kpis", "distributions", "correlations", "segments", "trends", "top_bottom",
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
