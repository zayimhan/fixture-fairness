"""Stage C data shared by C0 and C1 (docs/MODEL.md §7) and the result type.

Every cost comes from `calendar.py` on the dates t(m, d) = date(w(m), d); nothing here
re-implements a penalty formula:

* allowed days of game m: capacity C_d > 0 in week w(m) (a closed day of that week has
  capacity 0) and t(m, d) is not the date of a European game of h(m) or a(m) (hard rule
  y_{md} = 0);
* a postponed game m (season file, MODEL §7) gets one extra day index K = |D| with
  t(m, K) = its fixed date, and only that day is allowed. K is in no capacity or S_3
  row, so the game is outside the day capacity; its costs count in P_i like any other;
* c^EU_{i,m,d} = calendar.eu_cost(t(m, d), E_i) for both teams of m;
* league-rest pairs: for every team, consecutive games m, m' in date order (a week is
  ordered by its first match day, a postponed game by its fixed date, which lies between
  league weeks) with ℓ(d, d') = calendar.league_rest_cost(t(m,d), t(m',d')); pairs
  whose cost is 0 for every allowed day pair (e.g. across a BYE week or an international
  break) are dropped, they need no variables;
* breaks are not part of P_i (DECISIONS #26), so Stage C has no break term;
* `fixed` = {m: d}: game m may only use day d (played weeks in a reschedule, MODEL §8);
  its costs stay in P_i as constants.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from ..calendar import eu_cost, europe_games_of, league_rest_cost
from ..classes import s3_stadiums
from ..domain import Fixture, Game, Schedule, Season
from ..params import DEFAULT_PARAMS, Params


@dataclass(frozen=True)
class RestPair:
    """Two consecutive games m1 → m2 of `team` with cost[d1][d2] = ℓ (day indices)."""

    team: str
    m1: int
    m2: int
    cost: tuple[tuple[int, ...], ...]

    def positive(self, allowed1: tuple[int, ...], allowed2: tuple[int, ...]) -> list[tuple]:
        return [(a, b) for a in allowed1 for b in allowed2 if self.cost[a][b] > 0]


@dataclass(frozen=True)
class DayData:
    season: Season
    fixture: Fixture
    params: Params
    dates: tuple[tuple[dt.date, ...], ...]  # dates[m][d] = t(m, d)
    allowed: tuple[tuple[int, ...], ...]  # allowed day indices of game m
    eu: tuple[tuple[tuple[int, int], ...], ...]  # eu[m][d] = (c^EU home, c^EU away)
    pairs: tuple[RestPair, ...]
    s3_groups: tuple[tuple[int, ...], ...]  # games hosted by one S_3 stadium in one week
    blocked: tuple[tuple[int, str], ...] = field(default=())  # (m, reason): no allowed day

    @property
    def games(self) -> tuple[Game, ...]:
        return self.fixture.games

    @property
    def day_names(self) -> tuple[str, ...]:
        return self.season.day_names

    def games_of(self, team: str) -> list[int]:
        return [m for m, g in enumerate(self.games) if team in (g.home, g.away)]

    def eu_of(self, team: str, m: int, d: int) -> int:
        g = self.games[m]
        return self.eu[m][d][0] if team == g.home else self.eu[m][d][1]


def game_dates(season: Season, g: Game) -> tuple[dt.date, ...]:
    """t(m, d) for the match days d of week w(m); a postponed game gets its fixed date
    as an extra last entry (day index K = |D|)."""
    dates = tuple(season.date(g.week, d) for d in season.day_names)
    fixed = season.postponed_date(g)
    return dates if fixed is None else (*dates, fixed)


def day_index(season: Season, g: Game, t: dt.date) -> int | None:
    """Day index of game g on date t (K for a postponed game on its date), else None."""
    dates = game_dates(season, g)
    return dates.index(t) if t in dates else None


def day_data(
    season: Season,
    fixture: Fixture,
    params: Params = DEFAULT_PARAMS,
    fixed: dict[int, int] | None = None,
) -> DayData:
    days = season.day_names
    games = fixture.games
    dates = tuple(game_dates(season, g) for g in games)
    europe = {t: europe_games_of(season, t) for t in season.team_names}
    eu_dates = {t: {e.date: e for e in es} for t, es in europe.items()}

    allowed, blocked = [], []
    for m, g in enumerate(games):
        if len(dates[m]) > len(days):  # postponed: only its fixed date
            ok: tuple[int, ...] = (len(days),)
        else:
            ok = tuple(
                d
                for d, day in enumerate(days)
                if season.capacity(day, g.week) > 0
                and dates[m][d] not in eu_dates[g.home]
                and dates[m][d] not in eu_dates[g.away]
            )
        ok = tuple(d for d in ok if fixed is None or m not in fixed or fixed[m] == d)
        allowed.append(ok)
        if not ok:
            blocked.append((m, _blocked_reason(season, g, dates[m], eu_dates)))

    eu = tuple(
        tuple(
            (eu_cost(t, europe[g.home], params), eu_cost(t, europe[g.away], params))
            for t in dates[m]
        )
        for m, g in enumerate(games)
    )

    def order(m: int) -> tuple[dt.date, int]:
        """Date order of a team's games: postponed ones at their fixed date."""
        return (dates[m][-1] if len(dates[m]) > len(days) else dates[m][0], games[m].week)

    pairs = []
    for team in season.team_names:
        ms = sorted((m for m, g in enumerate(games) if team in (g.home, g.away)), key=order)
        for m1, m2 in zip(ms, ms[1:], strict=False):
            cost = tuple(
                tuple(league_rest_cost(t1, t2, params) for t2 in dates[m2]) for t1 in dates[m1]
            )
            pair = RestPair(team, m1, m2, cost)
            if pair.positive(allowed[m1], allowed[m2]):
                pairs.append(pair)

    s3_groups = []
    for teams in s3_stadiums(season).values():
        for w in range(season.n_weeks):
            hosted = tuple(m for m, g in enumerate(games) if g.week == w and g.home in teams)
            if len(hosted) > 1:
                s3_groups.append(hosted)

    return DayData(
        season=season,
        fixture=fixture,
        params=params,
        dates=dates,
        allowed=tuple(allowed),
        eu=eu,
        pairs=tuple(pairs),
        s3_groups=tuple(s3_groups),
        blocked=tuple(blocked),
    )


