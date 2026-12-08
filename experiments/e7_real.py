"""E7 — real seasons 2024-25 and 2025-26 (docs/EXPERIMENTS.md).

Per season (same code, same season-file format; 19 teams with BYE and 18 teams):

1. **real**: the real TFF first half scored with `api.score_fixture` (rest penalties from
   the real dates, breaks, hard rules split into organiser-type rules and our own
   preferences, off-week games listed);
2. **real/C0-fair, real/C1**: the same pairings, only the match days re-assigned, the
   postponed games fixed to their real dates; **real/C1-sameslots**: the same with, in
   every week, exactly the real number of games per day (`api.same_slots`), so the model
   has no more freedom than the TFF had; **real/C1-inweek**: the postponed games played
   in their own week (what the postponements cost, and the setting of a new draw, which
   has no postponed games);
3. **D2/C1**: 1,000 draws (a new draw ignores the postponed list), then **R1**
   warm-started from the best draw, `--r1-limit` seconds per lexicographic step;
4. **reveal** (2025-26): the data has no real European date change, so the scenario is
   the UEFA reveal of E5-B on the real calendar (`api.reveal`): plan with every
   league-phase European game on the Thursday of its week (venue kept), reveal the real
   days after w₀ = the weeks played before the first league-phase game, reschedule; for
   the real pairings with C1 days and D2/C1 draws 0–9: do nothing, unlimited
   reschedule, budget curve. Same as the CLI demo
   `python -m fixture_opt.cli reveal seasons/2025-26/season.yaml --from 2025-09-18
   --seed 5 --budget-curve`.

Steps 1, 2, 4 and R1 run in the main process after the draws (`followup`).

    python -m experiments.e7_real [--workers 4] [--r1-limit 1800] [--quick]
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.common import (
    METRICS,
    ROOT,
    Group,
    Task,
    design_of,
    estimate_seconds,
    figure,
    file_season,
    latex_table,
    metrics_row,
    run_experiment,
    save,
    season_of,
)
from fixture_opt import api

NAME = "e7"
SEASONS = ("2024-25", "2025-26")
SETTINGS = {s: file_season(s) for s in SEASONS}
R1_LIMIT = 1800.0  # seconds per lexicographic step (full run)
R1_LIMIT_QUICK = 5.0
DRAWS, DRAWS_QUICK = 1000, 3
REVEAL_SEASON = "2025-26"
REVEAL_DRAWS, REVEAL_DRAWS_QUICK = 10, 2  # published D2/C1 draws 0..9
REVEAL_DAY = "Thu"

# hard rules the organiser itself applies (TFF: one game per team and date/week, no league
# game on a European date, stadium clashes, big-team spacing) vs our own preferences
# taken from the data (day capacities incl. closed days, city-group home cap)
ORGANISER_KINDS = (
    "two_games_one_date",
    "two_games_one_week",
    "europe_same_date",
    "s3_stadium",
    "s2_pair",
    "big_spacing",
)
PREFERENCE_KINDS = ("capacity", "city_cap")
LABELS = {
    "real": "real (TFF)",
    "real/C0-fair": "pairings + C0-fair days",
    "real/C1": "pairings + C1 days",
    "real/C1-sameslots": "same, real slots",
    "real/C1-inweek": "same, postponed in week",
    "D2/C1": "D2/C1 draws",
    "R1": "R1 (no draw)",
}
R1_FIELDS = [
    "time_limit",
    "warm_draw",
    "warm_max",
    "warm_total",
    "z_status",
    "z_inc",
    "z_bound",
    "z_gap",
    "z_seconds",
    "t_status",
    "t_inc",
    "t_bound",
    "t_gap",
    "t_seconds",
    "binaries",
    "constraints",
]
REAL_FIELDS = ["teams", "weeks", "v_org", "v_pref", "off_week", "off_week_games", "team_pen"]
REVEAL_FIELDS = ["pub", "w0", "moved_eu", "k", "feasible", "changes", "plan_max", "plan_total"]
FIELDS = ["setting", "draw", "method", *METRICS, *REAL_FIELDS, *R1_FIELDS, *REVEAL_FIELDS]
REAL_METHODS = ("real", "real/C0-fair", "real/C1", "real/C1-sameslots", "real/C1-inweek")


def make_tasks(quick: bool) -> list[Task]:
    draws = DRAWS_QUICK if quick else DRAWS
    return [
        Task(name, k, ("D2/C1",), spec) for name, spec in SETTINGS.items() for k in range(draws)
    ]


def run_task(task: Task) -> list[dict]:
    """Draw k of D2 and C1 days (the postponed list does not apply to a new draw)."""
    season, d = season_of(task.season), design_of(task.season, "D2")
    row: dict = {"setting": task.setting, "draw": task.draw, "method": "D2/C1"}
    if not d.feasible:
        return [{**row, "status": "infeasible_design"}]
    t0 = time.perf_counter()
    fixture = api.run_draw(season, d, task.draw)
    t1 = time.perf_counter()
    a = api.assign_days(season, fixture, "C1", postponed=False)
    t2 = time.perf_counter()
    row.update(t_draw=t1 - t0, t_days=t2 - t1)
    if not a.feasible:
        return [{**row, "status": "infeasible_days"}]
    row.update(schedule_row(season, a.schedule))
    row.update(status=a.steps[-1].status, z_proven=a.z_proven)
    return [row]


# ---- real fixture, same pairings, R1 (main process) -----------------------------------------


def real_schedule(setting: str) -> api.Schedule:
    return api.load_real_fixture(season_of(SETTINGS[setting]), _fixture_csv(setting))


def _fixture_csv(setting: str) -> Path:
    return ROOT / "seasons" / setting / "real_fixture.csv"


def schedule_row(season: api.Season, schedule: api.Schedule) -> dict:
    """Metrics of a dated schedule plus the E7 columns (rule split, off-week games, P_i)."""
    row = metrics_row(season, schedule)
    r = api.evaluate(season, schedule)
    kinds = [v.kind for v in r.violations]
    off = [v for v in r.violations if v.kind == "off_week"]
    row.update(
        teams=season.n_teams,
        weeks=season.n_weeks,
        v_org=sum(k in ORGANISER_KINDS for k in kinds),
        v_pref=sum(k in PREFERENCE_KINDS for k in kinds),
        off_week=len(off),
        off_week_games="; ".join(
            f"{v.teams[0]}-{v.teams[1]}|{v.week + 1}|{v.date.isoformat()}" for v in off
        ),
        team_pen=";".join(f"{t}={p.total}" for t, p in r.penalties),
    )
    return row


def real_rows(setting: str, done: set[str] = frozenset()) -> Iterator[dict]:
    """The real fixture and the same pairings with new days (methods not in `done`).
    The rule split of every row uses the season file itself, so the same-slots
    capacities (its own season) do not count as violations of the others."""
    season, real = season_of(SETTINGS[setting]), real_schedule(setting)
    if "real" not in done:
        report = api.score_fixture(
            season,
            [
                {"week": g.week + 1, "date": d.isoformat(), "home": g.home, "away": g.away}
                for g, d in real.dated_games()
            ],
        )
        row = schedule_row(season, real)
        assert (row["max"], row["total"]) == (report.max, report.total)
        yield {**row, "setting": setting, "draw": -1, "method": "real", "status": "real"}
    sameslots = api.same_slots(season, real)
    for label, method, postponed, s in (
        ("real/C0-fair", "C0-fair", True, season),
        ("real/C1", "C1", True, season),
        ("real/C1-sameslots", "C1", True, sameslots),
        ("real/C1-inweek", "C1", False, season),
    ):
        if label in done:
            continue
        a = api.assign_days(s, real.fixture, method, postponed=postponed)
        if not a.feasible:
            yield {"setting": setting, "draw": -1, "method": label, "status": "none"}
            continue
        row = schedule_row(season, a.schedule)
        status = a.steps[-1].status if method == "C1" else "greedy"
        row.update(setting=setting, draw=-1, method=label, status=status)
        row.update(z_proven=a.z_proven, t_days=sum(s.seconds for s in a.steps))
        yield row


def reveal_first_date(setting: str) -> dt.date:
    """First league-phase European date of the season (`round` column of europe.csv)."""
    rows = pd.read_csv(ROOT / "seasons" / setting / "europe.csv")
    return dt.date.fromisoformat(rows[rows["round"] == "League phase"].date.min())


def reveal_rows(setting: str, quick: bool) -> Iterator[dict]:
    """Part 4: `api.reveal` for the real pairings (C1) and D2/C1 draws 0..9."""
    season, first = season_of(SETTINGS[setting]), reveal_first_date(setting)
    sources = [("real", -1, real_schedule(setting).fixture)]
    sources += [("draw", k, None) for k in range(REVEAL_DRAWS_QUICK if quick else REVEAL_DRAWS)]
    for pub, k, fixture in sources:
        t0 = time.perf_counter()
        r = api.reveal(season, first, REVEAL_DAY, fixture, max(k, 0), budget_curve=True)
        base = {
            "setting": setting,
            "draw": k,
            "pub": pub,
            "w0": r.last_played_week,
            "moved_eu": len(r.moved),
        }
        if r.result is None:
            yield {**base, "method": "reveal/nothing", "status": "none"}
            continue
        yield {
            **base,
            "method": "reveal/nothing",
            "status": "ok",
            "feasible": r.nothing.feasible,
            "changes": 0,
            "max": r.nothing.max,
            "total": r.nothing.total,
            "plan_max": r.planned.max,
            "plan_total": r.planned.total,
        }
        for method, kk, res in [("reveal/unlimited", None, r.result)] + [
            ("reveal/budget", j, b) for j, b in enumerate(r.budget)
        ]:
            yield {
                **base,
                "method": method,
                "status": "ok" if res.feasible else "infeasible",
                "k": kk,
                "feasible": res.feasible,
                "changes": res.changes,
                "max": res.z_star,
                "total": res.total,
                "z_proven": res.z_proven,
                "t_days": time.perf_counter() - t0 if method == "reveal/unlimited" else None,
            }


def add_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--r1-limit", type=float, default=None, help=f"R1 seconds per step ({R1_LIMIT:.0f})"
    )


def r1_limit(a: argparse.Namespace) -> float:
    return a.r1_limit if a.r1_limit is not None else (R1_LIMIT_QUICK if a.quick else R1_LIMIT)


def best_draw(raw: pd.DataFrame, setting: str) -> pd.Series | None:
    d = raw[(raw.setting == setting) & (raw.method == "D2/C1") & (raw.status == "optimal")]
    if d.empty:
        return None
    return d.sort_values(["max", "total", "draw"]).iloc[0]


def r1_row(raw: pd.DataFrame, setting: str, limit: float) -> dict:
    season = season_of(SETTINGS[setting])
    best = best_draw(raw, setting)
    warm = None if best is None else api.plan(season, "D2", int(best.draw), "C1").schedule
    print(
        f"e7: R1 on {setting}, {limit:.0f} s per step, warm start: "
        + (f"draw {int(best.draw)} ({best['max']:.0f}, {best.total:.0f})" if warm else "none"),
        flush=True,
    )
    r = api.solve_reference(season, time_limit=limit, warm_start=warm)
    row = schedule_row(season, r.schedule) if r.feasible else {}
    steps = {st.name: st for st in r.steps}
    row.update(
        setting=setting,
        draw=-1,
        method="R1",
        status="optimal" if r.proven_optimal else ("feasible" if r.feasible else "none"),
        z_proven=bool(steps.get("max") and steps["max"].proven_optimal),
        time_limit=limit,
        warm_draw=-1 if best is None else int(best.draw),
        warm_max=None if best is None else best["max"],
        warm_total=None if best is None else best.total,
        binaries=r.binaries,
        constraints=r.constraints,
    )
    for prefix, name in (("z", "max"), ("t", "total")):
        st = steps.get(name)
        if st is not None:
            row.update(
                {
                    f"{prefix}_status": st.status,
                    f"{prefix}_inc": st.incumbent,
                    f"{prefix}_bound": st.bound,
                    f"{prefix}_gap": st.gap,
                    f"{prefix}_seconds": st.seconds,
                }
            )
    print(
        f"e7: R1 {setting}: max {row.get('z_inc')} (bound {row.get('z_bound')}), "
        f"total {row.get('t_inc')} (bound {row.get('t_bound')})",
        flush=True,
    )
    return row


def followup(raw: pd.DataFrame, a: argparse.Namespace) -> Iterator[dict]:
    """Per season: the real fixture and the same pairings (methods not yet in raw.csv),
    the reveal scenario (if not yet run), then R1 (if not run with the same limit). Each
    row is written as soon as it is yielded."""
    limit = r1_limit(a)
    for setting in SETTINGS:
        rows = raw[raw.setting == setting] if not raw.empty else raw
        have = set(rows.method) if not rows.empty else set()
        if not set(REAL_METHODS) <= have:
            yield from real_rows(setting, have)
        if setting == REVEAL_SEASON and "reveal/nothing" not in have:
            yield from reveal_rows(setting, a.quick)
        done = rows[rows.method == "R1"] if not rows.empty else rows
        if done.empty or float(done.time_limit.iloc[0]) != limit:
            yield r1_row(raw, setting, limit)


# ---- report -----------------------------------------------------------------------------------


def z_floor(r1: pd.Series) -> int:
    """Proven lower bound on max_i P_i of any fixture with the season's rules."""
    b = r1.z_bound if pd.notna(r1.z_bound) else r1.z_inc
    return int(math.ceil(float(b) - 1e-6))


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    out = [main_table(raw, paper), real_table(raw, paper)]
    if not raw[raw.method == "reveal/unlimited"].empty:
        out.append(reveal_table(raw, paper))
    draws = raw[(raw.method == "D2/C1") & (raw.status == "optimal")]
    if not draws.empty:
        out.append(draws_plot(raw, paper))
    if not raw[raw.method == "real"].empty:
        out.append(teams_plot(raw, paper))
    return out


