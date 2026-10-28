"""Which columns can be predicted, and how to rank them for the user."""
from typing import Literal

Task = Literal["regression", "classification"]

# Roles that carry business meaning as an outcome, in suggestion order.
KPI_TARGET_ROLES: tuple[str, ...] = (
    "revenue", "profit", "delivery_time", "late_flag", "churn_flag", "attrition_flag", "stockout_flag",
    "return_flag", "readmitted_flag", "satisfaction", "rating", "length_of_stay", "conversions", "quantity", "cost",
)
MIN_CLASSES, MAX_CLASSES = 2, 20


def target_task(info: dict) -> Task | None:
    """The task a column would be trained for, or None when it cannot be a target."""
    if info.get("usage") == "excluded":
        return None
    unique = info.get("unique_count", 0)
    if info["type"] == "numeric":
        return "regression" if unique >= 2 else None
    if info["type"] in ("boolean", "categorical"):
        return "classification" if MIN_CLASSES <= unique <= MAX_CLASSES else None
    return None  # id, text, datetime


def target_rejection(info: dict) -> str:
    """Why a column is not a valid target (user-facing)."""
    if info["type"] in ("id", "text") or info.get("usage") == "excluded":
        return "This column is an identifier or free text and cannot be predicted."
    if info["type"] == "datetime":
        return "Dates cannot be predicted; use Forecast to project a metric over time."
    if info.get("unique_count", 0) < MIN_CLASSES:
        return "This column has fewer than 2 distinct values."
    return f"This column has more than {MAX_CLASSES} distinct values, too many classes to predict."


def _reason(info: dict, task: Task, role: str | None) -> str:
    if role in KPI_TARGET_ROLES:
        what = "a key outcome for your niche"
    elif task == "regression":
        what = "a numeric measure"
    else:
        what = f"a category with {info['unique_count']} classes"
    return f"{what.capitalize()}; predicted as {'a number' if task == 'regression' else 'a class'}."


def suggest_targets(columns: dict[str, dict]) -> list[dict]:
    """Ranked targets: KPI-relevant roles, then other numeric measures, then booleans/categoricals."""
    found = []
    for name, info in columns.items():
        task = target_task(info)
        if task is None:
            continue
        role = info.get("role")
        if role in KPI_TARGET_ROLES:
            rank = (0, KPI_TARGET_ROLES.index(role))
        elif task == "regression":
            rank = (1, 0)
        else:
            rank = (2, 0)
        found.append((rank, {"column": name, "task": task, "role": role, "reason": _reason(info, task, role)}))
    found.sort(key=lambda item: item[0])  # stable: column order breaks ties
    return [item for _rank, item in found]
