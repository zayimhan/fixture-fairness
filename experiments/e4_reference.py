"""E4 — how far is the draw from the best possible fixture? (docs/EXPERIMENTS.md)

R1 (MODEL §9) builds fixture and match days in one ILP with the D2 rules: its proven
bound on max_i P_i holds for every fixture, drawn or not. Per season: 1,000 D2/C1 draws,
then R1 warm-started from the best draw (min max_i P_i, then min Σ_i P_i), `--r1-limit`
seconds per lexicographic step (default 1,800). Reported: R1 incumbent, bound and gap per
step, and where the draws fall relative to the bound.

* hard: synth-18-hard (R1 is not proven within the limit; the bound is what counts);
* small: an 8-team hard variant (4 European teams, one game per match day, 2 qualifier
  midweeks) where R1 proves the optimum.

The draws run in the pool (`--workers`), R1 runs after them in the main process; a
rerun skips both if their rows exist (R1 only if run with the same limit).

    python -m experiments.e4_reference [--workers 4] [--r1-limit 1800] [--quick]
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.common import (
    METRICS,
    Task,
    estimate_seconds,
    figure,
    file_season,
    latex_table,
    metrics_row,
    run_experiment,
    save,
    season_of,
    solve_draw,
    synth_spec,
)
from fixture_opt import api

NAME = "e4"
R1_LIMIT = 1800.0  # seconds per lexicographic step (full run)
R1_LIMIT_QUICK = 5.0
SETTINGS = {
    "small": synth_spec(
        "synth-8",
        name="synth-8-hard",
        competitions=("UCL", "UCL", "UEL", "UECL"),
        europe_big=2,
        competition_days=(("UCL", ("Tue",)), ("UEL", ("Thu",)), ("UECL", ("Thu",))),
        match_days=(("Fri", 1), ("Sat", 1), ("Sun", 1), ("Mon", 1)),
        qualifier_weeks=2,
    ),
    "hard": file_season("synth-18-hard"),
}
SEASON_NAMES = {"small": "synth-8-hard", "hard": "synth-18-hard"}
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
FIELDS = ["setting", "season", "draw", "method", *METRICS, *R1_FIELDS]


def make_tasks(quick: bool) -> list[Task]:
    draws = 3 if quick else 1000
    return [
        Task(name, k, ("D2/C1",), spec, (("season", SEASON_NAMES[name]),))
        for name, spec in SETTINGS.items()
        for k in range(draws)
    ]


def run_task(task: Task) -> list[dict]:
    row = solve_draw(task.season, "D2", "C1", task.draw)
    row.update(setting=task.setting, season=task.get("season"), draw=task.draw, method="D2/C1")
    return [row]


# ---- R1 after the draws ----------------------------------------------------------------------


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


def followup(raw: pd.DataFrame, a: argparse.Namespace) -> Iterator[dict]:
    """R1 per setting, warm-started from the best draw; skipped if already in raw.csv.
    Each row is yielded (and written) as soon as its R1 run ends."""
    limit = r1_limit(a)
    for setting, spec in SETTINGS.items():
        done = raw[(raw.setting == setting) & (raw.method == "R1")]
        if not done.empty and float(done.time_limit.iloc[0]) == limit:
            continue
        best = best_draw(raw, setting)
        season = season_of(spec)
        warm = None
        if best is not None:
            warm = api.plan(season, "D2", int(best.draw), "C1").schedule
        print(
            f"e4: R1 on {SEASON_NAMES[setting]}, {limit:.0f} s per step, warm start: "
            + (f"draw {int(best.draw)} ({best['max']:.0f}, {best.total:.0f})" if warm else "none"),
            flush=True,
        )
        r = api.solve_reference(season, time_limit=limit, warm_start=warm)
        row = metrics_row(season, r.schedule) if r.feasible else {}
        steps = {st.name: st for st in r.steps}
        row.update(
            setting=setting,
            season=SEASON_NAMES[setting],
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
            f"e4: R1 {SEASON_NAMES[setting]}: max {row.get('z_inc')} (bound "
            f"{row.get('z_bound')}), total {row.get('t_inc')} (bound {row.get('t_bound')})",
            flush=True,
        )
        yield row


# ---- report -----------------------------------------------------------------------------------


def z_floor(r1: pd.Series) -> int:
    """Proven lower bound on max_i P_i of any fixture: ⌈bound⌉ (Z is an integer)."""
    b = r1.z_bound if pd.notna(r1.z_bound) else r1.z_inc
    return int(math.ceil(float(b) - 1e-6))


def report(raw: pd.DataFrame, paper: Path) -> list[Path]:
    draws = raw[(raw.method == "D2/C1") & (raw.status == "optimal")]
    r1 = raw[raw.method == "R1"].set_index("setting")
    out = [reference_table(draws, r1, paper)]
    if not draws.empty:
        out.append(draws_plot(draws, r1, paper))
    return out


def reference_table(draws: pd.DataFrame, r1: pd.DataFrame, paper: Path) -> Path:
    cols: list[list] = []  # one column per season
    names: list[str] = []
    for setting in SETTINGS:
        d = draws[draws.setting == setting]
        if setting not in r1.index or d.empty:
            continue
        r = r1.loc[setting]
        lb = z_floor(r)
        best = d.sort_values(["max", "total"]).iloc[0]
        at_inc = d[d["max"] == r.z_inc]
        names.append(SEASON_NAMES[setting])
        cols.append(
            [
                f"{r.time_limit:.0f}",
                f"{r.z_inc:.0f} / {lb}",
                "proven" if r.z_status == "optimal" else f"{100 * r.z_gap:.0f}\\,\\%",
                "--" if pd.isna(r.t_inc) else f"{r.t_inc:.0f} / {r.t_bound:.0f}",
                f"{best['max']:.0f} / {best.total:.0f}",
                len(d),
                f"{100 * (d['max'] <= lb).mean():.1f}",
                f"{100 * (d['max'] == lb + 1).mean():.1f}",
                f"{100 * (d['max'] >= lb + 2).mean():.1f}",
                "--" if at_inc.empty else f"{at_inc.total.mean():.1f}",
            ]
        )
    labels = [
        "R1 time limit per step (s)",
        r"R1 $\max_i P_i$ / LB",
        "R1 step 1 gap",
        r"R1 $\Sigma_i P_i$ / bound",
        r"best draw $\max_i P_i$ / $\Sigma_i P_i$",
        "D2/C1 draws $n$",
        r"draws at LB (\%)",
        r"draws at LB$+1$ (\%)",
        r"draws at $\geq$LB$+2$ (\%)",
        r"mean $\Sigma_i P_i$ at R1's max",
    ]
    rows = [[label] + [c[k] for c in cols] for k, label in enumerate(labels)]
    return latex_table(
        paper / "tables" / "e4_reference.tex",
        ["", *names],
        rows,
        "E4: the D2/C1 draws vs the no-draw reference R1",
        "tab:e4",
        align="l" + "r" * len(names),
        note="R1: fixture and days in one ILP with the D2 rules, warm start from the best "
        r"D2/C1 draw. LB: proven lower bound $\lceil$bound$\rceil$ on $\max_i P_i$ of any "
        r"fixture with the same rules; R1 $\Sigma_i P_i$: step 2 incumbent and bound. The "
        r"draw rows give the share of draws whose $\max_i P_i$ is at the bound, one above, "
        r"two or more above, and the mean $\Sigma_i P_i$ of the draws that reach R1's "
        r"$\max_i P_i$.",
    )


def draws_plot(draws: pd.DataFrame, r1: pd.DataFrame, paper: Path) -> Path:
    """Distribution of max_i P_i over the draws, with R1's proven bound and incumbent."""
    settings = [s for s in SETTINGS if not draws[draws.setting == s].empty]
    fig, axes = figure(2.0, ncols=len(settings), sharey=True)
    for ax, setting in zip(np.atleast_1d(axes), settings, strict=True):
        v = draws[draws.setting == setting]["max"].astype(int)
        xs = np.arange(0, v.max() + 2)
        share = [(v == x).mean() for x in xs]
        ax.bar(xs, share, 0.7, color="0.75", edgecolor="black", linewidth=0.5, label="draws")
        if setting in r1.index:
            r = r1.loc[setting]
            lb = z_floor(r)
            ax.axvline(lb - 0.45, color="black", linestyle="--", linewidth=0.8, label="R1 bound")
            ax.plot(
                [r.z_inc],
                [0],
                marker="v",
                color="black",
                markersize=5,
                clip_on=False,
                linestyle="none",
                label="R1 incumbent",
            )
        ax.set_xticks(xs)
        ax.set_title(SEASON_NAMES[setting])
        ax.set_xlabel(r"$\mathrm{max}_i\,P_i$")
    np.atleast_1d(axes)[0].set_ylabel("share of draws")
    np.atleast_1d(axes)[-1].legend(frameon=False, loc="upper left")
    return save(fig, paper / "figures" / "e4_draws_vs_r1.pdf")


def expected_wall_time(argv: Sequence[str] | None) -> str:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--r1-limit", type=float, default=None)
    a, _ = ap.parse_known_args(argv)
    draws = estimate_seconds(make_tasks(a.quick)) / max(1, a.workers)
    limit = r1_limit(a)
    # small proves its optimum in seconds; hard uses its full limit in both steps
    r1 = 2 * limit + 60
    return (
        f"e4: expected wall time about {(draws + r1) / 60:.0f} min "
        f"(draws {draws / 60:.1f} min on {a.workers} worker(s), R1 up to 2 x {limit:.0f} s "
        "on synth-18-hard + about 1 min on synth-8-hard); R1 runs in the main process"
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
