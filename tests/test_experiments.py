"""Experiment scripts in quick mode (docs/EXPERIMENTS.md, rule 3): every script runs into
a temp dir, writes raw.csv and summary.json, produces its tables and figures from the raw
rows, skips finished rows on a rerun, and rebuilds the report without solving."""

import json

import pandas as pd
import pytest

from experiments import (
    e1_manual_vs_method,
    e2_draw_design,
    e3_lexicographic,
    e4_reference,
    e5_reschedule,
    e6_sensitivity,
    e7_real,
)

SCRIPTS = {
    "e1": (
        e1_manual_vs_method,
        [
            "tables/e1_main.tex",
            "tables/e1_europe.tex",
            "tables/e1_paired.tex",
            "figures/e1_box_max.pdf",
            "figures/e1_europe.pdf",
        ],
    ),
    "e2": (
        e2_draw_design,
        [
            "tables/e2_designs.tex",
            "tables/e2_paired.tex",
            "tables/e2_round_order.tex",
            "figures/e2_team_penalties.pdf",
            "figures/e2_round_order.pdf",
        ],
    ),
    "e3": (
        e3_lexicographic,
        ["tables/e3_main.tex", "tables/e3_paired.tex", "figures/e3_sorted_penalties.pdf"],
    ),
    "e4": (
        e4_reference,
        ["tables/e4_reference.tex", "figures/e4_draws_vs_r1.pdf"],
    ),
    "e5": (
        e5_reschedule,
        ["tables/e5_main.tex", "tables/e5_budget.tex", "figures/e5_budget_curve.pdf"],
    ),
    "e6": (
        e6_sensitivity,
        [
            "tables/e6_sensitivity.tex",
            "tables/e6_certification.tex",
            "figures/e6_sensitivity.pdf",
        ],
    ),
    "e7": (
        e7_real,
        [
            "tables/e7_main.tex",
            "tables/e7_real.tex",
            "tables/e7_reveal.tex",
            "figures/e7_draws.pdf",
            "figures/e7_teams.pdf",
        ],
    ),
}
# columns that identify a raw row (E5: one budget row per k)
ROW_KEYS = {"e5": ["setting", "draw", "method", "k"]}


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_quick_run_resume_and_report(name, tmp_path):
    module, outputs = SCRIPTS[name]
    out, paper = tmp_path / "results", tmp_path / "paper"
    args = ["--quick", "--out", str(out), "--paper", str(paper)]
    first = module.main(args)
    assert first["new_rows"] > 0 and first["rows"] == first["new_rows"]
    for rel in outputs:
        path = paper / rel
        assert path.exists() and path.stat().st_size > 0, rel
    tex = (paper / outputs[0]).read_text(encoding="utf-8")
    assert r"\toprule" in tex and r"\bottomrule" in tex
    raw = pd.read_csv(out / "raw.csv")
    assert list(raw.columns) == module.FIELDS
    assert not raw.duplicated(ROW_KEYS.get(name, ["setting", "draw", "method"])).any()
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["pulp"] == "2.9.0" and summary["rows"] == len(raw)

    second = module.main(args)  # resume: nothing left to solve
    assert second["new_rows"] == 0 and second["rows"] == len(raw)
    (paper / outputs[0]).unlink()
    module.main([*args, "--report-only"])
    assert (paper / outputs[0]).exists()


def test_experiments_use_only_the_public_api():
    """docs/EXPERIMENTS.md rule 4: from the package, only `fixture_opt.api` is imported."""
    import ast
    from pathlib import Path

    for path in (Path(__file__).resolve().parents[1] / "experiments").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                names = names[:1] if node.module != "fixture_opt" else names[1:]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for n in names:
                if n.startswith("fixture_opt"):
                    assert n == "fixture_opt.api", f"{path.name} imports {n}"


def test_paired_statistics():
    """Paired differences on matched draws: mean, bootstrap CI around it, Wilcoxon p."""
    from experiments.common import paired

    rows = [
        {"setting": "s", "draw": k, "method": m, "max": v}
        for k in range(40)
        for m, v in (("A", 3 + (k % 2)), ("B", 5 + (k % 3)))
    ]
    r = paired(pd.DataFrame(rows), "A", "B")
    assert r["n"] == 40 and r["lo"] <= r["mean"] <= r["hi"] < 0
    assert r["p"] < 1e-6 and r["lower"] == 1.0
    same = paired(pd.DataFrame([{**x, "max": 1} for x in rows]), "A", "B")
    assert same["mean"] == 0 and same["p"] == 1.0 and same["tie"] == 1.0


def test_e5_scenarios_and_budget_curve(tmp_path):
    """Type A moves one European game by one day after week w₀; the budget curve ends at
    the unlimited result and is never better than it."""
    season = e5_reschedule.season_of(e5_reschedule.SEASON)
    for w0 in e5_reschedule.W0S:
        team, old, new = e5_reschedule.a_scenario(season, w0, 0)
        assert abs((new - old).days) == 1 and new.strftime("%a") in ("Tue", "Wed", "Thu")
        assert old > season.date(w0 - 1, season.day_names[-1])
    planned, w0 = e5_reschedule.assumed(e5_reschedule.SEASON)
    late = [e for e in planned.europe if e.date > season.date(w0 - 1, season.day_names[-1])]
    assert late and all(e.date.strftime("%a") == "Thu" for e in late)
    out = tmp_path / "r"
    e5_reschedule.main(["--quick", "--out", str(out), "--paper", str(tmp_path / "p")])
    raw = pd.read_csv(out / "raw.csv")
    for setting in raw.setting.unique():
        c = e5_reschedule.curve(raw, setting)
        unl = raw[(raw.setting == setting) & (raw.method == "unlimited")].set_index("draw")
        for draw, d in c.groupby("draw"):
            ok = d[d.feasible]
            assert ok["max"].min() == unl.loc[draw, "max"]
            assert ok["max"].is_monotonic_decreasing


def test_e7_real_rows(tmp_path):
    """E7 quick run: per season the real fixture (only off-week games, listed), the real
    pairings with new days (postponed games kept on their dates), the in-week variant,
    the draws and R1; every row is free of hard-rule violations."""
    out = tmp_path / "results"
    e7_real.main(["--quick", "--out", str(out), "--paper", str(tmp_path / "p")])
    raw = pd.read_csv(out / "raw.csv")
    for setting, (teams, off) in {"2024-25": (19, 3), "2025-26": (18, 6)}.items():
        r = raw[raw.setting == setting].set_index("method", drop=False)
        assert set(e7_real.REAL_METHODS) | {"D2/C1", "R1"} <= set(r.method)
        real = r.loc["real"]
        assert (real.teams, real.off_week) == (teams, off)
        assert len(real.off_week_games.split("; ")) == off
        assert r.loc["real/C1"].off_week == off and r.loc["real/C1-inweek"].off_week == 0
        assert r.loc["real/C1"]["max"] <= real["max"]
        assert r.loc["real/C1-sameslots"]["max"] >= r.loc["real/C1"]["max"]
        assert (r[["v_org", "v_pref"]].fillna(0) == 0).all().all()
    rev = raw[raw.method.str.startswith("reveal/")]
    assert set(rev.setting) == {e7_real.REVEAL_SEASON}
    assert set(rev[rev.method == "reveal/nothing"].draw) == {-1, 0, 1}
    unl = rev[rev.method == "reveal/unlimited"].set_index("draw")
    nothing = rev[rev.method == "reveal/nothing"].set_index("draw")
    assert (unl["max"] <= nothing.loc[unl.index, "max"]).all()