def _one(raw: pd.DataFrame, setting: str, method: str) -> pd.Series | None:
    d = raw[(raw.setting == setting) & (raw.method == method)]
    return None if d.empty else d.iloc[-1]


def main_table(raw: pd.DataFrame, paper: Path) -> Path:
    rows = []
    for setting in SEASONS:
        real = _one(raw, setting, "real")
        head = setting
        if real is not None:
            head += f" ({real.teams:.0f} teams, {real.weeks:.0f} weeks)"
        rows.append(Group(head))
        for method in REAL_METHODS:
            r = _one(raw, setting, method)
            if r is None or r.status == "none":
                continue
            rows.append(
                [
                    LABELS[method],
                    f"{r['max']:.0f}",
                    f"{r.total:.0f}",
                    f"{r.teams_pos:.0f}",
                    f"{r.breaks:.0f}",
                    f"{r.v_org:.0f}",
                    f"{r.v_pref:.0f}",
                    "--",
                ]
            )
        d = raw[(raw.setting == setting) & (raw.method == "D2/C1") & (raw.status == "optimal")]
        if not d.empty:
            share = "--"
            if real is not None:
                share = (
                    f"{100 * (d['max'] < real['max']).mean():.0f} / "
                    f"{100 * (d['max'] == real['max']).mean():.0f} / "
                    f"{100 * (d['max'] > real['max']).mean():.0f}"
                )
            rows.append(
                [
                    f"{LABELS['D2/C1']} ($n$={len(d)})",
                    f"{d['max'].mean():.2f} ({d['max'].min():.0f}--{d['max'].max():.0f})",
                    f"{d.total.mean():.1f}",
                    f"{d.teams_pos.mean():.1f}",
                    f"{d.breaks.mean():.1f}",
                    f"{d.v_org.sum():.0f}",
                    f"{d.v_pref.sum():.0f}",
                    share,
                ]
            )
        r1 = _one(raw, setting, "R1")
        if r1 is not None and r1.status != "none":
            rows.append(
                [
                    LABELS["R1"],
                    f"{r1.z_inc:.0f} (LB {z_floor(r1)})",
                    f"{r1.t_inc:.0f}" if pd.notna(r1.t_inc) else "--",
                    f"{r1.teams_pos:.0f}",
                    f"{r1.breaks:.0f}",
                    f"{r1.v_org:.0f}",
                    f"{r1.v_pref:.0f}",
                    "--",
                ]
            )
    header = [
        "Schedule",
        r"$\max_i P_i$",
        r"$\Sigma_i P_i$",
        r"$P_i{>}0$",
        "breaks",
        "org.",
        "pref.",
        "draws $<$/$=$/$>$\nreal \\%",
    ]
    align = "lrrrrrrr"
    # organiser / preference violations: a column only if some schedule has one
    data = [r for r in rows if not isinstance(r, Group)]
    if all(float(r[5]) == 0 and float(r[6]) == 0 for r in data):
        rows = [r if isinstance(r, Group) else [*r[:5], r[7]] for r in rows]
        header = [*header[:5], header[7]]
        align = "lrrrrr"
        clean = (
            " No schedule breaks an organiser-type rule (same date or week, European date, "
            "stadium clash, big-team spacing) or one of our preferences (day capacity, "
            "closed days, city cap)."
        )
    else:
        clean = ""
    return latex_table(
        paper / "tables" / "e7_main.tex",
        header,
        rows,
        'E7: real S\\"uper Lig first halves vs the method, same season file and code for both '
        "seasons (19 teams with BYE, 18 teams). pairings: the real fixture with only "
        "the match days re-assigned, postponed games fixed to their real dates; same: C1 with "
        "exactly the real number of games per day in every week (real slots), or with the "
        "postponed games played in their own week instead. D2/C1: mean "
        r"(min--max) of $\max_i P_i$ over the draws (a new draw ignores the postponed list); "
        r"R1: incumbent and proven lower bound (LB) on $\max_i P_i$ of any fixture with the "
        "same rules (no postponed games). "
        + (
            "org./pref.: hard-rule violations of organiser-type rules (same date or week, "
            "European date, stadium clash, big-team spacing) and of our own preferences (day "
            "capacity, closed days, city cap), summed over the draws. "
            if not clean
            else ""
        )
        + "The preferences are taken from the real fixtures (capacities and city cap = their "
        "maxima), so the real fixtures meet them by construction." + clean + " Off-week "
        "(postponed) games: Table~\\ref{tab:e7real}. Last column: share of draws "
        r"with $\max_i P_i$ below / equal to / above the real fixture.",
        "tab:e7",
        align=align,
    )


