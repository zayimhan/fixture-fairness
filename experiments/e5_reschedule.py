"""E5 — reschedule after a European date change: fairness vs stability (docs/EXPERIMENTS.md)

Published schedules: D2/C1 of synth-18-hard, draws 0–9. Two scenario types:

* A (one game moves): after w₀ ∈ {3, 8, 12} played weeks, one European game after week w₀
  moves by one day (Tue → Wed, Thu → Wed, Wed → Tue or Thu; venue unchanged); 100 random
  scenarios per w₀ (scenario j uses published draw j mod 10 and `random.Random(seed)`
  with seed = 100,000 + 1,000 w₀ + j).
* B ("UEFA reveal"): the schedule is planned with every league-phase European game on the
  Thursday of its midweek (qualifier midweeks unchanged); then the real days of the
  season are revealed at once; w₀ = the last week before the first league-phase game.

Per scenario: "do nothing" (the published days under the new calendar), the unlimited
reschedule (MODEL §8: min max_i P_i → min changed games → min Σ_i P_i) and the budget
curve k = 0, 1, … below the unlimited number of changes (at k = that number the budget
result equals the unlimited one, so it is not solved again).

    python -m experiments.e5_reschedule [--workers 4] [--quick] [--report-only]
"""

from __future__ import annotations

import datetime as dt
import math
import random
import time
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.common import (
    LINESTYLES,
    MARKERS,
    Task,
    figure,
    file_season,
    latex_table,
    run_experiment,
    save,
    season_of,
    stats,
)
from fixture_opt import api

NAME = "e5"
SEASON = file_season("synth-18-hard")
SEASON_NAME = "synth-18-hard"
PUBLISHED = 10  # published schedules: D2/C1 draws 0..9
W0S = (3, 8, 12)
SCENARIOS = 100  # per w₀ (type A)
THURSDAY = 3  # dt.date.weekday()
FIELDS = [
    "setting",
    "kind",
    "w0",
    "draw",
    "pub_draw",
    "team",
    "old_date",
    "new_date",
    "moved_eu",
    "method",
    "k",
    "feasible",
    "changes",
    "max",
    "total",
    "z_proven",
    "forced",
    "v_hard",
    "seconds",
    "reason",
]
# measured in the quick run (one worker): seconds per task, published plans included
TASK_SECONDS = {"A": 0.4, "B": 3.0}


# ---- scenarios -------------------------------------------------------------------------------


def midweek(season: api.Season, t: dt.date) -> int:
    """0-based league week w whose midweek (after its last match day) contains date t."""
    return max(w for w in range(season.n_weeks) if season.date(w, season.day_names[0]) < t)


def league_phase(season: api.Season, qualifier_weeks: int) -> tuple[list, int]:
    """European games after the first `qualifier_weeks` midweeks with European games, and
    w₀ = the played weeks (1-based count) before the first of them."""
    weeks = sorted({midweek(season, e.date) for e in season.europe})
    first = weeks[qualifier_weeks]
    games = [e for e in season.europe if midweek(season, e.date) >= first]
    return games, first + 1


def b_setup(spec) -> tuple[api.Season, int]:
    """The season as planned in type B (league phase on Thursday) and w₀."""
    season = season_of(spec)
    games, w0 = league_phase(season, api.synth_params(SEASON_NAME).qualifier_weeks)
    planned = season
    for e in games:
        thursday = e.date + dt.timedelta(days=THURSDAY - e.date.weekday())
        if thursday != e.date:
            planned = api.move_europe_game(planned, e.team, e.date, thursday)
    return planned, w0


assumed = cache(b_setup)


def a_scenario(season: api.Season, w0: int, j: int) -> tuple[str, dt.date, dt.date]:
    """Scenario j of type A: (team, old date, new date)."""
    rng = random.Random(100_000 + 1_000 * w0 + j)
    last = season.date(w0 - 1, season.day_names[-1])
    candidates = [e for e in season.europe if e.date > last]
    e = rng.choice(candidates)
    day = e.date.weekday()  # Tue 1, Wed 2, Thu 3
    shift = {1: 1, 3: -1}.get(day) or rng.choice((-1, 1))
    return e.team, e.date, e.date + dt.timedelta(days=shift)


def make_tasks(quick: bool) -> list[Task]:
    season = season_of(SEASON)
    n = 3 if quick else SCENARIOS
    tasks = []
    for w0 in W0S:
        for j in range(n):
            team, old, new = a_scenario(season, w0, j)
            extra = (
                ("kind", "A"),
                ("w0", w0),
                ("pub_draw", j % PUBLISHED),
                ("team", team),
                ("old", old),
                ("new", new),
            )
            tasks.append(Task(f"A-w{w0}", j, ("nothing", "unlimited"), SEASON, extra))
    for k in range(2 if quick else PUBLISHED):
        tasks.append(
            Task("B", k, ("nothing", "unlimited"), SEASON, (("kind", "B"), ("pub_draw", k)))
        )
    return tasks


