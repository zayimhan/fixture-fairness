"""E1 — does the method beat manual-like planning? (docs/EXPERIMENTS.md)

Baselines vs the proposed D2/C1 (all hard rules, fairness ILP) on the same draw seeds:
D0/C0 (plain lottery, greedy days in fixture order: today's practice), D2/C0 (the same
greedy on the D2 draw), D2/C0-prio (constrained games first) and D2/C0-fair (constrained
games first, day that keeps the worse-off team lowest), MODEL §7. Synth-18 and
synth-18-hard (1,000 draws each), and a sweep over the number of European teams m = 3..7
(synth-18-hard with its first m competitions, season seeds 1-3, 200 draws each). Every
"D2/C1 vs X" comparison is paired: mean difference of max_i P_i with a 95 % bootstrap CI
and the Wilcoxon signed-rank p-value.

    python -m experiments.e1_manual_vs_method [--workers 4] [--quick] [--report-only]
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd
from matplotlib.colors import to_rgba
from matplotlib.ticker import MaxNLocator

from experiments.common import (
    INK,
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
    synth_spec,
)
from fixture_opt import api

NAME = "e1"
METHODS = ("D0/C0", "D2/C0", "D2/C0-prio", "D2/C0-fair", "D2/C1")
PROPOSED = "D2/C1"
BASELINES = METHODS[:-1]
# plot style per method: (colour, line style, marker, marker face); line styles and
# markers keep the methods apart in a grayscale print
STYLE = {
    "D0/C0": (METHOD_COLOR["D0/C0"], ":", "x", METHOD_COLOR["D0/C0"]),
    "D2/C0": (METHOD_COLOR["D2/C0"], ":", "+", METHOD_COLOR["D2/C0"]),
    "D2/C0-prio": (METHOD_COLOR["D2/C0-prio"], "--", "s", "white"),
    "D2/C0-fair": (METHOD_COLOR["D2/C0-fair"], "-.", "^", "white"),
    "D2/C1": (METHOD_COLOR["D2/C1"], "-", "o", METHOD_COLOR["D2/C1"]),
}
SEASONS = ("synth-18", "synth-18-hard")
EUROPE_TEAMS = (3, 4, 5, 6, 7)
SEASON_SEEDS = (1, 2, 3)
FIELDS = ["setting", "group", "season", "n_europe", "season_seed", "draw", "method", *METRICS]


def make_tasks(quick: bool) -> list[Task]:
    draws_main, draws_sweep = (3, 2) if quick else (1000, 200)
    tasks = [
        Task(s, k, METHODS, file_season(s), (("group", "main"),))
        for s in SEASONS
        for k in range(draws_main)
    ]
    comps = api.synth_params("synth-18-hard").competitions
    for m in (3, 7) if quick else EUROPE_TEAMS:
        for seed in (1,) if quick else SEASON_SEEDS:
            spec = synth_spec(
                "synth-18-hard",
                name=f"synth-18-eu{m}-s{seed}",
                competitions=comps[:m],
                europe_big=min(4, m),
                seed=seed,
            )
            extra = (("group", "europe"), ("n_europe", m), ("season_seed", seed))
            tasks += [Task(f"eu{m}-s{seed}", k, METHODS, spec, extra) for k in range(draws_sweep)]
    return tasks


def run_task(task: Task) -> list[dict]:
    rows = []
    for label in task.methods:
        design, method = label.split("/")
        row = solve_draw(task.season, design, method, task.draw)
        row.update(
            setting=task.setting,
            group=task.get("group"),
            season=task.setting if task.get("group") == "main" else "synth-18-hard",
            n_europe=task.get("n_europe", ""),
            season_seed=task.get("season_seed", ""),
            draw=task.draw,
            method=label,
        )
        rows.append(row)
    return rows


# ---- report -----------------------------------------------------------------------------------


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    ok = raw[~raw.status.astype(str).str.startswith("infeasible")]
    main = ok[ok.group == "main"]
    out = [main_table(main, paper), box_plot(main, paper)]
    europe = ok[ok.group == "europe"]
    if not europe.empty:
        out += [europe_table(europe, paper), europe_plot(europe, paper)]
    out.append(paired_table(main, europe, paper))
    return out


def main_table(main: pd.DataFrame, paper: Path) -> Path:
    rows: list = []
    breaks: set[float] = set()
    for season in SEASONS:
        df = main[main.season == season]
        rows.append(Group(season))
        for m in METHODS:
            d = df[df.method == m]
            if d.empty:
                continue
            s = stats(d["max"])
            breaks |= set(d["breaks"].round(2))
            rows.append(
                [
                    m,
                    f"{s['mean']:.2f} ({s['worst']:.0f})",
                    s["p95"],
                    d["total"].mean(),
                    d["teams_pos"].mean(),
                    d["league"].mean(),
                    100 * (d["v_draw"] > 0).mean(),
                ]
            )
    n = main.groupby("method").size().min() // max(1, main.season.nunique())
    same = f" Every schedule has {breaks.pop():.0f} breaks." if len(breaks) == 1 else ""
    return latex_table(
        paper / "tables" / "e1_main.tex",
        [
            "Method",
            "$\\max_i P_i$\nmean (worst)",
            "p95",
            "$\\Sigma_i P_i$",
            "$P_i{>}0$",
            "$\\Sigma P^L$",
            "viol.\n\\%",
        ],
        rows,
        "E1: manual-like planning, greedy baselines and the proposed method",
        "tab:e1",
        align="lrrrrrr",
        note="D0/C0: plain lottery and greedy days (manual-like); on the D2 draw: C0 in fixture "
        "order, C0-prio constrained games first, C0-fair constrained games first and the day "
        f"that keeps the worse-off team lowest; D2/C1: proposed. {n} draws per season, same "
        "draw seeds, means over the draws. $P_i{>}0$: teams with a penalty; viol.\\,\\%: "
        "draws breaking a draw rule (big spacing, city cap, shared stadium)."
        f"{same}",
    )


def paired_table(main: pd.DataFrame, europe: pd.DataFrame, paper: Path) -> Path:
    """D2/C1 vs every baseline on the same draws: mean difference of max_i P_i (negative:
    D2/C1 lower) with 95 % bootstrap CI, Wilcoxon p, shares lower / equal / higher."""
    groups = [(s, main[main.season == s]) for s in SEASONS]
    if not europe.empty:
        groups.append(("sweep $m{=}3..7$", europe))
    rows: list = []
    for name, df in groups:
        rows.append(Group(name))
        for other in BASELINES:
            r = paired(df, PROPOSED, other)
            if not r["n"]:
                continue
            rows.append(
                [
                    other,
                    r["n"],
                    fmt_ci(r),
                    fmt_p(r["p"]),
                    f"{100 * r['lower']:.1f}/{100 * r['tie']:.1f}/{100 * r['higher']:.1f}",
                ]
            )
    return latex_table(
        paper / "tables" / "e1_paired.tex",
        ["vs", "$n$", "$\\Delta \\max_i P_i$\n[95\\,\\% CI]", "$p$", "lower/eq./\nhigher \\%"],
        rows,
        "E1: D2/C1 vs each baseline $X$ on the same draws. $\\Delta \\max_i P_i$: mean of "
        "$\\max_i P_i(\\mathrm{D2/C1}) - \\max_i P_i(X)$ with a 95\\,\\% bootstrap CI "
        "(10{,}000 resamples); $p$: Wilcoxon signed-rank test (two-sided); last column: "
        "share of draws where D2/C1 is lower / equal / higher.",
        "tab:e1-paired",
        align="lrlrr",
    )


def short(method: str) -> str:
    return {"D0/C0": "D0/C0", "D2/C1": "C1"}.get(method, method.split("/")[1])


def box_plot(main: pd.DataFrame, paper: Path) -> Path:
    """max_i P_i per method, one panel per season."""
    fig, axes = figure(2.4, ncols=len(SEASONS))
    for ax, season in zip(axes, SEASONS, strict=True):
        data, labels, colours = [], [], []
        for m in METHODS:
            d = main[(main.season == season) & (main.method == m)]["max"]
            if len(d):
                data.append(d.to_numpy())
                labels.append(short(m))
                colours.append(METHOD_COLOR[m])
        if not data:
            continue
        bp = ax.boxplot(
            data,
            patch_artist=True,
            widths=0.6,
            medianprops={"color": INK, "linewidth": 1.2},
            flierprops={"markersize": 2, "markeredgewidth": 0.5},
        )
        for i, c in enumerate(colours):
            bp["boxes"][i].set(facecolor=to_rgba(c, 0.35), edgecolor=c, linewidth=0.9)
            for part in ("whiskers", "caps"):
                for line in bp[part][2 * i : 2 * i + 2]:
                    line.set(color=c, linewidth=0.9)
            bp["fliers"][i].set(markeredgecolor=c)
        ax.set_xticks(range(1, len(labels) + 1), labels, rotation=40, ha="right")
        ax.set_title(season)
    axes[0].set_ylabel(r"$\mathrm{max}_i\,P_i$")
    axes[0].yaxis.set_major_locator(MaxNLocator(integer=True))
    return save(fig, paper / "figures" / "e1_box_max.pdf")


def europe_table(europe: pd.DataFrame, paper: Path) -> Path:
    rows = []
    for m in sorted(europe.n_europe.unique()):
        d = europe[europe.n_europe == m]
        mx = {k: d[d.method == k]["max"] for k in METHODS}
        tot = {k: d[d.method == k]["total"] for k in METHODS}
        rows.append(
            [int(m)]
            + [mx[k].mean() for k in METHODS]
            + [mx[k].max() for k in ("D2/C0-fair", PROPOSED)]
            + [tot[k].mean() for k in ("D2/C0-fair", PROPOSED)]
        )
    return latex_table(
        paper / "tables" / "e1_europe.tex",
        [
            "$m$",
            "D0/C0",
            "C0",
            "prio",
            "fair",
            "C1",
            "fair w.",
            "C1 w.",
            "fair $\\Sigma$",
            "C1 $\\Sigma$",
        ],
        rows,
        "E1: number of European teams $m$ (synth-18-hard calendar, season seeds 1--3, same "
        "draws for every method): mean $\\max_i P_i$ per method, worst $\\max_i P_i$ (w.) "
        "and mean $\\Sigma_i P_i$ of D2/C0-fair and D2/C1.",
        "tab:e1-europe",
    )


def europe_plot(europe: pd.DataFrame, paper: Path) -> Path:
    fig, ax = figure(2.2)
    ms = sorted(int(m) for m in europe.n_europe.unique())
    for m in METHODS:
        d = europe[europe.method == m].groupby("n_europe")["max"].mean()
        if d.empty:
            continue
        gray, ls, marker, face = STYLE[m]
        ax.plot(
            d.index.astype(int),
            d.to_numpy(),
            color=gray,
            linestyle=ls,
            marker=marker,
            markersize=3.5,
            markerfacecolor=face,
            label=m,
        )
    ax.set_xticks(ms)
    ax.set_xlabel("teams in European competitions $m$")
    ax.set_ylabel(r"mean $\mathrm{max}_i\,P_i$")
    ax.legend(frameon=False, ncols=2)
    return save(fig, paper / "figures" / "e1_europe.pdf")


def main(argv: Sequence[str] | None = None) -> dict:
    return run_experiment(NAME, argv, FIELDS, make_tasks, run_task, report, __doc__.split("\n")[0])


if __name__ == "__main__":
    main()
