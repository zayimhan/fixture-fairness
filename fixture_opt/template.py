"""Circle (Berger) template for n even: opponent slot opp(p, w), venue home(p, w),
complementary slot comp(p), breaks, and round orders π (docs/MODEL.md §3).

Indices are 0-based here: slots p ∈ {0..n−1} (model: 1..n), rounds and weeks
w ∈ {0..n−2} (model: 1..n−1).

Construction: slot 0 is fixed, slots 1..n−1 sit on a circle that turns by one position
per round. In every round the slot at circle position k plays the slot at position
n−1−k. Venues: the game of the fixed slot alternates (home in even rounds), the other
games alternate with k (position k at home for odd k). This gives the minimum n − 2
breaks and every slot p has a complementary slot comp(p) with the opposite venue in
every round; both properties are checked by `check_template` and by the tests for every
even n in 4..30.

A **round order** π is a permutation of the rounds: week w plays round π(w).
`Template.reorder(π)` returns the template seen week by week; opponents and complements
do not change, breaks and adjacency of rounds do.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class Template:
    """A single round robin on n slots, week by week.

    `opp[w][p]` is the opponent slot of p in week w, `home[w][p]` is 1 if p is at home,
    `comp[p]` the complementary slot of p, `order[w]` the template round played in week w.
    """

    n: int
    opp: tuple[tuple[int, ...], ...]
    home: tuple[tuple[int, ...], ...]
    comp: tuple[int, ...]
    order: tuple[int, ...]

    @property
    def n_weeks(self) -> int:
        return self.n - 1

    def reorder(self, order: Sequence[int]) -> Template:
        """Template for round order π = `order` (week w plays round π(w)) of the base rounds."""
        order = tuple(order)
        check_order(order, self.n)
        base = circle_template(self.n)
        return Template(
            n=self.n,
            opp=tuple(base.opp[r] for r in order),
            home=tuple(base.home[r] for r in order),
            comp=self.comp,
            order=order,
        )

    def slot_breaks(self) -> tuple[int, ...]:
        """Breaks per slot: weeks w with the same venue in w and w+1."""
        return tuple(
            sum(self.home[w][p] == self.home[w + 1][p] for w in range(self.n_weeks - 1))
            for p in range(self.n)
        )

    def breaks(self) -> int:
        """Total number of breaks of all slots."""
        return sum(self.slot_breaks())

    def slot_games(self) -> tuple[tuple[int, int, int], ...]:
        """All games as (week, home slot, away slot), week by week, home slot ascending."""
        return tuple(
            (w, p, self.opp[w][p])
            for w in range(self.n_weeks)
            for p in range(self.n)
            if self.home[w][p]
        )


def identity_order(n: int) -> tuple[int, ...]:
    """The standard round order π(w) = w."""
    return tuple(range(n - 1))


def check_order(order: Sequence[int], n: int) -> None:
    """Raise ValueError if `order` is not a permutation of the n − 1 rounds."""
    if sorted(order) != list(range(n - 1)):
        raise ValueError(f"round order must be a permutation of 0..{n - 2}, got {list(order)}")


@cache
def circle_template(n: int) -> Template:
    """Circle-method template for an even n ≥ 4 in the identity round order."""
    if n < 4 or n % 2:
        raise ValueError("circle_template needs an even n ≥ 4 (odd leagues get a BYE slot)")
    opp_rows, home_rows = [], []
    circle = list(range(n))  # circle[0] is the fixed slot
    for r in range(n - 1):
        opp, home = [-1] * n, [0] * n
        for k in range(n // 2):
            a, b = circle[k], circle[n - 1 - k]
            a_home = r % 2 == 0 if k == 0 else k % 2 == 1
            h, g = (a, b) if a_home else (b, a)
            opp[h], opp[g] = g, h
            home[h] = 1
        opp_rows.append(tuple(opp))
        home_rows.append(tuple(home))
        circle = [circle[0], circle[-1], *circle[1:-1]]  # turn the circle by one position

    comp = tuple(
        next(
            q
            for q in range(n)
            if q != p and all(home_rows[r][p] != home_rows[r][q] for r in range(n - 1))
        )
        for p in range(n)
    )
    t = Template(n, tuple(opp_rows), tuple(home_rows), comp, identity_order(n))
    check_template(t)
    return t


def check_template(t: Template) -> None:
    """Raise AssertionError unless t is a single round robin with the MODEL §3 properties:
    a perfect matching with one home team per game in every week, every pair meets once,
    n − 2 breaks in the identity order, and comp is an involution with opposite venues."""
    n = t.n
    for w in range(t.n_weeks):
        opp, home = t.opp[w], t.home[w]
        assert sorted(opp) == list(range(n)), f"week {w} is not a perfect matching"
        for p in range(n):
            q = opp[p]
            assert q != p and opp[q] == p, f"week {w}: slot {p} is not matched"
            assert home[p] + home[q] == 1, f"week {w}: exactly one of {p}, {q} is at home"
    for p in range(n):
        met = sorted(t.opp[w][p] for w in range(t.n_weeks))
        assert met == [q for q in range(n) if q != p], f"slot {p} does not meet every slot once"
    if t.order == identity_order(n):
        assert t.breaks() == n - 2, f"expected {n - 2} breaks, got {t.breaks()}"
    for p in range(n):
        q = t.comp[p]
        assert q != p and t.comp[q] == p, f"comp is not an involution at slot {p}"
        assert all(t.home[w][p] != t.home[w][q] for w in range(t.n_weeks))
