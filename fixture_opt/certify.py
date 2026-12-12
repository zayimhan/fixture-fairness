"""Certification of the models (docs/MODEL.md §10, learning outcome 3). Plain data only;
the tables are written in step 9.

(a) Stage C: LP relaxation bound of step 1 (min Z) for both linearisations and the
    check ⌈LP⌉ = Z* — then the integer optimum is certified by the LP bound alone.
(b) Stage A: for draw k, the LP relaxation value of max Σ w_{kp} a_{kp}, the ILP value
    and the best value over the enumerated feasible layouts (small instances).
(c) Day capacities: the LP duals of the capacity rows of the step 1 relaxation, summed
    over weeks per match day d (C_d is one number for all weeks), next to the actual
    change of the integer optimum (Z*, Σ P) when C_d is increased by 1 (re-solve). A dual
    of an LP relaxation is not a price of the integer problem; it is an indicator only.
"""

from __future__ import annotations

import dataclasses
import math
import random
from typing import Any

import pulp

from .classes import RULES
from .days.data import day_data
from .days.ilp import DEFAULT_LINEARISATION, assign_ilp, build_model, lp_bound
from .domain import Fixture, MatchDay, Season
from .draw.design_ilp import build_model as build_design_model
from .draw.design_ilp import design_draw, random_weights, solve_layout
from .draw.enumerate import best_layout, feasible_layouts
from .params import DEFAULT_PARAMS, Params
from .solver import solve

TOL = 1e-6


def stage_c_lp_bounds(
    season: Season, fixture: Fixture, params: Params = DEFAULT_PARAMS
) -> dict[str, float]:
    """LP relaxation value of step 1 (min Z) per linearisation; no integer solve."""
    return {lin: lp_bound(season, fixture, lin, "max", params) for lin in ("weak", "strong")}


def stage_c_certificate(
    season: Season, fixture: Fixture, params: Params = DEFAULT_PARAMS
) -> dict[str, Any]:
    """LP bounds of step 1 (weak, strong) and whether ⌈LP⌉ = Z* (C1, proven)."""
    c1 = assign_ilp(season, fixture, "C1", params=params)
    bounds = stage_c_lp_bounds(season, fixture, params)
    out: dict[str, Any] = {"z_star": c1.z_star, "z_proven": c1.z_proven, "total": c1.total}
    for lin, bound in bounds.items():
        out[f"lp_{lin}"] = bound
        out[f"certified_by_lp_{lin}"] = (
            c1.z_star is not None and math.ceil(bound - TOL) == c1.z_star
        )
    return out


def stage_a_certificate(
    season: Season, design: str = "D2", ks: range | list[int] = range(5)
) -> list[dict[str, Any]]:
    """Per draw k: LP value, ILP value and enumerated best of max Σ w_{kp} a_{kp}."""
    d = design_draw(season, design)
    layouts = feasible_layouts(season, d)
    rows = []
    for k in ks:
        model = build_design_model(season, RULES[design], d.order)
        weights = random_weights(model, random.Random(k))  # the weights of draw k
        _, info = solve_layout(model, weights)
        lp = build_design_model(season, RULES[design], d.order)
        for v in lp.a.values():
            v.cat = pulp.LpContinuous
        lp.problem.setObjective(pulp.lpSum(weights[key] * v for key, v in lp.a.items()))
        lp_value = solve(lp.problem).objective
        _, enum_value = best_layout(layouts, weights)
        rows.append(
            {
                "k": k,
                "lp": lp_value,
                "ilp": info.objective,
                "enumerated": enum_value,
                "feasible_layouts": len(layouts),
                "lp_gap": None if info.objective is None else lp_value - info.objective,
                "ilp_equals_enumeration": info.objective is not None
                and abs(info.objective - enum_value) < TOL,
            }
        )
    return rows


def capacity_duals(
    season: Season,
    fixture: Fixture,
    linearisation: str = DEFAULT_LINEARISATION,
    params: Params = DEFAULT_PARAMS,
) -> list[dict[str, Any]]:
    """Per match day d: Σ_w π(cap_{w,d}) of the step 1 LP relaxation and the integer
    (Z*, Σ P) of C1 with C_d and with C_d + 1."""
    model = build_model(day_data(season, fixture, params), linearisation, relax=True)
    for i, p in enumerate(model.penalty.values()):
        model.problem += p <= model.z_max, f"max_{i}"
    model.problem.setObjective(model.z_max)
    info = solve(model.problem)
    if info.objective is None:
        raise ValueError(f"LP relaxation not solved: {info.status}")
    base = assign_ilp(season, fixture, "C1", linearisation, params=params)
    rows = []
    for d, day in enumerate(season.day_names):
        duals = [
            c.pi or 0.0
            for name, c in model.problem.constraints.items()
            if name.startswith("cap_") and name.endswith(f"_{d}")
        ]
        more = _with_capacity(season, day, season.capacity(day) + 1)
        plus = assign_ilp(more, fixture, "C1", linearisation, params=params)
        rows.append(
            {
                "day": day,
                "capacity": season.capacity(day),
                "lp_value": info.objective,
                "dual": sum(duals),
                "binding_weeks": sum(1 for x in duals if abs(x) > TOL),
                "z_star": base.z_star,
                "z_star_plus_1": plus.z_star,
                "total": base.total,
                "total_plus_1": plus.total,
            }
        )
    return rows


def _with_capacity(season: Season, day: str, capacity: int) -> Season:
    days = tuple(
        MatchDay(m.day, capacity if m.day == day else m.capacity) for m in season.match_days
    )
    return dataclasses.replace(season, match_days=days)
