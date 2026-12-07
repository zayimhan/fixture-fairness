"""E1 — does the method beat manual-like planning? (docs/EXPERIMENTS.md)

D0/C0 (plain lottery, greedy days) vs D2/C1 (proposed: all hard rules, fairness ILP) on
synth-18 and synth-18-hard (1,000 draws each), and a sweep over the number of European
teams m = 3..7 (synth-18-hard with its first m competitions, season seeds 1-3, 200 draws).

    python -m experiments.e1_manual_vs_method [--workers 4] [--quick] [--report-only]
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from experiments.common import (
    GRAYS,
    LINESTYLES,
    MARKERS,
    METRICS,
    Task,
    figure,
    file_season,
    latex_table,
    run_experiment,
    save,
    solve_draw,
    stats,
    synth_spec,
)
from fixture_opt import api

NAME = "e1"
METHODS = ("D0/C0", "D2/C1")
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
    return out


def _better_share(df: pd.DataFrame) -> float:
    """Share of draws where D2/C1 has a lower max_i P_i than D0/C0 (same draw seed)."""
    p = df.pivot_table(index=["setting", "draw"], columns="method", values="max")
    p = p.dropna()
    return float((p["D2/C1"] < p["D0/C0"]).mean()) if len(p) else float("nan")


def main_table(main: pd.DataFrame, paper: Path) -> Path:
    rows = []
    for season in SEASONS:
        df = main[main.season == season]
        for m in METHODS:
            d = df[df.method == m]
            if d.empty:
                continue
            s = stats(d["max"])
            rows.append(
                [
                    season,
                    m,
                    f"{s['mean']:.2f} ({s['worst']:.0f})",
                    s["median"],
                    s["p95"],
                    d["total"].mean(),
                    d["teams_pos"].mean(),
                    d["league"].mean(),
                    100 * (d["v_draw"] > 0).mean(),
                    d["breaks"].mean(),
                    100 * _better_share(df) if m == "D2/C1" else None,
                ]
            )
    n = main.groupby("method").size().min() // max(1, main.season.nunique())
    return latex_table(
        paper / "tables" / "e1_main.tex",
        [
            "Season",
            "Method",
            "max mean (worst)",
            "med.",
            "p95",
            "$\\Sigma P$",
            "$P_i{>}0$",
            "$\\Sigma P^L$",
            "viol.\\,\\%",
            "breaks",
            "better\\,\\%",
        ],
        rows,
        f"E1: manual-like planning (D0/C0) vs the proposed method (D2/C1), {n} draws per "
        "season. viol.\\,\\%: draws breaking a draw rule (big spacing, city cap, shared "
        "stadium); better\\,\\%: draws where D2/C1 has a lower $\\max_i P_i$ than D0/C0.",
        "tab:e1",
        align="llrrrrrrrrr",
    )


def box_plot(main: pd.DataFrame, paper: Path) -> Path:
    fig, ax = figure(2.2)
    data, labels = [], []
    for season in SEASONS:
        for m in METHODS:
            d = main[(main.season == season) & (main.method == m)]["max"]
            if len(d):
                data.append(d.to_numpy())
                labels.append(f"{season.replace('synth-', '')}\n{m}")
    bp = ax.boxplot(data, patch_artist=True, widths=0.55, medianprops={"color": "black"})
    for i, box in enumerate(bp["boxes"]):
        box.set_facecolor(GRAYS[2] if i % 2 == 0 else "white")
        box.set_edgecolor("black")
    ax.set_xticks(range(1, len(labels) + 1), labels)
    ax.set_ylabel("$\\max_i P_i$")
    return save(fig, paper / "figures" / "e1_box_max.pdf")


def europe_table(europe: pd.DataFrame, paper: Path) -> Path:
    rows = []
    for m in sorted(europe.n_europe.unique()):
        d = europe[europe.n_europe == m]
        c0, c1 = d[d.method == "D0/C0"], d[d.method == "D2/C1"]
        rows.append(
            [
                int(m),
                c0["max"].mean(),
                c1["max"].mean(),
                c0["max"].max(),
                c1["max"].max(),
                c0["total"].mean(),
                c1["total"].mean(),
                100 * _better_share(d),
            ]
        )
    return latex_table(
        paper / "tables" / "e1_europe.tex",
        [
            "$m$",
            "C0 max",
            "C1 max",
            "C0 worst",
            "C1 worst",
            "C0 $\\Sigma$",
            "C1 $\\Sigma$",
            "better\\,\\%",
        ],
        rows,
        "E1: number of European teams $m$ (synth-18-hard calendar, season seeds 1--3); "
        "D0/C0 vs D2/C1, mean over seeds and draws.",
        "tab:e1-europe",
    )


def europe_plot(europe: pd.DataFrame, paper: Path) -> Path:
    fig, ax = figure(2.0)
    for i, m in enumerate(METHODS):
        d = europe[europe.method == m].groupby("n_europe")["max"].mean()
        ax.plot(
            d.index.astype(int),
            d.to_numpy(),
            color=GRAYS[i],
            linestyle=LINESTYLES[i],
            marker=MARKERS[i],
            markersize=3.5,
            label=m,
        )
    ax.set_xlabel("teams in European competitions $m$")
    ax.set_ylabel("mean $\\max_i P_i$")
    ax.legend(frameon=False)
    return save(fig, paper / "figures" / "e1_europe.pdf")


def main(argv: Sequence[str] | None = None) -> dict:
    return run_experiment(NAME, argv, FIELDS, make_tasks, run_task, report, __doc__.split("\n")[0])


if __name__ == "__main__":
    main()
