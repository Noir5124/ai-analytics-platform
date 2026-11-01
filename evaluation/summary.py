"""Turn the app's prediction payload into the app-CV fields of a RunRecord, and define the one gain formula."""


def gain(task: str, skewed: bool, score: float, baseline_score: float, mae: float, baseline_mae: float) -> float:
    """How much better than the simple guess: R2 / macro-F1 difference, or the MAE reduction for a skewed number
    target. A guess with no error to beat gives 0.0."""
    if task == "regression" and skewed:
        return float(1 - mae / baseline_mae) if baseline_mae and baseline_mae > 0 else 0.0
    return float(score - baseline_score)


def _row(leaderboard: list[dict], model: str) -> dict:
    return next(r for r in leaderboard if r["model"] == model)


def _interval(payload: dict) -> dict | None:
    found = payload.get("interval") or payload.get("prediction_set")
    if not found:
        return None
    out = {"holdout_coverage": found.get("holdout_coverage")}
    if "holdout_avg_width" in found:
        out["avg_width"] = found["holdout_avg_width"]
    if "avg_set_size" in found:
        out["avg_set_size"] = found["avg_set_size"]
    return out


def summarise(payload: dict, seconds: float) -> dict:
    task, primary = payload["task"], payload["primary_metric"]
    board = payload["leaderboard"]
    best, base = _row(board, payload["best_model"]), _row(board, payload["baseline_model"])
    skewed = bool(payload.get("skewed_target", False))
    stat = best["metrics"][primary]
    return {
        "task": task, "primary_metric": primary, "skewed_target": skewed,
        "imbalanced": bool(payload.get("imbalanced", False)),
        "validation_kind": payload["validation"]["kind"],
        "rows_used": int(payload["rows_used"]), "n_inputs": len(payload["feature_schema"]["inputs"]),
        "score_mean": float(stat["mean"]), "score_std": float(stat["std"]),
        "baseline_mean": float(base["metrics"][primary]["mean"]),
        "gain": gain(task, skewed, stat["mean"], base["metrics"][primary]["mean"],
                     best["metrics"].get("mae", {}).get("mean", 0.0), base["metrics"].get("mae", {}).get("mean", 0.0)),
        "mae_gain": payload.get("mae_improvement_vs_baseline") if task == "regression" else None,
        "models": {r["model"]: {"mean": float(r["metrics"][primary]["mean"]), "std": float(r["metrics"][primary]["std"]),
                                "tied": bool(r.get("tied", False))} for r in board},
        "best_model": payload["best_model"], "best_scoring_model": payload["best_scoring_model"],
        "tied_with": list(payload.get("tied_with") or []),
        "weak_model": bool(payload["weak_model"]), "suspiciously_good": bool(payload["suspiciously_good"]),
        "interval": _interval(payload),
        "excluded_features": [{"column": e["column"], "reason": e["reason"]} for e in payload.get("excluded_features", [])],
        "importance": [{"feature": i["feature"], "share": i["share"]} for i in payload.get("importance", [])],
        "seconds": round(float(seconds), 2),
    }
