"""Stage A (design ILP) and Stage B (draw): docs/MODEL.md §4, §6, docs/DECISIONS.md #25.

* every draw of D0/D1/D2 is a round robin and satisfies the design's rules
  (500 draws per design on synth-8 and 200 on synth-18 here, 5,000 in the `slow` test:
  `pytest -m slow`);
* synth-8: every sampled layout is in the exhaustively enumerated feasible set, the ILP
  optimum equals the enumeration optimum, and teams that used to be singleton classes
  get several slots;
* diagnose explains an infeasible city cap.
"""

import dataclasses
import itertools
import json
import random
from collections import defaultdict
from functools import cache
from pathlib import Path

import pytest

from fixture_opt.domain import Fixture
from fixture_opt.draw.design_ilp import build_model, design_draw, random_weights, solve_layout
from fixture_opt.draw.diagnose import diagnose
from fixture_opt.draw.enumerate import all_layouts, best_layout, feasible_layouts
from fixture_opt.draw.lottery import InfeasibleDesign, draws, fixture_from_slots, run_draw
from fixture_opt.fairness import fixture_violations
from fixture_opt.inputs.load import load_season

ROOT = Path(__file__).resolve().parents[1]
SEASONS = ("synth-8", "synth-18")
DRAWS = {"synth-8": 500, "synth-18": 200}  # normal suite; ~1 minute in total
DESIGNS = ("D0", "D1", "D2")


@cache
def season(name: str):
    return load_season(ROOT / "seasons" / name / "season.yaml")


@cache
def sampled(name: str, design: str):
    s = season(name)
    return tuple(draws(s, design_draw(s, design), range(DRAWS[name])))


def assert_round_robin(s, fixture: Fixture) -> None:
    pairs = [frozenset((g.home, g.away)) for g in fixture.games]
    assert len(pairs) == len(set(pairs)) == s.n_teams * (s.n_teams - 1) // 2
    for w in range(s.n_weeks):
        teams = [t for g in fixture.games_of_week(w) for t in (g.home, g.away)]
        assert len(teams) == len(set(teams))


def check_draws(name: str, design: str, results) -> None:
    s = season(name)
    rules = design_draw(s, design).rules
    for r in results:
        fixture = r.fixture
        assert_round_robin(s, fixture)
        assert fixture_violations(s, fixture, rules) == ()


# ---- every draw satisfies the rules of its design --------------------------------------


@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("name", SEASONS)
def test_draws_satisfy_the_design_rules(name, design):
    check_draws(name, design, sampled(name, design))


@pytest.mark.slow
@pytest.mark.parametrize("design", DESIGNS)
@pytest.mark.parametrize("name", SEASONS)
def test_5000_draws_satisfy_the_design_rules(name, design):
    s = season(name)
    check_draws(name, design, draws(s, design_draw(s, design), range(5000)))


def test_d0_and_d1_draws_do_violate_rules_they_do_not_guarantee():
    """Sanity check of the oracle: without the rules, violations do occur."""
    s = season("synth-18")
    d0 = [r.fixture for r in sampled("synth-18", "D0")]
    d1 = [r.fixture for r in sampled("synth-18", "D1")]
    assert any(v.kind == "big_spacing" for f in d0 for v in fixture_violations(s, f))
    assert any(v.kind in ("city_cap", "s2_pair") for f in d1 for v in fixture_violations(s, f))


# ---- reproducibility and fixture contents ----------------------------------------------


def test_draw_k_is_reproducible():
    s = season("synth-18")
    d = design_draw(s, "D2")
    assert run_draw(s, d, 7) == run_draw(s, d, 7)
    assert run_draw(s, d, 7) != run_draw(s, d, 8)
    f = run_draw(s, d, 7)
    assert (f.design, f.seed) == ("D2", 7)


def test_round_order_is_used():
    s = season("synth-8")
    order = (3, 1, 6, 0, 5, 2, 4)
    d = design_draw(s, "D2", order)
    assert d.order == order and d.feasible
    for r in draws(s, d, range(20)):
        assert_round_robin(s, r.fixture)
        assert fixture_violations(s, r.fixture, d.rules) == ()


def test_unknown_design_and_bad_order():
    s = season("synth-8")
    with pytest.raises(ValueError, match="unknown design"):
        design_draw(s, "D9")
    with pytest.raises(ValueError, match="permutation"):
        design_draw(s, "D2", (0, 1, 2))


def test_single_class_design_needs_no_solve():
    d = design_draw(season("synth-8"), "D0")
    assert d.info is None and d.feasible and len(d.classes) == 1


# ---- synth-8: enumeration ----------------------------------------------------------------


