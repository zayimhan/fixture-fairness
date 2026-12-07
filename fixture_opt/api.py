"""Public facade (docs/ARCHITECTURE.md §3): the only entry point for experiments,
whole-flow tests, the CLI and the future UI.

    load_season(path) -> Season                  raises InputError(issues)
    validate(raw) -> list[Issue]
    validate_file(path) -> list[Issue]           also reports unreadable files
    design_draw(season, design="D2", ...) -> DrawDesign          Stage A (feasibility)
    run_draw(season, design, draw_seed) -> Fixture               Stage A layout + Stage B
    assign_days(season, fixture, method="C1", linearisation="weak",
                time_limit=60, params=None, postponed=True) -> DayAssignment
                                 Stage C (C0 | C0-prio | C0-fair | C1 | C1-sum)
    without_postponed(season) -> Season          the season for a new draw
    evaluate(season, schedule, params=None) -> FairnessReport    MODEL §2
    real_schedule(season, rows) -> Schedule       rows {week (1-based), date, home, away}
    load_real_fixture(season, path) -> Schedule   real_fixture.csv of a season folder
    score_fixture(season, rows, params=None) -> FairnessReport   a real fixture, MODEL §2
    plan(season, design="D2", draw_seed=0, method="C1", ...) -> PlanResult   A → B → C
    load_published(path) -> (Season, Schedule)                   JSON of `plan --json`
    move_europe_game(season, team, old_date, new_date) -> Season
    reschedule(season_new, published, last_played_week, max_changes=None,
               season_published=None) -> RescheduleResult       MODEL §8
    solve_reference(season, time_limit=600, warm_start=None) -> ReferenceResult   R1, §9
    synth_params(preset) -> SynthParams;  synth_season(preset, **overrides) -> Season
    certify_days(season, fixture, params=None) -> dict           MODEL §10 (a)
    certify_draw(season, design="D2", ks=range(5)) -> list[dict] MODEL §10 (b)
    capacity_duals(season, fixture, ...) -> list[dict]           MODEL §10 (c)

`params` (a `Params`, default `DEFAULT_PARAMS`) is varied only in the sensitivity
analysis: the rest days and the penalty table are fixed, not user input (DECISIONS #9).

Errors are results, not stack traces: an infeasible draw design carries the `diagnose`
explanation, an infeasible match-day assignment or change budget its reason (ARCHITECTURE
§2, rule 6); invalid input raises InputError with readable issues.
The draw design is not optimised for fairness (no round-order search, DECISIONS #29).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import certify as _certify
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
from .inputs.published import read_fixture_csv, schedule_from_rows
from .params import DEFAULT_PARAMS, PENALTY_TABLES, Params
from .reference import ReferenceResult, ReferenceStep
from .reference import solve_reference as _solve_reference
from .synth import PRESETS, SynthParams, make_season

__all__ = [
    "DEFAULT_PARAMS",
    "DESIGNS",
    "INFO_KINDS",
    "LINEARISATIONS",
    "METHODS",
    "PENALTY_TABLES",
    "DayAssignment",
    "Diagnosis",
    "DrawDesign",
    "FairnessReport",
    "Fixture",
    "InputError",
    "Issue",
    "Move",
    "Params",
    "PlanResult",
    "ReferenceResult",
    "ReferenceStep",
    "RescheduleResult",
    "Schedule",
    "Season",
    "SynthParams",
    "assign_days",
    "capacity_duals",
    "certify_days",
    "certify_draw",
    "design_draw",
    "evaluate",
    "load_published",
    "load_season",
    "move_europe_game",
    "plan",
    "reschedule",
    "run_draw",
    "load_real_fixture",
    "real_schedule",
    "score_fixture",
    "solve_reference",
    "synth_params",
    "synth_season",
    "validate",
    "validate_file",
    "without_postponed",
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
    params: Params | None = None,
    postponed: bool = True,
) -> DayAssignment:
    """Stage C: greedy baselines C0 | C0-prio | C0-fair, the lexicographic fairness ILP C1
    or C1-sum (MODEL §7); `params` only for the sensitivity analysis. Games listed in the
    season's `postponed` are fixed to their dates; `postponed=False` ignores the list
    (it describes the published fixture, not a new draw)."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}, got {method!r}")
    params = params or DEFAULT_PARAMS
    if not postponed:
        season = without_postponed(season)
    if method.startswith("C0"):
        return assign_greedy(season, fixture, params, method=method)
    return assign_ilp(season, fixture, method, linearisation, time_limit, params)


