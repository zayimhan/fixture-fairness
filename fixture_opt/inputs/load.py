"""Season file I/O and validation (docs/INPUT_SCHEMA.md).

    validate(raw) -> list[Issue]          all problems at once (errors and warnings)
    season_from_dict(raw) -> Season       raises InputError if there is an error
    load_season(path) -> Season           YAML or JSON file
    season_to_yaml(season) -> str         Season -> YAML text (round trip)
    dump_season(season, path)             writes season_to_yaml to a file
    move_europe_game(season, team, old, new) -> Season     one European game moved
    europe_on_weekday(season, first_date, day) -> Season   European games from a date
                                                           assumed on one weekday
    same_slots(season, schedule) -> Season                 week capacities = the games
                                                           per day of a dated schedule

Team names in `big_teams`, `city_groups` and `europe` are matched to the team list with
`domain.name_key` (case, whitespace and Turkish İ/I/ı/i insensitive) and stored with the
spelling of the team list (docs/DECISIONS.md #24).

One of the two places in the package that may do file I/O (docs/ARCHITECTURE.md §2).
"""

from __future__ import annotations

import datetime as dt
import difflib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from ..domain import (
    VENUES,
    WEEKDAYS,
    CityGroup,
    ClosedDay,
    EuropeGame,
    MatchDay,
    PostponedGame,
    Schedule,
    Season,
    Team,
    WeekCapacity,
    name_key,
    weekday_offset,
)
from .issues import InputError, Issue, errors
from .schema import SeasonIn

RESERVED_TEAM_NAMES = ("BYE",)
MIN_TEAMS = 4
_FULL_DAY_NAMES = {
    d.casefold(): d[:3]
    for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
}


# ---- small helpers ---------------------------------------------------------------------


def _err(path: str, message: str, hint: str = "") -> Issue:
    return Issue(path, "error", message, hint)


def _warn(path: str, message: str, hint: str = "") -> Issue:
    return Issue(path, "warning", message, hint)


def _loc_to_path(loc: Iterable[Any]) -> str:
    path = ""
    for part in loc:
        path += f"[{part}]" if isinstance(part, int) else (f".{part}" if path else str(part))
    return path


def _pydantic_issues(exc: ValidationError) -> list[Issue]:
    out = []
    for e in exc.errors():
        path = _loc_to_path(e["loc"])
        if e["type"] == "extra_forbidden":
            out.append(_err(path, "unknown field", "check the spelling; see docs/INPUT_SCHEMA.md"))
        elif e["type"] == "missing":
            out.append(_err(path, "required field is missing"))
        else:
            out.append(_err(path, e["msg"], f"got {e.get('input')!r}"))
    return out


def normalise_day(day: str) -> str | None:
    """'fri', 'FRI', 'Friday' -> 'Fri'; None if not a weekday."""
    d = day.strip()
    if d[:1].upper() + d[1:].lower() in WEEKDAYS:
        return d[:1].upper() + d[1:].lower()
    return _FULL_DAY_NAMES.get(d.casefold())


class _Teams:
    """Resolves team references (matching key -> spelling of the team list)."""

    def __init__(self, names: list[str]):
        self.by_key: dict[str, str] = {}
        for n in names:
            self.by_key.setdefault(name_key(n), n)

    def resolve(self, name: str, path: str, issues: list[Issue]) -> str | None:
        found = self.by_key.get(name_key(name))
        if found is None:
            close = difflib.get_close_matches(name_key(name), list(self.by_key), n=1, cutoff=0.6)
            hint = f"did you mean {self.by_key[close[0]]!r}?" if close else "add it to `teams`"
            issues.append(_err(path, f"unknown team {name!r}", hint))
        return found


# ---- semantic checks (one function per field of the season file) ---------------------


def _check_teams(s: SeasonIn, issues: list[Issue]) -> None:
    if len(s.teams) < MIN_TEAMS:
        issues.append(_err("teams", f"{len(s.teams)} teams given, at least {MIN_TEAMS} needed"))
    seen: dict[str, int] = {}
    for i, t in enumerate(s.teams):
        if not t.name:
            issues.append(_err(f"teams[{i}].name", "team name is empty"))
            continue
        key = name_key(t.name)
        if key in seen:
            issues.append(
                _err(
                    f"teams[{i}].name",
                    f"duplicate team {t.name!r}",
                    f"same name as teams[{seen[key]}] "
                    "(names are compared ignoring case and spaces)",
                )
            )
        else:
            seen[key] = i
        if key in {name_key(r) for r in RESERVED_TEAM_NAMES}:
            issues.append(
                _err(
                    f"teams[{i}].name",
                    f"{t.name!r} is reserved",
                    "the tool adds a BYE team itself for an odd number of teams",
                )
            )
        if not t.stadium:
            issues.append(
                _err(
                    f"teams[{i}].stadium",
                    f"stadium of {t.name!r} is empty",
                    "every team needs exactly one home stadium",
                )
            )


