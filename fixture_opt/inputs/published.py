"""Published schedule file (docs/PLAN.md step 7): the JSON written by
`python -m fixture_opt.cli plan --json` (or by `reschedule --json`, so reschedules can be
chained). It holds the season the schedule was planned with (`season`, the full season
dict) and the dated games (`assignment.schedule.games` for a plan, `schedule.games` for a
reschedule), each `{"week": w (0-based), "date": ISO, "home": ..., "away": ...}`.

    load_published(path) -> (Season, Schedule)      raises InputError(issues)
    published_from_dict(raw) -> (Season, Schedule)

The check that the schedule belongs to a (new) season is done by `days.reschedule`.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from ..domain import Fixture, Game, Schedule, Season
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
