"""Smart workout planner endpoints.

POST /planner/generate   build a 4-week plan (public: visitors can try it)
POST /planner/next-load  progression advice from what the user actually lifted
GET  /planner/options    values the UI needs to build its form
"""
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.crud.gym import get_gym
from app.services import workout_planner as wp

router = APIRouter(tags=["Workout Planner"])

LIFT_KEYS = {"squat", "bench", "deadlift", "press"}


class Readiness(BaseModel):
    sleep_hours: Optional[float] = Field(None, ge=0, le=14)
    soreness: Optional[int] = Field(None, ge=1, le=5)
    stress: Optional[int] = Field(None, ge=1, le=5)


class PlanRequest(BaseModel):
    goal: Literal["strength", "hypertrophy", "fat_loss", "endurance", "general"] = "general"
    experience: Literal["beginner", "intermediate", "advanced"] = "beginner"
    days_per_week: int = Field(3, ge=2, le=6)
    session_minutes: int = Field(60, ge=20, le=120)
    location: Literal["gym", "home"] = "gym"
    gym_id: Optional[str] = None
    equipment: List[str] = Field(default_factory=list, max_length=40)
    injuries: List[Literal["knee", "shoulder", "lower_back", "wrist", "elbow"]] = Field(default_factory=list)
    one_rep_max: Dict[str, float] = Field(default_factory=dict)
    readiness: Optional[Readiness] = None

    @field_validator("one_rep_max")
    @classmethod
    def _check_1rm(cls, v: Dict[str, float]) -> Dict[str, float]:
        clean: Dict[str, float] = {}
        for key, val in v.items():
            if key not in LIFT_KEYS:
                raise ValueError(f"one_rep_max keys must be one of {sorted(LIFT_KEYS)}")
            if not 10 <= float(val) <= 500:
                raise ValueError("one_rep_max values must be between 10 and 500 kg")
            clean[key] = float(val)
        return clean


class NextLoadRequest(BaseModel):
    weight: float = Field(..., gt=0, le=1000)
    reps_per_set: List[int] = Field(..., min_length=1, max_length=12)
    target_min: int = Field(..., ge=1, le=60)
    target_max: int = Field(..., ge=1, le=60)
    rpe: Optional[float] = Field(None, ge=1, le=10)
    lower_body: bool = False

    @field_validator("reps_per_set")
    @classmethod
    def _check_reps(cls, v: List[int]) -> List[int]:
        if any(r < 0 or r > 100 for r in v):
            raise ValueError("reps must be between 0 and 100")
        return v


@router.get("/options")
def planner_options():
    return {
        "goals": list(wp.GOALS),
        "experience": list(wp.EXPERIENCE),
        "injuries": list(wp.INJURY_AREAS),
        "equipment": list(wp.ALL_EQUIPMENT),
        "lifts": sorted(LIFT_KEYS),
    }


@router.post("/generate")
def generate_plan(req: PlanRequest, db: Session = Depends(get_db)):
    extra_notes: List[str] = []
    gym_info = None
    equipment = None  # None = a fully equipped gym

    if req.location == "home":
        equipment = wp.canon_equipment(req.equipment)
    elif req.gym_id:
        gym = get_gym(db, req.gym_id)
        if not gym:
            raise HTTPException(status_code=404, detail="Gym not found")
        gym_info = {"gym_id": gym.gym_id, "name": gym.name}
        found = wp.canon_equipment(gym.equipment or [])
        if found:
            equipment = found
            extra_notes.append(f"Planned around the equipment {gym.name} lists.")
        else:
            extra_notes.append(f"{gym.name} has no recognisable equipment listed, so a standard gym was assumed.")
    elif req.equipment:
        equipment = wp.canon_equipment(req.equipment)

    readiness = req.readiness.model_dump(exclude_none=True) if req.readiness else None
    plan = wp.generate_plan(
        goal=req.goal,
        experience=req.experience,
        days_per_week=req.days_per_week,
        session_minutes=req.session_minutes,
        equipment=equipment,
        injuries=req.injuries,
        one_rep_max=req.one_rep_max,
        readiness=readiness,
    )
    plan["equipment_used"] = sorted(equipment) if equipment is not None else ["standard gym"]
    plan["gym"] = gym_info
    plan["notes"] = extra_notes + plan["notes"]
    return plan


@router.post("/next-load")
def planner_next_load(req: NextLoadRequest):
    try:
        return wp.next_load(
            weight=req.weight,
            reps_per_set=req.reps_per_set,
            target_min=req.target_min,
            target_max=req.target_max,
            rpe=req.rpe,
            lower_body=req.lower_body,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
