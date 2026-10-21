import numpy as np
import pandas as pd

from app.charts.recommend import chart_for_matrix, chart_for_two_numeric
from app.charts.spec import clean
from app.pipeline.analytics.common import numeric_columns
from app.pipeline.stages import StageContext, StageResult, cleaning_warnings

MAX_COLUMNS = 15
MAX_PAIRS = 5
MIN_ABS_R = 0.3


def correlations_stage(df: pd.DataFrame, ctx: StageContext) -> StageResult:
    cols = numeric_columns(df, ctx.columns)[:MAX_COLUMNS]
    if len(cols) < 2:
        return StageResult(payload={"charts": [], "summary": {"pairs": []}}, warnings=cleaning_warnings(ctx))
    matrix = df[cols].corr(method="pearson", min_periods=3).to_numpy()
    charts = [chart_for_matrix("corr_matrix", "Correlation between numeric columns", cols, matrix,
                               subtitle="Pearson correlation, -1 to 1")]
    ranked = sorted(((abs(matrix[i][j]), i, j) for i in range(len(cols)) for j in range(i + 1, len(cols))
                     if np.isfinite(matrix[i][j]) and abs(matrix[i][j]) >= MIN_ABS_R), reverse=True)
    pairs = []
    for _, i, j in ranked[:MAX_PAIRS]:
        x, y = cols[i], cols[j]
        scatter = chart_for_two_numeric(df[x], df[y], f"corr_{x}_vs_{y}", f"{y} vs {x}",
                                        subtitle=f"r = {matrix[i][j]:.2f}")
        if scatter:
            charts.append(scatter)
            pairs.append({"x": x, "y": y, "r": matrix[i][j], "n": scatter["annotations"][0]["n"]})
    payload = clean({"charts": [c for c in charts if c], "summary": {"pairs": pairs}})
    return StageResult(payload=payload, warnings=cleaning_warnings(ctx))
