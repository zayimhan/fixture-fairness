"""Public facade (docs/ARCHITECTURE.md §3): the only entry point for experiments,
whole-flow tests, the CLI and the future UI.

    load_season(path) -> Season                  raises InputError(issues)
    validate(raw) -> list[Issue]
    validate_file(path) -> list[Issue]           also reports unreadable files
    design_draw(season, design="D2", ...) -> DrawDesign          Stage A (feasibility)
    run_draw(season, design, draw_seed) -> Fixture               Stage A layout + Stage B
    assign_days(season, fixture, method="C1", linearisation="weak",
                time_limit=60) -> DayAssignment                  Stage C (C0 | C1 | C1-sum)
    evaluate(season, schedule) -> FairnessReport                 MODEL §2
    plan(season, design="D2", draw_seed=0, method="C1", ...) -> PlanResult   A → B → C

Errors are results, not stack traces: an infeasible draw design carries the `diagnose`
explanation, an infeasible match-day assignment its reason (ARCHITECTURE §2, rule 6).
Simulated annealing (D3), reschedule, R1 and `score_fixture` are added in steps 6, 7, 8
and 10.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .days.data import DayAssignment
from .days.greedy import assign_greedy
from .days.ilp import DEFAULT_LINEARISATION, assign_ilp
from .domain import INFO_KINDS, FairnessReport, Fixture, Schedule, Season
from .draw.design_ilp import DrawDesign
from .draw.design_ilp import design_draw as _design_draw
from .draw.diagnose import Diagnosis, diagnose
from .draw.lottery import run_draw as _run_draw
from .fairness import penalties
from .inputs.issues import InputError, Issue
from .inputs.load import load_season as _load_season
from .inputs.load import read_raw as _read_raw
from .inputs.load import validate as _validate

__all__ = [
    "DESIGNS",
    "INFO_KINDS",
    "LINEARISATIONS",
    "METHODS",
    "DayAssignment",
    "Diagnosis",
    "DrawDesign",
    "FairnessReport",
    "Fixture",
    "InputError",
    "Issue",
    "PlanResult",
    "Schedule",
    "Season",
    "assign_days",
    "design_draw",
    "evaluate",
    "load_season",
    "plan",
    "run_draw",
    "validate",
    "validate_file",
]

DESIGNS = ("D0", "D1", "D2")  # D3 (simulated annealing) arrives in step 6
METHODS = ("C0", "C1", "C1-sum")
LINEARISATIONS = ("weak", "strong")


def load_season(path: str | Path) -> Season:
    """Read and validate a season file (YAML or JSON); raises InputError with all issues."""
    return _load_season(path)


def validate(raw: dict) -> list[Issue]:
    """All issues (errors and warnings) of a raw season dict, without raising."""
    return _validate(raw)


def validate_file(path: str | Path) -> list[Issue]:
    """All issues of a season file, including an unreadable file or bad YAML/JSON."""
    try:
        raw = _read_raw(path)
    except InputError as e:
        return list(e.issues)
    return _validate(raw)


def design_draw(
    season: Season,
    design: str = "D2",
    seed: int = 0,
    sa_options: dict | None = None,
    order: Sequence[int] | None = None,
) -> DrawDesign:
    """Stage A for design D0 | D1 | D2 and round order π (identity if None).

    `seed` and `sa_options` belong to D3 (simulated annealing, step 6) and are unused
    for D0–D2.
    """
    if design == "D3":
        raise NotImplementedError("design D3 (simulated annealing) is added in step 6")
    return _design_draw(season, design, order)


def run_draw(season: Season, design: DrawDesign, draw_seed: int) -> Fixture:
    """Draw k = draw_seed: random Stage A layout + lottery inside classes (MODEL §6)."""
    return _run_draw(season, design, draw_seed)


def assign_days(
    season: Season,
    fixture: Fixture,
    method: str = "C1",
    linearisation: str = DEFAULT_LINEARISATION,
    time_limit: float | None = 60,
) -> DayAssignment:
    """Stage C: C0 greedy, C1 lexicographic fairness ILP or C1-sum (MODEL §7)."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")
    if method == "C0":
        return assign_greedy(season, fixture)
    return assign_ilp(season, fixture, method, linearisation, time_limit)


def evaluate(season: Season, schedule: Schedule) -> FairnessReport:
    """Penalties P_i, max, total, breaks and hard-rule checks of a dated schedule."""
    return penalties(season, schedule)


@dataclass(frozen=True)
class PlanResult:
    """Result of `plan`: draw design → fixture → match days → fairness report.

    `ok` is True when every stage succeeded. Otherwise `message` explains where it
    stopped: an infeasible draw design (with `diagnosis`) or an infeasible match-day
    assignment (with `assignment.reason`).
    """

    season: Season
    design: DrawDesign
    draw_seed: int
    fixture: Fixture | None = None
    assignment: DayAssignment | None = None
    report: FairnessReport | None = None
    diagnosis: Diagnosis | None = None

    @property
    def ok(self) -> bool:
        return self.report is not None

    @property
    def schedule(self) -> Schedule | None:
        return None if self.assignment is None else self.assignment.schedule

    @property
    def message(self) -> str:
        if self.diagnosis is not None:
            return self.diagnosis.message
        if self.assignment is not None and not self.assignment.feasible:
            return self.assignment.reason
        return "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "season": self.season.name,
            "design": self.design.to_dict(),
            "draw_seed": self.draw_seed,
            "ok": self.ok,
            "message": self.message,
            "diagnosis": None if self.diagnosis is None else self.diagnosis.to_dict(),
            "assignment": None if self.assignment is None else self.assignment.to_dict(),
            "report": None if self.report is None else self.report.to_dict(),
        }


def plan(
    season: Season,
    design: str = "D2",
    draw_seed: int = 0,
    method: str = "C1",
    linearisation: str = DEFAULT_LINEARISATION,
    time_limit: float | None = 60,
) -> PlanResult:
    """Stage A → B → C in one call, for one draw."""
    d = design_draw(season, design)
    if not d.feasible:
        return PlanResult(season, d, draw_seed, diagnosis=diagnose(season, design, d.order))
    fixture = run_draw(season, d, draw_seed)
    assignment = assign_days(season, fixture, method, linearisation, time_limit)
    if not assignment.feasible:
        return PlanResult(season, d, draw_seed, fixture, assignment)
    report = evaluate(season, assignment.schedule)
    return PlanResult(season, d, draw_seed, fixture, assignment, report)
