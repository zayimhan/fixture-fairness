"""Graphical abstract of the paper: one A4 page that explains the project on its own, in
the visual language of the app (docs/DESIGN.md).

Top to bottom: the problem (why the day of a game matters, the definition of the penalty
points), the method (four steps), the results (left: penalty points per team in the real
2025-26 first half, real days and C1 days; right: the worst team's penalty over all draws
of synth-18-hard for D0/C0, D2/C0-fair and D2/C1), key numbers and what we learned. Every
number comes from `results/` or `fixture_opt.params`.
Colours: the app's palette; font: Barlow Semi Condensed (SIL OFL, from
app/web/node_modules) if installed, else matplotlib's default.

    python tools/graphical_abstract.py [--dest ../paper-staging]
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from export_paper_assets import DEFAULT_DEST, MAX_BYTES, RESULTS, compute_numbers  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from experiments.common import read_raw  # noqa: E402
from fixture_opt.api import DEFAULT_PARAMS  # noqa: E402

INK, GRAPHITE, RULE, PAPER = "#1B2129", "#56606A", "#D3D7D1", "#F3F4F1"
EUROPE = "#1A64A6"
SHORT, WORST = "#EFB23A", "#8F1D2C"  # one point; the worst team
QUIET = "#9AA3AA"
FONTS = ROOT / "app" / "web" / "node_modules" / "@fontsource" / "barlow-semi-condensed" / "files"
SEASON = "synth-18-hard"
REAL = "2025-26"
W, H = 8.27, 11.69  # A4 portrait, inches; the page axes use inches as units
LEFT, RIGHT = 0.6, W - 0.6
CODE_URL = "github.com/zayimhan/fixture-fairness"


def load_font(tmp: Path) -> str:
    """Register Barlow Semi Condensed (woff -> ttf in a temp dir); return the family name."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return "DejaVu Sans"
    family = "Barlow Semi Condensed"
    for weight in ("400", "600"):
        src = FONTS / f"barlow-semi-condensed-latin-{weight}-normal.woff"
        if not src.exists():
            return "DejaVu Sans"
        font = TTFont(src)
        font.flavor = None
        # one family name for both weights, so that fontweight="semibold" finds the 600 face
        font["name"].setName(family, 1, 3, 1, 0x409)
        font["name"].removeNames(nameID=16)
        out = tmp / f"barlow-{weight}.ttf"
        font.save(out)
        font_manager.fontManager.addfont(str(out))
    return family


def text(ax, x: float, y: float, s: str, size: float = 10, color: str = INK, **kw) -> None:
    ax.text(x, y, s, fontsize=size, color=color, **{"va": "top", "linespacing": 1.15, **kw})


def section(ax, y: float, title: str) -> None:
    ax.plot([LEFT, RIGHT], [y + 0.16, y + 0.16], color=RULE, linewidth=1)
    text(ax, LEFT, y, title, 14, fontweight="semibold")


def mark(ax, x: float, y: float, color: str) -> None:
    """A league game: a filled box, as on the app's season map."""
    ax.add_patch(
        FancyBboxPatch(
            (x - 0.07, y - 0.13),
            0.14,
            0.26,
            boxstyle="round,pad=0,rounding_size=0.02",
            facecolor=color,
            edgecolor="none",
            zorder=2,
        )
    )


def diamond(ax, x: float, y: float) -> None:
    ax.plot(x, y, marker="D", markersize=7.5, color="white", markeredgecolor=EUROPE, mew=1.6)


