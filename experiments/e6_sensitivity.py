"""E6 — sensitivity and certification (docs/EXPERIMENTS.md)

Sensitivity on synth-18-hard, 200 D2 draws per setting, D2/C1 and D2/C0-fair: one
parameter at a time away from the default (r_A^away ∈ {3, 4, 5}, r_L ∈ {4, 5, 6}, Monday
capacity ∈ {1, 2, 3}, city cap ∈ {cap − 1, cap, cap + 1}, penalty table φ increasing
k(k+1)/2 vs linear k). A setting whose D2 draw design is infeasible is skipped and
reported with its diagnosis.

Certification (MODEL §10):
* Stage C LP bound: share of draws whose Z* is certified by ⌈LP⌉ = Z* (200 draws each of
  synth-18 and synth-18-hard, weak and strong LP);
* weak vs strong linearisation of C1 on 50 synth-18-hard draws: LP bound, nodes, time;
* LP bound of both linearisations on 50 synth-18-hard draws for r_L ∈ {4, 5, 6, 7}
  (r_L = 4: no day pair of consecutive weeks is short, so no league-rest cost): where the
  strong form is tighter;
* Stage A ILP vs enumeration of all feasible layouts on synth-8 (D1, D2; 100 weight
  vectors each);
* capacity duals of the step 1 LP relaxation vs the integer change of (Z*, Σ P) after
  C_d + 1, 20 synth-18-hard draws.

    python -m experiments.e6_sensitivity [--workers 4] [--quick] [--report-only]
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.common import (
    METRICS,
    SECONDS,
    Group,
    Task,
    figure,
    file_season,
    fmt,
    fmt_ci,
    fmt_p,
    header_cell,
    latex_table,
    mean_ci,
    paired,
    run_experiment,
    save,
    season_of,
    solve_draw,
    stats,
    synth_spec,
    table_note,
)
from fixture_opt import api

NAME = "e6"
HARD = "synth-18-hard"
METHODS = ("D2/C1", "D2/C0-fair")
BASE_CAPACITY = dict(api.synth_params(HARD).match_days)
BASE_CITY = api.synth_params(HARD).city_groups[0]  # (size, max home games per week)


def _days(mon: int) -> tuple[tuple[str, int], ...]:
    return tuple((d, mon if d == "Mon" else c) for d, c in BASE_CAPACITY.items())


# setting → (parameter, value label, season spec, Params overrides); the base setting is
# shared by every parameter (its default value)
SENSITIVITY: dict[str, tuple[str, str, tuple, tuple]] = {
    "base": ("base", "", file_season(HARD), ()),
    "r_away=3": ("r_away", "3", file_season(HARD), (("rest_after_eu_away", 3),)),
    "r_away=5": ("r_away", "5", file_season(HARD), (("rest_after_eu_away", 5),)),
    "r_L=4": ("r_L", "4", file_season(HARD), (("rest_league", 4),)),
    "r_L=6": ("r_L", "6", file_season(HARD), (("rest_league", 6),)),
    "mon=2": ("mon", "2", synth_spec(HARD, match_days=_days(2)), ()),
    "mon=3": ("mon", "3", synth_spec(HARD, match_days=_days(3)), ()),
    "city=-1": (
        "city",
        str(BASE_CITY[1] - 1),
        synth_spec(HARD, city_groups=((BASE_CITY[0], BASE_CITY[1] - 1),)),
        (),
    ),
    "city=+1": (
        "city",
        str(BASE_CITY[1] + 1),
        synth_spec(HARD, city_groups=((BASE_CITY[0], BASE_CITY[1] + 1),)),
        (),
    ),
    "phi=linear": ("phi", "linear", file_season(HARD), (("penalty_table", "linear"),)),
}
DEFAULTS = {
    "r_away": str(api.DEFAULT_PARAMS.rest_after_eu_away),
    "r_L": str(api.DEFAULT_PARAMS.rest_league),
    "mon": str(BASE_CAPACITY["Mon"]),
    "city": str(BASE_CITY[1]),
    "phi": "increasing",
}
PARAM_LABELS = {
    "r_away": r"$r_A^{\mathrm{away}}$",
    "r_L": "$r_L$",
    "mon": "Mon cap.",
    "city": "city cap",
    "phi": r"$\varphi$",
}
DRAWS = {"sens": 200, "cert": 200, "lin": 50, "lp_rl": 50, "stage_a": 100, "duals": 20}
QUICK = {"sens": 2, "cert": 2, "lin": 2, "lp_rl": 2, "stage_a": 2, "duals": 1}
CERT_SEASONS = ("synth-18", HARD)
LINS = ("weak", "strong")
LP_REST_LEAGUE = (4, 5, 6, 7)  # r_L of the LP bound comparison
CERT_FIELDS = [
    "z_star",
    "lp_weak",
    "lp_strong",
    "cert_weak",
    "cert_strong",
    "s1_status",
    "s1_seconds",
    "s1_nodes",
    "s2_status",
    "s2_seconds",
    "s2_nodes",
    "lp",
    "ilp",
    "enumerated",
    "layouts",
    "lp_gap",
    "ilp_eq_enum",
    "capacity",
    "dual",
    "binding_weeks",
    "lp_value",
    "z_plus",
    "total_plus",
    "seconds",
]
FIELDS = ["setting", "kind", "season", "param", "value", "draw", "method", *METRICS]
FIELDS += ["reason", *CERT_FIELDS]
# seconds per task on one worker, measured in the quick run (certification kinds)
TASK_SECONDS = {"cert": 1.0, "lin": 2.0, "lp_rl": 1.2, "stage_a": 0.3, "duals": 2.0}


def make_tasks(quick: bool) -> list[Task]:
    n = QUICK if quick else DRAWS
    tasks = []
    for name, (param, value, spec, over) in SENSITIVITY.items():
        extra = (("kind", "sens"), ("param", param), ("value", value), ("params", over))
        tasks += [Task(name, k, METHODS, spec, extra) for k in range(n["sens"])]
    for s in CERT_SEASONS:
        tasks += [
            Task(f"cert-{s}", k, ("cert",), file_season(s), (("kind", "cert"), ("season", s)))
            for k in range(n["cert"])
        ]
    tasks += [
        Task("lin", k, LINS, file_season(HARD), (("kind", "lin"), ("season", HARD)))
        for k in range(n["lin"])
    ]
    tasks += [
        Task(
            "lp_rl",
            k,
            tuple(f"r_L={r}" for r in LP_REST_LEAGUE),
            file_season(HARD),
            (("kind", "lp_rl"), ("season", HARD)),
        )
        for k in range(n["lp_rl"])
    ]
    for design in ("D1", "D2"):
        tasks += [
            Task(
                f"stage_a-{design}",
                k,
                (design,),
                file_season("synth-8"),
                (("kind", "stage_a"), ("season", "synth-8")),
            )
            for k in range(n["stage_a"])
        ]
    days = tuple(BASE_CAPACITY)
    tasks += [
        Task("duals", k, days, file_season(HARD), (("kind", "duals"), ("season", HARD)))
        for k in range(n["duals"])
    ]
    return tasks


def estimate(tasks: Sequence[Task]) -> float:
    total = 0.0
    for t in tasks:
        if t.get("kind") == "sens":
            total += sum(SECONDS[m.split("/")[1]] + SECONDS["draw"] for m in t.methods)
        else:
            total += TASK_SECONDS[t.get("kind")]
    return total


# ---- tasks ---------------------------------------------------------------------------------------


@cache
def design_reason(spec) -> str:
    """Diagnosis of an infeasible D2 draw design (one per setting and worker)."""
    return api.plan(season_of(spec), "D2", 0).message


def fixture_of(spec, draw: int) -> api.Fixture:
    season = season_of(spec)
    return api.run_draw(season, api.design_draw(season, "D2"), draw)


def run_task(task: Task) -> list[dict]:
    kind = task.get("kind")
    base = {"setting": task.setting, "kind": kind, "draw": task.draw}
    return {
        "sens": sens_rows,
        "cert": cert_rows,
        "lin": lin_rows,
        "lp_rl": lp_rl_rows,
        "stage_a": stage_a_rows,
        "duals": dual_rows,
    }[kind](task, base)


def sens_rows(task: Task, base: dict) -> list[dict]:
    params = api.Params(**dict(task.get("params")))
    base.update(season=HARD, param=task.get("param"), value=task.get("value"))
    rows = []
    for label in task.methods:
        design, method = label.split("/")
        row = solve_draw(task.season, design, method, task.draw, params=params)
        if row["status"] == "infeasible_design":
            row["reason"] = design_reason(task.season)[:200]
        rows.append({**base, **row, "method": label})
    return rows


def cert_rows(task: Task, base: dict) -> list[dict]:
    t = time.perf_counter()
    c = api.certify_days(season_of(task.season), fixture_of(task.season, task.draw))
    row = {
        **base,
        "season": task.get("season"),
        "method": "cert",
        "z_star": c["z_star"],
        "z_proven": c["z_proven"],
        "total": c["total"],
        "lp_weak": c["lp_weak"],
        "lp_strong": c["lp_strong"],
        "cert_weak": c["certified_by_lp_weak"],
        "cert_strong": c["certified_by_lp_strong"],
    }
    return [{**row, "seconds": time.perf_counter() - t}]


def lin_rows(task: Task, base: dict) -> list[dict]:
    season = season_of(task.season)
    fixture = fixture_of(task.season, task.draw)
    rows = []
    for lin in task.methods:
        t = time.perf_counter()
        a = api.assign_days(season, fixture, "C1", lin)
        s1, s2 = (a.steps + (None, None))[:2]
        rows.append(
            {
                **base,
                "season": task.get("season"),
                "method": lin,
                "status": a.steps[-1].status if a.steps else "",
                "z_proven": a.z_proven,
                "max": a.z_star,
                "total": a.total,
                "z_star": a.z_star,
                "s1_status": s1 and s1.status,
                "s1_seconds": s1 and s1.seconds,
                "s1_nodes": s1 and s1.nodes,
                "s2_status": s2 and s2.status,
                "s2_seconds": s2 and s2.seconds,
                "s2_nodes": s2 and s2.nodes,
                "seconds": time.perf_counter() - t,
            }
        )
    return rows


def lp_rl_rows(task: Task, base: dict) -> list[dict]:
    """Step 1 LP bounds (weak, strong) of one draw per r_L, other parameters default."""
    season = season_of(task.season)
    fixture = fixture_of(task.season, task.draw)
    rows = []
    for r, label in zip(LP_REST_LEAGUE, task.methods, strict=True):
        bounds = api.lp_bounds(season, fixture, api.Params(rest_league=r))
        rows.append(
            {
                **base,
                "season": task.get("season"),
                "param": "r_L",
                "value": str(r),
                "method": label,
                "lp_weak": bounds["weak"],
                "lp_strong": bounds["strong"],
            }
        )
    return rows


def stage_a_rows(task: Task, base: dict) -> list[dict]:
    design = task.methods[0]
    t = time.perf_counter()
    (r,) = api.certify_draw(season_of(task.season), design, [task.draw])
    return [
        {
            **base,
            "season": task.get("season"),
            "method": design,
            "lp": r["lp"],
            "ilp": r["ilp"],
            "enumerated": r["enumerated"],
            "layouts": r["feasible_layouts"],
            "lp_gap": r["lp_gap"],
            "ilp_eq_enum": r["ilp_equals_enumeration"],
            "seconds": time.perf_counter() - t,
        }
    ]


def dual_rows(task: Task, base: dict) -> list[dict]:
    t = time.perf_counter()
    rows = api.capacity_duals(season_of(task.season), fixture_of(task.season, task.draw))
    seconds = time.perf_counter() - t
    return [
        {
            **base,
            "season": task.get("season"),
            "method": r["day"],
            "capacity": r["capacity"],
            "dual": r["dual"],
            "binding_weeks": r["binding_weeks"],
            "lp_value": r["lp_value"],
            "z_star": r["z_star"],
            "z_plus": r["z_star_plus_1"],
            "total": r["total"],
            "total_plus": r["total_plus_1"],
            "seconds": seconds,
        }
        for r in rows
    ]


# ---- report --------------------------------------------------------------------------------------


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    sens = raw[raw.kind == "sens"]
    return [
        sensitivity_table(sens, paper),
        sensitivity_plot(sens, paper),
        certification_table(raw, paper),
    ]


def solved(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df.status.astype(str).str.startswith("infeasible")]


def as_bool(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower() == "true"


def settings_of(param: str) -> list[tuple[str, str]]:
    """(setting, value) of one parameter in value order, the base setting included."""
    out = [(n, v) for n, (p, v, _, _) in SENSITIVITY.items() if p == param]
    out.append(("base", DEFAULTS[param]))
    order = ["increasing", "linear"] if param == "phi" else None
    return sorted(out, key=lambda x: order.index(x[1]) if order else int(x[1]))


def sensitivity_table(df: pd.DataFrame, paper: Path) -> Path:
    rows: list = []
    ps: list[float] = []
    for param in PARAM_LABELS:
        rows.append(Group(PARAM_LABELS[param]))
        for setting, value in settings_of(param):
            d = df[df.setting == setting]
            if d.empty:
                continue
            ok = solved(d)
            shown = {"increasing": "incr."}.get(value, value)
            label = f"{shown}$^*$" if setting == "base" else shown
            if ok.empty:
                reason = str(d.reason.dropna().iloc[0]) if d.reason.notna().any() else ""
                # "cap 3 is too small, 4 would work"
                short = reason.rstrip(".").split(". ")[-1].split(": ")[-1]
                text = "D2 infeasible" + (f": {latex_escape(short)}" if short else "")
                rows.append([label, f"\\multicolumn{{4}}{{l}}{{{text}}}"])
                continue
            cells = []
            for m in METHODS:
                s = stats(ok[ok.method == m]["max"])
                cells.append(f"{s['mean']:.2f}")
            sums = [ok[ok.method == m]["total"].mean() for m in METHODS]
            r = paired(ok, *METHODS)
            ps.append(r.get("p") if r.get("p") is not None else 1.0)
            rows.append([label, *cells, f"{sums[0]:.1f} / {sums[1]:.1f}", fmt_ci(r)])
    n = solved(df).groupby(["setting", "method"]).size().min() if len(solved(df)) else 0
    p_note = (
        r" Wilcoxon signed-rank $p < 10^{-4}$ in every setting."
        if ps and max(ps) < 1e-4
        else " Wilcoxon $p$ per setting: " + ", ".join(fmt_p(p) for p in ps) + "."
    )
    return latex_table(
        paper / "tables" / "e6_sensitivity.tex",
        [
            "value",
            "C1\nmean",
            "C0-fair\nmean",
            "$\\Sigma_i P_i$\nC1 / C0-fair",
            "$\\Delta \\max_i P_i$\n[95\\,\\% CI]",
        ],
        rows,
        "E6: sensitivity to the rest and calendar parameters",
        "tab:e6-sens",
        align="lrrrl",
        note=f"{HARD}, {n} D2 draws per setting, one parameter changed at a time "
        r"($^*$: default). C1, C0-fair: mean of $\max_i P_i$; $\Delta$: paired mean of "
        r"$\max_i P_i$(C1) $-$ $\max_i P_i$(C0-fair) with a 95\,\% bootstrap CI."
        + p_note
        + r" Penalty table $\varphi$: incr.\ $\delta(\delta+1)/2$ or linear $\delta$; under the "
        "linear table the points are not comparable with the other rows.",
    )


def latex_escape(s: str) -> str:
    for a, b in (("\\", ""), ("_", r"\_"), ("%", r"\%"), ("&", r"\&"), ("#", r"\#")):
        s = s.replace(a, b)
    return s


def sensitivity_plot(df: pd.DataFrame, paper: Path) -> Path:
    """Small multiples: mean max_i P_i (95 % CI) per parameter value, C1 and C0-fair."""
    params = list(PARAM_LABELS)
    fig, axes = figure(2.1, ncols=len(params))
    styles = {"D2/C1": ("0.0", "o", "0.0"), "D2/C0-fair": ("0.5", "s", "white")}
    for ax, param in zip(axes, params, strict=True):
        values = settings_of(param)
        for m, (gray, marker, face) in styles.items():
            xs, ys, err = [], [], []
            for x, (setting, _) in enumerate(values):
                d = solved(df[(df.setting == setting) & (df.method == m)])
                if d.empty:
                    if not df[df.setting == setting].empty:  # infeasible D2 design
                        ax.plot(x, 0.3, marker="x", color="0.0", markersize=4, clip_on=False)
                    continue
                mean, lo, hi = mean_ci(d["max"])
                xs.append(x)
                ys.append(mean)
                err.append((mean - lo, hi - mean))
            if xs:
                ax.errorbar(
                    xs,
                    ys,
                    yerr=np.asarray(err).T,
                    color=gray,
                    marker=marker,
                    markersize=3,
                    markerfacecolor=face,
                    capsize=1.5,
                    linewidth=0.8,
                    label=m.split("/")[1],
                )
        ticks = [
            ("lin" if v == "linear" else "incr" if v == "increasing" else v) for _, v in values
        ]
        ax.set_xticks(range(len(values)), ticks)
        ax.set_xlim(-0.5, len(values) - 0.5)
        ax.set_xlabel(PARAM_LABELS[param])
    axes[0].set_ylabel(r"mean $\mathrm{max}_i\,P_i$")
    axes[0].set_ylim(bottom=0)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, loc="upper center", ncol=2, handlelength=1.5)
    return save(fig, paper / "figures" / "e6_sensitivity.pdf", rect=(0.04, 0, 1, 0.9))


def certification_table(raw: pd.DataFrame, paper: Path) -> Path:
    """One table, four blocks with their own column headings."""
    blocks = []
    ns: dict[str, int] = {}
    rows = []
    for s in CERT_SEASONS:
        d = raw[raw.setting == f"cert-{s}"]
        if d.empty:
            continue
        ns["a"] = len(d)
        rows.append(
            [
                s,
                f"{100 * as_bool(d.cert_weak).mean():.1f}",
                f"{100 * as_bool(d.cert_strong).mean():.1f}",
                f"{d.lp_weak.mean():.2f}",
                f"{d.z_star.mean():.2f}",
            ]
        )
    blocks.append(
        (
            [
                "(a) Stage C",
                "cert.\nweak \\%",
                "cert.\nstrong \\%",
                "mean\nLP",
                "mean\n$Z^*$",
            ],
            rows,
        )
    )
    rows = []
    lin = raw[raw.setting == "lin"]
    cert = raw[raw.setting == f"cert-{HARD}"].set_index("draw")
    for name in LINS:
        d = lin[lin.method == name]
        if d.empty:
            continue
        lp = cert.reindex(d.draw)[f"lp_{name}"]
        ns["b"] = len(d)
        nodes = d.s1_nodes.astype(float)
        rows.append(
            [
                name,
                fmt(lp.mean()),
                f"{nodes.mean():.0f} ({nodes.max():.0f})",
                f"{d.s1_seconds.mean():.2f} ({d.s1_seconds.max():.1f})",
                f"{d.seconds.mean():.2f} ({d.seconds.max():.1f})",
            ]
        )
    blocks.append(
        (
            [
                "(b) lineariz.",
                "mean\nLP",
                "step 1 nodes\nmean (max)",
                "step 1 s\nmean (max)",
                "C1 s\nmean (max)",
            ],
            rows,
        )
    )
    rows = []
    for design in ("D1", "D2"):
        d = raw[raw.setting == f"stage_a-{design}"]
        if d.empty:
            continue
        ns["c"] = len(d)
        rows.append(
            [
                design,
                f"{d.layouts.iloc[0]:.0f}",
                f"{100 * as_bool(d.ilp_eq_enum).mean():.0f}",
                f"{d.lp_gap.mean():.3f}",
                f"{d.lp_gap.max():.3f}",
            ]
        )
    blocks.append(
        (
            [
                "(c) Stage A",
                "layouts",
                "ILP =\nenum. \\%",
                "mean\nLP gap",
                "max\nLP gap",
            ],
            rows,
        )
    )
    rows = []
    duals = raw[raw.setting == "duals"]
    for day in BASE_CAPACITY:
        d = duals[duals.method == day]
        if d.empty:
            continue
        ns["d"] = len(d)
        dz = d.z_plus - d.z_star
        dt_ = d.total_plus - d.total
        rows.append(
            [
                f"{day} ({d.capacity.iloc[0]:.0f})",
                f"{d.dual.mean():.2f}",
                f"{100 * (d.dual.abs() > 1e-6).mean():.0f}",
                f"{dz.mean():.2f} ({100 * (dz < 0).mean():.0f})",
                f"{dt_.mean():.2f}",
            ]
        )
    blocks.append(
        (
            [
                "(d) day ($C_d$)",
                "mean\ndual",
                "dual\n$\\neq 0$ \\%",
                "$\\Delta Z^*$\n(lower \\%)",
                "$\\Delta\\Sigma_i P_i$",
            ],
            rows,
        )
    )
    return block_table(
        paper / "tables" / "e6_certification.tex",
        blocks,
        "E6: certification of the optimal values",
        "tab:e6-cert",
        note=r"(a) Share of draws whose $Z^*$ is proven "
        r"by the step 1 LP bound alone ($\lceil$LP$\rceil = Z^*$), "
        f"{ns.get('a', 0)} draws per season. (b) C1 with the weak and the strong "
        f"linearization on the same {ns.get('b', 0)} {HARD} draws (LP: step 1 relaxation). "
        f"(c) Stage A ILP on synth-8 vs enumeration of all feasible layouts, "
        f"{ns.get('c', 0)} random weight vectors; LP gap = LP $-$ ILP of the layout "
        f"objective. (d) {ns.get('d', 0)} {HARD} draws: summed LP duals of the "
        r"day-capacity rows of the step 1 relaxation vs the integer change of $Z^*$ and "
        r"$\Sigma_i P_i$ after "
        "$C_d + 1$ (an indicator only: the dual of a relaxation is not a price of the integer "
        "problem); lower: share of draws where $Z^*$ falls.",
    )


def block_table(path: Path, blocks, caption: str, label: str, note: str = "") -> Path:
    """Blocks (a)-(d) in one table: each block has its own header row, its name in
    italics in the first cell."""
    ncols = max(len(h) for h, _ in blocks)
    lines = [
        "% generated by experiments/ from results/*/raw.csv -- do not edit",
        "\\begin{table}[t]",
        "\\centering",
        f"\\caption{{{caption}}}",
        f"\\label{{{label}}}",
        "\\footnotesize",
        "\\setlength{\\tabcolsep}{3pt}",
        f"\\begin{{tabular}}{{l{'r' * (ncols - 1)}}}",
        "\\toprule",
    ]
    for i, (header, rows) in enumerate(blocks):
        if i:
            lines.append("\\midrule")
        cells = [header_cell(h, "l" if k == 0 else "r") for k, h in enumerate(header)]
        cells[0] = f"{{\\itshape {cells[0]}}}"
        lines.append(" & ".join(cells) + " \\\\")
        lines.append("\\cmidrule(lr){1-" + str(ncols) + "}")
        lines += [" & ".join(fmt(c) for c in row) + " \\\\" for row in rows]
    lines += ["\\bottomrule", "\\end{tabular}", *table_note(note), "\\end{table}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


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
