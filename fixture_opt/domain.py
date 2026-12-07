"""Domain value objects (frozen dataclasses), docs/ARCHITECTURE.md §4.

Notation of docs/MODEL.md §1: teams T, league weeks W (stored 0-based here: week w of
the model is index w − 1), match days D = (d_1, …, d_K) with capacities C_d, big teams
B, city groups G with caps c_g, one stadium σ(i) per team, European games E_i.

Results: `Game`, `Fixture` (games without dates), `Schedule` (a fixture with the date of
every game) and `FairnessReport` (output of `fairness.penalties`). Lowest layer: imports
nothing from the rest of the package.
"""

from __future__ import annotations

import datetime as dt
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

WEEKDAYS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
VENUES: tuple[str, ...] = ("home", "away")


def name_key(name: str) -> str:
    """Matching key of a team (or stadium, group) name (docs/DECISIONS.md #24).

    Unicode NFC, surrounding whitespace trimmed, inner whitespace collapsed, case folded,
    and the Turkish letters İ, I, ı, i treated as one letter, so that "Başakşehir",
    "BAŞAKŞEHİR" and "BAŞAKŞEHIR" are the same team. The displayed name is always the
    spelling given in the season's team list.
    """
    s = " ".join(unicodedata.normalize("NFC", name).split())
    for dotted_or_dotless in ("İ", "I", "ı"):
        s = s.replace(dotted_or_dotless, "i")
    return s.casefold()


def weekday_offset(first_day: str, day: str) -> int:
    """Days from `first_day` to the next (or same) `day`, in 0..6."""
    return (WEEKDAYS.index(day) - WEEKDAYS.index(first_day)) % 7


@dataclass(frozen=True)
class Team:
    name: str
    stadium: str


@dataclass(frozen=True)
class MatchDay:
    day: str  # one of WEEKDAYS
    capacity: int  # C_d


@dataclass(frozen=True)
class CityGroup:
    name: str
    teams: tuple[str, ...]  # T_g
    max_home_per_week: int  # c_g


@dataclass(frozen=True)
class EuropeGame:
    team: str
    date: dt.date
    venue: str  # "home" | "away"
    competition: str = ""
    opponent: str = ""


@dataclass(frozen=True)
class ClosedDay:
    """Match day `day` has no league games in week `week` (0-based), e.g. the Monday
    before an international break; its capacity in that week is 0."""

    week: int
    day: str
    note: str = ""


@dataclass(frozen=True)
class WeekCapacity:
    """Capacity of match day `day` in week `week` (0-based) only, replacing C_d there
    (e.g. the real number of games per day of a published fixture)."""

    week: int
    day: str
    capacity: int


@dataclass(frozen=True)
class PostponedGame:
    """Game `home`–`away` of week `week` (0-based) is played on `date`, outside the match
    days of its week (entered by hand, like European games). Stage C fixes it to `date`;
    it counts in P_i where it is played and is outside the day capacity C_d."""

    home: str
    away: str
    week: int
    date: dt.date
    note: str = ""


