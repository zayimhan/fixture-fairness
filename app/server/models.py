"""Request and response models of the HTTP API (pydantic v2).

They define the OpenAPI schema the web client's TypeScript types are generated from
(`app/web/openapi.json`, `npm run gen:types`). Conventions:

* weeks are **1-based** everywhere (as in the season file and the UI), dates are ISO;
* a season travels as the raw season-file dict (`docs/INPUT_SCHEMA.md`), so the server
  keeps no state: the client sends it with every request;
* invalid input is answered with 422 and `ErrorOut` (a list of issues with path, message
  and hint), never with a stack trace.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field

MAX_TIME_LIMIT = 120.0  # seconds per solver step accepted from a client

Season = dict[str, Any]  # raw season-file dict, validated by fixture_opt


# ---- errors and issues -------------------------------------------------------------------


class IssueOut(BaseModel):
    path: str = Field(description="field path, e.g. teams[3].stadium; '' = whole file")
    severity: Literal["error", "warning"]
    message: str
    hint: str = ""


class ErrorOut(BaseModel):
    issues: list[IssueOut]


# ---- season ------------------------------------------------------------------------------


class GameRow(BaseModel):
    """A dated game: week (1-based), date, home, away (a real or published fixture)."""

    week: int
    date: dt.date
    home: str
    away: str


class ExampleInfo(BaseModel):
    name: str
    title: str
    teams: int
    weeks: int
    has_real_fixture: bool


class ExampleOut(BaseModel):
    name: str
    season: Season
    real_fixture: list[GameRow] | None = None


class SeasonIn(BaseModel):
    season: Season


class ValidateOut(BaseModel):
    ok: bool = Field(description="no errors (warnings allowed)")
    issues: list[IssueOut]
    season: Season | None = Field(
        None, description="the normalised season (names as in the team list) if ok"
    )


class YamlIn(BaseModel):
    text: str


class YamlOut(BaseModel):
    text: str


# ---- schedules and reports ---------------------------------------------------------------


class GameOut(BaseModel):
    week: int
    home: str
    away: str
    date: dt.date
    day: str | None = Field(description="match day of its week (Fri, Sat, ...), None = off-week")
    postponed: bool = False


class TeamOut(BaseModel):
    team: str
    eu: int = Field(description="P_i^EU")
    league: int = Field(description="P_i^L")
    total: int = Field(description="P_i")
    breaks: int


class PenaltyItemOut(BaseModel):
    """One term of P_i: `rest` days where `required` are needed, costing `points`."""

    team: str
    week: int
    home: str
    away: str
    date: dt.date
    kind: Literal["eu_after", "eu_before", "league"]
    other: dt.date = Field(description="date of the European game or the previous league game")
    rest: int
    required: int
    points: int


class ViolationOut(BaseModel):
    kind: str
    message: str
    teams: list[str]
    week: int | None = None
    date: dt.date | None = None
    hard: bool = Field(description="False for information (off-week games)")


class ReportOut(BaseModel):
    max: int
    total: int
    teams_with_penalty: int
    total_breaks: int
    feasible: bool
    teams: list[TeamOut]
    items: list[PenaltyItemOut]
    violations: list[ViolationOut]


class StepOut(BaseModel):
    name: str
    status: str
    objective: float | None = None
    seconds: float
    nodes: int | None = None


class SolveOut(BaseModel):
    method: str
    z_proven: bool
    steps: list[StepOut]


# ---- plan --------------------------------------------------------------------------------


class PlanIn(BaseModel):
    season: Season
    design: Literal["D0", "D1", "D2"] = "D2"
    seed: int = Field(0, ge=0, description="draw seed k (random.Random(k))")
    method: Literal["C0", "C0-prio", "C0-fair", "C1", "C1-sum"] = "C1"
    time_limit: float = Field(30.0, gt=0, le=MAX_TIME_LIMIT)


class PlanOut(BaseModel):
    ok: bool
    message: str
    design: str
    seed: int
    season: Season = Field(description="the season the plan belongs to (postponed list removed)")
    games: list[GameOut] | None = None
    report: ReportOut | None = None
    solve: SolveOut | None = None


# ---- reschedule and reveal -----------------------------------------------------------------


class MoveEurope(BaseModel):
    team: str
    old_date: dt.date
    new_date: dt.date


class RescheduleIn(BaseModel):
    season: Season = Field(description="season of the published schedule")
    games: list[GameRow] = Field(description="the published schedule")
    played_weeks: int = Field(ge=0, description="weeks 1..N are played and stay fixed")
    max_changes: int | None = Field(None, ge=0, description="change budget k; None = unlimited")
    move_europe: MoveEurope | None = Field(None, description="move one European game first")
    season_new: Season | None = Field(
        None, description="the new calendar (default: `season` after `move_europe`)"
    )
    time_limit: float = Field(30.0, gt=0, le=MAX_TIME_LIMIT)


class MoveOut(BaseModel):
    week: int
    home: str
    away: str
    old_date: dt.date
    new_date: dt.date


class RescheduleOut(BaseModel):
    feasible: bool
    reason: str
    played_weeks: int
    max_changes: int | None
    changes: int | None
    forced: list[str]
    moves: list[MoveOut]
    season_new: Season
    games: list[GameOut] | None = None
    report: ReportOut | None = Field(None, description="new schedule, new calendar")
    published: ReportOut = Field(description="published schedule, published calendar")
    nothing: ReportOut = Field(description="published schedule, new calendar (do nothing)")
    steps: list[StepOut]


class RevealIn(BaseModel):
    season: Season = Field(description="season with the real European days")
    from_date: dt.date = Field(description="first European date not known when planning")
    day: str = Field("Thu", description="assumed weekday of those games")
    seed: int = Field(0, ge=0, description="D2 draw seed (without real_fixture)")
    real_fixture: list[GameRow] | None = Field(
        None, description="publish these pairings (C1 days) instead of a draw"
    )
    max_changes: int | None = Field(None, ge=0)
    budget_curve: bool = True
    time_limit: float = Field(30.0, gt=0, le=MAX_TIME_LIMIT)


class EuropeMoveOut(BaseModel):
    team: str
    planned: dt.date
    real: dt.date


class BudgetPoint(BaseModel):
    k: int
    feasible: bool
    max: int | None
    total: int | None


class RevealOut(BaseModel):
    ok: bool
    message: str
    played_weeks: int
    moved_europe: list[EuropeMoveOut]
    season_planned: Season
    season_real: Season
    published_games: list[GameOut] | None = None
    planned: ReportOut | None = Field(None, description="published schedule, assumed days")
    nothing: ReportOut | None = Field(None, description="published schedule, real days")
    result: RescheduleOut | None = None
    budget: list[BudgetPoint] = []


# ---- real season comparison ------------------------------------------------------------------


class RealIn(BaseModel):
    season: Season
    real_fixture: list[GameRow]
    draws: int = Field(20, ge=0, le=200, description="D2/C1 draws 0..draws-1")
    time_limit: float = Field(30.0, gt=0, le=MAX_TIME_LIMIT)


class RealScheduleOut(BaseModel):
    method: Literal["real", "real/C0-fair", "real/C1", "real/C1-sameslots", "real/C1-inweek"]
    ok: bool
    message: str = ""
    games: list[GameOut] | None = None
    report: ReportOut | None = None


class DrawSummary(BaseModel):
    seed: int
    ok: bool
    max: int | None = None
    total: int | None = None


class RealOut(BaseModel):
    schedules: list[RealScheduleOut]
    draws: list[DrawSummary]
