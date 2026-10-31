"""The assistant's read-only tools: specs the model sees, argument checks, and the dispatcher."""
from __future__ import annotations

import logging
import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.chat import tool_impl as impl
from app.chat.llm import ToolSpec
from app.chat.privacy import cap, strip_private
from app.core.errors import AppError

logger = logging.getLogger(__name__)

_NO_ARGS = {"type": "object", "properties": {}}


def _object(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required}


_TYPES = {"string": str, "object": dict, "array": list, "number": (int, float)}

# name -> (description, parameters, handler)
_TOOLS: dict[str, tuple[str, dict, Callable[[impl.ToolContext, dict], dict]]] = {
    "get_run_overview": (
        "Dataset name, niches, row and column counts, features run, which result modules exist, and warnings.",
        _NO_ARGS, impl.get_run_overview),
    "get_kpis": (
        "KPI values and whether each is improving or worsening vs the previous period: value, unit, status, change and the last few points. Use this for questions about which KPI is getting better or worse.",
        _NO_ARGS, impl.get_kpis),
    "get_quality_report": (
        "Data quality scores before and after cleaning, the top issues and what cleaning changed.",
        _NO_ARGS, impl.get_quality_report),
    "get_segment_breakdown": (
        "A metric broken down by one dimension (for example region): up to 20 groups with their values.",
        _object({"dimension": {"type": "string", "description": "Dimension name, e.g. a column such as region"},
                 "metric": {"type": "string", "description": "Optional metric name or KPI id"}}, ["dimension"]),
        impl.get_segment_breakdown),
    "get_trend": (
        "A metric over time: up to 36 (period, value) points, from a KPI or a trend chart.",
        _object({"metric": {"type": "string", "description": "KPI id or label, or a trend metric name"}}, ["metric"]),
        impl.get_trend),
    "get_model_summary": (
        "What drives / influences the predicted target (input importance) and how accurate the prediction is: target, accuracy against a simple guess, reliability flags, top drivers and range.",
        _NO_ARGS, impl.get_model_summary),
    "get_forecast": (
        "The forecast: chosen model, future periods with 80% and 95% bands, and the holdout error.",
        _NO_ARGS, impl.get_forecast),
    "run_whatif": (
        "Estimate the outcome if inputs change. Values must stay within the observed range of each driver.",
        _object({"inputs": {
            "type": "array", "description": "Inputs to change, one entry per driver. Give numbers as text, e.g. \"12.5\".",
            "items": _object({"driver": {"type": "string", "description": "Driver name"},
                              "value": {"type": "string", "description": "New value: a number or a category"}},
                             ["driver", "value"])}}, ["inputs"]),
        impl.run_whatif),
    "suggest_changes": (
        "Suggest input changes that would reach a goal: {target_class} for a category target, or {change_pct}.",
        _object({"goal": {
            "type": "object", "description": "Give target_class or change_pct, not both.",
            "properties": {"target_class": {"type": "string", "description": "The category to reach"},
                           "change_pct": {"type": "number", "description": "Wanted change in percent, e.g. 10 or -5"}}}},
                ["goal"]),
        impl.suggest_changes),
}

TOOL_SPECS: list[ToolSpec] = [ToolSpec(name, desc, params) for name, (desc, params, _fn) in _TOOLS.items()]


def _invalid(message: str) -> dict:
    return {"error": "invalid_arguments", "message": message}


def _check_args(schema: dict, args: object) -> str | None:
    """A message when `args` do not fit the tool's schema, else None."""
    if not isinstance(args, dict):
        return "Arguments must be a JSON object."
    for key in schema.get("required", []):
        if key not in args:
            return f"Missing argument: {key}."
    for key, value in args.items():
        spec = schema["properties"].get(key)
        if spec is not None and (
            not isinstance(value, _TYPES[spec["type"]]) or isinstance(value, bool)
        ):
            return f"Argument {key} must be a {spec['type']}."
    return None


def _finish(result: dict) -> dict:
    return cap(strip_private(result))


def run_tool(db: Session, owner_id: uuid.UUID, run_id: str, name: str, args: dict) -> dict:
    """Run one tool for the caller's own run. Never raises for bad input: errors come back as
    {"error": code, "message": ...} so the model can recover."""
    entry = _TOOLS.get(name) if isinstance(name, str) else None
    if entry is None:
        return _finish({"error": "unknown_tool", "message": f"There is no tool called {name}. Available tools: {', '.join(_TOOLS)}.",
                        "available_tools": list(_TOOLS)})
    _desc, schema, handler = entry
    problem = _check_args(schema, {} if args is None else args)
    if problem:
        return _finish(_invalid(problem))
    try:
        return _finish(handler(impl.ToolContext(db, owner_id, run_id), args or {}))
    except AppError as exc:
        return _finish(impl.error_result(exc))
    except Exception as exc:  # a tool failure must reach the model as a result, never as a 500
        logger.warning("assistant tool %s failed: %s", name, type(exc).__name__)
        return _finish({"error": "tool_failed", "message": "This lookup could not be completed."})
