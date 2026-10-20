from pathlib import Path

import yaml

from app.core.errors import AppError

TEMPLATES_DIR = Path(__file__).parent / "templates"

NICHE_IDS: tuple[str, ...] = (
    "sales_retail", "delivery_logistics", "hr_employee",
    "finance", "marketing", "healthcare_ops", "other",
)

NICHE_LABELS: dict[str, str] = {
    "sales_retail": "Sales / Retail",
    "delivery_logistics": "Delivery Logistics",
    "hr_employee": "HR / Employee",
    "finance": "Finance",
    "marketing": "Marketing",
    "healthcare_ops": "Healthcare Ops",
    "other": "Other",
}


def _read(niche: str) -> dict[str, list[str]]:
    data = yaml.safe_load((TEMPLATES_DIR / f"{niche}.yaml").read_text(encoding="utf-8")) or {}
    return {role: [str(s).lower() for s in names] for role, names in data.get("synonyms", {}).items()}


def load_synonyms(niche: str) -> dict[str, list[str]]:
    """Role -> lowercase name patterns: the niche template merged with the common `other` one."""
    if niche not in NICHE_IDS:
        raise AppError("unknown_niche", f"Unknown niche: {niche}", 400)
    merged = _read("other")
    if niche != "other":
        for role, names in _read(niche).items():
            merged[role] = list(dict.fromkeys(names + merged.get(role, [])))
    return merged