def evaluate(season: Season, schedule: Schedule, params: Params | None = None) -> FairnessReport:
    """Penalties P_i, max, total, breaks and hard-rule checks of a dated schedule."""
    return penalties(season, schedule, params or DEFAULT_PARAMS)


def real_schedule(season: Season, rows: Sequence[dict[str, Any]]) -> Schedule:
    """A real (or any external) fixture with dates: rows {week (1-based), date, home,
    away}; InputError lists every bad row. Games played outside their week (postponed)
    keep their real date."""
    return schedule_from_rows(season, rows)


def load_real_fixture(season: Season, path: str | Path) -> Schedule:
    """`real_schedule` of a CSV file with header week,date,home,away."""
    return schedule_from_rows(season, read_fixture_csv(path))


def score_fixture(
    season: Season, rows: Sequence[dict[str, Any]], params: Params | None = None
) -> FairnessReport:
    """Score a real fixture with THE penalty function: rest penalties from the real dates,
    breaks, hard-rule checks and off-week games (marked if listed in `postponed`)."""
    return evaluate(season, real_schedule(season, rows), params)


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
    params: Params | None = None,
) -> PlanResult:
    """Stage A → B → C in one call, for one draw. The season's `postponed` list is
    ignored: it describes the published fixture, not a new draw."""
    season = without_postponed(season)
    d = design_draw(season, design)
    if not d.feasible:
        return PlanResult(season, d, draw_seed, diagnosis=diagnose(season, design, d.order))
    fixture = run_draw(season, d, draw_seed)
    assignment = assign_days(season, fixture, method, linearisation, time_limit, params)
    if not assignment.feasible:
        return PlanResult(season, d, draw_seed, fixture, assignment)
    report = evaluate(season, assignment.schedule, params)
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
    incumbent, best bound, gap and whether it is proven optimal. Odd n: BYE is added as
    in the draw. The season's `postponed` list is ignored."""
    return _solve_reference(season, time_limit, warm_start)


def without_postponed(season: Season) -> Season:
    """The season without its `postponed` list (for new draws)."""
    return dataclasses.replace(season, postponed=()) if season.postponed else season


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


# ---- certification (MODEL §10) ------------------------------------------------------------


def certify_days(season: Season, fixture: Fixture, params: Params | None = None) -> dict[str, Any]:
    """Stage C: C1's Z* and the step 1 LP bounds (weak, strong); `certified_by_lp_*` is
    True when ⌈LP⌉ = Z*, i.e. the LP bound alone proves Z*."""
    return _certify.stage_c_certificate(season, fixture, params or DEFAULT_PARAMS)


def certify_draw(
    season: Season, design: str = "D2", ks: Sequence[int] = range(5)
) -> list[dict[str, Any]]:
    """Stage A, per draw k: LP value, ILP value and the best enumerated layout of
    max Σ w_{kp} a_{kp} (small seasons only: enumerates every feasible layout)."""
    if design not in DESIGNS:
        raise ValueError(f"design must be one of {DESIGNS}, got {design!r}")
    return _certify.stage_a_certificate(season, design, list(ks))


def capacity_duals(
    season: Season,
    fixture: Fixture,
    linearisation: str = DEFAULT_LINEARISATION,
    params: Params | None = None,
) -> list[dict[str, Any]]:
    """Per match day: summed LP dual of the capacity rows (step 1 relaxation) next to the
    integer (Z*, Σ P) of C1 with C_d and with C_d + 1 (an indicator, not a price)."""
    return _certify.capacity_duals(season, fixture, linearisation, params or DEFAULT_PARAMS)