@dataclass(frozen=True)
class Season:
    """A validated season (built by `fixture_opt.inputs.load`, never by hand in the models).

    `weeks[w]` is the date of the first match day of week w (0-based); the match days of a
    week are `match_days` in calendar order, so day d of week w is on `date(w, d)`.
    `closed` lists (week, day) without league games (capacity 0 in that week only);
    `week_capacities` replace C_d in single weeks (C_{wd});
    `postponed` lists games played on a fixed date outside their week.
    """

    name: str
    teams: tuple[Team, ...]
    big_teams: tuple[str, ...]
    city_groups: tuple[CityGroup, ...]
    match_days: tuple[MatchDay, ...]
    weeks: tuple[dt.date, ...]
    europe: tuple[EuropeGame, ...] = ()
    league: str = ""
    closed: tuple[ClosedDay, ...] = ()
    postponed: tuple[PostponedGame, ...] = ()
    week_capacities: tuple[WeekCapacity, ...] = ()
    _stadium: dict[str, str] = field(init=False, repr=False, compare=False)
    _closed: frozenset[tuple[int, str]] = field(init=False, repr=False, compare=False)
    _week_cap: dict[tuple[int, str], int] = field(init=False, repr=False, compare=False)
    _postponed: dict[tuple[int, str, str], dt.date] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_stadium", {t.name: t.stadium for t in self.teams})
        object.__setattr__(self, "_closed", frozenset((c.week, c.day) for c in self.closed))
        object.__setattr__(
            self, "_week_cap", {(c.week, c.day): c.capacity for c in self.week_capacities}
        )
        object.__setattr__(
            self, "_postponed", {(p.week, p.home, p.away): p.date for p in self.postponed}
        )

    # ---- sizes ---------------------------------------------------------------------
    @property
    def team_names(self) -> tuple[str, ...]:
        return tuple(t.name for t in self.teams)

    @property
    def n_teams(self) -> int:
        """Number of real teams |T| (without BYE)."""
        return len(self.teams)

    @property
    def n(self) -> int:
        """Number of template slots: |T| rounded up to an even number (BYE padding)."""
        return self.n_teams + self.n_teams % 2

    @property
    def n_weeks(self) -> int:
        return len(self.weeks)

    # ---- match days ----------------------------------------------------------------
    @property
    def day_names(self) -> tuple[str, ...]:
        return tuple(m.day for m in self.match_days)

    def capacity(self, day: str, week: int | None = None) -> int:
        """C_{wd} in week `week` (0-based): 0 if `day` is closed in that week, else its
        entry in `week_capacities`, else C_d. Without a week: C_d."""
        if week is not None and (week, day) in self._closed:
            return 0
        if week is not None and (week, day) in self._week_cap:
            return self._week_cap[week, day]
        return next(m.capacity for m in self.match_days if m.day == day)

    def postponed_date(self, game: Game) -> dt.date | None:
        """Fixed date of a postponed game (None if `game` is not postponed)."""
        return self._postponed.get((game.week, game.home, game.away))

    def day_offset(self, day: str) -> int:
        """Days from the first match day of a week to `day`."""
        return weekday_offset(self.match_days[0].day, day)

    def date(self, w: int, day: str) -> dt.date:
        """date(w, d): calendar date of match day `day` in week w (0-based)."""
        return self.weeks[w] + dt.timedelta(days=self.day_offset(day))

    def stadium(self, team: str) -> str:
        """σ(i): the single home stadium of a team."""
        return self._stadium[team]

    # ---- serialisation -------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """JSON-safe dict in the season-file layout (docs/INPUT_SCHEMA.md); dates as ISO.
        The optional `closed_days`, `week_capacities` and `postponed` are left out when
        empty."""
        d = {
            "name": self.name,
            "league": self.league,
            "teams": [{"name": t.name, "stadium": t.stadium} for t in self.teams],
            "big_teams": list(self.big_teams),
            "city_groups": [
                {"name": g.name, "teams": list(g.teams), "max_home_per_week": g.max_home_per_week}
                for g in self.city_groups
            ],
            "match_days": [{"day": m.day, "capacity": m.capacity} for m in self.match_days],
            "weeks": [d.isoformat() for d in self.weeks],
            "europe": [
                {
                    "team": e.team,
                    "date": e.date.isoformat(),
                    "venue": e.venue,
                    "competition": e.competition,
                    "opponent": e.opponent,
                }
                for e in self.europe
            ],
            "closed_days": [
                {"week": c.week + 1, "day": c.day, "note": c.note} for c in self.closed
            ],
            "week_capacities": [
                {"week": c.week + 1, "day": c.day, "capacity": c.capacity}
                for c in self.week_capacities
            ],
            "postponed": [
                {
                    "home": p.home,
                    "away": p.away,
                    "week": p.week + 1,
                    "date": p.date.isoformat(),
                    "note": p.note,
                }
                for p in self.postponed
            ],
        }
        optional = ("closed_days", "week_capacities", "postponed")
        return {k: v for k, v in d.items() if v or k not in optional}


# ---- fixtures and schedules ----------------------------------------------------------


@dataclass(frozen=True)
class Game:
    """One league game: `home` hosts `away` in league week `week` (0-based)."""

    week: int
    home: str
    away: str


@dataclass(frozen=True)
class Fixture:
    """Games per week without days (Stage B result, or a real fixture).

    Games against `BYE` are not listed (a team without a game in a week has a bye).
    `design` and `seed` record what produced the fixture ("" / None for real fixtures).
    """

    games: tuple[Game, ...]
    design: str = ""
    seed: int | None = None

    def games_of_week(self, w: int) -> tuple[Game, ...]:
        return tuple(g for g in self.games if g.week == w)

    def to_dict(self) -> dict[str, Any]:
        return {
            "design": self.design,
            "seed": self.seed,
            "games": [{"week": g.week, "home": g.home, "away": g.away} for g in self.games],
        }


@dataclass(frozen=True)
class Schedule:
    """A fixture with the calendar date of every game (`dates[j]` is the date of
    `fixture.games[j]`).

    Penalties are computed from these dates only (docs/MODEL.md §2), so a model schedule
    (`from_days`) and a real fixture with postponed games (dates given directly) are
    scored by the same function.
    """

    fixture: Fixture
    dates: tuple[dt.date, ...]

    def __post_init__(self) -> None:
        if len(self.dates) != len(self.fixture.games):
            raise ValueError(f"{len(self.dates)} dates for {len(self.fixture.games)} games")

    @classmethod
    def from_days(cls, season: Season, fixture: Fixture, days: Sequence[str]) -> Schedule:
        """Schedule from the match day of every game: date = date(w(m), d(m))."""
        if len(days) != len(fixture.games):
            raise ValueError(f"{len(days)} days for {len(fixture.games)} games")
        return cls(
            fixture, tuple(season.date(g.week, d) for g, d in zip(fixture.games, days, strict=True))
        )

    @property
    def games(self) -> tuple[Game, ...]:
        return self.fixture.games

    def dated_games(self) -> tuple[tuple[Game, dt.date], ...]:
        return tuple(zip(self.fixture.games, self.dates, strict=True))

    def date_of(self, game: Game) -> dt.date:
        return self.dates[self.fixture.games.index(game)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "design": self.fixture.design,
            "seed": self.fixture.seed,
            "games": [
                {"week": g.week, "date": d.isoformat(), "home": g.home, "away": g.away}
                for g, d in self.dated_games()
            ],
        }


# ---- fairness report -----------------------------------------------------------------


@dataclass(frozen=True)
class TeamPenalty:
    """P_i = P_i^EU + P_i^L (docs/MODEL.md §2). Breaks are not a penalty (DECISIONS #26)."""

    eu: int = 0  # P_i^EU
    league: int = 0  # P_i^L

    @property
    def total(self) -> int:
        return self.eu + self.league


@dataclass(frozen=True)
class PenaltyItem:
    """One term of P_i (docs/MODEL.md §2), for explanations in the UI: team `team`'s
    league game `game` on `date` has `rest` days of rest where `required` are needed,
    costing `points` = φ(required − rest).

    kind "eu_after": rest after the European game on `other` (r_A^v); "eu_before": rest
    before the European game on `other` (r_B); "league": rest after the team's previous
    league game on `other` (r_L), counted at the later game.
    """

    team: str
    game: Game
    date: dt.date
    kind: str  # "eu_after" | "eu_before" | "league"
    other: dt.date
    rest: int
    required: int
    points: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "team": self.team,
            "week": self.game.week,
            "home": self.game.home,
            "away": self.game.away,
            "date": self.date.isoformat(),
            "kind": self.kind,
            "other": self.other.isoformat(),
            "rest": self.rest,
            "required": self.required,
            "points": self.points,
        }