def real_table(raw: pd.DataFrame, paper: Path) -> Path:
    """Off-week (postponed) games of the real fixtures and their rest penalty context."""
    rows = []
    for setting in SEASONS:
        real = _one(raw, setting, "real")
        if real is None or not isinstance(real.off_week_games, str):
            continue
        for item in real.off_week_games.split("; "):
            game, week, date = item.split("|")
            rows.append([setting, game.replace("-", "--"), week, date])
    return latex_table(
        paper / "tables" / "e7_real.tex",
        ["Season", "game", "week", "played on"],
        rows,
        "E7: games of the real fixtures played outside their league week (postponed by the "
        "TFF; all involve clubs in European qualifiers or play-offs). They are listed in "
        "the season file, fixed to these dates in Stage C, outside the day capacity, and "
        "their rest penalties count where they were played.",
        "tab:e7real",
        align="llrl",
    )


def reveal_table(raw: pd.DataFrame, paper: Path) -> Path:
    """Part 4: per published schedule planned max / sum, do nothing, unlimited
    reschedule and the budget curve (max / sum for k = 0 .. changes − 1)."""
    d = raw[(raw.setting == REVEAL_SEASON) & raw.method.astype(str).str.startswith("reveal/")]
    rows = []
    for (pub, k), g in d.groupby(["pub", "draw"], sort=False):
        nothing = g[g.method == "reveal/nothing"].iloc[0]
        unl = g[g.method == "reveal/unlimited"]
        if unl.empty:
            continue
        u = unl.iloc[0]
        budget = g[g.method == "reveal/budget"].sort_values("k")
        curve = ", ".join(
            f"{b['max']:.0f}/{b.total:.0f}" if str(b.feasible).lower() == "true" else "--"
            for _, b in budget.iterrows()
        )
        name = "real pairings, C1" if pub == "real" else f"D2/C1 draw {int(k)}"
        rows.append(
            [
                name,
                f"{nothing.plan_max:.0f} / {nothing.plan_total:.0f}",
                f"{nothing['max']:.0f} / {nothing.total:.0f}",
                f"{u['max']:.0f} / {u.total:.0f}",
                f"{u.changes:.0f}",
                curve or "--",
            ]
        )
    w0 = int(d.w0.dropna().iloc[0]) if not d.empty else 0
    moved = int(d.moved_eu.dropna().iloc[0]) if not d.empty else 0
    return latex_table(
        paper / "tables" / "e7_reveal.tex",
        [
            "Published",
            "planned",
            "do\nnothing",
            "resched.",
            "chan-\nges",
            "budget\n$k=0,1,\\dots$",
        ],
        rows,
        f"E7, reveal scenario on the real {REVEAL_SEASON} calendar: planned with every "
        "league-phase European game on the Thursday of its week, the real days revealed "
        f"after $w_0={w0}$ played weeks ({moved} games on another day: Tuesday or "
        "Wednesday), then the unplayed match days rescheduled (min $\\max_i P_i$, then "
        r"changes, then $\Sigma_i P_i$). Values are $\max_i P_i$ / $\Sigma_i P_i$; "
        "planned: under the assumed calendar; do nothing: the published days under the real "
        "calendar; budget: at most $k$ changed games, for $k$ below the unlimited number of "
        "changes.",
        "tab:e7reveal",
        align="lrrrrl",
    )


