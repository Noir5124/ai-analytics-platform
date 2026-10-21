"""Chart choice rules (spec 8.2): data shape in, ChartSpec out. Empty input yields no chart, never zeros."""
import math

import numpy as np
import pandas as pd

from app.charts.spec import ChartSpec, make_spec

MAX_BARS = 12
TOP_N = 10
MAX_DONUT = 6
MAX_SCATTER_POINTS = 500
MIN_BINS, MAX_BINS = 10, 40
_VALUE = [{"key": "value", "label": "Value"}]


def chart_for_time_series(id: str, title: str, labels: list[str], series: list[tuple[str, str, list[float]]], *,
                          subtitle: str | None = None, unit: str | None = None,
                          annotations: list[dict] | None = None) -> ChartSpec | None:
    """series = [(key, label, values)]; one series -> area, several -> line."""
    if not labels or not series:
        return None
    data = [{"x": lab, **{key: vals[i] for key, _, vals in series}} for i, lab in enumerate(labels)]
    return make_spec(id, "area" if len(series) == 1 else "line", title, subtitle=subtitle, x="x",
                     series=[{"key": k, "label": lab} for k, lab, _ in series], data=data, unit=unit,
                     annotations=annotations)


def _bars(labels, values, weights, agg):
    order = sorted(range(len(labels)), key=lambda i: -values[i])
    rows = [(str(labels[i]), values[i], None if weights is None else weights[i]) for i in order]
    folded = [r for r in rows if r[0] == "Other"]  # a caller's own "Other" always sits last and joins any overflow
    rows = [r for r in rows if r[0] != "Other"]
    if len(rows) + len(folded) <= MAX_BARS:
        return [{"label": lab, "value": v} for lab, v, _ in rows + folded]
    top, rest = rows[:TOP_N], rows[TOP_N:] + folded
    if agg == "mean" and weights is not None and sum(w for *_, w in rest) > 0:
        other = sum(v * w for _, v, w in rest) / sum(w for *_, w in rest)  # count-weighted, so it is the true mean
    else:
        other = sum(v for _, v, _ in rest)
    return [{"label": lab, "value": v} for lab, v, _ in top] + [{"label": "Other", "value": other}]


def chart_for_category_metric(id: str, title: str, labels: list, values: list[float], *, subtitle: str | None = None,
                              unit: str | None = None, agg: str = "sum",
                              weights: list[float] | None = None) -> ChartSpec | None:
    """<= 12 categories: all, sorted desc. More: top 10 + "Other" (sum, or count-weighted mean when agg="mean")."""
    if not labels:
        return None
    return make_spec(id, "hbar", title, subtitle=subtitle, series=_VALUE, unit=unit,
                     data=_bars(labels, values, weights, agg))


def chart_for_ranking(id: str, title: str, labels: list, values: list[float], *, subtitle: str | None = None,
                      unit: str | None = None) -> ChartSpec | None:
    """hbar in the given order, no grouping (callers pass already-limited lists)."""
    if not labels:
        return None
    return make_spec(id, "hbar", title, subtitle=subtitle, series=_VALUE, unit=unit,
                     data=[{"label": str(lab), "value": v} for lab, v in zip(labels, values)])


def chart_for_part_to_whole(id: str, title: str, labels: list, values: list[float], *, subtitle: str | None = None,
                            unit: str | None = None) -> ChartSpec | None:
    """Shares of a total: <= 6 parts -> donut, else the hbar rule. Parts must be non-negative and sum > 0."""
    if not labels:
        return None
    if len(labels) <= MAX_DONUT and min(values) >= 0 and sum(values) > 0:
        data = [{"label": str(lab), "value": v} for lab, v in sorted(zip(labels, values), key=lambda p: -p[1])]
        return make_spec(id, "donut", title, subtitle=subtitle, series=_VALUE, data=data, unit=unit)
    return chart_for_category_metric(id, title, labels, values, subtitle=subtitle, unit=unit)


def _bin_count(values: np.ndarray) -> int:
    q1, q3 = np.percentile(values, [25, 75])
    width = 2 * (q3 - q1) * len(values) ** (-1 / 3)  # Freedman-Diaconis
    span = float(values.max() - values.min())
    if width <= 0 or span <= 0:
        return MIN_BINS
    return int(min(MAX_BINS, max(MIN_BINS, math.ceil(span / width))))


