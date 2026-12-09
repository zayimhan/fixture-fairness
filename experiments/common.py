"""Shared infrastructure of the experiment scripts (docs/EXPERIMENTS.md, "Rules").

An experiment defines

* `make_tasks(quick) -> list[Task]`: one task per (setting, draw); a task lists the
  methods it produces, so a rerun can skip tasks whose rows are all in raw.csv;
* `run_task(task) -> list[dict]` (top-level, picklable): solves through `fixture_opt.api`
  and returns one row per method;
* `report(raw, paper_dir) -> list[Path]`: tables and figures from the raw rows only;
* `FIELDS`: the raw.csv columns (rows are written as they finish).

`run_experiment` handles the command line (`--quick`, `--workers`, `--out`, `--paper`,
`--report-only`), resume, the process pool, the run-time estimate and summary.json.
Only the public API is used (`fixture_opt.api`).
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing
import platform
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from fixture_opt import api

ROOT = Path(__file__).resolve().parents[1]

# measured on the development laptop with 10 workers (step 9a fix, E1 full run): seconds
# per draw and method; "draw" = Stage A layout + lottery, repeated for every method
SECONDS = {
    "C0": 0.03,
    "C0-prio": 0.03,
    "C0-fair": 0.03,
    "C1": 0.6,
    "C1-sum": 0.4,
    "draw": 0.24,
}


# ---- tasks and seasons ----------------------------------------------------------------------

SeasonSpec = tuple  # ("file", path) | ("synth", preset, ((key, value), ...))


@dataclass(frozen=True)
class Task:
    setting: str
    draw: int
    methods: tuple[str, ...]  # method labels this task writes, e.g. ("D0/C0", "D2/C1")
    season: SeasonSpec
    extra: tuple[tuple[str, Any], ...] = field(default=())  # experiment-specific inputs

    def get(self, key: str, default: Any = None) -> Any:
        return dict(self.extra).get(key, default)

    def keys(self) -> list[tuple[str, str, str]]:
        return [(self.setting, str(self.draw), m) for m in self.methods]


def file_season(name: str) -> SeasonSpec:
    return ("file", str(ROOT / "seasons" / name / "season.yaml"))


def synth_spec(preset: str, **overrides: Any) -> SeasonSpec:
    return ("synth", preset, tuple(sorted(overrides.items())))


@cache
def season_of(spec: SeasonSpec) -> api.Season:
    """The season of a spec (cached per worker process)."""
    if spec[0] == "file":
        return api.load_season(spec[1])
    return api.synth_season(spec[1], **dict(spec[2]))


@cache
def design_of(spec: SeasonSpec, design: str, order: tuple[int, ...] | None = None):
    return api.design_draw(season_of(spec), design, order)


# ---- one schedule -> metrics ----------------------------------------------------------------

DRAW_KINDS = ("big_spacing", "city_cap", "s2_pair")
METRICS = [
    "status",
    "z_proven",
    "max",
    "total",
    "range",
    "teams_pos",
    "eu",
    "league",
    "breaks",
    "v_draw",
    "v_big",
    "v_city",
    "v_s2",
    "v_day",
    "t_draw",
    "t_days",
    "penalties",
]


def solve_draw(
    spec: SeasonSpec,
    design: str,
    method: str,
    draw: int,
    order: tuple[int, ...] | None = None,
    time_limit: float | None = 60,
    params: api.Params | None = None,
    postponed: bool = True,
) -> dict[str, Any]:
    """Draw k of `design` (round order `order`) and match days by `method` (rest
    parameters `params`, sensitivity only; `postponed=False` for a real season, whose
    postponed games belong to the real fixture, not to a new draw): metrics row."""
    season = season_of(spec)
    d = design_of(spec, design, order)
    if not d.feasible:
        return {"status": "infeasible_design"}
    t0 = time.perf_counter()
    fixture = api.run_draw(season, d, draw)
    t1 = time.perf_counter()
    a = api.assign_days(
        season, fixture, method, time_limit=time_limit, params=params, postponed=postponed
    )
    t2 = time.perf_counter()
    if not a.feasible:
        return {"status": "infeasible_days", "t_draw": t1 - t0, "t_days": t2 - t1}
    row = metrics_row(season, a.schedule, params)
    status = a.steps[-1].status if a.steps else "greedy"
    row.update(status=status, z_proven=a.z_proven, t_draw=t1 - t0, t_days=t2 - t1)
    return row


def metrics_row(
    season: api.Season, schedule: api.Schedule, params: api.Params | None = None
) -> dict[str, Any]:
    r = api.evaluate(season, schedule, params)
    values = [p.total for _, p in r.penalties]
    kinds = [v.kind for v in r.hard_violations]
    return {
        "max": r.max,
        "total": r.total,
        "range": max(values) - min(values),
        "teams_pos": len(r.teams_with_penalty),
        "eu": sum(p.eu for _, p in r.penalties),
        "league": sum(p.league for _, p in r.penalties),
        "breaks": r.total_breaks,
        "v_draw": sum(k in DRAW_KINDS for k in kinds),
        "v_big": kinds.count("big_spacing"),
        "v_city": kinds.count("city_cap"),
        "v_s2": kinds.count("s2_pair"),
        "v_day": sum(k not in DRAW_KINDS for k in kinds),
        "penalties": ";".join(str(v) for v in sorted(values, reverse=True)),
    }


# ---- statistics -----------------------------------------------------------------------------


def stats(x: Iterable[float]) -> dict[str, float]:
    a = np.asarray(list(x), dtype=float)
    if a.size == 0:
        return {"mean": np.nan, "median": np.nan, "p95": np.nan, "worst": np.nan, "n": 0}
    return {
        "mean": float(a.mean()),
        "median": float(np.median(a)),
        "p95": float(np.percentile(a, 95)),
        "worst": float(a.max()),
        "n": int(a.size),
    }


BOOTSTRAP = 10_000  # resamples of every bootstrap CI (seed 0)


def mean_ci(x: Iterable[float], level: float = 0.95) -> tuple[float, float, float]:
    """Mean and its percentile bootstrap CI (BOOTSTRAP resamples, seed 0)."""
    a = np.asarray(list(x), dtype=float)
    if a.size == 0:
        return np.nan, np.nan, np.nan
    rng = np.random.default_rng(0)
    chunk = max(1, 2_000_000 // a.size)  # resamples per batch (bounded memory)
    means = np.concatenate(
        [
            a[rng.integers(0, a.size, size=(min(chunk, BOOTSTRAP - i), a.size))].mean(axis=1)
            for i in range(0, BOOTSTRAP, chunk)
        ]
    )
    lo, hi = np.percentile(means, [50 * (1 - level), 50 * (1 + level)])
    return float(a.mean()), float(lo), float(hi)


def paired(
    df: pd.DataFrame,
    method: str,
    other: str,
    value: str = "max",
    keys: Sequence[str] = ("setting", "draw"),
) -> dict[str, float]:
    """Paired comparison of `method` vs `other` on the same draws (rows matched on `keys`):
    differences δ = value(method) − value(other) (negative: `method` is lower), their mean
    with a 95 % bootstrap CI, the Wilcoxon signed-rank p-value (two-sided, zero
    differences dropped; p = 1 if all are zero) and the shares of draws with δ < 0, = 0, > 0.
    """
    from scipy.stats import wilcoxon

    p = df.pivot_table(index=list(keys), columns="method", values=value).dropna()
    if method not in p or other not in p or p.empty:
        return {"n": 0}
    delta = (p[method] - p[other]).to_numpy(dtype=float)
    mean, lo, hi = mean_ci(delta)
    pvalue = 1.0 if not np.any(delta) else float(wilcoxon(delta).pvalue)
    return {
        "n": int(delta.size),
        "mean": mean,
        "lo": lo,
        "hi": hi,
        "p": pvalue,
        "lower": float((delta < 0).mean()),
        "tie": float((delta == 0).mean()),
        "higher": float((delta > 0).mean()),
    }


def fmt_p(p: float) -> str:
    """p-value for a table: $<10^{-4}$ below 0.0001, else three significant digits."""
    if p is None or np.isnan(p):
        return "--"
    return "$<10^{-4}$" if p < 1e-4 else f"{p:.3g}"


def fmt_ci(r: dict[str, float]) -> str:
    """Mean difference with its CI: `-4.20 [-4.38, -4.02]`."""
    if not r.get("n"):
        return "--"

    def num(x: float) -> str:
        return f"{x:.2f}".replace("-0.00", "0.00")

    return f"{num(r['mean'])} [{num(r['lo'])}, {num(r['hi'])}]"


def penalty_values(raw: pd.DataFrame) -> np.ndarray:
    """All per-team penalties of the rows (for distribution plots)."""
    out = [int(v) for s in raw["penalties"].dropna() for v in str(s).split(";") if v != ""]
    return np.asarray(out, dtype=int)


# ---- LaTeX tables and figures ----------------------------------------------------------------


def fmt(x: Any, digits: int = 2) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "--"
    if isinstance(x, float | np.floating):
        return f"{x:.{digits}f}"
    return str(x)


@dataclass(frozen=True)
class Group:
    """A group heading inside a table (e.g. the season), spanning all columns: replaces
    a column that would repeat the same value on every row."""

    text: str


def header_cell(cell: str, align: str) -> str:
    """A header cell; a line break (newline) splits it into lines, set as a small inner
    tabular with the column's alignment."""
    if "\n" not in cell:
        return cell
    a = align if align in "lrc" else "c"
    # `\\{}`: a line starting with `[` must not be read as the optional skip of `\\`
    inner = r"\\{}".join(cell.split("\n"))
    return rf"\begin{{tabular}}[b]{{@{{}}{a}@{{}}}}{inner}\end{{tabular}}"


