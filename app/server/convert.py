"""Library results (`fixture_opt.api`) → response models. Weeks become 1-based here."""

from __future__ import annotations

from collections.abc import Sequence

from fixture_opt import api

from .models import (
    GameOut,
    GameRow,
    IssueOut,
    MoveOut,
    PenaltyItemOut,
    ReportOut,
    StepOut,
    TeamOut,
    ViolationOut,
)


def issues_out(issues: Sequence[api.Issue]) -> list[IssueOut]:
    return [
        IssueOut(path=i.path, severity=i.severity, message=i.message, hint=i.hint) for i in issues
    ]


def schedule_of(season: api.Season, rows: Sequence[GameRow]) -> api.Schedule:
    """A dated schedule from rows (week 1-based); InputError lists every bad row."""
    return api.real_schedule(season, [r.model_dump(mode="json") for r in rows])


def games_out(season: api.Season, schedule: api.Schedule) -> list[GameOut]:
    """Games in week and date order with their match day (None = played off-week)."""
    out = []
    for g, d in sorted(schedule.dated_games(), key=lambda x: (x[0].week, x[1], x[0].home)):
        day = next((m for m in season.day_names if season.date(g.week, m) == d), None)
        out.append(
            GameOut(
                week=g.week + 1,
                home=g.home,
                away=g.away,
                date=d,
                day=day,
                postponed=season.postponed_date(g) is not None,
            )
        )
    return out


def report_out(season: api.Season, schedule: api.Schedule) -> ReportOut:
    """Fairness report of `schedule` under `season`'s calendar, with the terms of P_i."""
    r = api.evaluate(season, schedule)
    items = api.penalty_details(season, schedule)
    return ReportOut(
        max=r.max,
        total=r.total,
        teams_with_penalty=len(r.teams_with_penalty),
        total_breaks=r.total_breaks,
        feasible=r.feasible,
        teams=[
            TeamOut(team=t, eu=p.eu, league=p.league, total=p.total, breaks=r.breaks_of(t))
            for t, p in r.penalties
        ],
        items=[
            PenaltyItemOut(
                team=i.team,
                week=i.game.week + 1,
                home=i.game.home,
                away=i.game.away,
                date=i.date,
                kind=i.kind,
                other=i.other,
                rest=i.rest,
                required=i.required,
                points=i.points,
            )
            for i in items
        ],
        violations=[
            ViolationOut(
                kind=v.kind,
                message=v.message,
                teams=list(v.teams),
                week=None if v.week is None else v.week + 1,
                date=v.date,
                hard=v.kind not in api.INFO_KINDS,
            )
            for v in r.violations
        ],
    )


def steps_out(steps) -> list[StepOut]:
    return [
        StepOut(
            name=s.name, status=s.status, objective=s.objective, seconds=s.seconds, nodes=s.nodes
        )
        for s in steps
    ]


def moves_out(moves: Sequence[api.Move]) -> list[MoveOut]:
    return [
        MoveOut(
            week=m.game.week + 1, home=m.game.home, away=m.game.away, old_date=m.old, new_date=m.new
        )
        for m in sorted(moves, key=lambda m: (m.game.week, m.old, m.game.home))
    ]
