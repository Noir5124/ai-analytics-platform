from pathlib import Path

import yaml

from app.core.errors import AppError
from app.pipeline.parsing import normalize_name

TEMPLATES_DIR = Path(__file__).parent / "templates"

NICHE_IDS: tuple[str, ...] = (
    "sales_retail", "delivery_logistics", "hr_employee",
    "finance", "marketing", "healthcare_ops", "supply_chain", "other",
)

NICHE_LABELS: dict[str, str] = {
    "sales_retail": "Sales / Retail",
    "delivery_logistics": "Delivery Logistics",
    "hr_employee": "HR / Employee",
    "finance": "Finance",
    "marketing": "Marketing",
    "healthcare_ops": "Healthcare Ops",
    "supply_chain": "Supply Chain / Inventory",
    "other": "Other",
}


MAX_NICHES = 3


def _data(niche: str) -> dict:
    return yaml.safe_load((TEMPLATES_DIR / f"{niche}.yaml").read_text(encoding="utf-8")) or {}


def _read(niche: str) -> dict[str, list[str]]:
    data = _data(niche)
    return {role: [str(s).lower() for s in names] for role, names in data.get("synonyms", {}).items()}


def validate_niches(niches: list[str]) -> None:
    if not niches or len(niches) > MAX_NICHES:
        raise AppError("invalid_niches", f"Choose 1 to {MAX_NICHES} niches.", 400)
    if "other" in niches and len(niches) > 1:
        raise AppError("invalid_niches", "Other is used on its own and cannot be combined.", 400)
    if len(set(niches)) != len(niches):
        raise AppError("invalid_niches", "Niches must not repeat.", 400)
    unknown = [n for n in niches if n not in NICHE_IDS]
    if unknown:
        raise AppError("invalid_niches", f"Unknown niche: {unknown[0]}", 400)


def load_synonyms(niches: list[str]) -> dict[str, list[str]]:
    """Role -> lowercase name patterns, unioned over the selected niches plus the common `other` one.

    When one (normalised) synonym is claimed by different roles in different niches, the earliest niche wins and
    `other` is last. Within a single niche a synonym may serve several roles (e.g. `supplier_id` for a
    categorical `supplier` or an id-typed `supplier_id`); the detected column type picks between them.
    """
    validate_niches(niches)
    order = [n for n in niches if n != "other"] + ["other"]
    owner: dict[str, tuple[str, str]] = {}
    merged: dict[str, list[str]] = {}
    for niche in order:
        for role, names in _read(niche).items():
            for name in names:
                key = normalize_name(name)
                claimed_niche, claimed_role = owner.setdefault(key, (niche, role))
                if (claimed_niche == niche or claimed_role == role) and name not in merged.setdefault(role, []):
                    merged[role].append(name)
    return merged


def load_exact_only(niches: list[str]) -> frozenset[str]:
    """Generic words (e.g. `amount`) that may only match a column whose whole name equals the word."""
    validate_niches(niches)
    order = [n for n in niches if n != "other"] + ["other"]
    return frozenset(normalize_name(w) for niche in order for w in _data(niche).get("exact_only", []))


def load_kpi_entries(niche: str) -> list[dict]:
    """Raw KPI definitions declared in a niche template (validated by `app.kpis.templates`)."""
    return list(_data(niche).get("kpis") or [])
