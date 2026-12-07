"""Reschedule after a European date change (docs/MODEL.md §8).

The fixture and its match days y⁰ (day d⁰(m) of every game m) are published; later the
European calendar changes. Pairings never change. Games of the played weeks w(m) ≤ w₀
keep their published day (y fixed through `day_data(fixed=...)`, so their costs stay in
P_i as constants and later weeks can balance them). For the other games the C1 model of
`days/ilp.py` is solved with the new data in three lexicographic steps, each with an
absolute gap < 1 (all objectives are integer, DECISIONS #27). Stability comes before the
total (DECISIONS #30): a published game is moved to protect the worst-off team, not for
a small gain in the total.

    step 1  min Z                                  s.t. P_i(y) ≤ Z ∀i           → Z*
    step 2  min Σ_{w(m) > w₀} (1 − y_{m,d⁰(m)})    s.t. P_i(y) ≤ Z* ∀i          → changes*
    step 3  min Σ_i P_i(y)                         s.t. P_i ≤ Z*, changes ≤ changes*

A game whose published day is no longer allowed (a European game of one of its teams now
falls on that date, or the day has capacity 0) has no variable y_{m,d⁰(m)}: it is a
forced change and counts as the constant 1.

Budget variant (fairness–stability curve): Σ changes ≤ k as a hard constraint, then
min Z, then min Σ_i P_i (no change step). An infeasible budget is
explained: the forced changes if they alone exceed k, otherwise the smallest feasible
number of changes (one more solve: min changes subject to the hard rules only).

Input errors (raised as InputError): a published schedule that does not belong to the
season (unknown team, week out of range, a team twice in one week, a pair met twice, a
date that is not a match day of its week nor the date of a postponed game) and, when
the published season is given, any European change on or before the last match day of
week w₀.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

import pulp

from ..domain import Game, Schedule, Season
from ..inputs.issues import InputError, Issue
from ..params import DEFAULT_PARAMS, Params
from .data import DayData, StepInfo, day_data, day_index
from .ilp import (
    DEFAULT_LINEARISATION,
    DayModel,
    bound_max,
    build_model,
    minimise,
    minimise_max,
    no_solution,
    penalty_values,
)


@dataclass(frozen=True)
class Move:
    """A game whose date changed: published `old` date → `new` date."""

    game: Game
    old: dt.date
    new: dt.date

    def to_dict(self) -> dict[str, Any]:
        g = self.game
        return {
            "week": g.week,
            "home": g.home,
            "away": g.away,
            "old_date": self.old.isoformat(),
            "new_date": self.new.isoformat(),
        }


@dataclass(frozen=True)
class RescheduleResult:
    """Result of `reschedule`. If `feasible` is False, `schedule` is None and `reason`
    explains why (e.g. the change budget is too small)."""

    published: Schedule
    last_played_week: int  # w₀ (1-based count of played weeks; 0 = nothing played)
    max_changes: int | None  # k, None = unlimited
    linearisation: str
    schedule: Schedule | None
    moves: tuple[Move, ...] = ()
    z_star: int | None = None
    total: int | None = None
    steps: tuple[StepInfo, ...] = ()
    z_proven: bool = False
    feasible: bool = True
    reason: str = ""
    forced: tuple[str, ...] = field(default=())  # games whose published day is now forbidden

    @property
    def changes(self) -> int | None:
        return None if self.schedule is None else len(self.moves)

    def to_dict(self) -> dict[str, Any]:
        return {
            "last_played_week": self.last_played_week,
            "max_changes": self.max_changes,
            "linearisation": self.linearisation,
            "feasible": self.feasible,
            "reason": self.reason,
            "z_star": self.z_star,
            "z_proven": self.z_proven,
            "total": self.total,
            "changes": self.changes,
            "forced": list(self.forced),
            "moves": [m.to_dict() for m in self.moves],
            "steps": [s.to_dict() for s in self.steps],
            "schedule": None if self.schedule is None else self.schedule.to_dict(),
        }


# ---- input checks -----------------------------------------------------------------------


def check_published(season: Season, published: Schedule, last_played_week: int) -> list[Issue]:
    """Errors if `published` is not a schedule of `season` or w₀ is out of range."""
    issues: list[Issue] = []
    teams = set(season.team_names)
    if not 0 <= last_played_week <= season.n_weeks:
        issues.append(_err("last_played_week", f"{last_played_week} is not in 0..{season.n_weeks}"))
    seen_week: set[tuple[str, int]] = set()
    seen_pair: dict[frozenset[str], int] = {}
    for j, (g, t) in enumerate(published.dated_games()):
        path = f"schedule.games[{j}]"
        unknown = [x for x in (g.home, g.away) if x not in teams]
        if unknown:
            issues.append(_err(path, f"team {unknown[0]!r} is not in season {season.name}"))
            continue
        if not 0 <= g.week < season.n_weeks:
            issues.append(_err(path, f"week {g.week + 1} is not in 1..{season.n_weeks}"))
            continue
        for x in (g.home, g.away):
            if (x, g.week) in seen_week:
                issues.append(_err(path, f"{x} plays twice in week {g.week + 1}"))
            seen_week.add((x, g.week))
        pair = frozenset((g.home, g.away))
        if pair in seen_pair:
            issues.append(
                _err(path, f"{g.home} and {g.away} meet twice", f"see games[{seen_pair[pair]}]")
            )
        seen_pair.setdefault(pair, j)
        if day_index(season, g, t) is None:
            issues.append(
                _err(
                    f"{path}.date",
                    f"{g.home}–{g.away} on {t} is not a match day of week {g.week + 1}",
                    "the week dates or match days of the season changed (a game played "
                    "outside its week must be listed in `postponed`)",
                )
            )
    return issues


def check_europe_changes(
    season_published: Season, season_new: Season, last_played_week: int
) -> list[Issue]:
    """Errors for European games added, removed or moved on or before the last match day
    of the played weeks: the played games cannot be re-optimised."""
    if last_played_week == 0:
        return []
    cutoff = season_new.date(last_played_week - 1, season_new.day_names[-1])
    old = {(e.team, e.date, e.venue) for e in season_published.europe}
    new = {(e.team, e.date, e.venue) for e in season_new.europe}
    issues = []
    for label, diff in (("removed or moved", old - new), ("added or moved", new - old)):
        for team, date, venue in sorted(diff, key=lambda x: (x[1], x[0])):
            if date <= cutoff:
                issues.append(
                    _err(
                        "europe",
                        f"European game of {team} on {date} ({venue}) was {label}, but week "
                        f"{last_played_week} (until {cutoff}) is already played",
                        "only European changes after the played weeks can be rescheduled",
                    )
                )
    return issues


def _err(path: str, message: str, hint: str = "") -> Issue:
    return Issue(path, "error", message, hint)


# ---- model ------------------------------------------------------------------------------


def reschedule(
    season_new: Season,
    published: Schedule,
    last_played_week: int,
    max_changes: int | None = None,
    season_published: Season | None = None,
    linearisation: str = DEFAULT_LINEARISATION,
    time_limit: float | None = 60,
    params: Params = DEFAULT_PARAMS,
) -> RescheduleResult:
    """Re-optimise the match days of weeks > w₀ = `last_played_week` (MODEL §8)."""
    issues = check_published(season_new, published, last_played_week)
    if season_published is not None and not issues:
        issues += check_europe_changes(season_published, season_new, last_played_week)
    if max_changes is not None and max_changes < 0:
        issues.append(_err("max_changes", f"{max_changes} is negative"))
    if issues:
        raise InputError(issues)

    fixture = published.fixture
    d0 = [_day_index(season_new, g, t) for g, t in published.dated_games()]
    played = {m: d0[m] for m, g in enumerate(fixture.games) if g.week < last_played_week}
    data = day_data(season_new, fixture, params, fixed=played)

    def result(**kw) -> RescheduleResult:
        return RescheduleResult(published, last_played_week, max_changes, linearisation, **kw)

    if data.blocked:
        reason = " ".join(r for _, r in data.blocked)
        return result(schedule=None, feasible=False, reason=reason)
    forced = tuple(
        _forced_reason(data, m, d0[m])
        for m in range(len(fixture.games))
        if m not in played and d0[m] not in data.allowed[m]
    )
    if max_changes is not None and len(forced) > max_changes:
        reason = (
            f"a change budget of {max_changes} is too small: {len(forced)} games must move "
            "because their published day is no longer allowed: " + "; ".join(forced)
        )
        return result(schedule=None, feasible=False, reason=reason, forced=forced)

    model = build_model(data, linearisation)
    changes = _changes(model, d0, played)
    if max_changes is not None:
        model.problem += changes <= max_changes, "budget"

    steps: list[StepInfo] = []
    step, info = minimise_max(model, time_limit)
    steps.append(step)
    if not info.feasible:
        reason = no_solution(info)
        if max_changes is not None and info.status == "infeasible":
            reason = _budget_reason(data, d0, played, linearisation, time_limit, max_changes)
        return result(
            schedule=None, feasible=False, reason=reason, steps=tuple(steps), forced=forced
        )
    z_star, z_proven = bound_max(model), info.proven_optimal

    if max_changes is None:  # stability before the total (DECISIONS #30)
        step, info = minimise(model, "changes", changes, time_limit)
        steps.append(step)
        if not info.feasible:
            return result(
                schedule=None,
                feasible=False,
                reason=no_solution(info),
                steps=tuple(steps),
                forced=forced,
            )
        model.problem += changes <= round(pulp.value(changes)), "fix_changes"

    step, info = minimise(model, "total", pulp.lpSum(model.penalty.values()), time_limit)
    steps.append(step)
    if not info.feasible:
        return result(
            schedule=None,
            feasible=False,
            reason=no_solution(info),
            steps=tuple(steps),
            forced=forced,
        )

    choice = model.choice()
    new = Schedule(fixture, tuple(data.dates[m][d] for m, d in enumerate(choice)))
    moves = tuple(
        Move(g, old, t)
        for g, old, t in zip(fixture.games, published.dates, new.dates, strict=True)
        if old != t
    )
    values = penalty_values(model)
    proven = all(s.status == "optimal" for s in steps)
    return result(
        schedule=new,
        moves=moves,
        z_star=z_star,
        total=sum(values.values()),
        steps=tuple(steps),
        z_proven=z_proven,
        reason="" if proven else "a step stopped before proving optimality",
        forced=forced,
    )


def _day_index(season: Season, g: Game, t: dt.date) -> int:
    d = day_index(season, g, t)
    if d is None:
        raise ValueError(f"{t} is not a match day of week {g.week + 1}")  # checked before
    return d


def _changes(model: DayModel, d0: list[int], played: dict[int, int]):
    """Σ_{w(m) > w₀} (1 − y_{m,d⁰(m)}); a forced change (no variable) counts as 1."""
    return pulp.lpSum(
        1 - model.y[m, d0[m]] if (m, d0[m]) in model.y else 1
        for m in range(len(d0))
        if m not in played
    )


def _forced_reason(data: DayData, m: int, d: int) -> str:
    g, t = data.games[m], data.dates[m][d]
    day = data.day_names[d] if d < len(data.day_names) else "postponed date"
    who = [
        f"{e.team} plays {e.competition or 'in Europe'}"
        for e in data.season.europe
        if e.date == t and e.team in (g.home, g.away)
    ]
    why = ", ".join(who) or f"{day} is not allowed"
    return f"{g.home}–{g.away} (week {g.week + 1}) is published on {day} {t}: {why}"


def _budget_reason(
    data: DayData,
    d0: list[int],
    played: dict[int, int],
    linearisation: str,
    time_limit: float | None,
    max_changes: int,
) -> str:
    """Why the budget is infeasible: the smallest number of changes the hard rules need."""
    model = build_model(data, linearisation)
    _, info = minimise(model, "min_changes", _changes(model, d0, played), time_limit)
    if not info.feasible:
        return no_solution(info)
    need = round(info.objective)
    return (
        f"a change budget of {max_changes} is too small: the hard rules (day capacity, S_3 "
        f"stadium, European dates) need at least {need} changed games"
    )
