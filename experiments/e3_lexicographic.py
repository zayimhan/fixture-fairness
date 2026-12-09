"""E3 — what does the lexicographic objective buy? (docs/EXPERIMENTS.md)

D2/C1 (min max_i P_i, then min Σ_i P_i) vs D2/C1-sum (min Σ_i P_i only) on the same D2
draws, with the best greedy baseline D2/C0-fair as a reference: synth-18 and
synth-18-hard, 1,000 draws each. Metrics: max_i P_i, Σ_i P_i, teams at the max, teams with P_i > 0;
paired differences (95 % bootstrap CI, Wilcoxon p) and the sorted team penalties
(Lorenz-style) of the three methods.

    python -m experiments.e3_lexicographic [--workers 4] [--quick] [--report-only]
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.common import (
    METHOD_COLOR,
    METRICS,
    Group,
    Task,
    figure,
    file_season,
    fmt_ci,
    fmt_p,
    latex_table,
    paired,
    run_experiment,
    save,
    solve_draw,
    stats,
)

NAME = "e3"
METHODS = ("D2/C1", "D2/C1-sum", "D2/C0-fair")
SEASONS = ("synth-18", "synth-18-hard")
FIGURE_SEASON = "synth-18-hard"
FIELDS = ["setting", "season", "draw", "method", *METRICS]
# style per method: (colour, line style, marker, marker face)
STYLE = {
    "D2/C1": (METHOD_COLOR["D2/C1"], "-", "o", METHOD_COLOR["D2/C1"]),
    "D2/C1-sum": (METHOD_COLOR["D2/C1-sum"], "--", "s", "white"),
    "D2/C0-fair": (METHOD_COLOR["D2/C0-fair"], ":", "^", "white"),
}


def make_tasks(quick: bool) -> list[Task]:
    draws = 3 if quick else 1000
    return [
        Task(s, k, METHODS, file_season(s), (("season", s),)) for s in SEASONS for k in range(draws)
    ]


def run_task(task: Task) -> list[dict]:
    rows = []
    for label in task.methods:
        design, method = label.split("/")
        row = solve_draw(task.season, design, method, task.draw)
        row.update(setting=task.setting, season=task.get("season"), draw=task.draw, method=label)
        rows.append(row)
    return rows


# ---- report -----------------------------------------------------------------------------------


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    ok = raw[~raw.status.astype(str).str.startswith("infeasible")]
    return [main_table(ok, paper), paired_table(ok, paper), sorted_plot(ok, paper)]


def main_table(df: pd.DataFrame, paper: Path) -> Path:
    rows: list = []
    for season in SEASONS:
        rows.append(Group(season))
        for m in METHODS:
            d = df[(df.season == season) & (df.method == m)]
            if d.empty:
                continue
            s = stats(d["max"])
            rows.append(
                [
                    m,
                    f"{s['mean']:.2f} ({s['worst']:.0f})",
                    s["p95"],
                    d["total"].mean(),
                    at_max(d).mean(),
                    d["teams_pos"].mean(),
                    d["league"].mean(),
                ]
            )
    n = df.groupby(["season", "method"]).size().min() if len(df) else 0
    return latex_table(
        paper / "tables" / "e3_main.tex",
        [
            "Method",
            "$\\max_i P_i$\nmean (worst)",
            "p95",
            r"$\Sigma_i P_i$",
            "at\nmax",
            "$P_i{>}0$",
            r"$\Sigma P^L$",
        ],
        rows,
        f"E3: lexicographic C1 vs C1-sum (total only) on the same D2 draws ({n} per "
        "season), with the fairness-aware greedy C0-fair as reference. at max: teams "
        r"sharing the worst penalty $\max_i P_i$; $P_i{>}0$: teams with a penalty (every "
        r"draw has a team with $P_i = 0$, so the range equals $\max_i P_i$).",
        "tab:e3",
        align="lrrrrrr",
    )


def paired_table(df: pd.DataFrame, paper: Path) -> Path:
    rows: list = []
    ns: set[int] = set()
    for season in SEASONS:
        d = df[df.season == season]
        rows.append(Group(season))
        for other in METHODS[1:]:
            for value, label in (("max", r"$\max_i P_i$"), ("total", r"$\Sigma_i P_i$")):
                r = paired(d, "D2/C1", other, value)
                if not r["n"]:
                    continue
                ns.add(r["n"])
                rows.append(
                    [
                        other,
                        label,
                        fmt_ci(r),
                        fmt_p(r["p"]),
                        f"{100 * r['lower']:.1f}/{100 * r['tie']:.1f}/{100 * r['higher']:.1f}",
                    ]
                )
    n = f" {ns.pop()} draws per season." if len(ns) == 1 else ""
    return latex_table(
        paper / "tables" / "e3_paired.tex",
        ["vs $X$", "metric", "$\\Delta$\n[95\\,\\% CI]", "$p$", "lower/eq./\nhigher \\%"],
        rows,
        r"E3: D2/C1 vs $X$ on the same draws. $\Delta$: mean of metric(D2/C1) $-$ metric($X$) "
        r"with a 95\,\% bootstrap CI; $p$: Wilcoxon signed-rank test (two-sided); last "
        "column: share of draws where D2/C1 is lower / equal / higher." + n,
        "tab:e3-paired",
        align="lllrr",
    )


def at_max(df: pd.DataFrame) -> pd.Series:
    """Number of teams whose penalty equals max_i P_i, per row."""
    return (
        df["penalties"]
        .astype(str)
        .map(lambda s: (lambda v: v.count(max(v)) if v else 0)([int(x) for x in s.split(";") if x]))
    )


def sorted_profiles(df: pd.DataFrame) -> np.ndarray:
    """One row per draw: the team penalties sorted from the worst-off team down."""
    rows = [[int(v) for v in str(s).split(";") if v != ""] for s in df["penalties"].dropna()]
    width = max((len(r) for r in rows), default=0)
    return np.asarray([sorted(r, reverse=True) + [0] * (width - len(r)) for r in rows], float)


def sorted_plot(df: pd.DataFrame, paper: Path) -> Path:
    """Left: mean penalty of the k-th worst-off team. Right: Lorenz-style curve, share of
    Σ_i P_i carried by the k worst-off teams (pooled over draws)."""
    fig, (left, right) = figure(2.2, ncols=2, sharey=False)
    d = df[df.season == FIGURE_SEASON]
    for m in METHODS:
        prof = sorted_profiles(d[d.method == m])
        if prof.size == 0:
            continue
        gray, ls, marker, face = STYLE[m]
        k = np.arange(1, prof.shape[1] + 1)
        style = dict(color=gray, linestyle=ls, marker=marker, markersize=2.5, markerfacecolor=face)
        left.plot(k, prof.mean(axis=0), label=m, **style)
        total = prof.sum()
        share = np.cumsum(prof.sum(axis=0)) / total if total else np.zeros_like(k, float)
        right.plot(k, share, **style)
    left.set_xlabel("$k$-th worst-off team")
    left.set_ylabel("mean $P_{(k)}$")
    left.legend(frameon=False)
    right.set_xlabel("$k$ worst-off teams")
    right.set_ylabel(r"share of $\Sigma_i P_i$")
    right.set_ylim(0, 1.02)
    return save(fig, paper / "figures" / "e3_sorted_penalties.pdf")


def main(argv: Sequence[str] | None = None) -> dict:
    return run_experiment(NAME, argv, FIELDS, make_tasks, run_task, report, __doc__.split("\n")[0])


if __name__ == "__main__":
    main()