def rest_example(ax, x: float, y: float) -> None:
    """Two plans of the same week: league game on Sunday (one day short) or on Monday."""
    step, x0 = 0.5, x + 0.15
    diamond(ax, x0, y)
    text(ax, x0 + 0.15, y, "European away game", 9, GRAPHITE, va="center")
    mark(ax, x0 + 1.72, y, QUIET)
    text(ax, x0 + 1.87, y, "league game", 9, GRAPHITE, va="center")
    for i, d in enumerate(("Thu", "Fri", "Sat", "Sun", "Mon")):
        text(ax, x0 + i * step, y - 0.28, d, 9, GRAPHITE, ha="center")
    need, phi = DEFAULT_PARAMS.rest_after_eu_away, DEFAULT_PARAMS.phi
    for r, day in enumerate((3, 4)):
        yy, points = y - 0.7 - r * 0.62, phi(need - day)
        ax.plot([x0, x0 + day * step], [yy, yy], color=RULE, linewidth=1.5, zorder=1)
        diamond(ax, x0, yy)
        mark(ax, x0 + day * step, yy, SHORT if points else QUIET)
        text(ax, x0, yy - 0.18, f"{day} days of rest, {need} required", 9, GRAPHITE)
        label = f"{points} point" + ("" if points == 1 else "s")
        text(ax, x0 + 4 * step + 0.22, yy, label, 11, fontweight="semibold", va="center")


def penalty_definition() -> str:
    d, phi = DEFAULT_PARAMS, DEFAULT_PARAMS.phi
    return (
        f"Penalty points.  A rest that is 1, 2 or 3 days too short costs {phi(1)}, {phi(2)} or "
        f"{phi(3)} points. A team's points are summed over the half season.\n"
        f"Required rest: {d.rest_after_eu_home} days after a European home game, "
        f"{d.rest_after_eu_away} after an away game, {d.rest_before_eu} before any European "
        f"game, {d.rest_league} between league games."
    )


def pipeline(ax, y: float) -> None:
    """The four steps as boxes from left to right; y is the top of the boxes."""
    steps = (
        ("1  Draw design", "Reserve slots so that every\ndraw meets the hard rules"),
        ("2  Public draw", "Teams draw their slots\nat random"),
        ("3  Match days", "Minimize the worst team's\npenalty, then the total"),
        ("4  Reschedule", "If European dates change,\nmove as few games as possible"),
    )
    gap, h = 0.2, 0.8
    w = (RIGHT - LEFT - 3 * gap) / 4
    for i, (title, body) in enumerate(steps):
        x = LEFT + i * (w + gap)
        ax.add_patch(
            FancyBboxPatch(
                (x, y - h),
                w,
                h,
                boxstyle="round,pad=0,rounding_size=0.07",
                facecolor="white",
                edgecolor=INK,
                linewidth=1.3,
            )
        )
        text(ax, x + 0.1, y - 0.11, title, 11.5, fontweight="semibold")
        text(ax, x + 0.1, y - 0.41, body, 8.8, GRAPHITE)
        if i:
            ax.add_patch(
                FancyArrowPatch(
                    (x - gap + 0.01, y - h / 2),
                    (x - 0.01, y - h / 2),
                    arrowstyle="-|>",
                    mutation_scale=10,
                    color=GRAPHITE,
                    linewidth=1.2,
                    shrinkA=0,
                    shrinkB=0,
                )
            )


def clean_axes(ax) -> None:
    ax.set_facecolor(PAPER)
    ax.tick_params(colors=GRAPHITE, labelsize=8.5, length=0)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.set_axisbelow(True)


def team_bars(ax, p: list[int], title: str, top: int, axis: bool) -> None:
    """Penalty points per team, sorted; the worst teams in colour."""
    clean_axes(ax)
    ax.bar(range(len(p)), p, width=0.74, color=[WORST if x == max(p) else QUIET for x in p])
    for i, x in enumerate(p):
        if x == 0:
            ax.plot([i - 0.3, i + 0.3], [0, 0], color=QUIET, linewidth=1.2)
    ax.text(
        sum(x == max(p) for x in p) - 0.2,
        max(p),
        f"worst: {max(p)} points",
        va="top",
        color=WORST,
        fontsize=10,
        fontweight="semibold",
    )
    ax.set_ylim(0, top)
    ax.set_xlim(-0.8, len(p) - 0.2)
    ax.set_xticks([])
    ax.set_yticks(range(0, top + 1))
    ax.tick_params(labelleft=axis)
    ax.grid(axis="y", color=RULE, linewidth=0.6)
    ax.set_title(title, loc="left", color=INK, fontsize=10.5, fontweight="semibold", pad=5)
    ax.set_xlabel(f"{len(p)} teams, total {sum(p)} points", color=GRAPHITE, fontsize=9)


