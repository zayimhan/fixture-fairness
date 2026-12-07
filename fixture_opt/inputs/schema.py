"""Pydantic v2 models of the season file (docs/INPUT_SCHEMA.md).

These models check only the *shape* of the input (fields, types, dates). All semantic
rules (unknown teams, week count, capacities, …) are checked in `inputs.load`, so that
every problem is reported as an `Issue` with a readable message and hint. Unknown
fields are rejected (``extra="forbid"``) to catch typos such as ``big_team``.

The rest of the package never sees these models: `inputs.load` converts them into the
frozen dataclasses of `fixture_opt.domain`.
"""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TeamIn(_Model):
    name: str
    stadium: str


class CityGroupIn(_Model):
    name: str
    teams: list[str]
    max_home_per_week: int


class MatchDayIn(_Model):
    day: str
    capacity: int


class EuropeGameIn(_Model):
    team: str
    date: dt.date
    venue: str
    competition: str = ""
    opponent: str = ""


class ClosedDayIn(_Model):
    week: int  # 1-based
    day: str
    note: str = ""


class WeekCapacityIn(_Model):
    week: int  # 1-based
    day: str
    capacity: int


class PostponedIn(_Model):
    home: str
    away: str
    week: int  # 1-based
    date: dt.date
    note: str = ""


class SeasonIn(_Model):
    name: str
    league: str = ""
    teams: list[TeamIn]
    big_teams: list[str] = Field(default_factory=list)
    city_groups: list[CityGroupIn] = Field(default_factory=list)
    match_days: list[MatchDayIn]
    weeks: list[dt.date]
    europe: list[EuropeGameIn] = Field(default_factory=list)
    closed_days: list[ClosedDayIn] = Field(default_factory=list)
    week_capacities: list[WeekCapacityIn] = Field(default_factory=list)
    postponed: list[PostponedIn] = Field(default_factory=list)
