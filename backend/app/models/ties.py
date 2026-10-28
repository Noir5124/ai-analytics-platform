"""Tie rule: models that perform the same on unseen data are tied, and the simplest of them is recommended."""
SIMPLICITY = ("linear", "random_forest", "gradient_boosting", "catboost", "tabicl")
MIN_TOLERANCE = 0.01  # score points (R2 / macro-F1)
MAE_TOLERANCE = 0.03  # relative MAE, for skewed number targets


def apply_tie_rule(rows: list[dict], primary: str, skewed: bool, baseline: str) -> tuple[dict, list[str]]:
    """Mark `tied` on every row of the leaderboard (sorted best first) and return (recommended row, other tied names).

    Tied = a real model within max(best std, 0.01) of the best primary score, or within 3% MAE of the lowest MAE on a
    skewed target. A model alone in its group is not marked tied. The recommended row is the simplest tied model."""
    real = [r for r in rows if r["model"] != baseline]
    best = real[0]
    if skewed:
        limit = best["metrics"]["mae"]["mean"] * (1 + MAE_TOLERANCE)
        group = [r for r in real if r["metrics"]["mae"]["mean"] <= limit]
    else:
        stat = best["metrics"][primary]
        floor = stat["mean"] - max(stat["std"], MIN_TOLERANCE)
        group = [r for r in real if r["metrics"][primary]["mean"] >= floor]
    rank = lambda r: SIMPLICITY.index(r["model"]) if r["model"] in SIMPLICITY else len(SIMPLICITY)  # noqa: E731
    recommended = min(group, key=rank)
    for r in rows:
        r["tied"] = len(group) > 1 and r in group
    return recommended, [r["model"] for r in group if r is not recommended]