def draw_histograms(fig, raw, x: float, y: float, w: float, h: float) -> None:
    """The worst team's penalty over all draws, one row per method on one x axis."""
    rows = (
        ("D0/C0", "Manual-like planning", QUIET),
        ("D2/C0-fair", "Best greedy rule", QUIET),
        ("D2/C1", "Our method", INK),
    )
    worst = {m: raw[raw.method == m]["max"].astype(int) for m, *_ in rows}
    lo, hi = min(v.min() for v in worst.values()), max(v.max() for v in worst.values())
    each = h / len(rows)
    for i, (m, label, c) in enumerate(rows):
        v = worst[m]
        ax = fig.add_axes((x / W, (y + h - (i + 1) * each) / H, w / W, each * 0.86 / H))
        clean_axes(ax)
        xs = range(lo, hi + 1)
        ax.bar(xs, [(v == k).mean() for k in xs], width=0.82, color=c)
        ax.axhline(0, color=RULE, linewidth=0.8)
        ax.set_xlim(lo - 0.6, hi + 0.6)
        ax.set_ylim(0, 0.8)
        ax.set_yticks([])
        ax.set_xticks([])
        ax.text(
            hi + 0.5, 0.74, f"{label}: mean {v.mean():.2f}", ha="right", va="top",
            fontsize=10, color=INK, fontweight="semibold",
        )  # fmt: skip
        if i == len(rows) - 1:
            ax.set_xticks(range(lo, hi + 1, 2))
            ax.set_xlabel("penalty points of the worst team", color=GRAPHITE, fontsize=9)


def key_numbers(ax, n: dict[str, str], y: float) -> None:
    """Three results over many runs, side by side."""
    arrow = r" $\rightarrow$ "
    proven = n["NCOneProven"].replace("{,}", ",")
    items = (
        (
            f"{n['EtwoHardDzeroViol']}%{arrow}{float(n['EtwoHardDtwoViol']):.0f}%",
            "of the draws break a hard rule:\nplain lottery vs. our draw design",
        ),
        (
            f"{proven}",
            "match-day plans in our experiments,\nevery one proven optimal",
        ),
        (
            n["EfiveBNothingMax"] + arrow + n["EfiveBReschedMax"],
            "worst team's mean penalty after late\nEuropean dates, by moving "
            f"{n['EfiveBChanges']} games",
        ),
    )
    for i, (big, small) in enumerate(items):
        x = LEFT + i * (RIGHT - LEFT) / 3
        text(ax, x, y, big, 18, fontweight="semibold")
        text(ax, x, y - 0.38, small, 9, GRAPHITE)


def real_penalties(method: str) -> list[int]:
    raw = read_raw(RESULTS / "e7" / "raw.csv")
    r = raw[(raw.setting == REAL) & (raw.method == method)].iloc[0]
    return sorted((int(x) for x in str(r.penalties).split(";")), reverse=True)


def lessons(n: dict[str, str], raw) -> str:
    mean = raw.groupby("method")["max"].mean()
    cut = 1 - float(n["EsixMonTwoMax"]) / float(n["EsixBaseMax"])
    return (
        "•  The days matter more than the draw design. On the stress season the design alone moves "
        f"the worst team's\n    mean penalty from {mean['D0/C0']:.2f} to {mean['D2/C0']:.2f}; "
        f"optimal days bring it to {mean['D2/C1']:.2f}.\n"
        "•  The short rests that remain come from the calendar: a second Monday game per week "
        f"would cut that\n    penalty by {100 * cut:.0f}%.\n"
        f"•  One plan takes about {float(n['EoneHardCOneSecondsMed']):.1f} s on a laptop, so "
        "the league can compare many options."
    )


