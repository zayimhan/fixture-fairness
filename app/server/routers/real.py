"""Real season: the real fixture vs the same pairings with new days vs D2/C1 draws
(EXPERIMENTS E7, for a season with a real fixture)."""

from __future__ import annotations

from fastapi import APIRouter

from fixture_opt import api

from ..convert import games_out, report_out, schedule_of
from ..errors import ERROR_RESPONSES
from ..models import DrawSummary, RealIn, RealOut, RealScheduleOut

router = APIRouter(prefix="/api", tags=["real"], responses=ERROR_RESPONSES)

SAME_PAIRINGS = (  # label, method, postponed games fixed, same slots as the real fixture
    ("real/C0-fair", "C0-fair", True, False),
    ("real/C1", "C1", True, False),
    ("real/C1-sameslots", "C1", True, True),
    ("real/C1-inweek", "C1", False, False),
)


@router.post("/real", response_model=RealOut)
def real(body: RealIn) -> RealOut:
    """The real fixture scored; the same pairings with C0-fair / C1 days (postponed games
    fixed; with the real slots per day and week; with the postponed games in their own
    week); then `draws` D2/C1 draws (seeds 0..draws-1, postponed list ignored)."""
    season = api.season_from_dict(body.season)
    real_schedule = schedule_of(season, body.real_fixture)
    schedules = [
        RealScheduleOut(
            method="real",
            ok=True,
            games=games_out(season, real_schedule),
            report=report_out(season, real_schedule),
        )
    ]
    same = api.same_slots(season, real_schedule)
    for label, method, postponed, sameslots in SAME_PAIRINGS:
        s = same if sameslots else season
        a = api.assign_days(
            s, real_schedule.fixture, method, time_limit=body.time_limit, postponed=postponed
        )
        if not a.feasible:
            schedules.append(RealScheduleOut(method=label, ok=False, message=a.reason))
            continue
        scored = season if postponed else api.without_postponed(season)
        schedules.append(
            RealScheduleOut(
                method=label,
                ok=True,
                games=games_out(scored, a.schedule),
                report=report_out(scored, a.schedule),
            )
        )
    draws = []
    for k in range(body.draws):
        p = api.plan(season, "D2", k, "C1", time_limit=body.time_limit)
        draws.append(
            DrawSummary(
                seed=k,
                ok=p.ok,
                max=p.report.max if p.ok else None,
                total=p.report.total if p.ok else None,
            )
        )
    return RealOut(schedules=schedules, draws=draws)
