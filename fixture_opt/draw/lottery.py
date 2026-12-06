"""Stage B — the draw (docs/MODEL.md §6, docs/DECISIONS.md #25).

Draw k uses one generator rng = random.Random(k):

1. random layout: w_{kp} ~ U(0,1) from rng, Stage A ILP with objective
   max Σ w_{kp} a_{kp} → a random feasible slot layout (no ILP for a single class);
2. lottery inside classes: the teams of each class are shuffled over its slots with the
   same rng.

Slot p plays in week w the games of template round π(w); games against BYE are dropped.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass

from ..classes import BYE
from ..domain import Fixture, Game, Season
from ..template import circle_template
from .design_ilp import DesignModel, DrawDesign, Layout, build_model, random_weights, solve_layout


class InfeasibleDesign(ValueError):
    """Stage A has no feasible layout for this design (see `draw.diagnose`)."""


@dataclass(frozen=True)
class Draw:
    """Result of draw k: slot layout (class of every slot), slot of every team, fixture."""

    k: int
    layout: Layout
    slots: tuple[tuple[str, int], ...]  # (team, slot p), padded teams in season order
    fixture: Fixture

    def slot_of(self, team: str) -> int:
        return dict(self.slots)[team]


def draws(season: Season, design: DrawDesign, ks: Iterable[int]) -> list[Draw]:
    """Draws k ∈ ks (Stage A layout + Stage B lottery). The Stage A model is built once."""
    if not design.feasible:
        raise InfeasibleDesign(f"design {design.name} is infeasible for {season.name}")
    model = build_model(season, design.rules, design.order) if len(design.classes) > 1 else None
    out = []
    for k in ks:
        rng = random.Random(k)
        layout = _random_layout(model, design, rng)
        slot_of = team_slots(design, layout, rng)
        fixture = fixture_from_slots(season, design.order, slot_of, design.name, k)
        slots = tuple((t, slot_of[t]) for c in design.classes for t in c.teams)
        out.append(
            Draw(k, layout, tuple(sorted(slots, key=lambda x: _rank(season, x[0]))), fixture)
        )
    return out


def run_draw(season: Season, design: DrawDesign, k: int) -> Fixture:
    """Draw k of `design` (Stage B)."""
    return draws(season, design, [k])[0].fixture


def _random_layout(model: DesignModel | None, design: DrawDesign, rng: random.Random) -> Layout:
    if model is None:  # single class: the layout is unique
        return (0,) * len(design.classes[0].teams)
    layout, info = solve_layout(model, random_weights(model, rng))
    if layout is None:
        raise InfeasibleDesign(f"Stage A solve failed: {info.status}")
    return layout


def team_slots(design: DrawDesign, layout: Layout, rng: random.Random) -> dict[str, int]:
    """Shuffle the teams of each class (in class order) over the class's slots."""
    slot_of: dict[str, int] = {}
    for k, c in enumerate(design.classes):
        slots = [p for p, kk in enumerate(layout) if kk == k]
        teams = list(c.teams)
        rng.shuffle(teams)
        slot_of.update(zip(teams, slots, strict=True))
    return slot_of


def fixture_from_slots(
    season: Season, order: tuple[int, ...], slot_of: dict[str, int], design: str = "", seed=None
) -> Fixture:
    """Games of the template in round order π with team_of_slot; BYE games dropped."""
    team_of = {p: t for t, p in slot_of.items()}
    t = circle_template(season.n).reorder(order)
    games = tuple(
        Game(w, team_of[h], team_of[a])
        for w, h, a in t.slot_games()
        if BYE not in (team_of[h], team_of[a])
    )
    return Fixture(games, design=design, seed=seed)


def _rank(season: Season, team: str) -> int:
    names = season.team_names
    return names.index(team) if team in names else len(names)
