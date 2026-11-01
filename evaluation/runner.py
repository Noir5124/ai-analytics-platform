"""Run the app's own prediction stage on one dataset and score the model it returns on the harness's outer split."""
import io
import os
import re
import time
import uuid

import joblib
import pandas as pd

from app.models.features import PredictionError
from app.models.prediction_stage import prediction_stage
from app.pipeline.clean import clean_dataframe, impute_counts
from app.pipeline.profile import profile_dataframe
from app.pipeline.stages import StageContext
from app.models.features import imputed_target_mask
from evaluation.outer import score_outer, split_outer, test_matrix, training_target
from evaluation.spec import DatasetSpec, RunRecord
from evaluation.summary import summarise

MAX_REASON = 160
_QUOTED_OR_NUMBER = re.compile(r"'[^']*'|\"[^\"]*\"|\d+(?:\.\d+)?")


def _safe_reason(exc: Exception) -> str:
    """Exception type plus its message with quoted text and numbers masked: a reason never holds data values."""
    return f"{type(exc).__name__}: {_QUOTED_OR_NUMBER.sub('...', str(exc))}"[:MAX_REASON]


def prepare_stage(spec: DatasetSpec, train_raw: pd.DataFrame):
    """Profile, clean and run the prediction stage on the training part only.
    Returns (payload, fitted pipeline, training columns profile, training target values, cleaned training frame)."""
    columns = profile_dataframe(train_raw, spec.niches)["columns"]
    cleaned, actions = clean_dataframe(train_raw, columns)
    ctx = StageContext(columns=columns, niches=spec.niches, run_id=uuid.uuid4(), raw_df=train_raw,
                       impute_counts=impute_counts(actions), options={"prediction": {"target": spec.target}})
    result = prediction_stage(cleaned, ctx)
    pipeline = joblib.load(io.BytesIO(result.artifacts["model"]))  # bytes the app produced a moment ago
    return result.payload, pipeline, columns, training_target(cleaned, train_raw, columns, spec.target), cleaned


def _references(spec: DatasetSpec, payload: dict, cleaned: pd.DataFrame, train_raw: pd.DataFrame,
                test_raw: pd.DataFrame, columns: dict) -> dict:
    """Reference models on the matrices the app's final model used (inputs left after its leakage guard)."""
    from evaluation.references import run_references

    names = tuple(n for n in spec.references if n != "autogluon" or os.environ.get("EVAL_AUTOGLUON") == "1")
    real = ~imputed_target_mask(cleaned, train_raw, columns, spec.target)
    X_train, y_train = test_matrix(cleaned[real], payload, columns)
    X_test, y_test = test_matrix(test_raw, payload, columns)
    return run_references(names, X_train, y_train, X_test, y_test, payload["task"],
                          bool(payload.get("skewed_target", False)), imbalanced=bool(payload.get("imbalanced", False)))


def run_one(spec: DatasetSpec, raw: pd.DataFrame, *, with_references: bool = True) -> RunRecord:
    """One dataset, one RunRecord. Never raises: a target the app refuses is "skipped" (with the app's message), any
    other failure is "error" (with a masked reason)."""
    from evaluation.datasets import sample_rows  # lazy: the dataset registry imports this package's spec only

    record: RunRecord = {"key": spec.key, "status": "ok", "reason": None}
    try:
        # a loader that already sampled leaves the original size in .attrs
        record["rows_loaded"] = int(raw.attrs.get("rows_loaded", len(raw)))
        already_sampled = bool(raw.attrs.get("sampled", False))
        raw, truncated = sample_rows(raw, spec, spec.max_rows)
        raw = raw.reset_index(drop=True)
        record["sampled"] = already_sampled or truncated
        train_raw, test_raw = split_outer(raw, spec)
        started = time.perf_counter()
        payload, pipeline, columns, train_y, cleaned = prepare_stage(spec, train_raw)
        seconds = time.perf_counter() - started
        record.update(summarise(payload, seconds))
        record["outer"] = score_outer(payload, pipeline, test_raw, columns, spec, train_y=train_y)
        record["references"] = _references(spec, payload, cleaned, train_raw, test_raw, columns) if with_references else {}
    except PredictionError as exc:
        return {"key": spec.key, "status": "skipped", "reason": exc.message}
    except Exception as exc:  # noqa: BLE001 - the run continues with the other datasets
        return {"key": spec.key, "status": "error", "reason": _safe_reason(exc)}
    return record