def _check_big_teams(s: SeasonIn, teams: _Teams, issues: list[Issue]) -> list[str]:
    out: list[str] = []
    for i, name in enumerate(s.big_teams):
        t = teams.resolve(name, f"big_teams[{i}]", issues)
        if t is None:
            continue
        if t in out:
            issues.append(_err(f"big_teams[{i}]", f"{t!r} is listed twice"))
            continue
        out.append(t)
    return out


def _check_city_groups(s: SeasonIn, teams: _Teams, issues: list[Issue]) -> list[CityGroup]:
    out: list[CityGroup] = []
    group_of: dict[str, str] = {}
    names: dict[str, int] = {}
    for gi, g in enumerate(s.city_groups):
        path = f"city_groups[{gi}]"
        if not g.name:
            issues.append(_err(f"{path}.name", "group name is empty"))
        elif name_key(g.name) in names:
            issues.append(
                _err(
                    f"{path}.name",
                    f"duplicate group name {g.name!r}",
                    f"same name as city_groups[{names[name_key(g.name)]}]",
                )
            )
        else:
            names[name_key(g.name)] = gi
        if g.max_home_per_week < 1:
            issues.append(
                _err(f"{path}.max_home_per_week", f"must be at least 1, got {g.max_home_per_week}")
            )
        members: list[str] = []
        for ti, name in enumerate(g.teams):
            t = teams.resolve(name, f"{path}.teams[{ti}]", issues)
            if t is None:
                continue
            if t in members:
                issues.append(_err(f"{path}.teams[{ti}]", f"{t!r} is listed twice in {g.name!r}"))
            elif t in group_of:
                issues.append(
                    _err(
                        f"{path}.teams[{ti}]",
                        f"{t!r} is already in group {group_of[t]!r}",
                        "a team can be in at most one city group",
                    )
                )
            else:
                members.append(t)
                group_of[t] = g.name
        out.append(CityGroup(g.name, tuple(members), g.max_home_per_week))
    return out


def _check_match_days(s: SeasonIn, issues: list[Issue]) -> list[MatchDay] | None:
    """Returns the normalised match days, or None if they are unusable."""
    if not s.match_days:
        issues.append(_err("match_days", "no match days given"))
        return None
    days: list[MatchDay] = []
    ok = True
    for i, m in enumerate(s.match_days):
        day = normalise_day(m.day)
        if day is None:
            issues.append(
                _err(
                    f"match_days[{i}].day",
                    f"{m.day!r} is not a weekday",
                    f"use one of {', '.join(WEEKDAYS)}",
                )
            )
            ok = False
            continue
        if any(d.day == day for d in days):
            issues.append(_err(f"match_days[{i}].day", f"{day} is listed twice"))
            ok = False
            continue
        if m.capacity < 0:
            issues.append(_err(f"match_days[{i}].capacity", f"must be ≥ 0, got {m.capacity}"))
        days.append(MatchDay(day, m.capacity))
    if not ok:
        return None
    offsets = [weekday_offset(days[0].day, d.day) for d in days]
    if offsets != sorted(offsets):
        order = ", ".join(
            sorted((d.day for d in days), key=lambda x: weekday_offset(days[0].day, x))
        )
        issues.append(
            _err(
                "match_days",
                "match days are not in calendar order",
                f"list them as {order} (starting from the first match day)",
            )
        )
        return None
    games = len(s.teams) // 2
    total = sum(max(0, d.capacity) for d in days)
    if total < games:
        issues.append(
            _err(
                "match_days",
                f"total capacity {total} is below {games} games per week",
                f"{len(s.teams)} teams play {games} games every week",
            )
        )
    return days


