"""Saved what-if scenarios: named inputs plus the outputs the server computed for them (never client-supplied)."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.records import WhatIfScenario
from app.simulate import service

MAX_SCENARIOS = 20


def list_scenarios(db: Session, owner_id: uuid.UUID, run_id: str) -> list[WhatIfScenario]:
    run, _ = service.resolve(db, owner_id, run_id)
    return list(db.scalars(select(WhatIfScenario).where(WhatIfScenario.run_id == run.id)
                           .order_by(WhatIfScenario.created_at)))


def create_scenario(db: Session, owner_id: uuid.UUID, run_id: str, name: str, inputs: dict) -> WhatIfScenario:
    run, config = service.resolve(db, owner_id, run_id)
    count = db.scalar(select(func.count()).select_from(WhatIfScenario).where(WhatIfScenario.run_id == run.id))
    if count >= MAX_SCENARIOS:
        raise AppError("too_many_scenarios", f"At most {MAX_SCENARIOS} scenarios can be saved per run.", 400)
    result, clean = service.run_simulation(db, run, config, inputs)  # validates the inputs too
    scenario = WhatIfScenario(run_id=run.id, name=name.strip() or "Scenario", inputs=clean,
                              outputs={k: result[k] for k in ("output", "baseline_output", "delta")})
    db.add(scenario)
    db.commit()
    return scenario


def delete_scenario(db: Session, owner_id: uuid.UUID, run_id: str, scenario_id: str) -> None:
    run, _ = service.resolve(db, owner_id, run_id)
    try:
        sid = uuid.UUID(scenario_id)
    except ValueError:
        raise AppError("not_found", "Scenario not found.", 404) from None
    scenario = db.scalar(select(WhatIfScenario).where(WhatIfScenario.id == sid, WhatIfScenario.run_id == run.id))
    if scenario is None:
        raise AppError("not_found", "Scenario not found.", 404)
    db.delete(scenario)
    db.commit()
