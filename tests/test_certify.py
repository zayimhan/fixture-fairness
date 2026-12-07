"""Certification (docs/MODEL.md §10): Stage C LP bound, Stage A LP vs enumeration,
capacity duals vs the integer change."""

from functools import cache
from pathlib import Path

from fixture_opt import api
from fixture_opt.certify import capacity_duals, stage_a_certificate, stage_c_certificate

ROOT = Path(__file__).resolve().parents[1]


@cache
def hard_fixture():
    s = api.load_season(ROOT / "seasons" / "synth-18-hard" / "season.yaml")
    return s, api.plan(s, draw_seed=0).fixture


def test_stage_c_lp_bound_certifies_z_star():
    s, f = hard_fixture()
    c = stage_c_certificate(s, f)
    assert c["z_proven"]
    assert c["lp_weak"] <= c["lp_strong"] + 1e-6 <= c["z_star"] + 1e-6
    # draw 0: LP bound 4.6, Z* = 5 → certified by the LP bound alone
    assert c["certified_by_lp_weak"] and c["certified_by_lp_strong"]


def test_stage_a_lp_vs_enumeration_on_synth_8():
    s = api.load_season(ROOT / "seasons" / "synth-8" / "season.yaml")
    rows = stage_a_certificate(s, "D2", range(5))
    assert all(r["feasible_layouts"] == 38 for r in rows)
    assert all(r["ilp_equals_enumeration"] for r in rows)
    assert all(r["lp"] >= r["ilp"] - 1e-6 for r in rows)  # max problem: LP ≥ ILP


def test_capacity_duals_and_integer_change():
    s, f = hard_fixture()
    rows = {r["day"]: r for r in capacity_duals(s, f)}
    assert set(rows) == set(s.day_names)
    for r in rows.values():
        assert r["dual"] <= 1e-9  # min problem, ≤ rows: more capacity cannot hurt
        assert r["z_star_plus_1"] <= r["z_star"]
        if abs(r["dual"]) < 1e-9:
            assert r["binding_weeks"] == 0
    # Monday (capacity 1) is the bottleneck: LP indicator and integer re-solve agree
    assert rows["Mon"]["dual"] < 0 and rows["Mon"]["z_star_plus_1"] < rows["Mon"]["z_star"]
