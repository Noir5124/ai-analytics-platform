from dataclasses import dataclass

MIN_ROWS = 100


@dataclass(frozen=True)
class FeatureSpec:
    id: str
    label: str
    description: str
    group: str  # quality | kpis | descriptive | predictive
    requires: tuple[str, ...] = ()
    available: bool = False


FEATURES: list[FeatureSpec] = [
    FeatureSpec("data_quality", "Data quality report", "Completeness, validity, uniqueness and issues found.", "quality", available=True),
    FeatureSpec("kpis", "KPIs", "Key metrics for your niche.", "kpis", available=True),
    FeatureSpec("distributions", "Distributions", "How values are spread in each column.", "descriptive",
                ("has_measures",), available=True),
    FeatureSpec("correlations", "Correlations", "Which numeric columns move together.", "descriptive",
                ("has_measures",), available=True),
    FeatureSpec("segments", "Segments", "Compare groups within your data.", "descriptive", ("has_segments",), available=True),
    FeatureSpec("trends", "Trends", "How metrics change over time.", "descriptive", ("has_time_axis",), available=True),
    FeatureSpec("top_bottom", "Top and bottom performers", "Best and worst categories.", "descriptive",
                ("has_segments",), available=True),
    FeatureSpec("prediction", "Prediction", "Predict an outcome column.", "predictive", ("min_rows_for_ml", "target"),
                available=True),
    FeatureSpec("forecast", "Forecast", "Project a metric forward in time.", "predictive", ("has_time_axis", "min_rows_for_ml"),
                available=True),
    FeatureSpec("whatif", "What-if simulator", "Change inputs and see predicted impact.", "predictive", ("min_rows_for_ml",),
                available=True),
]

FEATURES_BY_ID = {f.id: f for f in FEATURES}

_REASONS = {
    "has_datetime": "Needs a date column",
    "has_time_axis": "Needs a date column",
    "has_measures": "Needs a numeric column to analyse",
    "min_rows_for_ml": f"Needs at least {MIN_ROWS} rows",
    "has_segments": "Needs a categorical column to group by",
    "target": "Needs a numeric or categorical target column",
}


def _missing_requirement(spec: FeatureSpec, capabilities: dict) -> str | None:
    for req in spec.requires:
        if req == "target":
            ok = capabilities.get("has_numeric_target") or capabilities.get("has_categorical_target")
        else:
            ok = capabilities.get(req)
        if not ok:
            return _REASONS[req]
    return None


def evaluate_features(capabilities: dict) -> list[dict]:
    out = []
    for spec in FEATURES:
        reason = _missing_requirement(spec, capabilities)
        supported = reason is None
        if reason is None and not spec.available:
            reason = "Coming in a later update"
        out.append(
            {
                "id": spec.id,
                "label": spec.label,
                "description": spec.description,
                "group": spec.group,
                "available": spec.available,
                "supported": supported,
                "reason": reason,
            }
        )
    return out
