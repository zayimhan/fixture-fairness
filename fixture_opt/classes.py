"""Team classes for the draw design (docs/MODEL.md §1, §4).

* BYE padding: an odd number of teams gets the dummy team `BYE` (n becomes even).
* Shared stadiums (derived, never entered; docs/DECISIONS.md #11): teams whose stadium
  names have the same `name_key`. S_2 = stadiums of exactly two teams (handled in the
  draw by complementary slots), S_3 = stadiums of three or more teams (handled on match
  days).
* Team classes: teams with the same membership signature (big?, city group, S_2 pair)
  form a class k with n_k teams. The two teams of an S_2 pair are split into their own
  classes so the pair constraint a_{k1,p} = a_{k2,comp(p)} can be written. `BYE` is a
  class of its own.

Class order and team order inside a class are deterministic (season order), so slot
reservations and draws are reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass

from .domain import Season, name_key

BYE = "BYE"


def padded_teams(season: Season) -> tuple[str, ...]:
    """Team names of the template: the season's teams, plus `BYE` if their number is odd."""
    names = season.team_names
    return names + (BYE,) if len(names) % 2 else names


def stadium_groups(season: Season) -> dict[str, tuple[str, ...]]:
    """Stadiums used by two or more teams: stadium name (first spelling) -> teams."""
    by_key: dict[str, list[str]] = {}
    spelling: dict[str, str] = {}
    for t in season.teams:
        k = name_key(t.stadium)
        spelling.setdefault(k, t.stadium)
        by_key.setdefault(k, []).append(t.name)
    return {spelling[k]: tuple(ts) for k, ts in by_key.items() if len(ts) >= 2}


def s2_pairs(season: Season) -> tuple[tuple[str, str], ...]:
    """S_2: pairs of teams that share a stadium with no other team (draw level)."""
    return tuple((ts[0], ts[1]) for ts in stadium_groups(season).values() if len(ts) == 2)


def s3_stadiums(season: Season) -> dict[str, tuple[str, ...]]:
    """S_3: stadiums shared by three or more teams (match-day level)."""
    return {s: ts for s, ts in stadium_groups(season).items() if len(ts) >= 3}


@dataclass(frozen=True)
class TeamClass:
    """Class k of the draw design: n_k = len(teams) teams with the same signature."""

    name: str
    teams: tuple[str, ...]
    is_big: bool
    city: str | None  # city group name, if any
    pair: int | None  # index into s2_pairs(season), if the class is one side of an S_2 pair
    is_bye: bool = False

    @property
    def size(self) -> int:
        return len(self.teams)


def team_classes(season: Season) -> tuple[TeamClass, ...]:
    """Partition of the padded teams into draw classes (docs/MODEL.md §4)."""
    big = set(season.big_teams)
    city_of = {t: g.name for g in season.city_groups for t in g.teams}
    side_of = {
        t: (k, side) for k, pair in enumerate(s2_pairs(season)) for side, t in enumerate(pair)
    }

    members: dict[tuple, list[str]] = {}
    for t in padded_teams(season):
        is_bye = t == BYE
        pair = side_of.get(t)
        signature = (is_bye, t in big, city_of.get(t), pair)
        members.setdefault(signature, []).append(t)

    def order(sig: tuple) -> tuple:
        is_bye, is_big, city, pair = sig
        return (is_bye, not is_big, city is None, city or "", pair is not None, pair or (0, 0))

    classes = []
    for sig in sorted(members, key=order):
        is_bye, is_big, city, pair = sig
        parts = (["BYE"] if is_bye else []) + (["big"] if is_big else []) + ([city] if city else [])
        if pair is not None:
            parts.append(f"pair{pair[0] + 1}{'ab'[pair[1]]}")
        classes.append(
            TeamClass(
                "+".join(parts) or "other",
                tuple(members[sig]),
                is_big,
                city,
                None if pair is None else pair[0],
                is_bye,
            )
        )
    return tuple(classes)


def class_index(classes: tuple[TeamClass, ...]) -> dict[str, int]:
    """Team -> index k of its class."""
    return {t: k for k, c in enumerate(classes) for t in c.teams}


def pair_classes(season: Season, classes: tuple[TeamClass, ...]) -> tuple[tuple[int, int], ...]:
    """(k1, k2) class indices of the two sides of every S_2 pair, in s2_pairs order."""
    idx = class_index(classes)
    return tuple((idx[a], idx[b]) for a, b in s2_pairs(season))
