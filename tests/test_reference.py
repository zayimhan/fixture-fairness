"""R1 — no-draw reference model (docs/MODEL.md §9, DECISIONS #31).

synth-8 solves to optimality; its objective equals `fairness.penalties`, it breaks no
hard rule and keeps the template's break structure; on a harder 8-team variant (more
European teams, one game per match day) R1 is a bound for the best D2/C1 draw of a
sample. `slow`: synth-18-hard with a short time limit, warm-started from the best draw.
"""

import dataclasses
from functools import cache
from pathlib import Path

import pytest

from fixture_opt import api
from fixture_opt.fairness import fixture_breaks
from fixture_opt.synth import PRESETS, make_season

ROOT = Path(__file__).resolve().parents[1]


@cache
def synth8():
    return api.load_season(ROOT / "seasons" / "synth-8" / "season.yaml")


def synth8_hard_params():
    return dataclasses.replace(
        PRESETS["synth-8"],
        name="synth-8-hard",
        competitions=("UCL", "UCL", "UEL", "UECL"),
        europe_big=2,
        competition_days=(("UCL", ("Tue",)), ("UEL", ("Thu",)), ("UECL", ("Thu",))),
        match_days=(("Fri", 1), ("Sat", 1), ("Sun", 1), ("Mon", 1)),
        qualifier_weeks=2,
    )


@cache
def synth8_hard():
    """synth-8 with 4 European teams (UCL on Tuesday), 2 qualifier midweeks and one game
    per match day (Fri, Sat, Sun, Mon = 4 = n/2): rest penalties cannot all be avoided."""
    return make_season(synth8_hard_params())


@cache
def reference(name: str):
    season = {"synth-8": synth8, "synth-8-hard": synth8_hard}[name]()
    return api.solve_reference(season, time_limit=120)


@cache
def best_draw(name: str, draws: int = 20):
    season = {"synth-8": synth8, "synth-8-hard": synth8_hard}[name]()
    plans = [api.plan(season, draw_seed=k) for k in range(draws)]
    return min((p for p in plans if p.ok), key=lambda p: p.report.key())


def check_r1(season, r):
    assert r.feasible and r.proven_optimal
    assert [s.name for s in r.steps] == ["max", "total"]
    report = api.evaluate(season, r.schedule)
    assert (r.z_star, r.total) == (report.max, report.total)  # model = fairness
    assert report.feasible, report.hard_violations  # incl. the D2 draw rules
    assert not report.violations
    breaks = fixture_breaks(season, r.schedule.fixture)
    n = len(season.team_names)
    assert max(breaks.values()) <= 1 and sum(breaks.values()) == n - 2
    assert len(r.schedule.games) == n // 2 * season.n_weeks


def test_r1_on_synth_8():
    r = reference("synth-8")
    check_r1(synth8(), r)
    assert r.binaries > 1000 and r.constraints > 0
    assert all(s.gap == 0 for s in r.steps)


def test_r1_is_a_bound_for_the_draw():
    """Every D2 draw satisfies R1's constraints (same rules, n − 2 breaks, at most one per
    team), so R1's lexicographic optimum is ≤ the best D2/C1 schedule of any sample."""
    r = reference("synth-8-hard")
    check_r1(synth8_hard(), r)
    best = best_draw("synth-8-hard")
    breaks = fixture_breaks(synth8_hard(), best.fixture)
    assert max(breaks.values()) <= 1 and sum(breaks.values()) == 6  # D2 is R1-feasible
    assert r.z_star >= 1  # the instance is not trivial
    assert (r.z_star, r.total) <= (best.report.max, best.report.total)


def test_r1_warm_start_is_used():
    """Warm start from the best D2/C1 draw: CBC accepts it in step 1 with cost = its max."""
    best = best_draw("synth-8")
    r = api.solve_reference(synth8(), time_limit=120, warm_start=best.schedule)
    first = r.steps[0]
    assert first.warm_start_used and first.warm_start_objective == best.report.max
    assert r.steps[1].warm_start_used  # step 2 starts from the step 1 solution
    check_r1(synth8(), r)


@cache
def synth7_hard():
    """synth-8-hard with 7 teams: a BYE every week."""
    return make_season(dataclasses.replace(synth8_hard_params(), name="synth-7-hard", n_teams=7))


def test_r1_with_an_odd_number_of_teams():
    """Odd n: BYE is a template team of R1, so the (n+1)-team break structure holds, every
    D2 draw is R1-feasible (bound) and a D2/C1 schedule is accepted as a warm start."""
    season = synth7_hard()
    plans = [api.plan(season, draw_seed=k) for k in range(10)]
    best = min((p for p in plans if p.ok), key=lambda p: p.report.key())
    r = api.solve_reference(season, time_limit=120, warm_start=best.schedule)
    assert r.feasible and r.proven_optimal
    assert r.steps[0].warm_start_used and r.steps[0].warm_start_objective == best.report.max
    report = api.evaluate(season, r.schedule)
    assert (r.z_star, r.total) == (report.max, report.total)
    assert not report.violations
    assert len(r.schedule.games) == 3 * season.n_weeks  # one team rests every week
    rests = {
        t: season.n_weeks - sum(t in (g.home, g.away) for g in r.schedule.games)
        for t in season.team_names
    }
    assert set(rests.values()) == {1}  # every team has exactly one bye
    breaks = fixture_breaks(season, r.schedule.fixture)
    assert max(breaks.values()) <= 1 and sum(breaks.values()) <= 6  # ≤ (n+1) − 2
    assert (r.z_star, r.total) <= (best.report.max, best.report.total)


def test_bye_venues_rebuild_the_template_structure():
    """The warm start infers the venue of every game against BYE from a D2 schedule."""
    from fixture_opt.reference import bye_venues

    season = synth7_hard()
    p = api.plan(season, draw_seed=0)
    venues = bye_venues(season, p.schedule)
    assert len(venues) == season.n_weeks  # one team without a game per week
    assert {w for _, w in venues} == set(range(season.n_weeks))


@pytest.mark.slow
def test_r1_on_synth_18_hard():
    """Short time limit, warm start from the best of 20 D2/C1 draws (numbers for PLAN)."""
    season = api.load_season(ROOT / "seasons" / "synth-18-hard" / "season.yaml")
    plans = [api.plan(season, draw_seed=k) for k in range(20)]
    best = min(plans, key=lambda p: p.report.key())
    r = api.solve_reference(season, time_limit=120, warm_start=best.schedule)
    print(
        f"\nR1 synth-18-hard: {r.binaries} binaries, {r.variables} variables, "
        f"{r.constraints} constraints; best draw max {best.report.max}, "
        f"total {best.report.total}"
    )
    for s in r.steps:
        print(
            f"  step {s.name}: {s.status}, incumbent {s.incumbent}, bound {s.bound}, "
            f"gap {s.gap}, nodes {s.nodes}, {s.seconds:.1f} s, warm start {s.warm_start_used}"
        )
    assert r.steps[0].warm_start_used
    assert r.feasible
    report = api.evaluate(season, r.schedule)
    assert (r.z_star, r.total) == (report.max, report.total) and report.feasible
    assert (r.z_star, r.total) <= (best.report.max, best.report.total)
    for s in r.steps:
        assert s.bound is None or s.bound <= s.incumbent + 1e-6