def test_layout_enumeration_counts():
    assert len(list(all_layouts((1, 1, 2)))) == 12  # 4! / 2!
    assert len(set(all_layouts((2, 3)))) == 10  # 5! / (2! 3!)


@pytest.mark.parametrize("design", ("D1", "D2"))
def test_sampled_layouts_are_feasible_and_ilp_matches_enumeration(design):
    s = season("synth-8")
    d = design_draw(s, design)
    feasible = set(feasible_layouts(s, d))
    sampled_layouts = {r.layout for r in sampled("synth-8", design)}
    assert sampled_layouts <= feasible

    model = build_model(s, d.rules, d.order)
    for seed in range(20):
        w = random_weights(model, random.Random(seed))
        layout, info = solve_layout(model, w)
        best, value = best_layout(sorted(feasible), w)
        assert info.proven_optimal
        assert info.objective == pytest.approx(value, abs=1e-6)
        assert layout == best


def slot_report(name: str) -> tuple[dict[str, set[int]], int]:
    results = sampled(name, "D2")
    slots = defaultdict(set)
    for r in results:
        for team, p in r.slots:
            slots[team].add(p)
    return slots, len({r.layout for r in results})


def test_every_team_gets_several_slots_in_synth_8():
    """DECISIONS #25: no team's slot is fixed before the draw. The formerly singleton
    classes of synth-8 (`big+City 1` = Team 01, `big` = Team 02) now get several slots;
    the S_2 pair (Team 03, Team 04) is no longer fixed either."""
    s = season("synth-8")
    d = design_draw(s, "D2")
    assert [c.teams[0] for c in d.classes if c.size == 1] == ["Team 01", "Team 02"]
    slots, distinct = slot_report("synth-8")
    n_feasible = len(feasible_layouts(s, d))
    print()
    print(f"synth-8 D2, 500 draws: {distinct} of {n_feasible} feasible layouts")
    print("; ".join(f"{t}: {len(p)} slots" for t, p in slots.items()))
    assert distinct >= n_feasible // 2
    assert all(len(slots[t]) >= 2 for t in s.team_names)


def test_every_team_gets_several_slots_in_synth_18():
    s = season("synth-18")
    d = design_draw(s, "D2")
    lone_big = next(c.teams[0] for c in d.classes if c.name == "big")
    slots, distinct = slot_report("synth-18")
    print()
    print(f"synth-18 D2, {DRAWS['synth-18']} draws: {distinct} distinct layouts")
    print("; ".join(f"{t}: {len(p)} slots" for t, p in slots.items()))
    assert distinct > 100
    assert len(slots[lone_big]) >= 5
    assert all(len(slots[t]) >= 2 for t in s.team_names)


# ---- infeasible input --------------------------------------------------------------------


def test_diagnose_city_cap_too_small():
    """synth-18 City 1 has 7 teams: on average 3.5 home games per week, so cap 3 is
    infeasible and cap 4 is the smallest that works."""
    s = season("synth-18")
    g = s.city_groups[0]
    tight = dataclasses.replace(s, city_groups=(dataclasses.replace(g, max_home_per_week=3),))
    d = design_draw(tight, "D2")
    assert not d.feasible and d.info.status == "infeasible"
    with pytest.raises(InfeasibleDesign):
        run_draw(tight, d, 0)
    diag = diagnose(tight, "D2")
    assert not diag.feasible
    assert diag.causes == ("home cap of city group City 1",)
    assert diag.cap_needed == (("City 1", 4),)
    assert "cap 3 is too small, 4 would work" in diag.message


def test_diagnose_feasible_input():
    assert diagnose(season("synth-8"), "D2").feasible


def test_design_to_dict_is_json_safe():
    d = design_draw(season("synth-8"), "D2")
    data = json.loads(json.dumps(d.to_dict()))
    assert data["feasible"] and data["solve"]["status"] == "optimal"
    assert [c["name"] for c in data["classes"]] == [c.name for c in d.classes]


def test_classes_of_a_design_are_interchangeable():
    """The enumeration oracle assumes teams of one class are interchangeable for the rules:
    permuting the teams of a class over its slots never changes the violations."""
    s = season("synth-8")
    d = design_draw(s, "D2")
    for layout in feasible_layouts(s, d)[:5]:
        slots = [[p for p, x in enumerate(layout) if x == k] for k in range(len(d.classes))]
        for perms in itertools.product(*(itertools.permutations(c.teams) for c in d.classes)):
            slot_of = {
                t: p
                for ts, ss in zip(perms, slots, strict=True)
                for t, p in zip(ts, ss, strict=True)
            }
            fixture = fixture_from_slots(s, d.order, slot_of)
            assert fixture_violations(s, fixture, d.rules) == ()
