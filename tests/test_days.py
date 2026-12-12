"""Stage C: C0 greedy, C1 lexicographic ILP, C1-sum; weak and strong (docs/MODEL.md §7).

Default linearisation: weak (DECISIONS #28); strong must give the same Z* and Σ P.
Normal suite: 20 draws of synth-18 (D2) and 5 of synth-18-hard, strong compared on all of
them; `slow`: 50 draws of synth-18 with the LP bounds of weak vs strong (printed, for the
paper), and the step 4b criteria on 20 draws of synth-18-hard.
"""

import dataclasses
import datetime as dt
import json
from functools import cache
from pathlib import Path

import pytest

from fixture_opt.days import ilp
from fixture_opt.days.data import day_data
from fixture_opt.days.greedy import assign_greedy
from fixture_opt.days.ilp import DEFAULT_LINEARISATION, assign_ilp, lp_bound
from fixture_opt.domain import Fixture, Game, weekday_offset
from fixture_opt.draw.design_ilp import design_draw
from fixture_opt.draw.lottery import draws
from fixture_opt.fairness import fixture_breaks, penalties
from fixture_opt.inputs.load import load_season, season_from_dict

ROOT = Path(__file__).resolve().parents[1]
N_NORMAL, N_SLOW = 20, 50


@cache
def synth18():
    return load_season(ROOT / "seasons" / "synth-18" / "season.yaml")


@cache
def fixtures(count: int) -> tuple[Fixture, ...]:
    s = synth18()
    return tuple(r.fixture for r in draws(s, design_draw(s, "D2"), range(count)))


@cache
def solved(k: int, method: str, linearisation: str = DEFAULT_LINEARISATION):
    s, f = synth18(), fixtures(N_SLOW if k >= N_NORMAL else N_NORMAL)[k]
    if method == "C0":
        return assign_greedy(s, f)
    return assign_ilp(s, f, method, linearisation)


def check_draw(k: int) -> None:
    s = synth18()
    c0, c1, c1sum = solved(k, "C0"), solved(k, "C1"), solved(k, "C1-sum")
    for a in (c1, c1sum):
        assert a.feasible and a.steps[-1].status == "optimal"
        report = penalties(s, a.schedule)
        assert (a.z_star, a.total) == (report.max, report.total)  # model = fairness
        assert report.feasible, report.hard_violations
    assert c1.z_proven and c1.steps[0].name == "max"
    report0 = penalties(s, c0.schedule)
    assert (c0.z_star, c0.total) == (report0.max, report0.total)
    assert c1.z_star <= c0.z_star
    assert c1.z_star <= c1sum.z_star
    assert c1sum.total <= c1.total
    strong = solved(k, "C1", "strong")
    assert strong.z_proven and (strong.z_star, strong.total) == (c1.z_star, c1.total)
    assert penalties(s, strong.schedule).feasible


@pytest.mark.parametrize("k", range(N_NORMAL))
def test_c1_on_synth_18_draws(k):
    check_draw(k)


@pytest.mark.slow
def test_c1_on_50_draws_and_lp_bounds():
    for k in range(N_SLOW):
        check_draw(k)
    s = synth18()
    print("\nLP relaxation bounds on synth-18 D2 draws (weak / strong):")
    for k in range(5):
        f = fixtures(N_SLOW)[k]
        b = {
            (lin, obj): lp_bound(s, f, lin, obj)
            for lin in ("weak", "strong")
            for obj in ("max", "total")
        }
        c1 = solved(k, "C1")
        c1sum = solved(k, "C1-sum")
        print(
            f"draw {k}: step 1 (max) LP {b['weak', 'max']:.3f} / {b['strong', 'max']:.3f}, "
            f"integer {c1.z_star}; total LP {b['weak', 'total']:.3f} / "
            f"{b['strong', 'total']:.3f}, integer {c1sum.total}; "
            f"breaks {sum(fixture_breaks(s, f).values())}"
        )
        assert b["weak", "max"] <= b["strong", "max"] + 1e-6 <= c1.z_star + 1e-6
        assert b["weak", "total"] <= b["strong", "total"] + 1e-6 <= c1sum.total + 1e-6


