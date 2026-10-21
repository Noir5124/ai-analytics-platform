"""Validation of the per-feature options a run is created with."""
from app.core.errors import AppError
from app.models.targets import target_rejection, target_task

MIN_HORIZON, MAX_HORIZON, DEFAULT_HORIZON = 1, 12, 3
_ALLOWED = {"prediction": {"target"}, "forecast": {"metric", "horizon"}}


def _invalid(message: str, option: str) -> AppError:
    return AppError("invalid_option", message, 400, {"option": option})


def _section(options: dict, key: str) -> dict:
    value = options.get(key, {})
    if not isinstance(value, dict):
        raise _invalid(f"Options for {key} must be an object.", key)
    unknown = sorted(set(value) - _ALLOWED[key])
    if unknown:
        raise _invalid(f"Unknown option: {key}.{unknown[0]}", f"{key}.{unknown[0]}")
    return value


def _prediction(section: dict, columns: dict) -> dict:
    target = section.get("target")
    if not isinstance(target, str) or not target:
        raise _invalid("Choose a column to predict.", "prediction.target")
    if target not in columns:
        raise _invalid(f"Unknown column: {target}", "prediction.target")
    if target_task(columns[target]) is None:
        raise _invalid(f"{target} cannot be predicted. {target_rejection(columns[target])}", "prediction.target")
    return {"target": target}


def _forecast(section: dict) -> dict:
    out: dict = {}
    metric = section.get("metric")
    if metric is not None:
        if not isinstance(metric, str) or not metric.strip() or len(metric) > 255:
            raise _invalid("The forecast metric must be a KPI id or column name.", "forecast.metric")
        out["metric"] = metric
    horizon = section.get("horizon", DEFAULT_HORIZON)
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not MIN_HORIZON <= horizon <= MAX_HORIZON:
        raise _invalid(
            f"The forecast horizon must be a whole number from {MIN_HORIZON} to {MAX_HORIZON}.", "forecast.horizon"
        )
    out["horizon"] = horizon
    return out


def validate_options(options: dict, features: list[str], columns: dict) -> dict:
    """Check options against the selected features and columns; return the normalised options to store.
    Options for features that are not selected are dropped."""
    if not isinstance(options, dict):
        raise _invalid("Options must be an object.", "options")
    unknown = sorted(set(options) - set(_ALLOWED))
    if unknown:
        raise _invalid(f"Unknown option: {unknown[0]}", unknown[0])
    if "whatif" in features and not ({"prediction", "kpis"} & set(features)):
        raise _invalid("What-if needs Prediction or KPIs in the same run", "whatif")
    clean: dict = {}
    if "prediction" in features:
        clean["prediction"] = _prediction(_section(options, "prediction"), columns)
    if "forecast" in features:
        clean["forecast"] = _forecast(_section(options, "forecast"))
    return clean
