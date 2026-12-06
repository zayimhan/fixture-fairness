"""Calendar helpers (docs/MODEL.md §2): date(w, d) of match day d in league week w,
European rest cost c^EU and league rest cost ℓ between consecutive league games.

The cost helpers are shared by `fairness.py` and every optimisation model, so all
penalties have one definition (docs/ARCHITECTURE.md §2, rule 1). All costs depend on
dates only.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from .domain import EuropeGame, Season
from .params import DEFAULT_PARAMS, Params, phi


def date(season: Season, w: int, day: str) -> dt.date:
    """date(w, d): calendar date of match day `day` in league week w (0-based)."""
    return season.date(w, day)


def europe_games_of(season: Season, team: str) -> tuple[EuropeGame, ...]:
    """E_i: the European games of a team, in date order."""
    return tuple(e for e in season.europe if e.team == team)


def rest_eu(t: dt.date, e: EuropeGame, params: Params = DEFAULT_PARAMS) -> int:
    """rest_EU(t, e, v) for a league game on date t and the European game e = (e, v):

    φ(r_A^v − (t − e))  if 0 < t − e < r_A^v   (league after European)
    φ(r_B − (e − t))    if 0 < e − t < r_B     (league before European)
    0                   otherwise (a same-date game is a hard violation, not a penalty)
    """
    after = (t - e.date).days
    r_a = params.rest_after_eu(e.venue)
    if 0 < after < r_a:
        return phi(r_a - after)
    before = -after
    if 0 < before < params.rest_before_eu:
        return phi(params.rest_before_eu - before)
    return 0


def eu_cost(t: dt.date, europe: Iterable[EuropeGame], params: Params = DEFAULT_PARAMS) -> int:
    """c^EU: Σ_{(e,v) ∈ E_i} rest_EU(t, e, v) for one league game of team i on date t."""
    return sum(rest_eu(t, e, params) for e in europe)


def league_rest_cost(t1: dt.date, t2: dt.date, params: Params = DEFAULT_PARAMS) -> int:
    """ℓ = φ(max(0, r_L − (t2 − t1))) for two chronologically consecutive league games."""
    return phi(max(0, params.rest_league - (t2 - t1).days))


def break_cost(home1: bool, home2: bool, params: Params = DEFAULT_PARAMS) -> int:
    """β if a team has the same venue in two consecutive weeks, else 0."""
    return params.break_penalty if home1 == home2 else 0