def _check_weeks(s: SeasonIn, days: list[MatchDay] | None, issues: list[Issue]) -> None:
    n = len(s.teams) + len(s.teams) % 2
    if len(s.weeks) != n - 1:
        issues.append(
            _err(
                "weeks",
                f"{len(s.weeks)} weeks given, {n - 1} needed",
                f"the first half of {len(s.teams)} teams has {n - 1} weeks; "
                "leave international-break weekends out",
            )
        )
    for w in range(1, len(s.weeks)):
        if s.weeks[w] <= s.weeks[w - 1]:
            issues.append(
                _err(
                    f"weeks[{w}]",
                    f"{s.weeks[w]} is not after {s.weeks[w - 1]}",
                    "weeks must be strictly increasing",
                )
            )
    if days is None:
        return
    first, span = days[0].day, weekday_offset(days[0].day, days[-1].day)
    for w, d in enumerate(s.weeks):
        if WEEKDAYS[d.weekday()] != first:
            issues.append(
                _err(
                    f"weeks[{w}]",
                    f"{d} is a {WEEKDAYS[d.weekday()]}, not a {first}",
                    "each week date is the date of the first match day",
                )
            )
    for w in range(1, len(s.weeks)):
        last = s.weeks[w - 1] + dt.timedelta(days=span)
        if s.weeks[w - 1] < s.weeks[w] <= last:
            issues.append(
                _err(
                    f"weeks[{w}]",
                    f"week starting {s.weeks[w]} overlaps the previous "
                    f"week ({s.weeks[w - 1]}..{last})",
                )
            )


def _check_europe(
    s: SeasonIn, teams: _Teams, days: list[MatchDay] | None, issues: list[Issue]
) -> list[EuropeGame]:
    indexed: list[tuple[int, EuropeGame]] = []  # (position in the file, game)
    seen: dict[tuple[str, dt.date], int] = {}
    for i, e in enumerate(s.europe):
        path = f"europe[{i}]"
        t = teams.resolve(e.team, f"{path}.team", issues)
        venue = e.venue.lower()
        if venue not in VENUES:
            issues.append(_err(f"{path}.venue", f"{e.venue!r} is not a venue", "use home or away"))
        if t is None or venue not in VENUES:
            continue
        if (t, e.date) in seen:
            issues.append(
                _err(
                    f"{path}.date",
                    f"{t!r} already has a European game on {e.date}",
                    f"see europe[{seen[t, e.date]}]",
                )
            )
            continue
        seen[t, e.date] = i
        indexed.append((i, EuropeGame(t, e.date, venue, e.competition, e.opponent)))
    if days is not None:
        _check_europe_on_match_days(s.weeks, days, indexed, issues)
    return [g for _, g in indexed]


def _check_europe_on_match_days(
    weeks: list[dt.date],
    days: list[MatchDay],
    games: list[tuple[int, EuropeGame]],
    issues: list[Issue],
) -> None:
    """Warnings: a European game on a match day; a team-week with every match day blocked."""
    first = days[0].day
    week_day_of = {
        weeks[w] + dt.timedelta(days=weekday_offset(first, d.day)): (w, d.day)
        for w in range(len(weeks))
        for d in days
    }
    blocked: dict[tuple[str, int], set[str]] = {}
    for i, e in games:
        if e.date not in week_day_of:
            continue
        w, day = week_day_of[e.date]
        issues.append(
            _warn(
                f"europe[{i}].date",
                f"{e.team} plays in Europe on {day} {e.date}, a match day of week {w + 1}",
                f"{e.team} cannot play its league game on that day",
            )
        )
        blocked.setdefault((e.team, w), set()).add(day)
    for (team, w), b in sorted(blocked.items()):
        if len(b) == len(days):
            issues.append(
                _warn(
                    "europe",
                    f"{team} has a European game on every match day of week {w + 1}",
                    "no match day is left for its league game",
                )
            )


