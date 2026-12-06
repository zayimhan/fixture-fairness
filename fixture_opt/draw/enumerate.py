"""Exhaustive Stage A check for small instances (docs/MODEL.md §10).

Enumerates every slot layout (assignment of classes to slots with the class sizes n_k,
n! / Π n_k! of them) and keeps those whose fixture satisfies the design's rules. The
check does **not** use the ILP rows: it places one representative assignment of the
teams on the layout and calls `fairness.fixture_violations` (an independent oracle).
Teams of one class are interchangeable for the rules, so one representative suffices.

For even n the enumerated set equals the ILP's feasible set. With BYE (odd n) the ILP
also applies big-team spacing to the BYE slot (MODEL §4), so the enumerated set may be
larger; tests use even n.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from math import factorial

from ..domain import Season
from ..fairness import fixture_violations
from .design_ilp import DrawDesign, Layout
from .lottery import fixture_from_slots


def all_layouts(sizes: tuple[int, ...]) -> Iterator[Layout]:
    """Every sequence with class k appearing sizes[k] times (distinct permutations)."""
    n = sum(sizes)
    left = list(sizes)
    current: list[int] = []

    def rec() -> Iterator[Layout]:
        if len(current) == n:
            yield tuple(current)
            return
        for k, m in enumerate(left):
            if m:
                left[k] -= 1
                current.append(k)
                yield from rec()
                current.pop()
                left[k] += 1

    yield from rec()


def layout_is_feasible(season: Season, design: DrawDesign, layout: Layout) -> bool:
    """True iff the representative fixture of the layout violates none of the rules."""
    slot_of: dict[str, int] = {}
    for k, c in enumerate(design.classes):
        slots = [p for p, kk in enumerate(layout) if kk == k]
        slot_of.update(zip(c.teams, slots, strict=True))
    fixture = fixture_from_slots(season, design.order, slot_of)
    return not fixture_violations(season, fixture, design.rules)


def feasible_layouts(season: Season, design: DrawDesign, limit: int = 2_000_000) -> list[Layout]:
    """All feasible layouts of `design` (raises if there are more than `limit` candidates)."""
    sizes = tuple(c.size for c in design.classes)
    total = _multinomial(sizes)
    if total > limit:
        raise ValueError(f"{total} layouts to enumerate, limit {limit}")
    return [lay for lay in all_layouts(sizes) if layout_is_feasible(season, design, lay)]


def best_layout(
    layouts: list[Layout], weights: Mapping[tuple[int, int], float]
) -> tuple[Layout, float]:
    """Layout maximising Σ w_{kp} a_{kp} over an enumerated set (ILP check)."""

    def value(lay: Layout) -> float:
        return sum(weights[k, p] for p, k in enumerate(lay))

    best = max(layouts, key=value)
    return best, value(best)


def _multinomial(sizes: tuple[int, ...]) -> int:
    out = factorial(sum(sizes))
    for m in sizes:
        out //= factorial(m)
    return out