# ---- small hand-made seasons --------------------------------------------------------------


def small_season(teams=("A", "B", "C", "D"), europe=(), stadium=None, days=None):
    stadium = stadium or {}
    days = days or [("Fri", 1), ("Sat", 2), ("Sun", 2), ("Mon", 2)]
    n = len(teams) + len(teams) % 2
    start = dt.date(2025, 8, 8) + dt.timedelta(days=weekday_offset("Fri", days[0][0]))
    return season_from_dict(
        {
            "name": "small",
            "teams": [{"name": t, "stadium": stadium.get(t, f"S{t}")} for t in teams],
            "match_days": [{"day": d, "capacity": c} for d, c in days],
            "weeks": [start + dt.timedelta(days=7 * w) for w in range(n - 1)],
            "europe": [
                {"team": t, "date": e, "venue": v, "competition": "UEL"} for t, e, v in europe
            ],
        }
    )


def test_c0_and_c1_avoid_short_rest_after_european_game():
    """A: UEL home Thu 2025-08-14. Week 2 game A–B on Fri costs φ(2) = 3, Sat φ(1) = 1,
    Sun 0 → both methods pick Sunday (week 1 games on Sat: no league-rest cost)."""
    s = small_season(europe=[("A", dt.date(2025, 8, 14), "home")])
    f = Fixture((Game(0, "C", "A"), Game(0, "D", "B"), Game(1, "A", "B"), Game(1, "C", "D")))
    for a in (assign_greedy(s, f), assign_ilp(s, f)):
        sched = a.schedule
        assert sched.date_of(Game(1, "A", "B")).strftime("%a") in ("Sun", "Mon")
        assert penalties(s, sched).of("A").eu == 0
    assert assign_greedy(s, f).schedule.date_of(Game(1, "A", "B")) == dt.date(2025, 8, 17)


def test_game_without_allowed_day_is_reported():
    """A plays UEL on Sat and Sun of week 1, the only match days → A–B cannot be placed."""
    s = small_season(
        europe=[("A", dt.date(2025, 8, 9), "home"), ("A", dt.date(2025, 8, 10), "away")],
        days=[("Sat", 2), ("Sun", 2)],
    )
    f = Fixture((Game(0, "A", "B"), Game(0, "C", "D")))
    a = assign_ilp(s, f)
    assert not a.feasible and a.schedule is None
    assert "A–B (week 1) has no allowed match day" in a.reason
    assert "A plays UEL on Sat 2025-08-09" in a.reason
    g = assign_greedy(s, f)
    assert g.hard_fallbacks and not penalties(s, g.schedule).feasible


def test_reason_names_the_step_without_optimality_proof(monkeypatch):
    """Step 1 stopped early, step 2 proven: the result says so (z_proven alone did not)."""
    real = ilp.minimise_max

    def stopped(model, time_limit):
        step, info = real(model, time_limit)
        return (
            dataclasses.replace(step, status="time_limit"),
            dataclasses.replace(info, status="time_limit"),
        )

    s, f = synth18(), fixtures(N_NORMAL)[0]
    assert assign_ilp(s, f).reason == ""
    monkeypatch.setattr(ilp, "minimise_max", stopped)
    a = assign_ilp(s, f)
    assert a.feasible and not a.z_proven
    assert a.reason == "step 1 stopped before proving optimality"