def _check_closed_days(
    s: SeasonIn, days: list[MatchDay] | None, issues: list[Issue]
) -> list[ClosedDay]:
    """Match days without league games in one week (week 1-based in the file)."""
    out: list[ClosedDay] = []
    names = [d.day for d in days] if days is not None else None
    seen: set[tuple[int, str]] = set()
    for i, c in enumerate(s.closed_days):
        path = f"closed_days[{i}]"
        ok = True
        if not 1 <= c.week <= len(s.weeks):
            issues.append(_err(f"{path}.week", f"week {c.week} is not in 1..{len(s.weeks)}"))
            ok = False
        day = normalise_day(c.day)
        if day is None:
            issues.append(
                _err(
                    f"{path}.day",
                    f"{c.day!r} is not a weekday",
                    f"use one of {', '.join(WEEKDAYS)}",
                )
            )
            ok = False
        elif names is not None and day not in names:
            issues.append(
                _err(f"{path}.day", f"{day} is not a match day", f"use one of {', '.join(names)}")
            )
            ok = False
        if not ok:
            continue
        if (c.week, day) in seen:
            issues.append(_err(path, f"{day} of week {c.week} is closed twice"))
            continue
        seen.add((c.week, day))
        out.append(ClosedDay(c.week - 1, day, c.note))
    return out


def _check_week_capacities(
    s: SeasonIn, days: list[MatchDay] | None, closed: list[ClosedDay], issues: list[Issue]
) -> list[WeekCapacity]:
    """Capacities of single (week, day) pairs (week 1-based in the file), replacing C_d."""
    out: list[WeekCapacity] = []
    names = [d.day for d in days] if days is not None else None
    shut = {(c.week, c.day) for c in closed}
    seen: set[tuple[int, str]] = set()
    for i, c in enumerate(s.week_capacities):
        path = f"week_capacities[{i}]"
        ok = True
        if not 1 <= c.week <= len(s.weeks):
            issues.append(_err(f"{path}.week", f"week {c.week} is not in 1..{len(s.weeks)}"))
            ok = False
        day = normalise_day(c.day)
        if day is None:
            issues.append(
                _err(
                    f"{path}.day",
                    f"{c.day!r} is not a weekday",
                    f"use one of {', '.join(WEEKDAYS)}",
                )
            )
            ok = False
        elif names is not None and day not in names:
            issues.append(
                _err(f"{path}.day", f"{day} is not a match day", f"use one of {', '.join(names)}")
            )
            ok = False
        if c.capacity < 0:
            issues.append(_err(f"{path}.capacity", f"capacity {c.capacity} is negative"))
            ok = False
        if not ok:
            continue
        w = c.week - 1
        if (w, day) in seen:
            issues.append(_err(path, f"{day} of week {c.week} has two capacities"))
            continue
        if (w, day) in shut:
            issues.append(
                _err(
                    path,
                    f"{day} of week {c.week} is also in closed_days",
                    "keep one of the two (a closed day has capacity 0)",
                )
            )
            continue
        seen.add((w, day))
        out.append(WeekCapacity(w, day, c.capacity))
    return out


def _check_postponed(
    s: SeasonIn,
    teams: _Teams,
    days: list[MatchDay] | None,
    europe: list[EuropeGame],
    issues: list[Issue],
) -> list[PostponedGame]:
    """Games played on a fixed date outside the match days of their week (week 1-based
    in the file). The date must lie between league weeks, so the order of every team's
    games is known before the match days are chosen."""
    out: list[PostponedGame] = []
    spans = []
    if days is not None:
        span = weekday_offset(days[0].day, days[-1].day)
        spans = [(w, d, d + dt.timedelta(days=span)) for w, d in enumerate(s.weeks)]
    eu = {(e.team, e.date): e for e in europe}
    seen: dict[tuple[int, str], int] = {}
    for i, g in enumerate(s.postponed):
        path = f"postponed[{i}]"
        home = teams.resolve(g.home, f"{path}.home", issues)
        away = teams.resolve(g.away, f"{path}.away", issues)
        ok = home is not None and away is not None
        if ok and home == away:
            issues.append(_err(path, f"{home} cannot play itself"))
            ok = False
        if not 1 <= g.week <= len(s.weeks):
            issues.append(_err(f"{path}.week", f"week {g.week} is not in 1..{len(s.weeks)}"))
            ok = False
        for w, first, last in spans:
            if first <= g.date <= last:
                issues.append(
                    _err(
                        f"{path}.date",
                        f"{g.date} lies on the match days of week {w + 1} ({first}..{last})",
                        "a postponed game is played between league weeks (e.g. midweek)",
                    )
                )
                ok = False
        if not ok:
            continue
        for t in (home, away):
            if (g.week, t) in seen:
                issues.append(
                    _err(
                        path,
                        f"{t} has two postponed games in week {g.week}",
                        f"see postponed[{seen[g.week, t]}]",
                    )
                )
                ok = False
            seen.setdefault((g.week, t), i)
            if (t, g.date) in eu:
                issues.append(
                    _warn(
                        f"{path}.date",
                        f"{t} plays in Europe on {g.date}, the date of its postponed game",
                    )
                )
        if ok:
            out.append(PostponedGame(home, away, g.week - 1, g.date, g.note))
    return out


