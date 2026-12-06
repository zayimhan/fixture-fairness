"""C0 — greedy match-day baseline (docs/MODEL.md §7): imitates manual planning; also
used as the fast surrogate inside simulated annealing (step 6).

Weeks in order; inside a week games in fixture order. Each game gets, among the days
with capacity left, no S_3 clash and no European same-date clash, the day that adds the
least penalty for its two teams given the days already fixed (European cost c^EU of the
day plus league rest ℓ to each team's previous game); ties → earliest day. If no day is
free of hard conflicts, the first day with capacity left is used and the game is listed
in `hard_fallbacks`.
"""

from __future__ import annotations

import time
from collections import Counter

from ..domain import Fixture, Season
from ..fairness import penalties
from ..params import DEFAULT_PARAMS, Params
from .data import DayAssignment, DayData, StepInfo, day_data, schedule_from_choice


def assign_greedy(
    season: Season, fixture: Fixture, params: Params = DEFAULT_PARAMS
) -> DayAssignment:
    start = time.perf_counter()
    data = day_data(season, fixture, params)
    choice, fallbacks = greedy_days(data)
    schedule = schedule_from_choice(data, choice)
    report = penalties(season, schedule, params)
    step = StepInfo("greedy", "done", float(report.max), time.perf_counter() - start)
    return DayAssignment(
        method="C0",
        linearisation="",
        schedule=schedule,
        z_star=report.max,
        total=report.total,
        steps=(step,),
        z_proven=False,
        hard_fallbacks=tuple(fallbacks),
    )


def greedy_days(data: DayData) -> tuple[list[int], list[str]]:
    """Day index of every game (C0) and the games that had to break a hard rule."""
    games = data.games
    season = data.season
    prev = {(p.team, p.m2): p for p in data.pairs}  # pair ending in game m2 for a team
    s3_of = {m: i for i, group in enumerate(data.s3_groups) for m in group}
    choice: list[int] = [-1] * len(games)
    fallbacks: list[str] = []

    for w in range(season.n_weeks):
        used: Counter[int] = Counter()
        s3_used: set[tuple[int, int]] = set()  # (S_3 group, day)
        for m in (m for m, g in enumerate(games) if g.week == w):
            g = games[m]
            free = [
                d
                for d in range(len(data.day_names))
                if used[d] < season.capacity(data.day_names[d])
            ]
            ok = [d for d in free if d in data.allowed[m] and (s3_of.get(m), d) not in s3_used]

            def added(d: int, m: int = m, g=g) -> int:
                cost = data.eu[m][d][0] + data.eu[m][d][1]
                for team in (g.home, g.away):
                    pair = prev.get((team, m))
                    if pair is not None:
                        cost += pair.cost[choice[pair.m1]][d]
                return cost

            if ok:
                d = min(ok, key=lambda d: (added(d), d))
            else:
                d = free[0]
                fallbacks.append(f"{g.home}–{g.away} (week {w + 1}) on {data.day_names[d]}")
            choice[m] = d
            used[d] += 1
            if m in s3_of:
                s3_used.add((s3_of[m], d))
    return choice, fallbacks
