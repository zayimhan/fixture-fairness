"""Greedy match-day baselines (docs/MODEL.md §7): C0, C0-prio, C0-fair.

All three go week by week and give each game, among the days with capacity left, no S_3
clash and no European same-date clash ("ok" days), one day; a game with no ok day gets
the first day with capacity left and is listed in `hard_fallbacks`. The added penalty of
day d for game m is a_i(m, d) = c^EU_{i,m,d} + ℓ(previous game of i, m) for its two teams
i (the previous game is in an earlier week, so its day is already fixed).

* C0 (manual planning as done in practice): games in fixture order; day with the least
  a_h + a_a, ties → earliest day.
* C0-prio (a careful planner places the constrained games first): inside a week, games
  ordered by the number of allowed days with a_h + a_a = 0 at the start of the week
  (fewest first, ties → fixture order); day rule of C0.
* C0-fair (a fairness-aware planner): the same order, ties → higher accumulated penalty
  max(A_h, A_a) first (A_i = penalty of team i from the games placed so far); the day
  that minimises max(A_h + a_h, A_a + a_a), then a_h + a_a, then the earliest day.

Postponed games (season file) have their fixed date as the only day; they use no
capacity and are placed in date order, after the week that precedes their date.

No method proves anything about max_i P_i; they are the baselines C1 is compared with.
"""

from __future__ import annotations

import datetime as dt
import time
from collections import Counter

from ..domain import Fixture, Season
from ..fairness import penalties
from ..params import DEFAULT_PARAMS, Params
from .data import DayAssignment, DayData, StepInfo, day_data, schedule_from_choice

GREEDY_METHODS = ("C0", "C0-prio", "C0-fair")


def assign_greedy(
    season: Season,
    fixture: Fixture,
    params: Params = DEFAULT_PARAMS,
    method: str = "C0",
) -> DayAssignment:
    start = time.perf_counter()
    data = day_data(season, fixture, params)
    choice, fallbacks = greedy_days(data, method)
    schedule = schedule_from_choice(data, choice)
    report = penalties(season, schedule, params)
    step = StepInfo("greedy", "done", float(report.max), time.perf_counter() - start)
    return DayAssignment(
        method=method,
        linearisation="",
        schedule=schedule,
        z_star=report.max,
        total=report.total,
        steps=(step,),
        z_proven=False,
        hard_fallbacks=tuple(fallbacks),
    )


def greedy_days(data: DayData, method: str = "C0") -> tuple[list[int], list[str]]:
    """Day index of every game and the games that had to break a hard rule."""
    if method not in GREEDY_METHODS:
        raise ValueError(f"greedy method must be one of {GREEDY_METHODS}, got {method!r}")
    games = data.games
    season = data.season
    prev = {(p.team, p.m2): p for p in data.pairs}  # pair ending in game m2 for a team
    s3_of = {m: i for i, group in enumerate(data.s3_groups) for m in group}
    choice: list[int] = [-1] * len(games)
    acc: Counter[str] = Counter()  # A_i: penalty of team i so far
    fallbacks: list[str] = []

    def added(m: int, d: int) -> tuple[int, int]:
        """(a_home, a_away) of game m on day d, given the days fixed so far."""
        out = []
        for side, team in enumerate((games[m].home, games[m].away)):
            cost = data.eu[m][d][side]
            pair = prev.get((team, m))
            if pair is not None:
                cost += pair.cost[choice[pair.m1]][d]
            out.append(cost)
        return out[0], out[1]

    K = len(data.day_names)  # day index of a postponed game's fixed date
    postponed = sorted(
        (m for m in range(len(games)) if data.allowed[m] and data.allowed[m][0] >= K),
        key=lambda m: data.dates[m][K],
    )
    postponed_set = set(postponed)

    def place_fixed(m: int, d: int) -> None:
        ah, aa = added(m, d)
        acc[games[m].home] += ah
        acc[games[m].away] += aa
        choice[m] = d

    def place_postponed(before: dt.date | None) -> None:
        """Postponed games dated before `before` (all remaining ones if None)."""
        while postponed and (before is None or data.dates[postponed[0]][K] < before):
            m = postponed.pop(0)
            place_fixed(m, data.allowed[m][0])

    for w in range(season.n_weeks):
        place_postponed(season.weeks[w])
        week = [m for m, g in enumerate(games) if g.week == w and m not in postponed_set]
        if method != "C0":
            zero = {m: sum(sum(added(m, d)) == 0 for d in data.allowed[m]) for m in week}
            if method == "C0-prio":
                week.sort(key=lambda m: zero[m])  # stable: ties keep fixture order
            else:
                week.sort(key=lambda m: (zero[m], -max(acc[games[m].home], acc[games[m].away])))
        used: Counter[int] = Counter()
        s3_used: set[tuple[int, int]] = set()  # (S_3 group, day)
        for m in week:
            g = games[m]
            free = [d for d in range(K) if used[d] < season.capacity(data.day_names[d], w)]
            ok = [d for d in free if d in data.allowed[m] and (s3_of.get(m), d) not in s3_used]
            if ok:
                if method == "C0-fair":

                    def key(d: int, g=g, m=m) -> tuple[int, int, int]:
                        ah, aa = added(m, d)
                        return (max(acc[g.home] + ah, acc[g.away] + aa), ah + aa, d)

                else:

                    def key(d: int, m=m) -> tuple[int, int]:
                        return (sum(added(m, d)), d)

                d = min(ok, key=key)
            else:
                d = free[0]
                fallbacks.append(f"{g.home}–{g.away} (week {w + 1}) on {data.day_names[d]}")
            ah, aa = added(m, d)
            acc[g.home] += ah
            acc[g.away] += aa
            choice[m] = d
            used[d] += 1
            if m in s3_of:
                s3_used.add((s3_of[m], d))
    place_postponed(None)
    return choice, fallbacks