MARKS = (  # method, marker, filled, legend label (real pairings with new days)
    ("real", "v", False, "real (TFF)"),
    ("real/C1", "D", True, "C1 days"),
    ("real/C1-sameslots", "o", False, "C1, real slots"),
    ("real/C1-inweek", "s", False, "C1, postp. in week"),
)


def draws_plot(raw: pd.DataFrame, paper: Path) -> Path:
    """max_i P_i over the draws, with the real fixture, the real pairings with C1 days
    (postponed games fixed / in their own week) and R1's proven bound."""
    fig, axes = figure(2.4, ncols=len(SEASONS), sharey=True)
    for ax, setting in zip(np.atleast_1d(axes), SEASONS, strict=True):
        d = raw[(raw.setting == setting) & (raw.method == "D2/C1") & (raw.status == "optimal")]
        if d.empty:
            continue
        v = d["max"].astype(int)
        marks = {m: _one(raw, setting, m) for m, *_ in MARKS}
        top = max([v.max()] + [float(r["max"]) for r in marks.values() if r is not None])
        xs = np.arange(0, int(top) + 2)
        ax.bar(
            xs,
            [(v == x).mean() for x in xs],
            0.7,
            color="0.75",
            edgecolor="black",
            linewidth=0.5,
            label="D2/C1 draws",
        )
        for k, (m, marker, filled, label) in enumerate(MARKS):
            r = marks[m]
            if r is not None and r.status != "none":
                ax.plot(
                    [r["max"]],
                    [0.04 + 0.08 * k],
                    marker=marker,
                    color="black",
                    markersize=4,
                    linestyle="none",
                    markerfacecolor="black" if filled else "white",
                    label=label,
                )
        r1 = _one(raw, setting, "R1")
        if r1 is not None and r1.status != "none":
            ax.axvline(
                z_floor(r1) - 0.45, color="black", linestyle="--", linewidth=0.8, label="R1 bound"
            )
        ax.set_xticks(xs)
        ax.set_title(setting)
        ax.set_xlabel(r"$\mathrm{max}_i\,P_i$")
    np.atleast_1d(axes)[0].set_ylabel("share of draws")
    handles, labels = np.atleast_1d(axes)[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, fontsize=7)
    return save(fig, paper / "figures" / "e7_draws.pdf", rect=(0, 0, 1, 0.78))


