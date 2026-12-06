"""Stage A — draw design ILP for a given round order π (docs/MODEL.md §4).

Variables a_{kp} ∈ {0,1}: slot p reserved for class k (a slot *layout*).

    Σ_p a_{kp} = n_k                                      ∀k        (class size)
    Σ_k a_{kp} = 1                                        ∀p        (one class per slot)
    u_{opp_π(p,w)} + u_{opp_π(p,w+1)} ≤ 1                 ∀p, w<W   (big-team spacing)
    Σ_p home_π(p,w) · v_p^g ≤ c_g                         ∀g, w     (city home cap)
    Σ_{p: home_π(p,w)=1} a_{k,p} ≤ 1                      ∀w, joint S_2 class k
    Σ_{p: home_π(p,w)=1} (a_{k1,p} + a_{k2,p}) ≤ 1        ∀w, split S_2 classes k1, k2

with u_p = Σ_{k big} a_{kp} and v_p^g = Σ_{k ⊆ T_g} a_{kp}. Which rows are present
depends on the design's `DrawRules` (D0 none, D1 big spacing, D2/D3 all).

Objective: none (feasibility check, `design_draw`) or max Σ w_{kp} a_{kp} with random
weights for draw k (`solve_layout`, MODEL §6). The number of weeks in which a city group
sits at its cap is only reported (`fairness.city_cap_weeks`, on the drawn fixture).
"""

from __future__ import annotations

import random
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

import pulp

from ..classes import RULES, DrawRules, TeamClass, pair_classes, team_classes
from ..domain import Season
from ..solver import SolveInfo, solve
from ..template import Template, check_order, circle_template, identity_order

Layout = tuple[int, ...]  # layout[p] = class index k of slot p


@dataclass
class DesignModel:
    """The Stage A ILP of one season, rule set and round order (mutable PuLP problem)."""

    season: Season
    rules: DrawRules
    template: Template
    classes: tuple[TeamClass, ...]
    problem: pulp.LpProblem
    a: dict[tuple[int, int], pulp.LpVariable] = field(repr=False)

    @property
    def n(self) -> int:
        return self.template.n

    def layout(self) -> Layout:
        """Slot layout of the current solution."""
        return tuple(
            next(k for k in range(len(self.classes)) if (self.a[k, p].varValue or 0) > 0.5)
            for p in range(self.n)
        )


@dataclass(frozen=True)
class DrawDesign:
    """A design (rules + round order) and the result of its Stage A feasibility check."""

    name: str
    rules: DrawRules
    order: tuple[int, ...]
    classes: tuple[TeamClass, ...]
    info: SolveInfo | None  # None: single class, nothing to solve

    @property
    def feasible(self) -> bool:
        return self.info is None or self.info.status == "optimal"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "rules": {
                "big_spacing": self.rules.big_spacing,
                "city_cap": self.rules.city_cap,
                "s2_pairs": self.rules.s2_pairs,
            },
            "order": list(self.order),
            "classes": [{"name": c.name, "teams": list(c.teams)} for c in self.classes],
            "feasible": self.feasible,
            "solve": None if self.info is None else self.info.to_dict(),
        }


