"""Experiment scripts in quick mode (docs/EXPERIMENTS.md, rule 3): every script runs into
a temp dir, writes raw.csv and summary.json, produces its tables and figures from the raw
rows, skips finished rows on a rerun, and rebuilds the report without solving."""

import json

import pandas as pd
import pytest

from experiments import e1_manual_vs_method, e2_draw_design, e3_lexicographic, e4_reference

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
}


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
    assert not raw.duplicated(["setting", "draw", "method"]).any()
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
