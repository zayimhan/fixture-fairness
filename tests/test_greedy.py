"""Greedy baselines C0, C0-prio, C0-fair (docs/MODEL.md §7).

A hand-built week shows the game order and the day rules; on synth-18-hard D2 draws every
baseline gives a schedule that keeps the hard day rules and whose reported max / total
equal `fairness.penalties`, and C1 is never worse on max_i P_i.
"""

import dataclasses
import datetime as dt
from functools import cache
from pathlib import Path

import pytest

from fixture_opt import api
from fixture_opt.days.data import day_data
from fixture_opt.days.greedy import GREEDY_METHODS, greedy_days
from fixture_opt.domain import Fixture, Game
from fixture_opt.fairness import penalties
from fixture_opt.inputs.load import season_from_dict

ROOT = Path(__file__).resolve().parents[1]


def four_teams(fri_capacity: int):
    start = dt.date(2025, 8, 8)  # a Friday
    return season_from_dict(
        {
            "name": "hand",
            "teams": [{"name": t, "stadium": f"S{t}"} for t in "ABCD"],
            "match_days": [
                {"day": "Fri", "capacity": fri_capacity},
                {"day": "Sat", "capacity": 2},
                {"day": "Sun", "capacity": 2},
            ],
            "weeks": [start + dt.timedelta(days=7 * w) for w in range(3)],
            "europe": [],
        }
    )


# games m: 0 A-B, 1 C-D (week 1); 2 B-D, 3 A-C (week 2). eu[m][d] = (c^EU home, c^EU away)
GAMES = (Game(0, "A", "B"), Game(0, "C", "D"), Game(1, "B", "D"), Game(1, "A", "C"))
EU = (
    ((3, 0),) * 3,  # A pays 3 whatever the day → A_A = 3 after week 1
    ((0, 0),) * 3,
    ((1, 0), (2, 0), (2, 0)),  # B-D: no zero-cost day
    ((0, 2), (1, 0), (1, 1)),  # A-C: no zero-cost day; Sat is cheapest, Fri spares A
)


def hand_choice(method: str, fri_capacity: int) -> list[int]:
    s = four_teams(fri_capacity)
    data = dataclasses.replace(day_data(s, Fixture(GAMES)), eu=EU, pairs=())
    choice, fallbacks = greedy_days(data, method)
    assert not fallbacks
    return choice


def test_fair_orders_by_accumulated_penalty_and_spares_the_worst_team():
    """Fri holds one game. Week 2: both games have no zero-cost day; C0 and C0-prio keep
    fixture order (B-D takes Fri), C0-fair places A-C first (A_A = 3) on Fri, where
    max(A_A + 0, A_C + 2) = 3 beats Sat's max(3 + 1, 0) = 4."""
    FRI, SAT = 0, 1
    for method in ("C0", "C0-prio"):
        assert hand_choice(method, 1)[2:] == [FRI, SAT]
    assert hand_choice("C0-fair", 1)[2:] == [SAT, FRI]
    # with room on Friday the fair day rule alone decides: C0 takes the cheaper Sat
    assert hand_choice("C0", 2)[3] == SAT and hand_choice("C0-fair", 2)[3] == FRI


def test_prio_places_the_constrained_game_first():
    """A plays a European home game on Mon 2025-08-11 (r_B = 3): for A-B only Fri is free
    of cost (Sat φ(1) = 1, Sun φ(2) = 3). Fri holds one game and C-D comes first in the
    fixture: C0 gives Fri to C-D, C0-prio and C0-fair give it to A-B."""
    s = season_from_dict(
        {
            **four_teams(1).to_dict(),
            "europe": [
                {"team": "A", "date": dt.date(2025, 8, 11), "venue": "home", "competition": "UEL"}
            ],
        }
    )
    f = Fixture((Game(0, "C", "D"), Game(0, "A", "B")))
    for method, a_total in (("C0", 1), ("C0-prio", 0), ("C0-fair", 0)):
        a = api.assign_days(s, f, method)
        assert a.method == method
        assert penalties(s, a.schedule).of("A").total == a_total


@cache
def hard():
    s = api.load_season(ROOT / "seasons" / "synth-18-hard" / "season.yaml")
    d = api.design_draw(s, "D2")
    return s, [api.run_draw(s, d, k) for k in range(5)]


@pytest.mark.parametrize("k", range(5))
def test_baselines_keep_hard_rules_and_c1_is_never_worse(k):
    s, fixtures = hard()
    f = fixtures[k]
    c1 = api.assign_days(s, f, "C1")
    for method in GREEDY_METHODS:
        a = api.assign_days(s, f, method)
        report = penalties(s, a.schedule)
        assert not a.hard_fallbacks and report.feasible, report.hard_violations
        assert (a.z_star, a.total) == (report.max, report.total)
        assert c1.z_star <= a.z_star


def test_unknown_greedy_method():
    s, fixtures = hard()
    with pytest.raises(ValueError):
        greedy_days(day_data(s, fixtures[0]), "C0-best")