def _blocked_reason(season: Season, g: Game, dates, eu_dates) -> str:
    """Why game g has no allowed day, and what to do: postpone it (season file)."""
    if len(dates) > len(season.day_names):
        return (
            f"{g.home}–{g.away} (week {g.week + 1}) is postponed to {dates[-1]}, which is "
            "fixed in a reschedule to another day"
        )
    why = []
    for day, t in zip(season.day_names, dates, strict=True):
        if season.capacity(day, g.week) == 0:
            why.append(f"{day} {t} is closed" if season.capacity(day) else f"{day} has capacity 0")
            continue
        for team in (g.home, g.away):
            if t in eu_dates[team]:
                e = eu_dates[team][t]
                why.append(f"{team} plays {e.competition or 'a European game'} on {day} {t}")
    return (
        f"{g.home}–{g.away} (week {g.week + 1}) has no allowed match day: "
        + "; ".join(why)
        + ". Postpone this game: add it to `postponed` in the season file with the date "
        "it is played on."
    )


# ---- result -------------------------------------------------------------------------------


@dataclass(frozen=True)
class StepInfo:
    name: str  # "max" (step 1), "total" (step 2), "greedy"
    status: str
    objective: float | None
    seconds: float
    nodes: int | None = None  # branch-and-bound nodes (None for greedy or when not logged)
    size: tuple[int, int, int] | None = None  # (variables, integers, constraints), ILP only

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "objective": self.objective,
            "seconds": round(self.seconds, 3),
            "nodes": self.nodes,
        }


@dataclass(frozen=True)
class DayAssignment:
    """Result of Stage C: the dated schedule and how it was obtained.

    `z_star` = max_i P_i fixed in step 1 (C1), `z_proven` whether step 1 proved it optimal;
    `total` = Σ_i P_i of the schedule. If `feasible` is False, `schedule` is None and
    `reason` explains why (e.g. a game without an allowed match day).
    """

    method: str  # "C0" | "C0-prio" | "C0-fair" | "C1" | "C1-sum"
    linearisation: str  # "strong" | "weak" | "" (C0)
    schedule: Schedule | None
    z_star: int | None
    total: int | None
    steps: tuple[StepInfo, ...] = ()
    z_proven: bool = False
    feasible: bool = True
    reason: str = ""
    hard_fallbacks: tuple[str, ...] = ()  # greedy: games placed on a day breaking a hard rule

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "linearisation": self.linearisation,
            "feasible": self.feasible,
            "reason": self.reason,
            "z_star": self.z_star,
            "z_proven": self.z_proven,
            "total": self.total,
            "steps": [s.to_dict() for s in self.steps],
            "hard_fallbacks": list(self.hard_fallbacks),
            "schedule": None if self.schedule is None else self.schedule.to_dict(),
        }


def infeasible(method: str, linearisation: str, reason: str, steps=()) -> DayAssignment:
    return DayAssignment(
        method, linearisation, None, None, None, tuple(steps), feasible=False, reason=reason
    )


def schedule_from_choice(data: DayData, choice: list[int]) -> Schedule:
    """Schedule from the day index of every game."""
    return Schedule(data.fixture, tuple(data.dates[m][d] for m, d in enumerate(choice)))
