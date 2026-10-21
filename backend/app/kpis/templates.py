"""Niche KPI definitions: loaded from the niche YAML templates and validated up front."""
from dataclasses import dataclass
from functools import lru_cache

from app.kpis.formula import Formula, FormulaError, parse_formula
from app.niches.registry import load_kpi_entries, validate_niches
from app.niches.roles import ROLES

UNITS = frozenset({"currency", "percent", "count", "hours", "days", "km", "kg", "score", "ratio", "none"})
DIRECTIONS = frozenset({"higher_is_better", "lower_is_better", "neutral"})


class KpiTemplateError(ValueError):
    pass


@dataclass(frozen=True)
class KpiDef:
    id: str
    label: str
    description: str
    formula: str
    parsed: Formula
    unit: str
    direction: str
    target: float | None = None
    group_by: str | None = None


def _build(niche: str, entry: dict) -> KpiDef:
    kpi_id = str(entry.get("id", "?"))
    where = f"{niche}/{kpi_id}"
    for key in ("id", "label", "description", "formula", "unit", "direction"):
        if not entry.get(key):
            raise KpiTemplateError(f"KPI {where}: missing '{key}'")
    if entry["unit"] not in UNITS:
        raise KpiTemplateError(f"KPI {where}: unknown unit '{entry['unit']}'")
    if entry["direction"] not in DIRECTIONS:
        raise KpiTemplateError(f"KPI {where}: unknown direction '{entry['direction']}'")
    try:
        parsed = parse_formula(str(entry["formula"]))
    except FormulaError as exc:
        raise KpiTemplateError(f"KPI {where}: invalid formula ({exc.message})") from None
    unknown = sorted(r for r in parsed.roles if r not in ROLES)
    if unknown:
        raise KpiTemplateError(f"KPI {where}: unknown role(s) {', '.join(unknown)}")
    group_by = entry.get("group_by")
    if group_by is not None and group_by not in ROLES:
        raise KpiTemplateError(f"KPI {where}: unknown group_by role {group_by}")
    target = entry.get("target")
    if target is not None and (isinstance(target, bool) or not isinstance(target, (int, float))):
        raise KpiTemplateError(f"KPI {where}: target must be a number")
    return KpiDef(
        id=kpi_id, label=str(entry["label"]), description=str(entry["description"]), formula=str(entry["formula"]),
        parsed=parsed, unit=entry["unit"], direction=entry["direction"],
        target=float(target) if target is not None else None, group_by=group_by,
    )


@lru_cache(maxsize=None)
def _niche_kpis(niche: str) -> tuple[KpiDef, ...]:
    kpis = [_build(niche, e) for e in load_kpi_entries(niche)]
    ids = [k.id for k in kpis]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise KpiTemplateError(f"{niche}: duplicate KPI id {dupes[0]}")
    return tuple(kpis)


def load_kpis(niches: list[str]) -> list[KpiDef]:
    """KPIs of the selected niches (primary first) plus `other`; the earliest niche wins on an id clash."""
    validate_niches(niches)
    seen: dict[str, KpiDef] = {}
    for niche in [n for n in niches if n != "other"] + ["other"]:
        for kpi in _niche_kpis(niche):
            seen.setdefault(kpi.id, kpi)
    return list(seen.values())