def table_note(note: str, width: str = r"\columnwidth") -> list[str]:
    """The explanation below a table: small, ragged right, as wide as the column. The
    caption above the table stays one short line."""
    if not note:
        return []
    return [rf"\par\vspace{{3pt}}\parbox{{{width}}}{{\scriptsize\raggedright {note}\par}}"]


def latex_table(
    path: Path,
    header: Sequence[str],
    rows: Sequence[Sequence[Any] | Group],
    caption: str,
    label: str,
    align: str | None = None,
    note: str = "",
    wide: bool = False,
) -> Path:
    """A booktabs table with `header` and preformatted `rows`: IEEE single column, or
    both columns with `wide` (table*). A header cell may contain a newline (two lines);
    a `Group` row is an italic heading over all columns (with space above it, except
    for the first). `caption` is a short title; `note` explains the columns below the
    table."""
    align = align or "l" + "r" * (len(header) - 1)
    env = "table*" if wide else "table"
    width = r"\textwidth" if wide else r"\columnwidth"
    heads = [header_cell(h, a) for h, a in zip(header, align, strict=True)]
    lines = [
        "% generated by experiments/ from results/*/raw.csv -- do not edit",
        rf"\begin{{{env}}}[t]",
        r"\centering",
        rf"\caption{{{caption}}}",
        rf"\label{{{label}}}",
        r"\footnotesize",
        r"\setlength{\tabcolsep}{3pt}",
        rf"\begin{{tabular}}{{{align}}}",
        r"\toprule",
        " & ".join(heads) + r" \\",
        r"\midrule",
    ]
    for i, row in enumerate(rows):
        if isinstance(row, Group):
            space = r"\addlinespace[3pt]" if i else ""
            lines.append(rf"{space}\multicolumn{{{len(header)}}}{{l}}{{\textit{{{row.text}}}}} \\")
        else:
            lines.append(" & ".join(fmt(c) for c in row) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", *table_note(note, width)]
    lines.append(rf"\end{{{env}}}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---- figure style (the app's visual language, app/web/DESIGN.md) -----------------------------

INK, GRAPHITE, RULE = "#1B2129", "#56606A", "#D3D7D1"
EUROPE, MOVED, BREAK = "#1A64A6", "#0B7A61", "#7A4FB0"
FATIGUE = ("#EFB23A", "#E07B24", "#C2412F", "#8F1D2C")  # 1, 2, 3, 4+ penalty points
QUIET = "#9AA3AA"
# one colour per method in every figure: our method blue, the baselines warm to grey
METHOD_COLOR = {
    "D0/C0": FATIGUE[3],
    "D2/C0": FATIGUE[2],
    "D2/C0-prio": FATIGUE[1],
    "D2/C0-fair": GRAPHITE,
    "D2/C1": EUROPE,
    "D2/C1-sum": BREAK,
}
# series colours where the series are not methods (settings, designs)
SERIES = (EUROPE, FATIGUE[1], MOVED, BREAK)
GRAYS = SERIES  # kept for older call sites
# every colour a paper figure may use (tools/export_paper_assets.py checks this)
PALETTE = (INK, GRAPHITE, RULE, EUROPE, MOVED, BREAK, *FATIGUE, QUIET)
HATCHES = ("", "///", "...", "xxx")
MARKERS = ("o", "s", "^", "D")
LINESTYLES = ("-", "--", ":", "-.")
FONT_DIR = ROOT / "app" / "web" / "node_modules" / "@fontsource" / "barlow-semi-condensed" / "files"
FONT_CACHE = Path(tempfile.gettempdir()) / "fixture-fairness-fonts"


@cache
def font_family() -> str:
    """Barlow Semi Condensed (the app's font, OFL) for the figures: the web font files
    converted to TrueType once into a cache folder. Falls back to DejaVu Sans when the
    web app's packages or fontTools are not installed."""
    from matplotlib import font_manager

    family = "Barlow Semi Condensed"
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return "DejaVu Sans"
    FONT_CACHE.mkdir(parents=True, exist_ok=True)
    for weight in ("400-normal", "600-normal", "400-italic"):
        out = FONT_CACHE / f"barlow-{weight}.ttf"
        if not out.exists():
            src = FONT_DIR / f"barlow-semi-condensed-latin-{weight}.woff"
            if not src.exists():
                return "DejaVu Sans"
            font = TTFont(src)
            font.flavor = None
            # one family name for both weights, so that a semibold title finds the 600 face
            font["name"].setName(family, 1, 3, 1, 0x409)
            font["name"].removeNames(nameID=16)
            font.save(out)
        font_manager.fontManager.addfont(str(out))
    return family


def figure(height: float = 2.3, width: float = 3.5, ncols: int = 1, sharey: bool = True):
    """A figure in the paper style: IEEE single column (3.5 in), 8 pt, the app's font and
    colours, no top/right frame. With `ncols` > 1 the axes are returned as an array."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "font.family": font_family(),
            # math letters in the same font as the text; symbols fall back to STIX sans
            "mathtext.fontset": "custom",
            "mathtext.rm": font_family(),
            "mathtext.it": f"{font_family()}:italic",
            "mathtext.bf": f"{font_family()}:semibold",
            "mathtext.fallback": "stixsans",
            "font.size": 8,
            "axes.labelsize": 8,
            "axes.titlesize": 8.5,
            "axes.titleweight": "semibold",
            "axes.titlecolor": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": QUIET,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": GRAPHITE,
            "ytick.color": GRAPHITE,
            "xtick.labelcolor": INK,
            "ytick.labelcolor": INK,
            "text.color": INK,
            "legend.fontsize": 7,
            "xtick.labelsize": 7,
            "ytick.labelsize": 7,
            "axes.linewidth": 0.6,
            "lines.linewidth": 1.2,
            "lines.markeredgewidth": 0.8,
            "pdf.fonttype": 42,
        }
    )
    fig, ax = plt.subplots(1, ncols, figsize=(width, height), sharey=sharey and ncols > 1)
    for a in np.atleast_1d(ax):
        a.grid(axis="y", color=RULE, linewidth=0.5)
        a.set_axisbelow(True)
    return fig, ax


def save(fig, path: Path, rect: tuple[float, float, float, float] | None = None) -> Path:
    """Tight layout (inside `rect`, e.g. to leave room for a figure legend) and save."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(pad=0.3, rect=rect)
    fig.savefig(path, metadata={"CreationDate": None})  # same bytes on every run
    import matplotlib.pyplot as plt

    plt.close(fig)
    return path


# ---- running ---------------------------------------------------------------------------------


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        return out.stdout.strip() or None
    except OSError:
        return None


def read_raw(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, dtype={"setting": str, "method": str})


def _done_keys(path: Path) -> set[tuple[str, str, str]]:
    raw = read_raw(path)
    if raw.empty:
        return set()
    return {
        (str(s), str(d), str(m)) for s, d, m in zip(raw.setting, raw.draw, raw.method, strict=True)
    }


def estimate_seconds(tasks: Sequence[Task]) -> float:
    total = 0.0
    for t in tasks:
        for m in t.methods:
            total += SECONDS.get(m.split("/")[-1], SECONDS["C1"]) + SECONDS["draw"]
    return total


def run_experiment(
    name: str,
    argv: Sequence[str] | None,
    fields: Sequence[str],
    make_tasks: Callable[[bool], list[Task]],
    run_task: Callable[[Task], list[dict]],
    report: Callable[[pd.DataFrame, Path], list[Path]],
    description: str = "",
    add_args: Callable[[argparse.ArgumentParser], None] | None = None,
    followup: Callable[[pd.DataFrame, argparse.Namespace], Iterable[dict]] | None = None,
    estimate: Callable[[Sequence[Task]], float] = estimate_seconds,
) -> dict[str, Any]:
    """`add_args` adds experiment options; `followup(raw, args)` runs after the draw tasks
    (e.g. a long reference solve that needs their results) and yields more raw rows, each
    written as soon as it is yielded; `estimate(tasks)` = seconds on one worker (default:
    `SECONDS` per draw and method)."""
    ap = argparse.ArgumentParser(prog=f"python -m experiments.{name}", description=description)
    ap.add_argument("--quick", action="store_true", help="a few draws, < 1 min")
    ap.add_argument("--workers", type=int, default=1, help="processes (one CBC each)")
    ap.add_argument("--out", type=Path, default=None, help="results dir (default results/<exp>)")
    ap.add_argument("--paper", type=Path, default=ROOT / "paper", help="tables/ and figures/")
    ap.add_argument("--report-only", action="store_true", help="only tables/figures from raw.csv")
    if add_args is not None:
        add_args(ap)
    a = ap.parse_args(argv)
    out = a.out or ROOT / "results" / (name + ("-quick" if a.quick else ""))
    out.mkdir(parents=True, exist_ok=True)
    raw_path = out / "raw.csv"
    start = time.perf_counter()
    new_rows = 0

    if not a.report_only:
        all_tasks = make_tasks(a.quick)
        done = _done_keys(raw_path)
        tasks = [t for t in all_tasks if not set(t.keys()) <= done]
        full = estimate(make_tasks(False))
        todo = estimate(tasks)
        print(
            f"{name}: {len(all_tasks)} tasks, {len(all_tasks) - len(tasks)} already done; "
            f"estimate {todo / max(1, a.workers) / 60:.1f} min for this run with "
            f"{a.workers} worker(s) (full run: {full / 60:.0f} min on 1 worker, "
            f"{full / 60 / max(1, a.workers):.0f} min on {a.workers})",
            flush=True,
        )
        new_rows = _run(tasks, run_task, raw_path, fields, a.workers)
        if followup is not None:
            for row in followup(read_raw(raw_path), a):
                with open(raw_path, "a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=list(fields), extrasaction="ignore")
                    new_rows += _write(writer, f, [row])

    raw = read_raw(raw_path)
    outputs = report(raw, a.paper) if not raw.empty else []
    seconds = time.perf_counter() - start
    summary = {
        "experiment": name,
        "quick": a.quick,
        "workers": a.workers,
        "rows": int(len(raw)),
        "new_rows": new_rows,
        "seconds": round(seconds, 1),
        "machine": platform.platform(),
        "processor": platform.processor(),
        "cpus": multiprocessing.cpu_count(),
        "python": sys.version.split()[0],
        "pulp": __import__("pulp").__version__,
        "git_commit": _git_commit(),
        "outputs": [str(p) for p in outputs],
    }
    if not a.report_only:
        (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"{name}: {new_rows} new rows, {len(raw)} in {raw_path}, {seconds:.0f} s")
    for p in outputs:
        print(f"  wrote {p}")
    return summary


def _run(
    tasks: Sequence[Task],
    run_task: Callable[[Task], list[dict]],
    raw_path: Path,
    fields: Sequence[str],
    workers: int,
) -> int:
    if not tasks:
        return 0
    new_file = not raw_path.exists() or raw_path.stat().st_size == 0
    if not new_file:
        with open(raw_path, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f))
        if header != list(fields):
            raise SystemExit(f"{raw_path} has other columns; move it away or use --out")
    count = 0
    with open(raw_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(fields), extrasaction="ignore")
        if new_file:
            writer.writeheader()
        if workers > 1:
            with multiprocessing.Pool(workers) as pool:
                for rows in pool.imap_unordered(run_task, tasks):
                    count += _write(writer, f, rows)
        else:
            for task in tasks:
                count += _write(writer, f, run_task(task))
    return count


def _write(writer: csv.DictWriter, f, rows: list[dict]) -> int:
    for row in rows:
        writer.writerow({k: _cell(v) for k, v in row.items()})
    f.flush()
    return len(rows)


def _cell(v: Any) -> Any:
    if isinstance(v, float):
        return round(v, 4)
    return v
