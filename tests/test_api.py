"""Whole flow through the public API (docs/ARCHITECTURE.md §3, docs/PLAN.md step 5)."""

import dataclasses
import json
from functools import cache
from pathlib import Path

import pytest

from fixture_opt import api

ROOT = Path(__file__).resolve().parents[1]
SYNTH18 = ROOT / "seasons" / "synth-18" / "season.yaml"


@cache
def synth18():
    return api.load_season(SYNTH18)


@cache
def planned(draw_seed: int = 0, method: str = "C1"):
    return api.plan(synth18(), draw_seed=draw_seed, method=method)


def test_plan_runs_stage_a_b_c_with_the_defaults():
    r = planned()
    assert r.ok and r.message == "ok" and r.diagnosis is None
    assert r.design.name == "D2" and r.draw_seed == 0
    a = r.assignment
    assert (a.method, a.linearisation) == ("C1", "weak") and a.z_proven
    assert len(r.schedule.games) == 153
    # the report is the one penalty function on the chosen schedule (MODEL §2)
    assert r.report == api.evaluate(r.season, r.schedule)
    assert (a.z_star, a.total) == (r.report.max, r.report.total)
    assert r.report.feasible and r.report.total_breaks == 16


def test_plan_equals_the_separate_calls():
    s = synth18()
    d = api.design_draw(s)
    f = api.run_draw(s, d, 0)
    assert f == planned().fixture
    a = api.assign_days(s, f)
    assert a.schedule == planned().schedule


def test_c0_and_c1_sum_through_the_api():
    c0, c1, c1sum = (planned(1, m) for m in ("C0", "C1", "C1-sum"))
    assert c0.assignment.method == "C0" and c0.ok
    assert c1.report.max <= c0.report.max and c1.report.max <= c1sum.report.max
    assert c1sum.report.total <= c1.report.total


def test_plan_result_to_dict_is_json_safe():
    data = json.loads(json.dumps(planned().to_dict()))
    assert data["ok"] and data["design"]["name"] == "D2"
    assert data["report"]["max"] == planned().report.max
    assert len(data["assignment"]["schedule"]["games"]) == 153


def test_infeasible_design_returns_a_diagnosis():
    s = synth18()
    g = s.city_groups[0]
    tight = dataclasses.replace(s, city_groups=(dataclasses.replace(g, max_home_per_week=3),))
    r = api.plan(tight)
    assert not r.ok and r.fixture is None and r.report is None
    assert "cap 3 is too small, 4 would work" in r.message
    data = json.loads(json.dumps(r.to_dict()))
    assert data["diagnosis"]["cap_needed"] == {"City 1": 4}


def test_validate_file_reports_unreadable_and_invalid_files(tmp_path):
    assert api.validate_file(SYNTH18) == []
    missing = api.validate_file(tmp_path / "nope.yaml")
    assert len(missing) == 1 and "cannot read" in missing[0].message
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: x\nteams: []\n", encoding="utf-8")
    assert any(i.severity == "error" for i in api.validate_file(bad))


def test_bad_arguments():
    s = synth18()
    with pytest.raises(NotImplementedError):
        api.design_draw(s, "D3")
    with pytest.raises(ValueError):
        api.assign_days(s, planned().fixture, method="C2")
