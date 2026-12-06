"""Team classes for the draw design (docs/MODEL.md §1, §4).

* BYE padding: an odd number of teams gets the dummy team `BYE` (n becomes even).
* Shared stadiums (derived, never entered; docs/DECISIONS.md #11): teams whose stadium
  names have the same `name_key`. S_2 = stadiums of exactly two teams (handled in the
  draw: never both at home in one week), S_3 = stadiums of three or more teams (handled on match
  days).
* Draw rules (`DrawRules`) of the designs: D0 none, D1 big-team spacing, D2/D3 big-team
  spacing + city home cap + S_2 pairs. Classes depend on the rules: D0 one class with
  all padded teams, D1 big / non-big, D2 the full signature.
* Team classes (D2): teams with the same membership signature (big?, city group, S_2
  pair) form a class k with n_k teams. `BYE` is a class of its own.
* S_2 pairs: if both teams of a pair have the same other memberships (big?, city group),
  they form ONE class of size 2 and the draw decides which team gets which of its two
  slots. Only if their other memberships differ are they split into two classes k1, k2.
  Either way Stage A keeps at most one of the two slots at home per week (MODEL §4).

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
class DrawRules:
    """Draw-level hard rules guaranteed by a design (docs/MODEL.md §4)."""

    big_spacing: bool = True
    city_cap: bool = True
    s2_pairs: bool = True

    @property
    def any(self) -> bool:
        return self.big_spacing or self.city_cap or self.s2_pairs


RULES: dict[str, DrawRules] = {
    "D0": DrawRules(big_spacing=False, city_cap=False, s2_pairs=False),
    "D1": DrawRules(big_spacing=True, city_cap=False, s2_pairs=False),
    "D2": DrawRules(),
    "D3": DrawRules(),
}
ALL_RULES = RULES["D2"]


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


def team_classes(season: Season, rules: DrawRules = ALL_RULES) -> tuple[TeamClass, ...]:
    """Partition of the padded teams into draw classes for `rules` (docs/MODEL.md §4).

    A team's signature contains only what the active rules need: big? (big spacing),
    city group (city cap), S_2 pair (S_2 rule), and BYE as its own class when the city
    cap or the S_2 rule is active. So D0 gives one class, D1 big / non-big, D2 the full
    signature.
    """
    big = set(season.big_teams) if rules.big_spacing else set()
    city_of = {t: g.name for g in season.city_groups for t in g.teams} if rules.city_cap else {}
    bye_apart = rules.city_cap or rules.s2_pairs

    # pair membership of each S_2 team: (pair index, side); side "ab" = joint class
    pair_of: dict[str, tuple[int, str]] = {}
    if rules.s2_pairs:
        for k, (a, b) in enumerate(s2_pairs(season)):
            joint = (a in big, city_of.get(a)) == (b in big, city_of.get(b))
            pair_of[a] = (k, "ab" if joint else "a")
            pair_of[b] = (k, "ab" if joint else "b")

    members: dict[tuple, list[str]] = {}
    for t in padded_teams(season):
        signature = (bye_apart and t == BYE, t in big, city_of.get(t), pair_of.get(t))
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
        default = "all" if not rules.any else "non-big" if not bye_apart else "other"
        classes.append(
            TeamClass(
                name="+".join(parts) or default,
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

    k1 == k2 for a joint class (Stage A: Σ_{p home in w} a_{k,p} ≤ 1); otherwise
    Σ_{p home in w} (a_{k1,p} + a_{k2,p}) ≤ 1, for every week w.
    """
    idx = class_index(classes)
    return tuple(
        (idx[a], idx[b])
        for k, (a, b) in enumerate(s2_pairs(season))
        if any(c.pair == k for c in classes)
    )
