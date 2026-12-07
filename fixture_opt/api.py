"""Public facade (docs/ARCHITECTURE.md §3): the only entry point for experiments,
whole-flow tests, the CLI and the future UI.

    load_season(path) -> Season                  raises InputError(issues)
    validate(raw) -> list[Issue]
    validate_file(path) -> list[Issue]           also reports unreadable files
    design_draw(season, design="D2", ...) -> DrawDesign          Stage A (feasibility)
    run_draw(season, design, draw_seed) -> Fixture               Stage A layout + Stage B
    assign_days(season, fixture, method="C1", linearisation="weak",
                time_limit=60) -> DayAssignment   Stage C (C0 | C0-prio | C0-fair | C1 | C1-sum)
    evaluate(season, schedule) -> FairnessReport                 MODEL §2
    plan(season, design="D2", draw_seed=0, method="C1", ...) -> PlanResult   A → B → C
    load_published(path) -> (Season, Schedule)                   JSON of `plan --json`
    move_europe_game(season, team, old_date, new_date) -> Season
    reschedule(season_new, published, last_played_week, max_changes=None,
               season_published=None) -> RescheduleResult       MODEL §8
    solve_reference(season, time_limit=600, warm_start=None) -> ReferenceResult   R1, §9
    synth_params(preset) -> SynthParams;  synth_season(preset, **overrides) -> Season

Errors are results, not stack traces: an infeasible draw design carries the `diagnose`
explanation, an infeasible match-day assignment or change budget its reason (ARCHITECTURE
§2, rule 6); invalid input raises InputError with readable issues.
`score_fixture` is added in step 10. The draw design is
not optimised for fairness (no round-order search, DECISIONS #29).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .days.data import DayAssignment
from .days.greedy import assign_greedy
from .days.ilp import DEFAULT_LINEARISATION, assign_ilp
from .days.reschedule import Move, RescheduleResult
from .days.reschedule import reschedule as _reschedule
from .domain import INFO_KINDS, FairnessReport, Fixture, Schedule, Season
from .draw.design_ilp import DrawDesign
from .draw.design_ilp import design_draw as _design_draw
from .draw.diagnose import Diagnosis, diagnose
from .draw.lottery import run_draw as _run_draw
from .fairness import penalties
from .inputs.issues import InputError, Issue
from .inputs.load import load_season as _load_season
from .inputs.load import move_europe_game as _move_europe_game
from .inputs.load import read_raw as _read_raw
from .inputs.load import validate as _validate
from .inputs.published import load_published as _load_published
from .reference import ReferenceResult, ReferenceStep
from .reference import solve_reference as _solve_reference
from .synth import PRESETS, SynthParams, make_season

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
    "Move",
    "PlanResult",
    "ReferenceResult",
    "ReferenceStep",
    "RescheduleResult",
    "Schedule",
    "Season",
    "SynthParams",
    "assign_days",
    "design_draw",
    "evaluate",
    "load_published",
    "load_season",
    "move_europe_game",
    "plan",
    "reschedule",
    "run_draw",
    "solve_reference",
    "synth_params",
    "synth_season",
    "validate",
    "validate_file",
]

DESIGNS = ("D0", "D1", "D2")
METHODS = ("C0", "C0-prio", "C0-fair", "C1", "C1-sum")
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
    order: Sequence[int] | None = None,
) -> DrawDesign:
    """Stage A for design D0 | D1 | D2 and round order π (identity if None; the proposed
    method always uses the identity, DECISIONS #29)."""
    if design not in DESIGNS:
        raise ValueError(f"design must be one of {DESIGNS}, got {design!r}")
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
    """Stage C: greedy baselines C0 | C0-prio | C0-fair, the lexicographic fairness ILP C1
    or C1-sum (MODEL §7)."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")
    if method.startswith("C0"):
        return assign_greedy(season, fixture, method=method)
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
            "season": self.season.to_dict(),  # full season: input of `reschedule`
            "design_name": self.design.name,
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


# ---- reschedule (MODEL §8) ----------------------------------------------------------------


def load_published(path: str | Path) -> tuple[Season, Schedule]:
    """The season and schedule of a published plan (`plan --json` or `reschedule --json`
    output); raises InputError with all issues."""
    return _load_published(path)


def move_europe_game(season: Season, team: str, old_date: dt.date, new_date: dt.date) -> Season:
    """A validated new season in which the European game of `team` on `old_date` is played
    on `new_date`; raises InputError if there is no such game or the result is invalid."""
    return _move_europe_game(season, team, old_date, new_date)


def reschedule(
    season_new: Season,
    published: Schedule,
    last_played_week: int,
    max_changes: int | None = None,
    season_published: Season | None = None,
    linearisation: str = DEFAULT_LINEARISATION,
    time_limit: float | None = 60,
) -> RescheduleResult:
    """Re-optimise the match days of the weeks after `last_played_week` (1-based count of
    played weeks) for the new European calendar: min max_i P_i, then the number of changed
    games, then Σ_i P_i (DECISIONS #30); `max_changes` = change budget k (hard). Pairings never
    change. Raises InputError if `published` does not belong to `season_new` or (when
    `season_published` is given) a European game changed inside the played weeks."""
    return _reschedule(
        season_new,
        published,
        last_played_week,
        max_changes,
        season_published,
        linearisation,
        time_limit,
    )


# ---- R1 reference (MODEL §9) --------------------------------------------------------------


def solve_reference(
    season: Season,
    time_limit: float | None = 600,
    warm_start: Schedule | None = None,
) -> ReferenceResult:
    """R1, the no-draw reference: fixture and days in one ILP with the D2 rules and the
    template's break structure (DECISIONS #31); lexicographic min max_i P_i, then
    Σ_i P_i, `time_limit` seconds per step. `warm_start` (e.g. the best D2/C1 schedule)
    is passed to CBC as a MIP start. The result has the schedule and, per step,
    incumbent, best bound, gap and whether it is proven optimal. Even n only (BYE: step
    10)."""
    return _solve_reference(season, time_limit, warm_start)


# ---- synthetic seasons (experiments) ------------------------------------------------------


def synth_params(preset: str = "synth-18-hard") -> SynthParams:
    """Parameters of a synthetic preset (`synth-18`, `synth-18-hard`, `synth-8`)."""
    if preset not in PRESETS:
        raise ValueError(f"unknown preset {preset!r}, expected one of {sorted(PRESETS)}")
    return PRESETS[preset]


def synth_season(preset: str = "synth-18-hard", **overrides: Any) -> Season:
    """A validated synthetic season: the preset with some parameters replaced (e.g.
    `competitions`, `europe_big`, `seed`, `name`); pure, randomness from `seed` only."""
    return make_season(dataclasses.replace(synth_params(preset), **overrides))
