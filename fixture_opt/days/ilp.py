"""C1 — fairness ILP over all weeks in one model (docs/MODEL.md §7): lexicographic
min max_i P_i, then min Σ_i P_i; C1-sum (total only); weak and strong linearisation of
the league-rest terms.

Variables: y_{md} ∈ {0,1} for the allowed days d of game m (y_{md} = 0 on a European date
of either team and on days with C_d = 0 is enforced by not creating the variable);
z ≥ 0 for league-rest day pairs; Z ≥ 0.

    Σ_d y_{md} = 1                                       ∀m           (one day per game)
    Σ_{m ∈ M_w} y_{md} ≤ C_{wd}                          ∀w, d        (day capacity;
                                     C_{wd} = 0 on a closed day, postponed games excluded)
    Σ_{m ∈ M_w : σ(h(m)) = s} y_{md} ≤ 1                 ∀s ∈ S_3, w, d
    weak:   z_{p,d,d'} ≥ y_{m d} + y_{m' d'} − 1           for ℓ(d,d') > 0
    strong: Σ_{d'} z_{p,d,d'} = y_{md},  Σ_d z_{p,d,d'} = y_{m'd'}   (all allowed pairs)

    P_i(y) = Σ_{m ∈ M_i, d} c^EU_{imd} y_{md} + Σ_{pairs p of i} Σ ℓ(d,d') z_{p,d,d'}
    (breaks are not a penalty, DECISIONS #26)

C1:     step 1  min Z  s.t. P_i(y) ≤ Z ∀i                       → Z* (rounded, integer)
        step 2  min Σ_i P_i(y)  s.t. P_i(y) ≤ Z* ∀i              → schedule
C1-sum: step 2 only, without the Z* bound.

Z is an integer variable and both steps stop at an absolute gap < 1 (GAP_ABS), which
proves optimality because every objective is integer at integer y (DECISIONS #27).
If step 1 stops on the time limit, step 2 uses its incumbent Z and `z_proven` is False.
Default linearisation: weak (DECISIONS #28); strong is kept for the ablation.
"""

from __future__ import annotations

from dataclasses import dataclass

import pulp

from ..domain import Fixture, Season
from ..params import DEFAULT_PARAMS, Params
from ..solver import SolveInfo, solve
from .data import DayAssignment, DayData, StepInfo, day_data, infeasible, schedule_from_choice

LINEARISATIONS = ("weak", "strong")
DEFAULT_LINEARISATION = "weak"  # DECISIONS #28: same results, much faster on synth-18-hard
# every Stage C objective is integer at integer y, so an absolute gap < 1 proves optimality
GAP_ABS = 0.99  # DECISIONS #27
METHODS = ("C1", "C1-sum")


@dataclass
class DayModel:
    data: DayData
    problem: pulp.LpProblem
    y: dict[tuple[int, int], pulp.LpVariable]
    penalty: dict[str, pulp.LpAffineExpression]  # P_i(y)
    z_max: pulp.LpVariable

    def choice(self) -> list[int]:
        return [
            max(self.data.allowed[m], key=lambda d: self.y[m, d].varValue or 0)
            for m in range(len(self.data.games))
        ]


def build_model(data: DayData, linearisation: str = "strong", relax: bool = False) -> DayModel:
    """The C1 constraints and P_i(y) expressions (no objective yet)."""
    if linearisation not in LINEARISATIONS:
        raise ValueError(f"linearisation must be one of {LINEARISATIONS}")
    cat = "Continuous" if relax else "Binary"
    season, games = data.season, data.games
    prob = pulp.LpProblem("stage_C", pulp.LpMinimize)
    y = {
        (m, d): pulp.LpVariable(f"y_{m}_{d}", 0, 1, cat=cat)
        for m in range(len(games))
        for d in data.allowed[m]
    }
    for m in range(len(games)):
        prob += pulp.lpSum(y[m, d] for d in data.allowed[m]) == 1, f"one_{m}"
    for w in range(season.n_weeks):
        week = [m for m, g in enumerate(games) if g.week == w]
        for d, day in enumerate(data.day_names):  # a postponed game's day K is in no row
            on_day = [y[m, d] for m in week if (m, d) in y]
            if len(on_day) > season.capacity(day, w):
                prob += pulp.lpSum(on_day) <= season.capacity(day, w), f"cap_{w}_{d}"
    for i, group in enumerate(data.s3_groups):
        for d in range(len(data.day_names)):
            on_day = [y[m, d] for m in group if (m, d) in y]
            if len(on_day) > 1:
                prob += pulp.lpSum(on_day) <= 1, f"s3_{i}_{d}"

    terms: dict[str, list] = {t: [] for t in season.team_names}
    for m, g in enumerate(games):
        for d in data.allowed[m]:
            home_cost, away_cost = data.eu[m][d]
            if home_cost:
                terms[g.home].append(home_cost * y[m, d])
            if away_cost:
                terms[g.away].append(away_cost * y[m, d])

    for k, pair in enumerate(data.pairs):
        a1, a2 = data.allowed[pair.m1], data.allowed[pair.m2]
        if linearisation == "weak":
            for d1, d2 in pair.positive(a1, a2):
                z = pulp.LpVariable(f"z_{k}_{d1}_{d2}", 0)
                prob += z >= y[pair.m1, d1] + y[pair.m2, d2] - 1, f"zw_{k}_{d1}_{d2}"
                terms[pair.team].append(pair.cost[d1][d2] * z)
        else:
            z = {(d1, d2): pulp.LpVariable(f"z_{k}_{d1}_{d2}", 0) for d1 in a1 for d2 in a2}
            for d1 in a1:
                prob += pulp.lpSum(z[d1, d2] for d2 in a2) == y[pair.m1, d1], f"zr_{k}_{d1}"
            for d2 in a2:
                prob += pulp.lpSum(z[d1, d2] for d1 in a1) == y[pair.m2, d2], f"zc_{k}_{d2}"
            terms[pair.team] += [
                pair.cost[d1][d2] * v for (d1, d2), v in z.items() if pair.cost[d1][d2]
            ]

    penalty = {t: pulp.lpSum(terms[t]) for t in season.team_names}
    z_max = pulp.LpVariable("Z", 0, cat="Continuous" if relax else "Integer")
    return DayModel(data, prob, y, penalty, z_max)


