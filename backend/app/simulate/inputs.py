"""Validation of what-if inputs against the drivers the whatif stage published. Nothing outside them is accepted."""
import math

from app.core.errors import AppError

MAX_INPUTS = 50


def _bad(code: str, message: str, details: dict) -> AppError:
    return AppError(code, message, 400, details)


def validate_inputs(drivers: list[dict], inputs: dict) -> tuple[dict, list[dict]]:
    """(clean inputs, warnings). Drivers not given stay at baseline (they are simply absent from the result).

    Numeric/percent values must lie in [min, max] (400 out_of_range with the bounds); categorical values must be one
    of the listed categories (400 unknown_category); an unlisted driver is 400 unknown_driver. A numeric value outside
    [p5, p95] is accepted but flagged `near_edge`, since the model saw little data there. Percent drivers (formula mode) have no typical range: a
    change beyond `large_change` is flagged `large_change` instead."""
    if len(inputs) > MAX_INPUTS:
        raise _bad("too_many_inputs", "Too many inputs.", {"max": MAX_INPUTS})
    by_name = {d["name"]: d for d in drivers}
    clean: dict = {}
    warnings: list[dict] = []
    for name, value in inputs.items():
        d = by_name.get(name)
        if d is None:
            raise _bad("unknown_driver", f"{name} is not an input of this simulator.", {"driver": name})
        if d["kind"] == "categorical":
            if not isinstance(value, str) or value not in d["categories"]:
                raise _bad("unknown_category", f"{name} must be one of the listed options.",
                           {"driver": name, "categories": d["categories"]})
            clean[name] = value
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _bad("invalid_value", f"{name} must be a number.", {"driver": name})
        try:
            value = float(value)  # a huge int overflows here
        except OverflowError:
            raise _bad("invalid_value", f"{name} must be a number.", {"driver": name}) from None
        if not math.isfinite(value):
            raise _bad("invalid_value", f"{name} must be a number.", {"driver": name})
        if value < d["min"] or value > d["max"]:
            raise _bad("out_of_range", f"{name} must be between {d['min']:g} and {d['max']:g}.",
                       {"driver": name, "min": d["min"], "max": d["max"]})
        clean[name] = float(value)
        if "large_change" in d:  # formula mode: a big percentage change, not a data-range claim
            if abs(value) > d["large_change"]:
                warnings.append({"driver": name, "kind": "large_change"})
        elif value < d["p5"] or value > d["p95"]:
            warnings.append({"driver": name, "kind": "near_edge"})
    return clean, warnings
