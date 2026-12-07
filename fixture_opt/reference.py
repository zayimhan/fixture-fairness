"""R1 — no-draw reference model (docs/MODEL.md §9, docs/DECISIONS.md #31).

Fixture and match days are decided together, without a draw. R1 is not a production
method: it measures the **price of the draw** (how far the best draw is from the best
schedule that obeys the same rules).

Variables (odd n: the dummy team BYE is added as in the draw, so n is even below):

    x_{ijwd} ∈ {0,1}   i hosts j in week w on match day d (i ≠ j); not created on a
                       European date of i or j (same-date ban) or on a day with C_{wd} = 0
                       (closed days included); a game against BYE has no day (one
                       variable x_{ijw} per week, no capacity, no penalty)
    plays_{iwd} = Σ_j (x_{ijwd} + x_{jiwd}),   home_{iw} = Σ_{j,d} x_{ijwd}
    br_{iw} ≥ 0        break of i between w and w+1
    z_{iwdd'} ≥ 0      league-rest pair (weak linearisation), only where ℓ(d, d') > 0
    Z ∈ ℤ≥0

Hard constraints:

    Σ_{j,d} (x_{ijwd} + x_{jiwd}) = 1                        ∀i, w      (one game a week)
    Σ_{w,d} (x_{ijwd} + x_{jiwd}) = 1                        ∀i < j     (each pair once)
    Σ_{i≠j} x_{ijwd} ≤ C_d                                   ∀w, d      (capacity)
    Σ_{i∈s, j} x_{ijwd} ≤ 1                                  ∀s ∈ S_3, w, d
    big_{iw} + big_{i,w+1} ≤ 1, big_{iw} = Σ_{b∈B, d} (x_{ibwd} + x_{biwd})   (big spacing)
    Σ_{i∈T_g} home_{iw} ≤ c_g                                ∀g, w      (city cap)
    home_{aw} + home_{bw} ≤ 1                                ∀{a,b} ∈ S_2, w
    (city cap and S_2 count real home games only; big_{iw} only real big opponents)
    br_{iw} ≥ home_{iw} + home_{i,w+1} − 1,  br_{iw} ≥ 1 − home_{iw} − home_{i,w+1}
    Σ_w br_{iw} ≤ 1  ∀i,   Σ_{i,w} br_{iw} = n − 2                (break structure)

The break constraints keep the structure of the circle template (DECISIONS #31): br may
exceed the real breaks, but a single round robin of even n has at least n − 2 breaks (de
Werra 1981), so the real total is exactly n − 2 and every team has at most one. Every D2
draw satisfies all constraints, hence R1's optimum is a bound for every draw, and R1
cannot buy rest with extra breaks. With BYE the break rows include BYE and the games
against it (home_{iw} counts hosting BYE): this is the structure of the (n+1)-team circle
template that every D2 draw comes from, while the hard rules above count real games only
(a relaxation of D2, which also counts games against BYE in its slot rules).

Postponed games of the season file belong to a published fixture and are ignored here.

Penalty (rest only, DECISIONS #26), from the cost helpers of `calendar.py`:

    P_i = Σ_{w,d} c^EU_i(date(w,d)) · plays_{iwd} + Σ ℓ(date(w,d), date(w+1,d')) · z_{iwdd'}
    z_{iwdd'} ≥ plays_{iwd} + plays_{i,w+1,d'} − 1   (weak linearisation)

Objective: step 1 min Z s.t. P_i ≤ Z; step 2 min Σ_i P_i s.t. P_i ≤ Z*, each step with
an absolute gap < 1 (DECISIONS #27). A warm start (e.g. the best D2/C1 schedule) sets
every variable; step 2 starts from the step 1 solution.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pulp

from .calendar import eu_cost, europe_games_of, league_rest_cost
from .classes import BYE, padded_teams, s2_pairs, s3_stadiums
from .domain import Fixture, Game, Schedule, Season
from .params import DEFAULT_PARAMS, Params
from .solver import SolveInfo, solve

GAP_ABS = 0.99  # DECISIONS #27: all objectives are integer


@dataclass(frozen=True)
class ReferenceStep:
    """One lexicographic step of R1: incumbent, best bound, gap, proof, time."""

    name: str  # "max" | "total"
    status: str
    incumbent: float | None
    bound: float | None
    gap: float | None
    nodes: int | None
    seconds: float
    warm_start_used: bool
    warm_start_objective: float | None = None

    @property
    def proven_optimal(self) -> bool:
        return self.status == "optimal"

    @classmethod
    def of(cls, name: str, info: SolveInfo) -> ReferenceStep:
        return cls(
            name,
            info.status,
            info.objective,
            info.bound,
            info.gap,
            info.nodes,
            info.seconds,
            info.warm_start_used,
            info.warm_start_objective,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "proven_optimal": self.proven_optimal,
            "incumbent": self.incumbent,
            "bound": self.bound,
            "gap": None if self.gap is None else round(self.gap, 6),
            "nodes": self.nodes,
            "seconds": round(self.seconds, 3),
            "warm_start_used": self.warm_start_used,
        }


@dataclass(frozen=True)
class ReferenceResult:
    """Result of R1. `z_star` / `total` are those of `schedule` (None without a
    solution); `steps` carry incumbent, bound, gap and proof of each step."""

    schedule: Schedule | None
    z_star: int | None
    total: int | None
    steps: tuple[ReferenceStep, ...]
    binaries: int
    variables: int
    constraints: int
    reason: str = ""

    @property
    def feasible(self) -> bool:
        return self.schedule is not None

    @property
    def proven_optimal(self) -> bool:
        return bool(self.steps) and all(s.proven_optimal for s in self.steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "feasible": self.feasible,
            "proven_optimal": self.proven_optimal,
            "reason": self.reason,
            "z_star": self.z_star,
            "total": self.total,
            "binaries": self.binaries,
            "variables": self.variables,
            "constraints": self.constraints,
            "steps": [s.to_dict() for s in self.steps],
            "schedule": None if self.schedule is None else self.schedule.to_dict(),
        }


@dataclass
class ReferenceModel:
    season: Season
    problem: pulp.LpProblem
    x: dict[tuple[str, str, int, int], pulp.LpVariable]
    br: dict[tuple[str, int], pulp.LpVariable]
    z: dict[tuple[str, int, int, int], pulp.LpVariable]
    penalty: dict[str, pulp.LpAffineExpression]
    z_max: pulp.LpVariable

    bye: dict[tuple[str, str, int], pulp.LpVariable]  # (home, away, w), one of them BYE

    def schedule(self) -> Schedule:
        s = self.season
        chosen = sorted(
            (w, d, i, j) for (i, j, w, d), v in self.x.items() if (v.varValue or 0) > 0.5
        )
        games = tuple(Game(w, i, j) for w, _, i, j in chosen)
        dates = tuple(s.date(w, s.day_names[d]) for w, d, _, _ in chosen)
        return Schedule(Fixture(games, design="R1"), dates)


def build_model(season: Season, params: Params = DEFAULT_PARAMS) -> ReferenceModel:
    """The R1 constraints and P_i expressions (no objective yet)."""
    teams = season.team_names
    slots = padded_teams(season)  # + BYE for odd n
    n = len(slots)
    weeks = range(season.n_weeks)
    days = season.day_names
    dates = {(w, d): season.date(w, day) for w in weeks for d, day in enumerate(days)}
    europe = {t: europe_games_of(season, t) for t in teams}
    eu_dates = {t: {e.date for e in es} for t, es in europe.items()}

    def open_(i: str, j: str, w: int, d: int) -> bool:
        t = dates[w, d]
        return season.capacity(days[d], w) > 0 and t not in eu_dates[i] and t not in eu_dates[j]

    prob = pulp.LpProblem("R1", pulp.LpMinimize)
    x = {
        (i, j, w, d): pulp.LpVariable(f"x_{a}_{b}_{w}_{d}", cat="Binary")
        for a, i in enumerate(teams)
        for b, j in enumerate(teams)
        if i != j
        for w in weeks
        for d in range(len(days))
        if open_(i, j, w, d)
    }
    bye = {
        (i, j, w): pulp.LpVariable(f"b_{slots.index(i)}_{slots.index(j)}_{w}", cat="Binary")
        for t in teams
        if n > len(teams)
        for i, j in ((t, BYE), (BYE, t))
        for w in weeks
    }
    by_team_week: dict[tuple[str, int], list] = {(t, w): [] for t in slots for w in weeks}
    plays: dict[tuple[str, int, int], list] = {}
    home: dict[tuple[str, int], list] = {(t, w): [] for t in slots for w in weeks}
    on_date: dict[tuple[int, int], list] = {}
    pair: dict[frozenset[str], list] = {}
    big = set(season.big_teams)
    meets_big: dict[tuple[str, int], list] = {(t, w): [] for t in teams for w in weeks}
    for (i, j, w, d), v in x.items():
        by_team_week[i, w].append(v)
        by_team_week[j, w].append(v)
        plays.setdefault((i, w, d), []).append(v)
        plays.setdefault((j, w, d), []).append(v)
        home[i, w].append(v)
        on_date.setdefault((w, d), []).append((i, v))
        pair.setdefault(frozenset((i, j)), []).append(v)
        if j in big:
            meets_big[i, w].append(v)
        if i in big:
            meets_big[j, w].append(v)
    real_home = {key: pulp.lpSum(vs) for key, vs in home.items()}  # real games only
    for (i, j, w), v in bye.items():
        by_team_week[i, w].append(v)
        by_team_week[j, w].append(v)
        home[i, w].append(v)
        pair.setdefault(frozenset((i, j)), []).append(v)

    for (t, w), vs in by_team_week.items():
        prob += pulp.lpSum(vs) == 1, f"week_{slots.index(t)}_{w}"
    for a, i in enumerate(slots):
        for j in slots[a + 1 :]:
            prob += pulp.lpSum(pair.get(frozenset((i, j)), [])) == 1, f"pair_{a}_{slots.index(j)}"
    for (w, d), hosts in on_date.items():
        if len(hosts) > season.capacity(days[d], w):
            prob += pulp.lpSum(v for _, v in hosts) <= season.capacity(days[d], w), f"cap_{w}_{d}"
    for k, group in enumerate(s3_stadiums(season).values()):
        for (w, d), hosts in on_date.items():
            on = [v for i, v in hosts if i in group]
            if len(on) > 1:
                prob += pulp.lpSum(on) <= 1, f"s3_{k}_{w}_{d}"

    home_of = {key: pulp.lpSum(vs) for key, vs in home.items()}  # with games against BYE
    for a, t in enumerate(teams if big else ()):
        for w in weeks[:-1]:
            both = meets_big[t, w] + meets_big[t, w + 1]
            if both:
                prob += pulp.lpSum(both) <= 1, f"big_{a}_{w}"
    for g, group in enumerate(season.city_groups):
        for w in weeks:
            prob += (
                pulp.lpSum(real_home[t, w] for t in group.teams) <= group.max_home_per_week,
                f"city_{g}_{w}",
            )
    for k, (p, q) in enumerate(s2_pairs(season)):
        for w in weeks:
            prob += real_home[p, w] + real_home[q, w] <= 1, f"s2_{k}_{w}"

    br = {
        (t, w): pulp.LpVariable(f"br_{a}_{w}", 0) for a, t in enumerate(slots) for w in weeks[:-1]
    }
    for (t, w), b in br.items():
        a = slots.index(t)
        prob += b >= home_of[t, w] + home_of[t, w + 1] - 1, f"brh_{a}_{w}"
        prob += b >= 1 - home_of[t, w] - home_of[t, w + 1], f"bra_{a}_{w}"
    for a, t in enumerate(slots):
        prob += pulp.lpSum(br[t, w] for w in weeks[:-1]) <= 1, f"br_team_{a}"
    prob += pulp.lpSum(br.values()) == n - 2, "br_total"

    terms: dict[str, list] = {t: [] for t in teams}
    for (t, w, d), vs in plays.items():
        cost = eu_cost(dates[w, d], europe[t], params)
        if cost:
            terms[t].append(cost * pulp.lpSum(vs))
    z = {}
    for a, t in enumerate(teams):
        for w in weeks[:-1]:
            for d1 in range(len(days)):
                for d2 in range(len(days)):
                    cost = league_rest_cost(dates[w, d1], dates[w + 1, d2], params)
                    if cost and (t, w, d1) in plays and (t, w + 1, d2) in plays:
                        v = pulp.LpVariable(f"z_{a}_{w}_{d1}_{d2}", 0)
                        prob += (
                            v >= pulp.lpSum(plays[t, w, d1]) + pulp.lpSum(plays[t, w + 1, d2]) - 1,
                            f"z_{a}_{w}_{d1}_{d2}",
                        )
                        z[t, w, d1, d2] = v
                        terms[t].append(cost * v)
    penalty = {t: pulp.lpSum(terms[t]) for t in teams}
    z_max = pulp.LpVariable("Z", 0, cat="Integer")
    return ReferenceModel(season, prob, x, br, z, penalty, z_max, bye)


def set_warm_start(model: ReferenceModel, schedule: Schedule, params: Params = DEFAULT_PARAMS):
    """Initial values of every variable from a dated schedule (e.g. the best D2/C1 draw).
    Raises ValueError if a game of the schedule has no variable (not an R1 solution)."""
    s = model.season
    day_of = {}
    for g, t in schedule.dated_games():
        d = next((k for k, day in enumerate(s.day_names) if s.date(g.week, day) == t), None)
        if d is None or (g.home, g.away, g.week, d) not in model.x:
            raise ValueError(f"warm start: {g.home}–{g.away} on {t} is not an R1 variable")
        day_of[g] = d
    for v in (*model.x.values(), *model.bye.values()):
        v.setInitialValue(0)
    on = {(g.home, g.away, g.week, d) for g, d in day_of.items()}
    for key in on:
        model.x[key].setInitialValue(1)
    plays = {(t, g.week, d) for g, d in day_of.items() for t in (g.home, g.away)}
    home = {(g.home, g.week): 1 for g in day_of} | {(g.away, g.week): 0 for g in day_of}
    if model.bye:
        for (t, w), h in bye_venues(s, schedule).items():
            model.bye[(t, BYE, w) if h else (BYE, t, w)].setInitialValue(1)
            home[t, w], home[BYE, w] = h, 1 - h
    for (t, w), b in model.br.items():
        b.setInitialValue(int(home[t, w] == home[t, w + 1]))
    for (t, w, d1, d2), v in model.z.items():
        v.setInitialValue(int((t, w, d1) in plays and (t, w + 1, d2) in plays))
    values = [pulp.value(p) or 0 for p in model.penalty.values()]
    model.z_max.setInitialValue(round(max(values, default=0)))


def bye_venues(season: Season, schedule: Schedule) -> dict[tuple[str, int], int]:
    """Venue of every team's game against BYE (1 = hosts BYE) in a schedule with byes,
    chosen so that the break structure of R1 holds (≤ 1 break per slot, n − 2 in all, n
    with BYE): a small feasibility ILP. Raises ValueError if there is none (the
    schedule is not an R1 solution). Used for the warm start."""
    slots = padded_teams(season)
    weeks = range(season.n_weeks)
    home: dict[tuple[str, int], Any] = {}
    for g in schedule.games:
        home[g.home, g.week], home[g.away, g.week] = 1, 0
    prob = pulp.LpProblem("bye_venues", pulp.LpMinimize)
    h = {
        (t, w): pulp.LpVariable(f"h_{slots.index(t)}_{w}", cat="Binary")
        for t in season.team_names
        for w in weeks
        if (t, w) not in home
    }
    for (t, w), v in h.items():
        home[t, w] = v
    for w in weeks:
        byes = [v for (t, x), v in h.items() if x == w]
        if len(byes) != 1:
            raise ValueError(f"week {w + 1} has {len(byes)} teams without a game, expected 1")
        home[BYE, w] = 1 - byes[0]
    br = {
        (t, w): pulp.LpVariable(f"br_{a}_{w}", 0) for a, t in enumerate(slots) for w in weeks[:-1]
    }
    for (t, w), b in br.items():
        prob += b >= home[t, w] + home[t, w + 1] - 1
        prob += b >= 1 - home[t, w] - home[t, w + 1]
    for t in slots:
        prob += pulp.lpSum(br[t, w] for w in weeks[:-1]) <= 1
    prob += pulp.lpSum(br.values()) == len(slots) - 2
    prob.setObjective(pulp.lpSum(br.values()))
    info = solve(prob)
    if not info.feasible:
        raise ValueError("warm start: no venues against BYE give the R1 break structure")
    return {key: round(v.varValue) for key, v in h.items()}


def solve_reference(
    season: Season,
    time_limit: float | None = 600,
    warm_start: Schedule | None = None,
    params: Params = DEFAULT_PARAMS,
    threads: int | None = None,
) -> ReferenceResult:
    """R1 lexicographically: step 1 min Z, step 2 min Σ_i P_i with P_i ≤ Z* (each with
    `time_limit` seconds and an absolute gap < 1)."""
    model = build_model(season, params)
    prob, penalty = model.problem, model.penalty
    if warm_start is not None:
        set_warm_start(model, warm_start, params)

    for i, p in enumerate(penalty.values()):
        prob += p <= model.z_max, f"max_{i}"
    prob.setObjective(model.z_max)
    sizes = dict(
        binaries=len(model.x),
        variables=len(prob.variables()),
        constraints=len(prob.constraints),
    )
    info = solve(
        prob, time_limit, threads=threads, gap_abs=GAP_ABS, warm_start=warm_start is not None
    )
    steps = [ReferenceStep.of("max", info)]
    if not info.feasible:
        return ReferenceResult(None, None, None, tuple(steps), **sizes, reason=_reason(info))
    z_star = round(model.z_max.varValue)
    for i, p in enumerate(penalty.values()):
        prob += p <= z_star, f"fix_{i}"

    for v in prob.variables():  # step 2 starts from the step 1 solution
        if v.varValue is not None:
            v.setInitialValue(round(v.varValue) if v.cat == "Integer" else v.varValue)
    prob.setObjective(pulp.lpSum(penalty.values()))
    info = solve(prob, time_limit, threads=threads, gap_abs=GAP_ABS, warm_start=True)
    steps.append(ReferenceStep.of("total", info))
    if not info.feasible:
        return ReferenceResult(None, None, None, tuple(steps), **sizes, reason=_reason(info))
    values = {t: round(pulp.value(p)) for t, p in penalty.items()}
    return ReferenceResult(
        model.schedule(),
        max(values.values(), default=0),
        sum(values.values()),
        tuple(steps),
        **sizes,
    )


def _reason(info: SolveInfo) -> str:
    if info.status == "infeasible":
        return "no schedule satisfies all hard rules of R1 (incl. the break structure)"
    return f"no solution found ({info.status})"
