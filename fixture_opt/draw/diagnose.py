"""Explains why Stage A is infeasible (docs/ARCHITECTURE.md §2, rule 6), so the user
gets a reason instead of a solver status.

Procedure (all with the classes of the design, so every run is a relaxation of the
same model, docs/MODEL.md §4):

1. drop one rule family at a time (big-team spacing, the cap of one city group, the S_2
   pairs) and re-solve: the rules whose removal makes the model feasible are the causes;
2. for every city group: the smallest cap c'_g ≥ c_g that makes the model feasible with
   all other rules kept (searched up to the group size).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..classes import RULES, DrawRules
from ..domain import Season
from .design_ilp import build_model, solve_layout


@dataclass(frozen=True)
class Diagnosis:
    feasible: bool
    causes: tuple[str, ...] = ()  # rule families whose removal alone restores feasibility
    cap_needed: tuple[tuple[str, int], ...] = ()  # (group, smallest feasible cap) if > c_g
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "feasible": self.feasible,
            "causes": list(self.causes),
            "cap_needed": dict(self.cap_needed),
            "message": self.message,
        }


def _feasible(season: Season, rules: DrawRules, order: Sequence[int] | None, **kw) -> bool:
    _, info = solve_layout(build_model(season, rules, order, **kw))
    return info.status == "optimal"


def diagnose(season: Season, design: str = "D2", order: Sequence[int] | None = None) -> Diagnosis:
    """Why is Stage A of `design` infeasible? (feasible=True if it is not)."""
    rules = RULES[design]
    if _feasible(season, rules, order):
        return Diagnosis(True, message=f"design {design} is feasible")

    families = []
    if rules.big_spacing:
        families.append(("big_spacing", "big-team spacing"))
    if rules.city_cap:
        families += [
            (f"city:{g.name}", f"home cap of city group {g.name}") for g in season.city_groups
        ]
    if rules.s2_pairs:
        families.append(("s2_pairs", "two-team shared stadiums"))
    causes = tuple(label for key, label in families if _feasible(season, rules, order, drop={key}))

    caps = []
    for g in season.city_groups if rules.city_cap else ():
        for cap in range(g.max_home_per_week + 1, len(g.teams) + 1):
            if _feasible(season, rules, order, caps={g.name: cap}):
                caps.append((g.name, cap))
                break

    lines = [f"design {design} is infeasible for {season.name}."]
    if causes:
        lines.append(
            "Removing any one of these rules makes it feasible: " + "; ".join(causes) + "."
        )
    else:
        lines.append("No single rule causes it alone; several rules conflict together.")
    for name, cap in caps:
        current = next(g.max_home_per_week for g in season.city_groups if g.name == name)
        lines.append(f"City group {name}: cap {current} is too small, {cap} would work.")
    return Diagnosis(False, causes, tuple(caps), " ".join(lines))