def _check_week_capacity(
    s: SeasonIn,
    days: list[MatchDay] | None,
    closed: list[ClosedDay],
    week_caps: list[WeekCapacity],
    postponed: list[PostponedGame],
    issues: list[Issue],
) -> None:
    """With closed days or week capacities, every week must still have room for its
    games (postponed games are outside the capacity)."""
    if days is None or not (closed or week_caps):
        return
    shut = {(c.week, c.day) for c in closed}
    cap = {(c.week, c.day): c.capacity for c in week_caps}
    path = "week_capacities" if week_caps else "closed_days"
    games = len(s.teams) // 2
    for w in range(len(s.weeks)):
        room = sum(
            0 if (w, d.day) in shut else max(0, cap.get((w, d.day), d.capacity)) for d in days
        )
        need = games - sum(p.week == w for p in postponed)
        if room < need:
            issues.append(
                _err(
                    path,
                    f"week {w + 1}: capacity {room} of the open days is below {need} games",
                    "open a day or raise a capacity",
                )
            )


# ---- public functions ------------------------------------------------------------------


def _parse(raw: Any) -> tuple[SeasonIn | None, list[Issue]]:
    if not isinstance(raw, dict):
        return None, [_err("", "the season file must contain a mapping (key: value pairs)")]
    try:
        return SeasonIn.model_validate(raw), []
    except ValidationError as exc:
        return None, _pydantic_issues(exc)


def _check(s: SeasonIn) -> tuple[list[Issue], Season | None]:
    issues: list[Issue] = []
    if not s.name:
        issues.append(_err("name", "season name is empty"))
    _check_teams(s, issues)
    teams = _Teams([t.name for t in s.teams if t.name])
    big = _check_big_teams(s, teams, issues)
    groups = _check_city_groups(s, teams, issues)
    days = _check_match_days(s, issues)
    _check_weeks(s, days, issues)
    europe = _check_europe(s, teams, days, issues)
    closed = _check_closed_days(s, days, issues)
    week_caps = _check_week_capacities(s, days, closed, issues)
    postponed = _check_postponed(s, teams, days, europe, issues)
    _check_week_capacity(s, days, closed, week_caps, postponed, issues)
    if errors(issues) or days is None:
        return issues, None
    season = Season(
        name=s.name,
        league=s.league,
        teams=tuple(Team(t.name, t.stadium) for t in s.teams),
        big_teams=tuple(big),
        city_groups=tuple(groups),
        match_days=tuple(days),
        weeks=tuple(s.weeks),
        europe=tuple(sorted(europe, key=lambda e: (e.date, e.team))),
        closed=tuple(sorted(closed, key=lambda c: (c.week, WEEKDAYS.index(c.day)))),
        postponed=tuple(sorted(postponed, key=lambda p: (p.week, p.date, p.home))),
        week_capacities=tuple(
            sorted(week_caps, key=lambda c: (c.week, [d.day for d in days].index(c.day)))
        ),
    )
    return issues, season


def validate(raw: Any) -> list[Issue]:
    """All problems of a raw season dict (errors and warnings), in field order."""
    parsed, issues = _parse(raw)
    return issues if parsed is None else _check(parsed)[0]


def season_from_dict(raw: Any) -> Season:
    """Validated Season from a raw dict; raises InputError if there is any error."""
    parsed, issues = _parse(raw)
    if parsed is None:
        raise InputError(issues)
    issues, season = _check(parsed)
    if season is None:
        raise InputError(issues)
    return season