def assign_ilp(
    season: Season,
    fixture: Fixture,
    method: str = "C1",
    linearisation: str = DEFAULT_LINEARISATION,
    time_limit: float | None = 60,
    params: Params = DEFAULT_PARAMS,
) -> DayAssignment:
    """Stage C by the fairness ILP (C1) or the total-only ablation (C1-sum)."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    data = day_data(season, fixture, params)
    if data.blocked:
        return infeasible(method, linearisation, " ".join(reason for _, reason in data.blocked))
    model = build_model(data, linearisation)
    steps: list[StepInfo] = []
    z_star, z_proven = None, False

    if method == "C1":
        step, info = minimise_max(model, time_limit)
        steps.append(step)
        if not info.feasible:
            return infeasible(method, linearisation, no_solution(info), steps)
        z_star, z_proven = bound_max(model), info.proven_optimal

    step, info = minimise(model, "total", pulp.lpSum(model.penalty.values()), time_limit)
    steps.append(step)
    if not info.feasible:
        return infeasible(method, linearisation, no_solution(info), steps)

    values = penalty_values(model)
    if method == "C1-sum":
        z_star = max(values.values(), default=0)
    stopped = [f"step {k}" for k, t in enumerate(steps, 1) if t.status != "optimal"]
    return DayAssignment(
        method=method,
        linearisation=linearisation,
        schedule=schedule_from_choice(data, model.choice()),
        z_star=z_star,
        total=sum(values.values()),
        steps=tuple(steps),
        z_proven=z_proven if method == "C1" else info.proven_optimal,
        reason=f"{' and '.join(stopped)} stopped before proving optimality" if stopped else "",
    )


# ---- lexicographic steps (shared with days/reschedule.py) ---------------------------------


def minimise(
    model: DayModel, name: str, objective, time_limit: float | None
) -> tuple[StepInfo, SolveInfo]:
    """One lexicographic step: min `objective` over the current constraints, stopped at an
    absolute gap < 1 (every Stage C objective is integer at integer y, DECISIONS #27)."""
    model.problem.setObjective(objective)
    info = solve(model.problem, time_limit=time_limit, gap_abs=GAP_ABS)
    return _step(name, info), info


def minimise_max(model: DayModel, time_limit: float | None) -> tuple[StepInfo, SolveInfo]:
    """Step 1: min Z s.t. P_i(y) ≤ Z ∀i."""
    for i, p in enumerate(model.penalty.values()):
        model.problem += p <= model.z_max, f"max_{i}"
    return minimise(model, "max", model.z_max, time_limit)


def bound_max(model: DayModel) -> int:
    """Z* = the step 1 value (Z is integer); adds P_i(y) ≤ Z* ∀i for the next steps."""
    z_star = round(model.z_max.varValue)
    for i, p in enumerate(model.penalty.values()):
        model.problem += p <= z_star, f"fix_{i}"
    return z_star


def penalty_values(model: DayModel) -> dict[str, int]:
    """P_i of the current solution, rounded (integer at integer y)."""
    return {t: round(pulp.value(p)) for t, p in model.penalty.items()}


def lp_bound(
    season: Season,
    fixture: Fixture,
    linearisation: str = "strong",
    objective: str = "max",
    params: Params = DEFAULT_PARAMS,
) -> float:
    """LP relaxation value (y, z continuous) of step 1 (`objective="max"`: min Z) or of
    the total (`"total"`: min Σ_i P_i, the C1-sum objective), for the certification of
    weak vs strong linearisation (MODEL §7, §10)."""
    model = build_model(day_data(season, fixture, params), linearisation, relax=True)
    if objective == "max":
        for i, p in enumerate(model.penalty.values()):
            model.problem += p <= model.z_max, f"max_{i}"
        model.problem.setObjective(model.z_max)
    elif objective == "total":
        model.problem.setObjective(pulp.lpSum(model.penalty.values()))
    else:
        raise ValueError("objective must be 'max' or 'total'")
    info = solve(model.problem)
    if info.objective is None:
        raise ValueError(f"LP relaxation not solved: {info.status}")
    return info.objective


def _step(name: str, info: SolveInfo) -> StepInfo:
    return StepInfo(name, info.status, info.objective, info.seconds, info.nodes, info.size)


def no_solution(info: SolveInfo) -> str:
    if info.status == "infeasible":
        return (
            "no match-day assignment satisfies all hard rules (day capacity, S_3 stadium, "
            "European dates) for this fixture"
        )
    return f"solver returned no solution ({info.status})"