@dataclass(frozen=True)
class Violation:
    """A hard-rule violation found in a schedule.

    kind: "two_games_one_date", "two_games_one_week", "europe_same_date", "capacity",
    "s3_stadium", "s2_pair", "big_spacing", "city_cap", or "off_week" (a game not on a
    match day of its week, e.g. a postponed real game; information, not a model error).
    """

    kind: str
    message: str
    teams: tuple[str, ...] = ()
    week: int | None = None  # 0-based
    date: dt.date | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "message": self.message,
            "teams": list(self.teams),
            "week": self.week,
            "date": None if self.date is None else self.date.isoformat(),
        }


INFO_KINDS: tuple[str, ...] = ("off_week",)


@dataclass(frozen=True)
class FairnessReport:
    """Per-team penalties (season team order), max_i P_i, Σ_i P_i, violations, and the
    breaks per team as a separate metric (not part of P_i, DECISIONS #26)."""

    penalties: tuple[tuple[str, TeamPenalty], ...]
    violations: tuple[Violation, ...] = ()
    breaks: tuple[tuple[str, int], ...] = ()  # breaks per team (season order)

    def of(self, team: str) -> TeamPenalty:
        return dict(self.penalties)[team]

    def breaks_of(self, team: str) -> int:
        return dict(self.breaks)[team]

    @property
    def total_breaks(self) -> int:
        return sum(b for _, b in self.breaks)

    @property
    def max(self) -> int:
        return max((p.total for _, p in self.penalties), default=0)

    @property
    def total(self) -> int:
        return sum(p.total for _, p in self.penalties)

    @property
    def teams_with_penalty(self) -> tuple[str, ...]:
        return tuple(t for t, p in self.penalties if p.total > 0)

    @property
    def hard_violations(self) -> tuple[Violation, ...]:
        return tuple(v for v in self.violations if v.kind not in INFO_KINDS)

    @property
    def feasible(self) -> bool:
        """True iff no hard rule is violated (off-week games do not count)."""
        return not self.hard_violations

    def key(self) -> tuple[int, int]:
        """Lexicographic fairness key (max_i P_i, Σ_i P_i): smaller is better."""
        return (self.max, self.total)

    def to_dict(self) -> dict[str, Any]:
        return {
            "max": self.max,
            "total": self.total,
            "teams_with_penalty": list(self.teams_with_penalty),
            "feasible": self.feasible,
            "total_breaks": self.total_breaks,
            "teams": {
                t: {
                    "eu": p.eu,
                    "league": p.league,
                    "total": p.total,
                    "breaks": dict(self.breaks).get(t, 0),
                }
                for t, p in self.penalties
            },
            "violations": [v.to_dict() for v in self.violations],
        }
