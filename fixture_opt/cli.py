"""Command line on top of `fixture_opt.api` (docs/PLAN.md step 5).

    python -m fixture_opt.cli plan <season.yaml> [--design D2] [--seed 0] [--method C1]
                                  [--linearisation weak] [--time-limit 60] [--json out.json]
    python -m fixture_opt.cli validate <season.yaml>
    python -m fixture_opt.cli reschedule <season_new.yaml> <published.json> --played-weeks N
                                  [--max-changes k] [--move-europe "TEAM,OLD_DATE,NEW_DATE"]
                                  [--json out.json]
    python -m fixture_opt.cli reveal <season.yaml> --from DATE [--day Thu]
                                  [--seed K | --real real_fixture.csv] [--max-changes k]
                                  [--budget-curve] [--json out.json]

`plan` prints the fixture week by week with the date and day of every game, a per-team
table (P^EU, P^L, P = rest penalty; breaks in a separate column, they are not part of
P, DECISIONS #26), max_i P_i, sum_i P_i, the solve status and any violations. `--json`
writes `PlanResult.to_dict()` ("-" = standard output); that file is the "published"
input of `reschedule`.

`reschedule` re-optimises the match days of the weeks after the N played weeks for a new
European calendar (MODEL §8). `--move-europe` first moves one European game of the season
file (`move_europe_game`). It prints the moved games (old -> new date), then the per-team
table with dP = P(new) - P(published schedule, published calendar), and what the
unchanged published schedule would cost under the new calendar.

`reveal` is the "UEFA reveal" scenario (EXPERIMENTS E5-B, E7) in one command: every
European game from DATE on is assumed on `--day` (venue kept), a schedule is published
on that calendar (D2 draw `--seed` with C1 days, or `--real`: the pairings of a real
fixture CSV with new C1 days and the season's postponed games fixed), the real days of
the season file are revealed after the weeks played before DATE, and the unplayed match
days are rescheduled. It prints the European games that moved, "do nothing" (the
published days under the real calendar), the reschedule and, with `--budget-curve`,
max / sum for every change budget below the unlimited number of changes.

Exit codes: 0 ok, 1 invalid input, 2 no plan (infeasible design, match days or budget).
The formatting functions return strings, so they are tested without a terminal. This
module and the `main` of `synth` are the only places that print or write user files
(ARCHITECTURE §2, rule 2).

Output is ASCII only, so it prints on any console (team names are printed as given).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections.abc import Sequence

from . import api
from .api import DayAssignment, FairnessReport, Issue, RescheduleResult, Schedule, Season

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


def format_report(
    season: Season, report: FairnessReport, before: FairnessReport | None = None
) -> str:
    """Per-team table (P^EU, P^L, P, breaks; with `before` also dP = P - P_before),
    summary line and violations."""
    width = max(len("Team"), *(len(t) for t in season.team_names))
    head = f"{'Team':<{width}}  {'P^EU':>4}  {'P^L':>4}  {'P':>4}"
    head += f"  {'dP':>4}" if before is not None else ""
    head += f"  {'breaks':>6}"
    lines = [
        "Penalties (P = P^EU + P^L, rest only; breaks are reported separately)",
        head,
        "-" * len(head),
    ]
    for team, p in report.penalties:
        breaks = report.breaks_of(team)
        mark = "  <- max" if p.total == report.max and report.max > 0 else ""
        row = f"{team:<{width}}  {p.eu:>4}  {p.league:>4}  {p.total:>4}"
        if before is not None:
            row += f"  {_signed(p.total - before.of(team).total):>4}"
        lines.append(f"{row}  {breaks:>6}{mark}")
    lines.append("-" * len(head))
    lines.append(
        f"max_i P_i = {report.max}   sum_i P_i = {report.total}   "
        f"teams with P > 0: {len(report.teams_with_penalty)}   breaks: {report.total_breaks}"
    )
    lines.append(format_violations(report))
    return "\n".join(lines) + "\n"


def _signed(x: int) -> str:
    return f"{x:+d}" if x else "0"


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


def format_moves(result: RescheduleResult) -> str:
    if not result.moves:
        return "Moved games: none"
    lines = [f"Moved games: {len(result.moves)}"]
    for mv in sorted(result.moves, key=lambda x: (x.game.week, x.old)):
        g = mv.game
        lines.append(
            f"  Week {g.week + 1:>2}  {g.home} - {g.away}:  "
            f"{mv.old.strftime('%a')} {mv.old} -> {mv.new.strftime('%a')} {mv.new}"
        )
    return "\n".join(lines)


def format_reschedule(
    season_new: Season,
    result: RescheduleResult,
    published_report: FairnessReport,
    unchanged_report: FairnessReport,
) -> str:
    budget = "unlimited" if result.max_changes is None else str(result.max_changes)
    head = (
        f"Reschedule {season_new.name} | played weeks 1..{result.last_played_week}"
        f" | change budget {budget}"
    )
    if not result.feasible:
        return f"{head}\nNo plan: {result.reason}\n"
    parts = [
        head,
        "",
        format_moves(result),
        "",
        format_report(season_new, evaluate_new(season_new, result), published_report),
        f"Published schedule: published calendar max {published_report.max}, "
        f"sum {published_report.total}; new calendar without changes max "
        f"{unchanged_report.max}, sum {unchanged_report.total}"
        f" ({len(unchanged_report.hard_violations)} hard violations)",
        "Steps: " + "; ".join(f"{s.name} {s.status} {s.seconds:.2f} s" for s in result.steps),
    ]
    return "\n".join(parts) + "\n"


def format_reveal(r: api.RevealResult, source: str) -> str:
    s = r.season_real
    lines = [
        f"Reveal {s.name} | published: {source} | played weeks 1..{r.last_played_week}",
        f"European games on another day than planned: {len(r.moved)}",
    ]
    for team, old, new in r.moved:
        lines.append(
            f"  {team}: planned {old.strftime('%a')} {old} -> real {new.strftime('%a')} {new}"
        )
    if r.result is None:
        return "\n".join([*lines, f"No plan: {r.message}"]) + "\n"
    p, n, res = r.planned, r.nothing, r.result
    lines += [
        "",
        f"Published schedule, planned calendar:  max {p.max}  sum {p.total}",
        f"Do nothing, real calendar:             max {n.max}  sum {n.total}"
        f"  ({len(n.hard_violations)} hard violations)",
    ]
    if not res.feasible:
        return "\n".join([*lines, f"Reschedule: no plan: {res.reason}"]) + "\n"
    budget = "unlimited" if res.max_changes is None else f"budget {res.max_changes}"
    lines += [
        f"{'Reschedule (' + budget + '):':<39}max {res.z_star}  sum {res.total}"
        f"  changes {res.changes}",
        "",
        format_moves(res),
        "",
        format_report(s, evaluate_new(s, res), n).rstrip("\n"),
    ]
    if r.budget:
        lines += ["", "Budget curve (k = allowed changes):", "     k   max   sum"]
        lines += [
            f"  {k:>4}  {b.z_star if b.feasible else '-':>4}  {b.total if b.feasible else '-':>4}"
            for k, b in enumerate(r.budget)
        ]
        lines.append(f"  {res.changes:>4}  {res.z_star:>4}  {res.total:>4}  (= unlimited)")
    return "\n".join(lines) + "\n"


def evaluate_new(season_new: Season, result: RescheduleResult) -> FairnessReport:
    return api.evaluate(season_new, result.schedule)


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
        _write_json(a.json, result.to_dict())
    return 0 if result.ok else 2


def _write_json(path: str, data: dict) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if path == "-":
        sys.stdout.write(text + "\n")
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    sys.stdout.write(f"JSON written to {path}\n")


def _parse_move(text: str) -> tuple[str, dt.date, dt.date]:
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 3:
        raise ValueError("--move-europe needs TEAM,OLD_DATE,NEW_DATE")
    return parts[0], dt.date.fromisoformat(parts[1]), dt.date.fromisoformat(parts[2])


def _reschedule(a: argparse.Namespace) -> int:
    try:
        season_new = api.load_season(a.season)
        season_published, published = api.load_published(a.published)
        if a.move_europe:
            try:
                team, old, new = _parse_move(a.move_europe)
            except ValueError as e:
                sys.stdout.write(f"ERROR --move-europe: {e}\n")
                return 1
            season_new = api.move_europe_game(season_new, team, old, new)
            sys.stdout.write(f"European game of {team} moved: {old} -> {new}\n")
        result = api.reschedule(
            season_new,
            published,
            a.played_weeks,
            a.max_changes,
            season_published,
            a.linearisation,
            a.time_limit,
        )
    except api.InputError as e:
        sys.stdout.write(format_issues(e.issues))
        return 1
    published_report = api.evaluate(season_published, published)
    unchanged_report = api.evaluate(season_new, published)
    sys.stdout.write(format_reschedule(season_new, result, published_report, unchanged_report))
    if a.json:
        data = {"season": season_new.to_dict(), **result.to_dict()}
        if result.feasible:
            data["report"] = evaluate_new(season_new, result).to_dict()
        _write_json(a.json, data)
    return 0 if result.feasible else 2


def _reveal(a: argparse.Namespace) -> int:
    try:
        season = api.load_season(a.season)
        fixture, source = None, f"D2 draw seed {a.seed} with C1 days"
        if a.real:
            fixture = api.load_real_fixture(season, a.real).fixture
            source = "real pairings with C1 days"
        r = api.reveal(
            season,
            dt.date.fromisoformat(a.from_date),
            a.day,
            fixture,
            a.seed,
            a.max_changes,
            a.budget_curve,
            a.time_limit,
        )
    except api.InputError as e:
        sys.stdout.write(format_issues(e.issues))
        return 1
    except ValueError as e:
        sys.stdout.write(f"ERROR: {e}\n")
        return 1
    sys.stdout.write(format_reveal(r, source))
    if a.json and r.result is not None:
        data = {
            "season": r.season_real.to_dict(),
            "season_planned": r.season_planned.to_dict(),
            "moved_europe": [
                {"team": t, "planned": o.isoformat(), "real": n.isoformat()} for t, o, n in r.moved
            ],
            "planned_report": r.planned.to_dict(),
            "nothing_report": r.nothing.to_dict(),
            **r.result.to_dict(),
            "budget_curve": [
                {"k": k, "feasible": b.feasible, "max": b.z_star, "total": b.total}
                for k, b in enumerate(r.budget)
            ],
        }
        _write_json(a.json, data)
    return 0 if r.ok else 2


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

    r = sub.add_parser("reschedule", help="re-optimise unplayed match days (MODEL 8)")
    r.add_argument("season", help="new season file (YAML or JSON)")
    r.add_argument("published", help="published plan: JSON written by `plan --json`")
    r.add_argument("--played-weeks", type=int, required=True, help="weeks 1..N are played")
    r.add_argument("--max-changes", type=int, help="change budget k (default: unlimited)")
    r.add_argument(
        "--move-europe",
        metavar="TEAM,OLD,NEW",
        help="first move this European game in the season file (dates YYYY-MM-DD)",
    )
    r.add_argument("--linearisation", default="weak", choices=api.LINEARISATIONS)
    r.add_argument("--time-limit", type=float, default=60, help="seconds per solver step")
    r.add_argument("--json", metavar="PATH", help="write the result as JSON ('-' = stdout)")
    r.set_defaults(func=_reschedule)

    e = sub.add_parser(
        "reveal", help="plan on assumed European days, reveal the real ones, reschedule"
    )
    e.add_argument("season", help="season file with the real European days")
    e.add_argument(
        "--from",
        dest="from_date",
        required=True,
        metavar="DATE",
        help="first European date not known when planning (YYYY-MM-DD)",
    )
    e.add_argument("--day", default="Thu", help="assumed weekday of those games (Thu)")
    e.add_argument("--seed", type=int, default=0, help="D2 draw seed (without --real)")
    e.add_argument("--real", metavar="CSV", help="publish the pairings of this real fixture")
    e.add_argument("--max-changes", type=int, help="change budget k (default: unlimited)")
    e.add_argument("--budget-curve", action="store_true", help="also solve k = 0, 1, ...")
    e.add_argument("--time-limit", type=float, default=60, help="seconds per solver step")
    e.add_argument("--json", metavar="PATH", help="write the result as JSON ('-' = stdout)")
    e.set_defaults(func=_reveal)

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
