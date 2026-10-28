from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.auth.models import User
from app.core.db import get_db
from app.simulate import scenarios, service
from app.simulate.schemas import CounterfactualIn, CounterfactualOut, ScenarioIn, ScenarioOut, SimulateIn, SimulateOut

router = APIRouter(prefix="/api/runs/{run_id}/whatif", tags=["whatif"])


@router.post("/simulate", response_model=SimulateOut)
def simulate(run_id: str, body: SimulateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return service.simulate(db, user.id, run_id, body.inputs)


@router.post("/counterfactual", response_model=CounterfactualOut)
def counterfactual(run_id: str, body: CounterfactualIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    return service.counterfactual(db, user.id, run_id, body.inputs, body.goal)


@router.get("/scenarios", response_model=list[ScenarioOut])
def list_scenarios(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return scenarios.list_scenarios(db, user.id, run_id)


@router.post("/scenarios", response_model=ScenarioOut, status_code=201)
def create_scenario(run_id: str, body: ScenarioIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return scenarios.create_scenario(db, user.id, run_id, body.name, body.inputs)


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete_scenario(run_id: str, scenario_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    scenarios.delete_scenario(db, user.id, run_id, scenario_id)