def test_s3_stadium_hosts_once_per_date():
    """C, D, E share a stadium (S_3). Two of them at home in week 1 → different days;
    three at home with only two match days → infeasible, explained."""
    stadium = {"C": "Dome", "D": "Dome", "E": "Dome"}
    teams = ("A", "B", "C", "D", "E", "F")
    s = small_season(teams=teams, stadium=stadium, days=[("Sat", 3), ("Sun", 3)])
    f = Fixture((Game(0, "C", "A"), Game(0, "D", "B"), Game(0, "F", "E")))
    a = assign_ilp(s, f)
    assert a.feasible and penalties(s, a.schedule).feasible
    assert a.schedule.date_of(f.games[0]) != a.schedule.date_of(f.games[1])
    three = Fixture((Game(0, "C", "A"), Game(0, "D", "B"), Game(0, "E", "F")))
    bad = assign_ilp(s, three)
    assert not bad.feasible and "S_3" in bad.reason


def test_result_to_dict_is_json_safe():
    a = solved(0, "C1")
    data = json.loads(json.dumps(a.to_dict()))
    assert data["method"] == "C1" and data["linearisation"] == "weak"
    assert [st["name"] for st in data["steps"]] == ["max", "total"]
    assert len(data["schedule"]["games"]) == 153


def test_bad_arguments():
    s, f = synth18(), fixtures(N_NORMAL)[0]
    with pytest.raises(ValueError):
        assign_ilp(s, f, method="C2")
    with pytest.raises(ValueError):
        assign_ilp(s, f, linearisation="medium")


# ---- synth-18-hard (step 4b) --------------------------------------------------------------
# Before the absolute gap (DECISIONS #27) step 1 of the strong form often hit the time
# limit here; with gap_abs = 0.99 both forms prove the optimum in about a second.

N_HARD_NORMAL, N_HARD_SLOW = 5, 20


@cache
def hard_season():
    return load_season(ROOT / "seasons" / "synth-18-hard" / "season.yaml")


@cache
def hard_fixtures() -> tuple[Fixture, ...]:
    s = hard_season()
    return tuple(r.fixture for r in draws(s, design_draw(s, "D2"), range(N_HARD_SLOW)))


@cache
def hard_solved(k: int, method: str, linearisation: str = DEFAULT_LINEARISATION):
    s, f = hard_season(), hard_fixtures()[k]
    if method == "C0":
        return assign_greedy(s, f)
    return assign_ilp(s, f, method, linearisation, time_limit=120)


def check_hard_draw(k: int) -> None:
    s, f = hard_season(), hard_fixtures()[k]
    assert not day_data(s, f).blocked  # every game has an allowed day
    c0, c1, c1sum = (hard_solved(k, m) for m in ("C0", "C1", "C1-sum"))
    assert c1.z_proven
    for a in (c1, c1sum):
        report = penalties(s, a.schedule)
        assert (a.z_star, a.total) == (report.max, report.total)
        assert report.feasible
    assert c1.z_star <= c0.z_star and c1.z_star <= c1sum.z_star
    assert c1sum.total <= c1.total
    strong = hard_solved(k, "C1", "strong")
    assert strong.z_proven and (strong.z_star, strong.total) == (c1.z_star, c1.total)


@pytest.mark.parametrize("k", range(N_HARD_NORMAL))
def test_hard_season_draws(k):
    check_hard_draw(k)


@pytest.mark.slow
def test_hard_season_is_a_real_fairness_problem():
    """Done-when of step 4b on 20 D2 draws: no blocked game, max_i P_i under C1 takes at
    least two values, league-rest penalties occur under C0, C1 beats C0 on max_i P_i."""
    s = hard_season()
    for k in range(N_HARD_SLOW):
        check_hard_draw(k)
    c1_max = [hard_solved(k, "C1").z_star for k in range(N_HARD_SLOW)]
    c0 = [penalties(s, hard_solved(k, "C0").schedule) for k in range(N_HARD_SLOW)]
    assert len(set(c1_max)) >= 2
    assert any(p.league > 0 for r in c0 for _, p in r.penalties)
    assert sum(c1_max) < sum(r.max for r in c0)