def teams_plot(raw: pd.DataFrame, paper: Path) -> Path:
    """P_i of every team, sorted: real fixture vs the same pairings with C1 days
    (postponed games fixed to their real dates / played in their own week)."""
    lines = (
        ("real", "real (TFF)", "-"),
        ("real/C1", "real pairings, C1", "--"),
        ("real/C1-sameslots", "real pairings, C1, real slots", "-."),
        ("real/C1-inweek", "real pairings, C1, postponed in week", ":"),
    )
    fig, axes = figure(2.3, ncols=len(SEASONS), sharey=True)
    for ax, setting in zip(np.atleast_1d(axes), SEASONS, strict=True):
        for m, label, style in lines:
            r = _one(raw, setting, m)
            if r is None or not isinstance(r.team_pen, str):
                continue
            p = sorted((int(x.split("=")[1]) for x in r.team_pen.split(";")), reverse=True)
            xs = np.arange(1, len(p) + 1)
            ax.step(xs, p, where="mid", color="black", linestyle=style, label=label)
        ax.set_title(setting)
        ax.set_xlabel("team (sorted)")
    np.atleast_1d(axes)[0].set_ylabel(r"$P_i$")
    handles, labels = np.atleast_1d(axes)[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False)
    return save(fig, paper / "figures" / "e7_teams.pdf", rect=(0, 0, 1, 0.74))


def expected_wall_time(argv: Sequence[str] | None) -> str:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--r1-limit", type=float, default=None)
    a, _ = ap.parse_known_args(argv)
    draws = estimate_seconds(make_tasks(a.quick)) / max(1, a.workers)
    limit = r1_limit(a)
    r1 = len(SEASONS) * 2 * limit
    return (
        f"e7: expected wall time up to {(draws + r1 + 30) / 60:.0f} min (draws "
        f"{draws / 60:.1f} min on {a.workers} worker(s); R1 up to 2 x {limit:.0f} s per "
        f"season, {len(SEASONS)} seasons, in the main process; real fixture and same "
        "pairings, reveal < 1 min)"
    )


def main(argv: Sequence[str] | None = None) -> dict:
    if "--report-only" not in (argv or []):
        print(expected_wall_time(argv), flush=True)
    return run_experiment(
        NAME,
        argv,
        FIELDS,
        make_tasks,
        run_task,
        report,
        __doc__.split("\n")[0],
        add_args=add_args,
        followup=followup,
    )


if __name__ == "__main__":
    main()
