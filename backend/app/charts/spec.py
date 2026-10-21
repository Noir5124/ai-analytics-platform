"""ChartSpec: the JSON-safe description of one chart. Numbers are rounded to 10 significant digits and must be finite."""
import math
from typing import Any, TypedDict

import numpy as np

CHART_TYPES = ("kpi", "line", "area", "bar", "hbar", "stacked_bar", "donut", "histogram", "box", "scatter", "heatmap")
UNITS = ("currency", "percent", "count", "hours", "days", "km", "kg", "score", "ratio", "none")


class ChartSpec(TypedDict, total=False):
    id: str
    type: str
    title: str
    subtitle: str
    x: str
    y: str
    series: list[dict]
    data: list
    unit: str
    annotations: list[dict]
    contains_points: bool


def clean(value: Any) -> Any:
    """Plain-Python copy of `value` with floats rounded to 10 significant digits. NaN/inf raise ValueError."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if not math.isfinite(value):
            raise ValueError("chart values must be finite")
        return float(f"{float(value):.10g}")
    return value


def make_spec(id: str, type: str, title: str, *, series: list[dict], data: list, subtitle: str | None = None,
              x: str | None = None, y: str | None = None, unit: str | None = None,
              annotations: list[dict] | None = None, contains_points: bool = False) -> ChartSpec:
    if type not in CHART_TYPES:
        raise ValueError(f"unknown chart type {type!r}")
    if unit is not None and unit not in UNITS:
        raise ValueError(f"unknown unit {unit!r}")
    spec: dict = {"id": id, "type": type, "title": title, "series": series, "data": data}
    for key, val in (("subtitle", subtitle), ("x", x), ("y", y), ("unit", unit)):
        if val is not None:
            spec[key] = val
    if annotations:
        spec["annotations"] = annotations
    if contains_points:
        spec["contains_points"] = True
    return clean(spec)