def estimate(tasks: Sequence[Task]) -> float:
    return sum(TASK_SECONDS[t.get("kind")] for t in tasks)


@cache
def published(spec, draw: int, planned_thursday: bool) -> api.Schedule:
    season = assumed(spec)[0] if planned_thursday else season_of(spec)
    r = api.plan(season, "D2", draw, "C1")
    if not r.ok:
        raise RuntimeError(f"published draw {draw}: {r.message}")
    return r.schedule


# ---- one scenario ------------------------------------------------------------------------------


def run_task(task: Task) -> list[dict]:
    season = season_of(task.season)
    kind, pub_draw = task.get("kind"), task.get("pub_draw")
    if kind == "A":
        w0 = task.get("w0")
        new = api.move_europe_game(season, task.get("team"), task.get("old"), task.get("new"))
        old_season, pub = season, published(task.season, pub_draw, False)
        moved = 1
        base = {"team": task.get("team"), "old_date": task.get("old"), "new_date": task.get("new")}
    else:
        old_season, w0 = assumed(task.season)
        new, pub = season, published(task.season, pub_draw, True)
        moved = sum(1 for a, b in zip(old_season.europe, new.europe, strict=True) if a != b)
        base = {}
    base.update(setting=task.setting, kind=kind, w0=w0, draw=task.draw, pub_draw=pub_draw)
    base["moved_eu"] = moved

    rep = api.evaluate(new, pub)
    rows = [
        {
            **base,
            "method": "nothing",
            "feasible": rep.feasible,
            "changes": 0,
            "max": rep.max,
            "total": rep.total,
            "v_hard": len(rep.hard_violations),
        }
    ]
    t = time.perf_counter()
    unl = api.reschedule(new, pub, w0, None, old_season)
    rows.append(result_row(base, "unlimited", None, unl, time.perf_counter() - t))
    for k in range(unl.changes or 0):
        t = time.perf_counter()
        r = api.reschedule(new, pub, w0, k, old_season)
        rows.append(result_row(base, "budget", k, r, time.perf_counter() - t))
    return rows


def result_row(base: dict, method: str, k: int | None, r, seconds: float) -> dict:
    return {
        **base,
        "method": method,
        "k": k,
        "feasible": r.feasible,
        "changes": r.changes,
        "max": r.z_star,
        "total": r.total,
        "z_proven": r.z_proven,
        "forced": len(r.forced),
        "seconds": seconds,
        "reason": r.reason[:120],
    }


# ---- report -------------------------------------------------------------------------------------

SETTINGS = (*(f"A-w{w}" for w in W0S), "B")
LABELS = {**{f"A-w{w}": f"A, $w_0={w}$" for w in W0S}, "B": "B (reveal)"}


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    return [main_table(raw, paper), budget_table(raw, paper), budget_plot(raw, paper)]