def read_raw(path: str | Path) -> Any:
    """Raw content of a YAML or JSON season file; InputError if it cannot be read."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputError([_err("", f"cannot read {path}: {exc.strerror or exc}")]) from exc
    try:
        return json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        raise InputError([_err("", f"{path} is not valid YAML/JSON: {exc}")]) from exc


def raw_from_text(text: str) -> dict[str, Any]:
    """Raw season dict of YAML (or JSON) text, e.g. an uploaded file, not yet validated;
    InputError if it is not YAML or not a mapping."""
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        raise InputError(
            [_err("", f"the file is not valid YAML{where}", "check indentation and colons")]
        ) from exc
    if not isinstance(raw, dict):
        raise InputError([_err("", "the season file must contain a mapping (key: value pairs)")])
    return raw


def load_season(path: str | Path) -> Season:
    """Read and validate a season file (YAML or JSON)."""
    return season_from_dict(read_raw(path))


def season_to_yaml(season: Season, header: str = "") -> str:
    """Season -> YAML text in the layout of docs/INPUT_SCHEMA.md (dates unquoted)."""
    d = season.to_dict()
    d["weeks"] = list(season.weeks)
    for e, src in zip(d["europe"], season.europe, strict=True):
        e["date"] = src.date
    for g, src in zip(d.get("postponed", []), season.postponed, strict=True):
        g["date"] = src.date
    text = yaml.safe_dump(
        d, sort_keys=False, allow_unicode=True, default_flow_style=None, width=120
    )
    comment = "".join(f"# {line}\n" for line in header.splitlines())
    return comment + text


def dump_season(season: Season, path: str | Path, header: str = "") -> None:
    """Write `season_to_yaml(season)` to `path` (UTF-8), creating the folder."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(season_to_yaml(season, header), encoding="utf-8")


def move_europe_game(season: Season, team: str, old_date: dt.date, new_date: dt.date) -> Season:
    """The season with the European game of `team` on `old_date` moved to `new_date`
    (venue, competition and opponent kept), validated again; InputError if there is no
    such game or the new season has errors."""
    key = name_key(team)
    raw = season.to_dict()
    hits = [
        e for e in raw["europe"] if name_key(e["team"]) == key and e["date"] == old_date.isoformat()
    ]
    if not hits:
        raise InputError(
            [_err("europe", f"{team} has no European game on {old_date}", "check team and date")]
        )
    hits[0]["date"] = new_date.isoformat()
    return season_from_dict(raw)


def assumed_europe_dates(
    season: Season, first_date: dt.date, day: str = "Thu"
) -> tuple[dt.date, ...]:
    """The assumed date of every European game, aligned with `season.europe` (entry i
    belongs to game i): weekday `day` of its calendar week (Monday–Sunday) for a game on
    or after `first_date`, its own date before. Pairs a game with its assumed date by
    position, so games that share team, competition, venue and opponent (or have no
    opponent) are never confused."""
    wd = normalise_day(day)
    if wd is None:
        raise InputError([_err("day", f"{day!r} is not a weekday", f"use one of {WEEKDAYS}")])
    target = WEEKDAYS.index(wd)
    return tuple(
        e.date + dt.timedelta(days=target - e.date.weekday()) if e.date >= first_date else e.date
        for e in season.europe
    )


def europe_on_weekday(season: Season, first_date: dt.date, day: str = "Thu") -> Season:
    """The season as planned before the real European days are known: every European
    game on or after `first_date` is moved to weekday `day` of its calendar week
    (`assumed_europe_dates`; venue, competition and opponent kept), validated again.
    Used for the "reveal" scenario (EXPERIMENTS E5-B, E7): plan on this season, then
    reschedule on the real one."""
    dates = assumed_europe_dates(season, first_date, day)
    raw = season.to_dict()  # europe in the order of season.europe
    for e, t in zip(raw["europe"], dates, strict=True):
        e["date"] = t.isoformat()
    return season_from_dict(raw)


def same_slots(season: Season, schedule: Schedule) -> Season:
    """The season with `week_capacities` = the number of games of `schedule` per match
    day in every week (games inside their week only; postponed games are outside the
    capacity anyway; closed days stay closed). Re-assigning the days of `schedule` on
    this season uses exactly its slots per week (E7, real/C1-sameslots)."""
    used: dict[tuple[int, str], int] = {}
    for g, t in schedule.dated_games():
        for d in season.day_names:
            if season.date(g.week, d) == t:
                used[g.week, d] = used.get((g.week, d), 0) + 1
    shut = {(c.week, c.day) for c in season.closed}
    raw = season.to_dict()
    raw["week_capacities"] = [
        {"week": w + 1, "day": d, "capacity": used.get((w, d), 0)}
        for w in range(season.n_weeks)
        for d in season.day_names
        if (w, d) not in shut
    ]
    return season_from_dict(raw)
