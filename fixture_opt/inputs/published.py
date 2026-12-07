"""Published schedule file (docs/PLAN.md step 7): the JSON written by
`python -m fixture_opt.cli plan --json` (or by `reschedule --json`, so reschedules can be
chained). It holds the season the schedule was planned with (`season`, the full season
dict) and the dated games (`assignment.schedule.games` for a plan, `schedule.games` for a
reschedule), each `{"week": w (0-based), "date": ISO, "home": ..., "away": ...}`.

    load_published(path) -> (Season, Schedule)      raises InputError(issues)
    published_from_dict(raw) -> (Season, Schedule)

A real fixture (`real_fixture.csv` next to a season file, columns week,date,home,away
with 1-based weeks; step 10) is read the same way:

    read_fixture_csv(path) -> list[dict]            rows as strings
    schedule_from_rows(season, rows) -> Schedule    raises InputError(issues)

The check that the schedule belongs to a (new) season is done by `days.reschedule`.
"""

from __future__ import annotations

import csv
import datetime as dt
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from ..domain import Fixture, Game, Schedule, Season, name_key
from .issues import InputError, Issue
from .load import read_raw, season_from_dict


def load_published(path: str | Path) -> tuple[Season, Schedule]:
    """Season and schedule of a published plan file; InputError with all issues."""
    return published_from_dict(read_raw(path))


def published_from_dict(raw: Any) -> tuple[Season, Schedule]:
    if not isinstance(raw, dict):
        raise InputError([_err("", "a published plan must be a JSON object")])
    if not isinstance(raw.get("season"), dict):
        raise InputError(
            [
                _err(
                    "season",
                    "the published plan has no season",
                    "write it with `python -m fixture_opt.cli plan ... --json FILE`",
                )
            ]
        )
    try:
        season = season_from_dict(raw["season"])
    except InputError as e:
        raise InputError([_prefixed(i) for i in e.issues]) from e
    sched, path = _schedule_dict(raw)
    if sched is None:
        raise InputError(
            [_err("assignment.schedule", "the published plan has no schedule (no plan was found)")]
        )
    games, dates, issues = [], [], []
    rows = sched.get("games")
    if not isinstance(rows, list):
        raise InputError([_err(f"{path}.games", "must be a list of games")])
    for j, row in enumerate(rows):
        where = f"{path}.games[{j}]"
        try:
            games.append(Game(int(row["week"]), str(row["home"]), str(row["away"])))
            dates.append(dt.date.fromisoformat(str(row["date"])))
        except (KeyError, TypeError, ValueError) as exc:
            issues.append(_err(where, f"needs week, date (YYYY-MM-DD), home and away: {exc}"))
    if issues:
        raise InputError(issues)
    fixture = Fixture(tuple(games), sched.get("design", ""), sched.get("seed"))
    return season, Schedule(fixture, tuple(dates))


def _schedule_dict(raw: dict) -> tuple[dict | None, str]:
    assignment = raw.get("assignment")
    if isinstance(assignment, dict) and isinstance(assignment.get("schedule"), dict):
        return assignment["schedule"], "assignment.schedule"
    if isinstance(raw.get("schedule"), dict):
        return raw["schedule"], "schedule"
    return None, ""


def _prefixed(issue: Issue) -> Issue:
    path = f"season.{issue.path}" if issue.path else "season"
    return Issue(path, issue.severity, issue.message, issue.hint)


def _err(path: str, message: str, hint: str = "") -> Issue:
    return Issue(path, "error", message, hint)


# ---- real fixture (week,date,home,away; weeks 1-based) -----------------------------------


def read_fixture_csv(path: str | Path) -> list[dict[str, str]]:
    """Rows of a fixture CSV (header week,date,home,away); InputError if unreadable."""
    path = Path(path)
    try:
        with path.open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError as exc:
        raise InputError([_err("", f"cannot read {path}: {exc.strerror or exc}")]) from exc


def schedule_from_rows(season: Season, rows: Iterable[Mapping[str, Any]]) -> Schedule:
    """A dated schedule of `season` from rows {week (1-based), date, home, away}. Team names
    are matched like the season file (`name_key`) and stored with the season's spelling.
    InputError lists every row with a missing field, a bad date, an unknown team or a
    week outside 1..n_weeks. Hard rules are not checked here (that is `fairness`)."""
    team_of = {name_key(t): t for t in season.team_names}
    games, dates, issues = [], [], []
    for j, row in enumerate(rows):
        where = f"rows[{j}]"
        try:
            week = int(row["week"])
            date = dt.date.fromisoformat(str(row["date"]).strip())
            home, away = str(row["home"]), str(row["away"])
        except (KeyError, TypeError, ValueError) as exc:
            issues.append(_err(where, f"needs week, date (YYYY-MM-DD), home and away: {exc}"))
            continue
        names = [team_of.get(name_key(x)) for x in (home, away)]
        for x, found in zip((home, away), names, strict=True):
            if found is None:
                issues.append(_err(where, f"unknown team {x!r}", f"not in season {season.name}"))
        if not 1 <= week <= season.n_weeks:
            issues.append(_err(f"{where}.week", f"week {week} is not in 1..{season.n_weeks}"))
        if None in names or not 1 <= week <= season.n_weeks:
            continue
        games.append(Game(week - 1, names[0], names[1]))
        dates.append(date)
    if issues:
        raise InputError(issues)
    return Schedule(Fixture(tuple(games), design="real"), tuple(dates))
