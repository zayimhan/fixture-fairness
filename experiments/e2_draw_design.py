"""E2 — what does each part of the draw design contribute? (docs/EXPERIMENTS.md)

Part "design": D0/C1, D1/C1, D2/C1 on the same draw seeds, 1,000 draws each on synth-18
and synth-18-hard: fairness metrics and the draw-rule violations D2 rules out.

Part "order" (round order check, MODEL §5, DECISIONS #29): D2/C1 on synth-18-hard with
the identity round order vs all cyclic shifts and their reversals (34 orders for n = 18),
200 draws each: Stage A feasibility, breaks, max_i P_i and Σ_i P_i per order.

    python -m experiments.e2_draw_design [--workers 4] [--quick] [--report-only]
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator

from experiments.common import (
    GRAYS,
    HATCHES,
    MARKERS,
    METRICS,
    Group,
    Task,
    figure,
    file_season,
    fmt_ci,
    fmt_p,
    latex_table,
    mean_ci,
    paired,
    penalty_values,
    run_experiment,
    save,
    season_of,
    solve_draw,
    stats,
)

NAME = "e2"
DESIGNS = ("D0/C1", "D1/C1", "D2/C1")
SEASONS = ("synth-18", "synth-18-hard")
ORDER_SEASON = "synth-18-hard"
FIELDS = ["setting", "part", "season", "shift", "reversed", "draw", "method", *METRICS]


def round_order(rounds: int, shift: int, rev: bool) -> tuple[int, ...]:
    """Week w plays round (w + shift) mod R; reversed: the same sequence backwards."""
    order = tuple((w + shift) % rounds for w in range(rounds))
    return tuple(reversed(order)) if rev else order


def make_tasks(quick: bool) -> list[Task]:
    draws_design, draws_order = (3, 2) if quick else (1000, 200)
    tasks = [
        Task(s, k, DESIGNS, file_season(s), (("part", "design"), ("season", s)))
        for s in SEASONS
        for k in range(draws_design)
    ]
    spec = file_season(ORDER_SEASON)
    rounds = season_of(spec).n - 1
    shifts = (0, 1) if quick else range(rounds)
    for shift in shifts:
        for rev in (False, True):
            extra = (
                ("part", "order"),
                ("season", ORDER_SEASON),
                ("shift", shift),
                ("reversed", rev),
            )
            setting = f"order-{shift}-{'rev' if rev else 'fwd'}"
            tasks += [Task(setting, k, ("D2/C1",), spec, extra) for k in range(draws_order)]
    return tasks


def run_task(task: Task) -> list[dict]:
    order = None
    if task.get("part") == "order":
        rounds = season_of(task.season).n - 1
        order = round_order(rounds, task.get("shift"), task.get("reversed"))
    rows = []
    for label in task.methods:
        design, method = label.split("/")
        row = solve_draw(task.season, design, method, task.draw, order)
        row.update(
            setting=task.setting,
            part=task.get("part"),
            season=task.get("season"),
            shift=task.get("shift", ""),
            reversed=task.get("reversed", ""),
            draw=task.draw,
            method=label,
        )
        rows.append(row)
    return rows


# ---- report -----------------------------------------------------------------------------------


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    out = []
    design = raw[raw.part == "design"]
    if not design.empty:
        out += [
            design_table(design, paper),
            design_paired_table(design, paper),
            penalty_plot(design, paper),
        ]
    order = raw[raw.part == "order"]
    if not order.empty:
        out += order_outputs(order, paper)
    return out


def design_table(df: pd.DataFrame, paper: Path) -> Path:
    rows: list = []
    breaks: set[float] = set()
    for season in SEASONS:
        rows.append(Group(season))
        for m in DESIGNS:
            d = df[(df.season == season) & (df.method == m)]
            d = d[d.status == "optimal"]
            if d.empty:
                continue
            s = stats(d["max"])
            breaks |= set(d["breaks"].round(2))
            rows.append(
                [
                    m.split("/")[0],
                    f"{s['mean']:.2f} ({s['worst']:.0f})",
                    s["p95"],
                    d["total"].mean(),
                    100 * (d["v_draw"] > 0).mean(),
                    d["v_big"].mean(),
                    d["v_city"].mean(),
                    d["v_s2"].mean(),
                ]
            )
    same = f" Every schedule has {breaks.pop():.0f} breaks." if len(breaks) == 1 else ""
    return latex_table(
        paper / "tables" / "e2_designs.tex",
        [
            "Design",
            "$\\max_i P_i$\nmean (worst)",
            "p95",
            "$\\Sigma_i P_i$",
            "viol.\n\\%",
            "big",
            "city",
            "$S_2$",
        ],
        rows,
        "E2: draw designs, all with fairness-optimal match days (C1)",
        "tab:e2",
        align="lrrrrrrr",
        note="Same draw seeds for every design. viol.\\,\\%: draws breaking a draw rule; "
        "big / city / $S_2$: mean number of violated weeks of big-team spacing, city home cap "
        "and shared stadiums." + same,
    )


def design_paired_table(df: pd.DataFrame, paper: Path) -> Path:
    """D2/C1 vs D0/C1 and D1/C1 on the same draws: mean difference of max_i P_i (95 %
    bootstrap CI) and the Wilcoxon p-value; draws where a design is infeasible are left out."""
    ok = df[df.status == "optimal"]
    rows: list = []
    for season in SEASONS:
        d = ok[ok.season == season]
        rows.append(Group(season))
        for other in DESIGNS[:-1]:
            r = paired(d, "D2/C1", other)
            if not r["n"]:
                continue
            rows.append(
                [
                    other.split("/")[0],
                    r["n"],
                    fmt_ci(r),
                    fmt_p(r["p"]),
                    f"{100 * r['lower']:.1f}/{100 * r['tie']:.1f}/{100 * r['higher']:.1f}",
                ]
            )
    return latex_table(
        paper / "tables" / "e2_paired.tex",
        ["vs", "$n$", "$\\Delta \\max_i P_i$\n[95\\,\\% CI]", "$p$", "lower/eq./\nhigher \\%"],
        rows,
        "E2: D2 vs the designs without draw rules, both with C1 days, same draws. "
        r"$\Delta$ max: mean of $\max_i P_i(\mathrm{D2}) - \max_i P_i(X)$ with a "
        r"95\,\% bootstrap CI; $p$: Wilcoxon signed-rank test (two-sided).",
        "tab:e2-paired",
        align="lrlrr",
    )


def penalty_plot(df: pd.DataFrame, paper: Path) -> Path:
    """Share of (team, draw) pairs with P_i = v, per design, on synth-18-hard."""
    hard = df[(df.season == "synth-18-hard") & (df.status == "optimal")]
    fig, ax = figure(2.1)
    values = {m: penalty_values(hard[hard.method == m]) for m in DESIGNS}
    top = max((int(v.max()) for v in values.values() if v.size), default=0)
    xs = np.arange(top + 1)
    width = 0.8 / len(DESIGNS)
    for i, m in enumerate(DESIGNS):
        v = values[m]
        share = [(v == x).mean() if v.size else 0 for x in xs]
        ax.bar(
            xs + (i - 1) * width,
            share,
            width,
            color=GRAYS[i] if i else "white",
            edgecolor="black",
            linewidth=0.5,
            hatch=HATCHES[i],
            label=m.split("/")[0],
        )
    ax.set_xlabel("team penalty $P_i$")
    ax.set_ylabel("share of teams")
    ax.set_xticks(xs)
    ax.legend(frameon=False)
    return save(fig, paper / "figures" / "e2_team_penalties.pdf")


def order_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (shift, rev), d in df.groupby(["shift", "reversed"]):
        ok = d[d.status == "optimal"]
        mean, lo, hi = mean_ci(ok["max"])
        rows.append(
            {
                "shift": int(shift),
                "reversed": str(rev) == "True",
                "feasible": not d.status.eq("infeasible_design").all(),
                "draws": len(ok),
                "breaks": ok["breaks"].mean() if len(ok) else np.nan,
                "max_mean": mean,
                "max_lo": lo,
                "max_hi": hi,
                "max_worst": ok["max"].max() if len(ok) else np.nan,
                "total_mean": ok["total"].mean() if len(ok) else np.nan,
            }
        )
    return pd.DataFrame(rows).sort_values(["reversed", "shift"])


def order_outputs(df: pd.DataFrame, paper: Path) -> list[Path]:
    s = order_summary(df)
    feas = s[s.feasible]

    def label(r) -> str:
        return f"shift {r['shift']}" + (", reversed" if r["reversed"] else "")

    picks = []
    ident = s[(s["shift"] == 0) & (~s.reversed)]
    if len(ident):
        picks.append(("identity", ident.iloc[0]))
    rev0 = s[(s["shift"] == 0) & (s.reversed)]
    if len(rev0):
        picks.append(("reversal", rev0.iloc[0]))
    if len(feas):
        best, worst = feas.loc[feas.max_mean.idxmin()], feas.loc[feas.max_mean.idxmax()]
        picks += [(f"best: {label(best)}", best), (f"worst: {label(worst)}", worst)]
    half = float(np.nanmean((feas.max_hi - feas.max_lo) / 2)) if len(feas) else float("nan")
    rows = [
        [name, "yes" if r.feasible else "no", r.breaks, r.max_mean, r.max_worst, r.total_mean]
        for name, r in picks
    ]
    rows.append(
        [
            f"all {len(s)} orders",
            f"{len(feas)}/{len(s)}",
            f"{feas.breaks.min():.0f}--{feas.breaks.max():.0f}" if len(feas) else "--",
            f"{feas.max_mean.min():.2f}--{feas.max_mean.max():.2f}" if len(feas) else "--",
            feas.max_worst.max() if len(feas) else None,
            f"{feas.total_mean.min():.1f}--{feas.total_mean.max():.1f}" if len(feas) else "--",
        ]
    )
    table = latex_table(
        paper / "tables" / "e2_round_order.tex",
        ["Round order", "feasible", "breaks", "mean max", "worst max", "mean $\\Sigma P$"],
        rows,
        "E2: round order check on synth-18-hard (D2/C1, same draws per order): identity "
        r"vs all cyclic shifts and their reversals. The 95\,\% CI of a mean max over the "
        rf"draws of one order is about $\pm${half:.2f}: differences of about 0.1 between "
        r"orders are of the order of the sampling noise (Fig.~\ref{fig:e2-order}).",
        "tab:e2-order",
    )
    fig, ax = figure(2.0)
    for i, rev in enumerate((False, True)):
        d = feas[feas.reversed == rev]
        x = d["shift"] + (0.2 if rev else -0.2)  # side by side, CIs do not overlap visually
        ax.errorbar(
            x,
            d.max_mean,
            yerr=[d.max_mean - d.max_lo, d.max_hi - d.max_mean],
            linestyle="none",
            marker=MARKERS[i],
            markersize=3,
            color=GRAYS[i],
            markerfacecolor=GRAYS[i] if i == 0 else "white",
            elinewidth=0.6,
            capsize=1.2,
            label="reversed" if rev else "cyclic shift",
        )
    # an honest scale: from 0 to one above the largest worst case, integer ticks
    top = float(np.nanmax(feas.max_worst)) if len(feas) else 1.0
    ax.set_ylim(0, top + 1)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_xlabel("cyclic shift of the round order")
    ax.set_ylabel(r"mean $\mathrm{max}_i\,P_i$ (95 % CI)")
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(frameon=False, loc="lower right", ncols=2)
    return [table, save(fig, paper / "figures" / "e2_round_order.pdf")]


def main(argv: Sequence[str] | None = None) -> dict:
    return run_experiment(NAME, argv, FIELDS, make_tasks, run_task, report, __doc__.split("\n")[0])


if __name__ == "__main__":
    main()