def make(dest: Path) -> Path:
    raw = read_raw(RESULTS / "e1" / "raw.csv")
    raw = raw[(raw.group == "main") & (raw.season == SEASON)]
    n = compute_numbers()
    draws = n["NDraws"].replace("{,}", ",")
    real, ours = real_penalties("real"), real_penalties("real/C1")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        plt.rcParams["font.family"] = load_font(Path(tmp))
        plt.rcParams["mathtext.fontset"] = "dejavusans"
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        page = fig.add_axes((0, 0, 1, 1))
        page.set_axis_off()
        page.set_xlim(0, W)
        page.set_ylim(0, H)

        text(page, LEFT, 11.25, "Fair match days for a drawn football fixture", 23, weight=600)
        byline = (
            "Integer programming for the Turkish Süper Lig  ·  Zayimhan Korkmaz  ·  "
            "CSE 413, Akdeniz University"
        )
        text(page, LEFT, 10.78, byline, 10, GRAPHITE)

        section(page, 10.28, "The problem")
        story = (
            "A public draw decides who plays whom in each week.\n"
            "The league still chooses the day of every game, from\n"
            "Friday to Monday. Some clubs also play in Europe in\n"
            "midweek, and for them a badly chosen day means too\n"
            "little rest. Monday would often solve it, but only a\n"
            "few games fit on a Monday."
        )
        text(page, LEFT, 9.91, story, 10.5)
        question = (
            "Can the days be chosen so that no team carries much\n"
            "more of the short rest than the others?"
        )
        text(page, LEFT, 8.6, question, 10.5, fontweight="semibold")
        rest_example(page, 4.75, 9.82)
        text(page, LEFT, 8.0, penalty_definition(), 9.5, GRAPHITE)

        section(page, 7.36, "The method")
        pipeline(page, 7.02)
        rules = (
            "Hard rules, in every draw: no team plays two big teams in consecutive weeks; at most "
            "a set number of clubs\nof one city (e.g. 4 in Istanbul) play at home in a week; two "
            "clubs that share a stadium are never both at home."
        )
        text(page, LEFT, 6.14, rules, 9.5, GRAPHITE)

        section(page, 5.54, "The results")
        mid = LEFT + (RIGHT - LEFT) / 2 + 0.2
        text(page, LEFT, 5.26, "Real Süper Lig, first half of 2025–26, same pairings", 10, GRAPHITE)
        text(page, mid, 5.26, f"Synthetic stress season, {draws} random draws", 10, GRAPHITE)
        top = max(real) + 1
        for i, (title, p) in enumerate((("Real match days", real), ("Our match days", ours))):
            x = LEFT + 0.2 + i * 1.72
            ax = fig.add_axes((x / W, 3.68 / H, 1.55 / W, 1.2 / H))
            team_bars(ax, p, title, top, axis=i == 0)
        caveat = (
            "Our plan ignores TV slots, security and club requests, so\n"
            "part of this gain may not be available in practice."
        )
        text(page, LEFT, 3.35, caveat, 9, GRAPHITE)
        draw_histograms(fig, raw, mid, 3.62, RIGHT - mid, 1.42)
        methods = (
            "Manual-like: plain lottery, each game takes its best free day.\n"
            "Greedy: hardest games first, protecting the worse-off team."
        )
        text(page, mid, 3.17, methods, 9, GRAPHITE)
        key_numbers(page, n, 2.7)

        section(page, 1.62, "What we learned")
        text(page, LEFT, 1.3, lessons(n, raw), 10)
        note = "Real season: postponed games keep their real dates."
        text(page, LEFT, 0.22, note, 8, GRAPHITE, va="center")
        text(page, RIGHT, 0.22, CODE_URL, 8, GRAPHITE, ha="right", va="center")

        dest.mkdir(parents=True, exist_ok=True)
        out = dest / "graphical_abstract.pdf"
        fig.savefig(out, facecolor=PAPER, metadata={"CreationDate": None})
        fig.savefig(RESULTS / "graphical_abstract.png", facecolor=PAPER, dpi=200)
        plt.close(fig)
    if out.stat().st_size > MAX_BYTES:
        raise SystemExit(f"{out} is over 1 MB")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="paper folder")
    a = ap.parse_args(argv)
    out = make(a.dest.resolve())
    print(
        f"written {out} ({out.stat().st_size / 1e3:.0f} kB); preview results/graphical_abstract.png"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