def build_model(
    season: Season,
    rules: DrawRules,
    order: Sequence[int] | None = None,
    caps: Mapping[str, int] | None = None,
    drop: Collection[str] = (),
) -> DesignModel:
    """Build the Stage A ILP (constraints only, objective 0).

    `caps` overrides city caps c_g by group name; `drop` removes constraint families
    ("big_spacing", "s2_pairs", "city:<group name>") for `diagnose`. The classes always
    follow `rules`, so dropping rows gives a relaxation of the same model.
    """
    n = season.n
    order = identity_order(n) if order is None else tuple(order)
    check_order(order, n)
    t = circle_template(n).reorder(order)
    classes = team_classes(season, rules)
    K, P, W = range(len(classes)), range(n), range(t.n_weeks)

    prob = pulp.LpProblem("stage_A", pulp.LpMaximize)
    a = {(k, p): pulp.LpVariable(f"a_{k}_{p}", cat="Binary") for k in K for p in P}
    prob += pulp.lpSum([])  # objective set per draw
    for k in K:
        prob += pulp.lpSum(a[k, p] for p in P) == classes[k].size, f"size_{k}"
    for p in P:
        prob += pulp.lpSum(a[k, p] for k in K) == 1, f"slot_{p}"

    if rules.big_spacing and "big_spacing" not in drop:
        big = [k for k in K if classes[k].is_big]
        u = {p: pulp.lpSum(a[k, p] for k in big) for p in P}
        if big:
            for p in P:
                for w in range(t.n_weeks - 1):
                    q1, q2 = t.opp[w][p], t.opp[w + 1][p]
                    prob += u[q1] + u[q2] <= 1, f"big_{p}_{w}"

    if rules.city_cap:
        for gi, g in enumerate(season.city_groups):
            if f"city:{g.name}" in drop:
                continue
            cap = (caps or {}).get(g.name, g.max_home_per_week)
            members = [k for k in K if classes[k].city == g.name]
            for w in W:
                home_slots = [p for p in P if t.home[w][p]]
                prob += (
                    pulp.lpSum(a[k, p] for k in members for p in home_slots) <= cap,
                    f"city_{gi}_{w}",
                )

    if rules.s2_pairs and "s2_pairs" not in drop:
        # the rule itself: the two S_2 teams are never both at home in one week
        for i, (k1, k2) in enumerate(pair_classes(season, classes)):
            pair = (k1,) if k1 == k2 else (k1, k2)
            for w in W:
                home_slots = [p for p in P if t.home[w][p]]
                prob += (
                    pulp.lpSum(a[k, p] for k in pair for p in home_slots) <= 1,
                    f"pair_{i}_{w}",
                )

    return DesignModel(season, rules, t, classes, prob, a)


def random_weights(model: DesignModel, rng: random.Random) -> dict[tuple[int, int], float]:
    """w_{kp} ~ U(0,1), drawn in the fixed order k, p (reproducible for a given rng)."""
    return {(k, p): rng.random() for k in range(len(model.classes)) for p in range(model.n)}


def solve_layout(
    model: DesignModel,
    weights: Mapping[tuple[int, int], float] | None = None,
    time_limit: float | None = None,
) -> tuple[Layout | None, SolveInfo]:
    """Solve max Σ w_{kp} a_{kp} (or a feasibility problem if weights is None)."""
    if weights is None:
        model.problem.setObjective(pulp.lpSum([]))
    else:
        model.problem.setObjective(pulp.lpSum(weights[key] * v for key, v in model.a.items()))
    info = solve(model.problem, time_limit=time_limit)
    return (model.layout() if info.feasible else None), info


def design_draw(
    season: Season, design: str = "D2", order: Sequence[int] | None = None
) -> DrawDesign:
    """Design `design` (D0, D1, D2) for round order π (identity if None): classes and the
    Stage A feasibility check. A single-class design needs no solve."""
    if design not in RULES:
        raise ValueError(f"unknown design {design!r}, expected one of {sorted(RULES)}")
    rules = RULES[design]
    order = identity_order(season.n) if order is None else tuple(order)
    classes = team_classes(season, rules)
    if len(classes) == 1:
        check_order(order, season.n)
        return DrawDesign(design, rules, order, classes, None)
    _, info = solve_layout(build_model(season, rules, order))
    return DrawDesign(design, rules, order, classes, info)


def layout_slots(classes: Sequence[TeamClass], layout: Layout) -> tuple[tuple[int, ...], ...]:
    """Slots of every class (ascending) for a layout."""
    return tuple(tuple(p for p, k in enumerate(layout) if k == c) for c in range(len(classes)))