def chart_for_distribution(series: pd.Series, id: str, title: str, *, subtitle: str | None = None,
                           unit: str | None = None) -> list[ChartSpec]:
    """[histogram, box] for a numeric series; [] when there are fewer than 3 distinct values."""
    values = pd.to_numeric(series, errors="coerce").dropna().to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if len(np.unique(values)) < 3:
        return []
    counts, edges = np.histogram(values, bins=_bin_count(values))
    hist = make_spec(f"{id}_hist", "histogram", title, subtitle=subtitle or "Number of rows per value range",
                     x="x0", series=[{"key": "count", "label": "Rows"}], unit=unit,
                     data=[{"x0": edges[i], "x1": edges[i + 1], "count": counts[i]} for i in range(len(counts))])
    q1, med, q3 = np.percentile(values, [25, 50, 75])
    iqr = q3 - q1
    inside = values[(values >= q1 - 1.5 * iqr) & (values <= q3 + 1.5 * iqr)]
    box = make_spec(f"{id}_box", "box", title, subtitle="Quartiles; whiskers reach 1.5x the interquartile range",
                    series=[{"key": "box", "label": "Spread"}], unit=unit,
                    data=[{"min": inside.min(), "q1": q1, "median": med, "q3": q3, "max": inside.max(),
                           "outliers": len(values) - len(inside)}])
    return [hist, box]


def chart_for_two_numeric(x: pd.Series, y: pd.Series, id: str, title: str, *,
                          subtitle: str | None = None) -> ChartSpec | None:
    """Scatter of <= 500 points sampled with a fixed seed; the linear fit uses every complete pair."""
    pairs = pd.concat([pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")], axis=1,
                      keys=["x", "y"]).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pairs) < 3 or pairs["x"].nunique() < 2 or pairs["y"].nunique() < 2:
        return None
    slope, intercept = np.polyfit(pairs["x"], pairs["y"], 1)
    r = float(np.corrcoef(pairs["x"], pairs["y"])[0, 1])
    sample = pairs.sample(n=MAX_SCATTER_POINTS, random_state=0) if len(pairs) > MAX_SCATTER_POINTS else pairs
    return make_spec(id, "scatter", title, subtitle=subtitle, x=str(x.name), y=str(y.name),
                     series=[{"key": "y", "label": str(y.name)}],
                     data=[{"x": a, "y": b} for a, b in zip(sample["x"], sample["y"])],
                     annotations=[{"type": "linear_fit", "slope": slope, "intercept": intercept, "r": r,
                                   "n": len(pairs)}],
                     contains_points=True)


def chart_for_matrix(id: str, title: str, labels: list[str], matrix: np.ndarray, *,
                     subtitle: str | None = None) -> ChartSpec | None:
    """Heatmap of a square matrix (e.g. correlations); undefined (NaN) cells are left out."""
    cells = [{"x": labels[j], "y": labels[i], "value": matrix[i][j]}
             for i in range(len(labels)) for j in range(len(labels)) if np.isfinite(matrix[i][j])]
    if not cells:
        return None
    return make_spec(id, "heatmap", title, subtitle=subtitle, x="x", y="y",
                     series=[{"key": "value", "label": "Correlation"}], data=cells)


def chart_for_cat_cat(id: str, title: str, a: pd.Series, b: pd.Series, *,
                      subtitle: str | None = None) -> ChartSpec | None:
    """Row counts of category `a` split by category `b`; a keeps its 10 biggest groups, b its 5 (rest -> "Other")."""
    def top(s: pd.Series, n: int) -> pd.Series:
        s = s.astype("object").where(s.notna(), "(missing)").astype(str)
        keep = s.value_counts().index[:n]
        return s.where(s.isin(keep), "Other")

    if len(a) == 0:
        return None
    table = pd.crosstab(top(a, TOP_N), top(b, MAX_DONUT - 1))
    cols = list(table.columns)
    data = [{"label": str(idx), **{f"s{j}": int(row[c]) for j, c in enumerate(cols)}} for idx, row in table.iterrows()]
    return make_spec(id, "stacked_bar", title, subtitle=subtitle,
                     series=[{"key": f"s{j}", "label": str(c)} for j, c in enumerate(cols)], data=data, unit="count")
