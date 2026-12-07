"""Plan: draw design → draw → match days → fairness report, for one draw seed."""

from __future__ import annotations

from fastapi import APIRouter

from fixture_opt import api

from ..convert import games_out, report_out, steps_out
from ..errors import ERROR_RESPONSES
from ..models import PlanIn, PlanOut, SolveOut

router = APIRouter(prefix="/api", tags=["plan"], responses=ERROR_RESPONSES)


@router.post("/plan", response_model=PlanOut)
def plan(body: PlanIn) -> PlanOut:
    """`api.plan` (a new draw: the postponed list is ignored). A sync endpoint, so the
    solve runs in FastAPI's worker thread pool. An infeasible design or match-day
    assignment is a result (`ok` False, `message` explains), not an error."""
    season = api.season_from_dict(body.season)
    r = api.plan(season, body.design, body.seed, body.method, time_limit=body.time_limit)
    out = PlanOut(
        ok=r.ok,
        message=r.message,
        design=body.design,
        seed=body.seed,
        season=r.season.to_dict(),
    )
    if r.assignment is not None:
        a = r.assignment
        out.solve = SolveOut(method=a.method, z_proven=a.z_proven, steps=steps_out(a.steps))
    if r.ok:
        out.games = games_out(r.season, r.schedule)
        out.report = report_out(r.season, r.schedule)
    return out