def as_bool(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower() == "true"


def curve(raw: pd.DataFrame, setting: str) -> pd.DataFrame:
    """One row per (scenario, k), k = 0..K (K = most unlimited changes of the setting):
    the budget result if solved, else the unlimited result once k ≥ its changes;
    `feasible` False where the budget k is too small."""
    d = raw[raw.setting == setting]
    unl = d[d.method == "unlimited"].set_index("draw")
    if unl.empty:
        return pd.DataFrame(columns=["draw", "k", "feasible", "max", "total"])
    budget = {(int(r.draw), int(r.k)): r for r in d[d.method == "budget"].itertuples()}
    top = int(unl.changes.max())
    rows = []
    for draw, u in unl.iterrows():
        for k in range(top + 1):
            if k >= u.changes:
                rows.append((draw, k, True, u["max"], u["total"]))
            else:
                b = budget.get((int(draw), k))
                ok = b is not None and str(b.feasible).lower() == "true"
                rows.append((draw, k, ok, b.max if ok else np.nan, b.total if ok else np.nan))
    return pd.DataFrame(rows, columns=["draw", "k", "feasible", "max", "total"])


def main_table(raw: pd.DataFrame, paper: Path) -> Path:
    rows = []
    infeasible: list[float] = []
    times: list[float] = []
    counts: list[str] = []
    for setting in SETTINGS:
        d = raw[raw.setting == setting]
        nothing = d[d.method == "nothing"].set_index("draw")
        unl = d[d.method == "unlimited"].set_index("draw")
        if unl.empty:
            continue
        c = curve(raw, setting)
        k0 = c[c.k == 0]
        times.extend(unl.seconds.astype(float))
        counts.append(f"{len(unl)}")
        improved = (unl["max"] < nothing.loc[unl.index, "max"]).mean()
        infeasible.append(100 * (1 - k0.feasible.mean()))
        rows.append(
            [
                LABELS[setting],
                f"{nothing['max'].mean():.2f} / {nothing['total'].mean():.1f}",
                f"{unl['max'].mean():.2f} / {unl['total'].mean():.1f}",
                f"{unl.changes.mean():.1f} ({unl.changes.max():.0f})",
                f"{100 * improved:.0f}",
            ]
        )
    t = stats(times)
    k0_note = (
        r" With $k{=}0$ (no change) every scenario stays feasible: no published day becomes "
        "forbidden."
        if infeasible and max(infeasible) == 0
        else r" Scenarios infeasible with $k{=}0$: "
        + ", ".join(f"{x:.0f}\\,\\%" for x in infeasible)
        + "."
    )
    return latex_table(
        paper / "tables" / "e5_main.tex",
        [
            "Scenario",
            "do nothing\n$\\max_i P_i$ / $\\Sigma$",
            "resched.\n$\\max_i P_i$ / $\\Sigma$",
            "changes\nmean (max)",
            "impr.\n\\%",
        ],
        rows,
        f"E5: reschedule of published D2/C1 schedules ({SEASON_NAME}, draws 0--{PUBLISHED - 1}) "
        r"after European date changes, " + " / ".join(counts) + " scenarios. A: one game "
        r"moves by one day after $w_0$ played weeks; "
        "B: planned with the league phase on Thursday, real days revealed before the first "
        "league-phase game. do nothing: published days under the new calendar; resched.: "
        r"unlimited reschedule (min $\max_i P_i$, then changes, then $\Sigma_i P_i$); impr.: "
        r"scenarios where the reschedule lowers $\max_i P_i$. All three steps of an unlimited "
        f"reschedule take {t['median']:.2f}\\,s (median), at most {t['worst']:.1f}\\,s." + k0_note,
        "tab:e5",
        align="lrrrr",
    )


def table_ks(top: int) -> list[int]:
    return [k for k in (*range(7), 8, 10, 15, 20, 30, 40, 60) if k <= top]


def budget_table(raw: pd.DataFrame, paper: Path) -> Path:
    rows = []
    for setting in SETTINGS:
        c = curve(raw, setting)
        if c.empty:
            continue
        for k in table_ks(int(c.k.max())):
            d = c[c.k == k]
            ok = d[d.feasible]
            rows.append(
                [
                    LABELS[setting],
                    k,
                    f"{100 * (1 - d.feasible.mean()):.0f}",
                    ok["max"].mean() if len(ok) else "--",
                    ok["total"].mean() if len(ok) else "--",
                ]
            )
    return latex_table(
        paper / "tables" / "e5_budget.tex",
        ["Scenario", "$k$", r"infeas. \%", r"mean $\max_i P_i$", r"mean $\Sigma_i P_i$"],
        rows,
        r"E5: change budget $k$ (at most $k$ published days change). infeas.: scenarios with "
        "no schedule within the budget; the means are over the feasible scenarios. For $k$ "
        "at or above a scenario's unlimited number of changes its unlimited result is used.",
        "tab:e5-budget",
        align="lrrrr",
    )


def budget_plot(raw: pd.DataFrame, paper: Path) -> Path:
    """Mean max_i P_i vs budget k (feasible scenarios), do-nothing level dashed."""
    fig, (left, right) = figure(2.2, ncols=2, sharey=False)
    for i, setting in enumerate(SETTINGS):
        c = curve(raw, setting)
        if c.empty:
            continue
        ax = right if setting == "B" else left
        nothing = raw[(raw.setting == setting) & (raw.method == "nothing")]["max"].mean()
        mean = c[c.feasible].groupby("k")["max"].mean()
        gray = ("0.0", "0.35", "0.6", "0.0")[i]
        ax.plot(
            mean.index,
            mean.values,
            color=gray,
            linestyle="-",
            marker=MARKERS[i],
            markersize=2.5,
            label=LABELS[setting],
        )
        ax.axhline(nothing, color=gray, linestyle=LINESTYLES[1], linewidth=0.8)
    for ax, title in ((left, "A: one game moves"), (right, "B: days revealed")):
        ax.set_title(title)
        ax.set_xlabel("change budget $k$")
        top = max(0, math.floor(ax.get_xlim()[1]))
        ax.set_xticks(range(0, top + 1, max(1, math.ceil((top + 1) / 8))))
        ax.set_xlim(-0.5, top + 0.5)
        ax.set_ylim(bottom=0)  # an axis from 0: small differences are not exaggerated
    left.set_ylabel(r"mean $\mathrm{max}_i\,P_i$")
    left.legend(frameon=False, loc="lower left", fontsize=8)  # subscript w_0 >= 5.6 pt
    return save(fig, paper / "figures" / "e5_budget_curve.pdf")


def main(argv: Sequence[str] | None = None) -> dict:
    return run_experiment(
        NAME,
        argv,
        FIELDS,
        make_tasks,
        run_task,
        report,
        __doc__.split("\n")[0],
        estimate=estimate,
    )


if __name__ == "__main__":
    main()
