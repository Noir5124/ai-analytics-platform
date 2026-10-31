"""Keeps raw rows away from the LLM: strips row-level data from tool output and caps its size."""
from __future__ import annotations

import copy
import json
from typing import Any

PRIVATE_KEYS = frozenset({"holdout_points", "points", "learning_curve"})
CAP_LIMIT = 12_000
_SHRINK = 0.75  # each pass keeps this share of the longest list
_LONG_TEXT = 200


def strip_private(obj: Any) -> Any:
    """Copy of `obj` without row-level data, at any depth: the `data` of charts flagged `contains_points`, and the
    keys holdout_points, points and learning_curve."""
    if isinstance(obj, dict):
        drop_data = obj.get("contains_points") is True
        return {k: strip_private(v) for k, v in obj.items()
                if k not in PRIVATE_KEYS and not (drop_data and k == "data")}
    if isinstance(obj, (list, tuple)):
        return [strip_private(v) for v in obj]
    return obj


def _size(obj: Any) -> int:
    return len(json.dumps(obj, ensure_ascii=False))


def _longest_list(obj: Any, best: list | None = None) -> list | None:
    if isinstance(obj, list):
        if len(obj) > 1 and (best is None or len(obj) > len(best)):
            best = obj
        children = obj
    elif isinstance(obj, dict):
        children = obj.values()
    else:
        return best
    for child in children:
        best = _longest_list(child, best)
    return best


def _shorten_text(obj: Any) -> Any:
    if isinstance(obj, str):
        return obj[:_LONG_TEXT]
    if isinstance(obj, list):
        return [_shorten_text(v) for v in obj]
    if isinstance(obj, dict):
        return {k: _shorten_text(v) for k, v in obj.items()}
    return obj


def cap(obj: Any, limit: int = CAP_LIMIT) -> Any:
    """`obj` unchanged when its JSON fits `limit` characters; otherwise a copy with the longest lists cut until it
    does, marked `"truncated": true`."""
    if _size(obj) <= limit:
        return obj
    out = copy.deepcopy(obj)
    if not isinstance(out, dict):
        out = {"value": out}
    out["truncated"] = True
    while _size(out) > limit:
        longest = _longest_list(out)
        if longest is None:
            break
        del longest[max(1, int(len(longest) * _SHRINK)):]
    if _size(out) > limit:
        out = _shorten_text(out)
    if _size(out) > limit:
        return {"truncated": True, "error": "result_too_large", "message": "This result is too large to show."}
    return out
