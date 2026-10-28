"""Model mode: re-score the run's trained model with some inputs changed and every other input at its baseline
(median for numbers, most common value for categories). The baseline output is computed at simulate time from the
cached model, not stored in the stage payload."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.models import conformal

MAX_DRIVERS = 6


@dataclass
class ModelEntry:
    pipeline: object
    baseline_row: dict
    task: str
    error_band: float | None
    baseline_output: dict
    conformal: dict | None = None


def _step(d: dict) -> float:
    integer = all(float(d[k]).is_integer() for k in ("min", "max", "p5", "p95", "median"))
    raw = (d["max"] - d["min"]) / 100
    if integer:
        return float(max(1, round(raw)))
    return float(f"{raw:.1g}") if raw > 0 else 1.0


def _driver(spec: dict) -> dict:
    if spec["kind"] == "categorical":
        return {"name": spec["name"], "kind": "categorical", "categories": list(spec["categories"]),
                "baseline": spec["mode"]}
    return {"name": spec["name"], "kind": "numeric", "min": spec["min"], "max": spec["max"], "step": _step(spec),
            "p5": spec["p5"], "p95": spec["p95"], "baseline": spec["median"]}


def error_band(metrics: dict) -> tuple[float | None, str | None]:
    """(band, metric name) for regression: the best model's cross-validated MAE (the same typical error the Predictions
    tab reports), else RMSE, as stored with the model."""
    if metrics.get("task") != "regression":
        return None, None
    best = metrics["best"]
    for name in ("mae", "rmse"):
        if name in best:
            return float(best[name]["mean"]), name
    return None, None


def build_config(prediction: dict) -> dict:
    """Stage payload for model mode from the prediction stage's payload. Drivers are the most influential inputs."""
    inputs = {i["name"]: i for i in prediction["feature_schema"]["inputs"]}
    ranked = [i["feature"] for i in prediction.get("importance", []) if i["feature"] in inputs]
    names = (ranked + [n for n in inputs if n not in ranked])[:MAX_DRIVERS]
    drivers_from_importance = bool(ranked)
    drivers = [_driver(inputs[n]) for n in names]
    best = next(r for r in prediction["leaderboard"]
                if r["model"] == prediction["best_model"])
    band, error_metric = error_band({"task": prediction["task"], "best": best["metrics"]})
    return {"mode": "model", "target": prediction["target"], "task": prediction["task"], "drivers": drivers,
            "baseline_inputs": {d["name"]: d["baseline"] for d in drivers}, "baseline_output": None,
            "error_band": band, "weak_model": bool(prediction.get("weak_model")),
            "suspiciously_good": bool(prediction.get("suspiciously_good")),
            "leakage_warning": prediction.get("leakage_warning"),
            "drivers_from_importance": drivers_from_importance, "error_metric": error_metric,
            "model_note": prediction.get("model_note"),
            "range_coverage": (prediction.get("interval") or prediction.get("prediction_set") or {}).get("holdout_coverage")}


def _baseline_row(feature_schema: dict) -> dict:
    return {i["name"]: (float(i["median"]) if i["kind"] == "numeric" else str(i["mode"]))
            for i in feature_schema["inputs"]}


def _score_rows(pipeline, rows: list[dict], task: str, error_band: float | None, params: dict | None = None) -> list[dict]:
    """Score many input rows in one model call."""
    frame = pd.DataFrame(rows)
    if task == "regression":
        values = np.asarray(pipeline.predict(frame), dtype=float)
        ranges = conformal.regression_range(values, params["q"], params["kind"]) if params and "q" in params else None
        outs = []
        for i, value in enumerate(values):
            out = {"value": float(value)}
            if error_band is not None:
                out["error_band"] = error_band
            if ranges is not None:
                out["range"] = {"low": float(ranges[0][i]), "high": float(ranges[1][i]), "level": params["level"]}
            outs.append(out)
        return outs
    classes = [str(c) for c in pipeline.classes_]
    outs = []
    for probs in pipeline.predict_proba(frame):
        out = {"probabilities": {c: float(p) for c, p in zip(classes, probs)}, "predicted_class": classes[int(np.argmax(probs))]}
        if params and "threshold" in params:
            out["likely_set"] = [str(c) for c in conformal.likely_classes(probs, classes, params["threshold"])]
        outs.append(out)
    return outs


def _score(pipeline, row: dict, task: str, error_band: float | None, params: dict | None = None) -> dict:
    return _score_rows(pipeline, [row], task, error_band, params)[0]


def score_many(entry: "ModelEntry", rows: list[dict]) -> list[dict]:
    """Outputs for rows of inputs (each a full row: baseline overridden by the given values)."""
    return _score_rows(entry.pipeline, [{**entry.baseline_row, **r} for r in rows], entry.task, entry.error_band,
                       entry.conformal)


def load_entry(pipeline, record) -> ModelEntry:
    task = record.metrics["task"]
    row = _baseline_row(record.feature_schema)
    band, _ = error_band(record.metrics)
    params = record.metrics.get("conformal")
    return ModelEntry(pipeline, row, task, band, _score(pipeline, row, task, band, params), params)


def simulate(entry: ModelEntry, inputs: dict) -> tuple[dict, dict, object]:
    """(output, baseline_output, delta). Regression delta is a number; classification a per-class probability change."""
    output = _score(entry.pipeline, {**entry.baseline_row, **inputs}, entry.task, entry.error_band, entry.conformal)
    base = entry.baseline_output
    if entry.task == "regression":
        delta = output["value"] - base["value"]
    else:
        delta = {c: output["probabilities"][c] - base["probabilities"][c] for c in output["probabilities"]}
    return output, base, delta
