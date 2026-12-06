"""Domain value objects (frozen dataclasses), docs/ARCHITECTURE.md §4.

Notation of docs/MODEL.md §1: teams T, league weeks W (stored 0-based here: week w of
the model is index w − 1), match days D = (d_1, …, d_K) with capacities C_d, big teams
B, city groups G with caps c_g, one stadium σ(i) per team, European games E_i.

`Game`, `Fixture`, `Schedule` and `FairnessReport` are added with the stages that
produce them (steps 2–3). Lowest layer: imports nothing from the rest of the package.
"""

from __future__ import annotations

import datetime as dt
import unicodedata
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
class Season:
    """A validated season (built by `fixture_opt.inputs.load`, never by hand in the models).

    `weeks[w]` is the date of the first match day of week w (0-based); the match days of a
    week are `match_days` in calendar order, so day d of week w is on `date(w, d)`.
    """

    name: str
    teams: tuple[Team, ...]
    big_teams: tuple[str, ...]
    city_groups: tuple[CityGroup, ...]
    match_days: tuple[MatchDay, ...]
    weeks: tuple[dt.date, ...]
    europe: tuple[EuropeGame, ...] = ()
    league: str = ""
    _stadium: dict[str, str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_stadium", {t.name: t.stadium for t in self.teams})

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

    def capacity(self, day: str) -> int:
        return next(m.capacity for m in self.match_days if m.day == day)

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
        """JSON-safe dict in the season-file layout (docs/INPUT_SCHEMA.md); dates as ISO."""
        return {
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
        }
