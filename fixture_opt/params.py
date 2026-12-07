"""Fixed model parameters (docs/MODEL.md §1, "Fixed parameters").

    r_A^home = 3   minimum days from a European home game to the next league game
    r_A^away = 4   minimum days from a European away game to the next league game
    r_B      = 3   minimum days from a league game to the next European game
    r_L      = 5   minimum days between two league games of the same team
    φ(k)     = k(k+1)/2   penalty for a rest that is k days short ("increasing" table;
                          the sensitivity analysis also uses "linear": φ(k) = k)

Breaks are not a penalty (docs/DECISIONS.md #26): they are counted and reported, so
there is no break weight. These are not user input (docs/DECISIONS.md #9); they are
varied only in the sensitivity analysis, by passing another `Params` object. Lowest
layer.
"""

from __future__ import annotations

from dataclasses import dataclass

PENALTY_TABLES = ("increasing", "linear")


def phi(k: int, table: str = "increasing") -> int:
    """Penalty φ(k) for a rest that is k days short: k(k+1)/2 ("increasing", default) or
    k ("linear", sensitivity analysis only); φ(k) = 0 for k ≤ 0."""
    if k <= 0:
        return 0
    return k * (k + 1) // 2 if table == "increasing" else k


@dataclass(frozen=True)
class Params:
    """Rest requirements (days) and penalty weights of docs/MODEL.md §1."""

    rest_after_eu_home: int = 3  # r_A^home
    rest_after_eu_away: int = 4  # r_A^away
    rest_before_eu: int = 3  # r_B
    rest_league: int = 5  # r_L
    penalty_table: str = "increasing"  # φ: "increasing" k(k+1)/2 or "linear" k

    def __post_init__(self) -> None:
        if self.penalty_table not in PENALTY_TABLES:
            raise ValueError(f"penalty_table must be one of {PENALTY_TABLES}")

    def phi(self, k: int) -> int:
        """φ(k) of this parameter set's penalty table."""
        return phi(k, self.penalty_table)

    def rest_after_eu(self, venue: str) -> int:
        """r_A^v for venue v ∈ {home, away}."""
        return self.rest_after_eu_home if venue == "home" else self.rest_after_eu_away


DEFAULT_PARAMS = Params()
