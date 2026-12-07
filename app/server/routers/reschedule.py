"""Calendar changes: reschedule a published schedule after a European date change, and
the "UEFA reveal" (plan on assumed European days, reveal the real ones, reschedule)."""

from __future__ import annotations

from fastapi import APIRouter

from fixture_opt import api

from ..convert import games_out, moves_out, report_out, schedule_of, steps_out
from ..errors import ERROR_RESPONSES
from ..models import (
    BudgetPoint,
    EuropeMoveOut,
    RescheduleIn,
    RescheduleOut,
    RevealIn,
    RevealOut,
)

router = APIRouter(prefix="/api", tags=["reschedule"], responses=ERROR_RESPONSES)


def reschedule_out(
    season_published: api.Season,
    season_new: api.Season,
    published: api.Schedule,
    r: api.RescheduleResult,
) -> RescheduleOut:
    out = RescheduleOut(
        feasible=r.feasible,
        reason=r.reason,
        played_weeks=r.last_played_week,
        max_changes=r.max_changes,
        changes=r.changes,
        forced=list(r.forced),
        moves=moves_out(r.moves),
        season_new=season_new.to_dict(),
        published=report_out(season_published, published),
        nothing=report_out(season_new, published),
        steps=steps_out(r.steps),
    )
    if r.feasible:
        out.games = games_out(season_new, r.schedule)
        out.report = report_out(season_new, r.schedule)
    return out


@router.post("/reschedule", response_model=RescheduleOut)
def reschedule(body: RescheduleIn) -> RescheduleOut:
    """Re-optimise the match days after `played_weeks` for the new calendar (MODEL §8):
    min max_i P_i, then changed games, then Σ_i P_i; `max_changes` = hard budget."""
    season = api.season_from_dict(body.season)
    published = schedule_of(season, body.games)
    new = api.season_from_dict(body.season_new) if body.season_new is not None else season
    if body.move_europe is not None:
        m = body.move_europe
        new = api.move_europe_game(new, m.team, m.old_date, m.new_date)
    r = api.reschedule(
        new, published, body.played_weeks, body.max_changes, season, time_limit=body.time_limit
    )
    return reschedule_out(season, new, published, r)


@router.post("/reveal", response_model=RevealOut)
def reveal(body: RevealIn) -> RevealOut:
    """Plan with every European game from `from_date` on `day`, reveal the real days of
    `season` after the weeks played before `from_date`, reschedule (E5-B, E7)."""
    season = api.season_from_dict(body.season)
    fixture = None if body.real_fixture is None else schedule_of(season, body.real_fixture).fixture
    r = api.reveal(
        season,
        body.from_date,
        body.day,
        fixture,
        body.seed,
        body.max_changes,
        body.budget_curve,
        body.time_limit,
    )
    out = RevealOut(
        ok=r.ok,
        message=r.message or ("" if r.ok else (r.result.reason if r.result else "")),
        played_weeks=r.last_played_week,
        moved_europe=[EuropeMoveOut(team=t, planned=o, real=n) for t, o, n in r.moved],
        season_planned=r.season_planned.to_dict(),
        season_real=r.season_real.to_dict(),
    )
    if r.published is not None:
        out.published_games = games_out(r.season_planned, r.published)
        out.planned = report_out(r.season_planned, r.published)
        out.nothing = report_out(r.season_real, r.published)
        out.result = reschedule_out(r.season_planned, r.season_real, r.published, r.result)
        out.budget = [
            BudgetPoint(k=k, feasible=b.feasible, max=b.z_star, total=b.total)
            for k, b in enumerate(r.budget)
        ]
    return out
