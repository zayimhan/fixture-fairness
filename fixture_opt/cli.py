"""Command line on top of `fixture_opt.api` (docs/PLAN.md step 5).

    python -m fixture_opt.cli plan <season.yaml> [--design D2] [--seed 0] [--method C1]
                                  [--linearisation weak] [--time-limit 60] [--json out.json]
    python -m fixture_opt.cli validate <season.yaml>

`plan` prints the fixture week by week with the date and day of every game, a per-team
table (P^EU, P^L, P = rest penalty; breaks in a separate column, they are not part of
P, DECISIONS #26), max_i P_i, sum_i P_i, the solve status and any violations. `--json`
writes `PlanResult.to_dict()` ("-" = standard output).

Exit codes: 0 ok, 1 invalid season file, 2 no plan (infeasible design or match days).
The formatting functions return strings, so they are tested without a terminal. This
module and the `main` of `synth` are the only places that print or write user files
(ARCHITECTURE §2, rule 2).

Output is ASCII only, so it prints on any console (team names are printed as given).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from . import api
from .api import DayAssignment, FairnessReport, Issue, Schedule, Season

# ---- formatting ---------------------------------------------------------------------------


def format_fixture(season: Season, schedule: Schedule) -> str:
    """The schedule week by week: header with the week's first and last match day, then
    one line per game (day, date, home - away) in date order."""
    first, last = season.day_names[0], season.day_names[-1]
    lines = []
    for w in range(season.n_weeks):
        start, end = season.date(w, first), season.date(w, last)
        lines.append(f"Week {w + 1} ({first} {start} - {last} {end})")
        games = sorted(
            ((d, g) for g, d in schedule.dated_games() if g.week == w),
            key=lambda x: (x[0], x[1].home),
        )
        for d, g in games:
            lines.append(f"  {d.strftime('%a')} {d}  {g.home} - {g.away}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_report(season: Season, report: FairnessReport) -> str:
    """Per-team table (P^EU, P^L, P, breaks), summary line and violations."""
    width = max(len("Team"), *(len(t) for t in season.team_names))
    head = f"{'Team':<{width}}  {'P^EU':>4}  {'P^L':>4}  {'P':>4}  {'breaks':>6}"
    lines = [
        "Penalties (P = P^EU + P^L, rest only; breaks are reported separately)",
        head,
        "-" * len(head),
    ]
    for team, p in report.penalties:
        breaks = report.breaks_of(team)
        mark = "  <- max" if p.total == report.max and report.max > 0 else ""
        lines.append(f"{team:<{width}}  {p.eu:>4}  {p.league:>4}  {p.total:>4}  {breaks:>6}{mark}")
    lines.append("-" * len(head))
    lines.append(
        f"max_i P_i = {report.max}   sum_i P_i = {report.total}   "
        f"teams with P > 0: {len(report.teams_with_penalty)}   breaks: {report.total_breaks}"
    )
    lines.append(format_violations(report))
    return "\n".join(lines) + "\n"


def format_violations(report: FairnessReport) -> str:
    if not report.violations:
        return "Violations: none"
    lines = [f"Violations: {len(report.violations)}"]
    for v in report.violations:
        tag = "info" if v.kind in api.INFO_KINDS else "HARD"
        lines.append(f"  [{tag}] {v.kind}: {v.message}")
    return "\n".join(lines)


def format_solve(assignment: DayAssignment) -> str:
    method = assignment.method + (
        f" ({assignment.linearisation})" if assignment.linearisation else ""
    )
    steps = "; ".join(f"{s.name} {s.status} {s.seconds:.2f} s" for s in assignment.steps)
    proof = ""
    if assignment.method == "C1":
        proof = "  (max_i P_i proven optimal)" if assignment.z_proven else "  (max not proven)"
    return f"Match days: {method}: {steps}{proof}"


def format_plan(result: api.PlanResult) -> str:
    s = result.season
    head = (
        f"Season {s.name} ({s.n_teams} teams, {s.n_weeks} weeks) | design {result.design.name}"
        f" | draw seed {result.draw_seed}"
    )
    if not result.ok:
        return f"{head}\nNo plan: {result.message}\n"
    parts = [head, "", format_fixture(s, result.schedule), format_report(s, result.report)]
    parts.append(format_solve(result.assignment))
    return "\n".join(parts) + "\n"


def format_issues(issues: Sequence[Issue]) -> str:
    if not issues:
        return "OK: no issues\n"
    errors = sum(i.severity == "error" for i in issues)
    lines = [f"{errors} error(s), {len(issues) - errors} warning(s)"]
    lines += [f"  {i}" for i in issues]
    return "\n".join(lines) + "\n"


# ---- commands -----------------------------------------------------------------------------


def _plan(a: argparse.Namespace) -> int:
    try:
        season = api.load_season(a.season)
    except api.InputError as e:
        sys.stdout.write(format_issues(e.issues))
        return 1
    result = api.plan(season, a.design, a.seed, a.method, a.linearisation, a.time_limit)
    sys.stdout.write(format_plan(result))
    if a.json:
        text = json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
        if a.json == "-":
            sys.stdout.write(text + "\n")
        else:
            with open(a.json, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            sys.stdout.write(f"JSON written to {a.json}\n")
    return 0 if result.ok else 2


def _validate(a: argparse.Namespace) -> int:
    issues = api.validate_file(a.season)
    sys.stdout.write(format_issues(issues))
    return 1 if any(i.severity == "error" for i in issues) else 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python -m fixture_opt.cli", description=__doc__.split("\n")[0]
    )
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("plan", help="draw design -> draw -> match days -> fairness report")
    p.add_argument("season", help="season file (YAML or JSON)")
    p.add_argument("--design", default="D2", choices=api.DESIGNS)
    p.add_argument("--seed", type=int, default=0, help="draw seed k (random.Random(k))")
    p.add_argument("--method", default="C1", choices=api.METHODS)
    p.add_argument("--linearisation", default="weak", choices=api.LINEARISATIONS)
    p.add_argument("--time-limit", type=float, default=60, help="seconds per solver step")
    p.add_argument("--json", metavar="PATH", help="write the result as JSON ('-' = stdout)")
    p.set_defaults(func=_plan)

    v = sub.add_parser("validate", help="check a season file and print all issues")
    v.add_argument("season", help="season file (YAML or JSON)")
    v.set_defaults(func=_validate)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # e.g. a cp1254 Windows console
        sys.stdout.reconfigure(errors="replace")
    a = parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
