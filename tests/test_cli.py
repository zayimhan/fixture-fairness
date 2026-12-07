"""Command line `python -m fixture_opt.cli plan | validate` (docs/PLAN.md step 5)."""

import ast
import json
import subprocess
import sys
from pathlib import Path

from fixture_opt import cli

ROOT = Path(__file__).resolve().parents[1]
SYNTH8 = ROOT / "seasons" / "synth-8" / "season.yaml"


def run(capsys, *argv: str) -> tuple[int, str]:
    code = cli.main([str(a) for a in argv])
    return code, capsys.readouterr().out


def test_cli_imports_only_the_public_api():
    tree = ast.parse((ROOT / "fixture_opt" / "cli.py").read_text(encoding="utf-8"))
    internal = {
        (node.level, node.module)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level
    }
    assert internal <= {(1, None), (1, "api")}


def test_plan_prints_fixture_table_and_summary(capsys):
    code, out = run(capsys, "plan", SYNTH8)
    assert code == 0
    assert out.startswith("Season synth-8 (8 teams, 7 weeks) | design D2 | draw seed 0")
    lines = out.splitlines()
    weeks = [ln for ln in lines if ln.startswith("Week ")]
    assert len(weeks) == 7 and weeks[0].startswith("Week 1 (")
    games = [ln for ln in lines if ln.startswith("  ") and " - " in ln and ln[2:5].isalpha()]
    assert len(games) == 28  # 7 weeks x 4 games, each with day and date
    assert "Team  " in out and "P^EU" in out and "P^L" in out and "breaks" in out
    assert "max_i P_i = " in out and "sum_i P_i = " in out
    assert "Violations: none" in out
    assert "(max_i P_i proven optimal)" in out
    assert out.isascii()


def test_plan_json_writes_to_dict(capsys, tmp_path):
    path = tmp_path / "plan.json"
    code, out = run(capsys, "plan", SYNTH8, "--seed", "2", "--method", "C0", "--json", path)
    assert code == 0 and f"JSON written to {path}" in out
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["ok"] and data["draw_seed"] == 2
    assert data["assignment"]["method"] == "C0"
    assert set(data["report"]) >= {"max", "total", "teams", "violations", "total_breaks"}


def test_plan_invalid_season_prints_issues(capsys, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: x\nteams: []\n", encoding="utf-8")
    code, out = run(capsys, "plan", bad)
    assert code == 1 and "ERROR" in out and "Season" not in out


def test_validate(capsys, tmp_path):
    code, out = run(capsys, "validate", SYNTH8)
    assert (code, out) == (0, "OK: no issues\n")
    code, out = run(capsys, "validate", tmp_path / "missing.yaml")
    assert code == 1 and "cannot read" in out


def test_module_entry_point():
    p = subprocess.run(
        [sys.executable, "-m", "fixture_opt.cli", "validate", str(SYNTH8)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0 and p.stdout.strip() == "OK: no issues"
