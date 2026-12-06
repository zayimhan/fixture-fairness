"""Team classes for the draw design (docs/MODEL.md §1, §4).

* BYE padding: an odd number of teams gets the dummy team `BYE` (n becomes even).
* Shared stadiums (derived, never entered; docs/DECISIONS.md #11): teams whose stadium
  names have the same `name_key`. S_2 = stadiums of exactly two teams (handled in the
  draw by complementary slots), S_3 = stadiums of three or more teams (handled on match
  days).
* Team classes: teams with the same membership signature (big?, city group, S_2 pair)
  form a class k with n_k teams. `BYE` is a class of its own.
* S_2 pairs: if both teams of a pair have the same other memberships (big?, city group),
  they form ONE class of size 2 with the constraint a_{k,p} = a_{k,comp(p)}: the class
  holds two complementary slots and the draw decides which team gets which. Only if
  their other memberships differ are they split into two classes k1, k2 with
  a_{k1,p} = a_{k2,comp(p)} (docs/MODEL.md §4).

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
    pair: int | None  # index into s2_pairs(season), if the class belongs to an S_2 pair
    is_bye: bool = False
    side: str | None = None  # "ab": both teams of the pair (joint class); "a" / "b": one side

    @property
    def size(self) -> int:
        return len(self.teams)


def team_classes(season: Season) -> tuple[TeamClass, ...]:
    """Partition of the padded teams into draw classes (docs/MODEL.md §4)."""
    big = set(season.big_teams)
    city_of = {t: g.name for g in season.city_groups for t in g.teams}

    # pair membership of each S_2 team: (pair index, side); side "ab" = joint class
    pair_of: dict[str, tuple[int, str]] = {}
    for k, (a, b) in enumerate(s2_pairs(season)):
        joint = (a in big, city_of.get(a)) == (b in big, city_of.get(b))
        pair_of[a] = (k, "ab" if joint else "a")
        pair_of[b] = (k, "ab" if joint else "b")

    members: dict[tuple, list[str]] = {}
    for t in padded_teams(season):
        signature = (t == BYE, t in big, city_of.get(t), pair_of.get(t))
        members.setdefault(signature, []).append(t)

    def order(sig: tuple) -> tuple:
        is_bye, is_big, city, pair = sig
        return (is_bye, not is_big, city is None, city or "", pair is not None, pair or (0, ""))

    classes = []
    for sig in sorted(members, key=order):
        is_bye, is_big, city, pair = sig
        parts = (["BYE"] if is_bye else []) + (["big"] if is_big else []) + ([city] if city else [])
        if pair is not None:
            parts.append(f"pair{pair[0] + 1}" + ("" if pair[1] == "ab" else pair[1]))
        classes.append(
            TeamClass(
                name="+".join(parts) or "other",
                teams=tuple(members[sig]),
                is_big=is_big,
                city=city,
                pair=None if pair is None else pair[0],
                is_bye=is_bye,
                side=None if pair is None else pair[1],
            )
        )
    return tuple(classes)


def class_index(classes: tuple[TeamClass, ...]) -> dict[str, int]:
    """Team -> index k of its class."""
    return {t: k for k, c in enumerate(classes) for t in c.teams}


def pair_classes(season: Season, classes: tuple[TeamClass, ...]) -> tuple[tuple[int, int], ...]:
    """(k1, k2) class indices of the two teams of every S_2 pair, in s2_pairs order.

    k1 == k2 for a joint class (constraint a_{k,p} = a_{k,comp(p)}); otherwise the
    constraint is a_{k1,p} = a_{k2,comp(p)}.
    """
    idx = class_index(classes)
    return tuple((idx[a], idx[b]) for a, b in s2_pairs(season))
