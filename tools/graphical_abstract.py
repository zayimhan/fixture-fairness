"""Graphical abstract of the paper: one A4 page that explains the project on its own, in
the visual language of the app (docs/DESIGN.md).

Top to bottom: the problem (why the day of a game matters, with a small rest example), the
method (draw design, draw, match days, reschedule), the results (penalty points per team:
one synth-18-hard draw planned the manual way, D0/C0, and by D2/C1 with the same seed; the
real 2025-26 first half with its real days and with C1 days), key numbers and what we
learned. Every number comes from `results/`, through the same code as numbers.tex.
Colours: the app's fatigue scale and Ink/Graphite/Paper; font: Barlow Semi Condensed
(SIL OFL, from app/web/node_modules) if installed, else matplotlib's default.

    python tools/graphical_abstract.py [--dest ../paper-staging] [--draw K]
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

INK, GRAPHITE, RULE, PAPER = "#1B2129", "#56606A", "#D3D7D1", "#F3F4F1"
EUROPE, MOVED = "#1A64A6", "#0B7A61"
FATIGUE = ("#EFB23A", "#E07B24", "#C2412F", "#8F1D2C")  # 1, 2, 3, 4+ points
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


def colour(p: int) -> str:
    return QUIET if p <= 0 else FATIGUE[min(p, 4) - 1]


def penalties(raw, method: str, draw: int) -> list[int]:
    r = raw[(raw.method == method) & (raw.draw == draw)].iloc[0]
    return sorted((int(x) for x in str(r.penalties).split(";")), reverse=True)


def pick_draw(raw, want_left: int, want_right: int) -> int:
    """First draw whose D0/C0 and D2/C1 maxima are the rounded means (a typical draw)."""
    a = raw[raw.method == "D0/C0"].set_index("draw")["max"]
    b = raw[raw.method == "D2/C1"].set_index("draw")["max"]
    for k in sorted(set(a.index) & set(b.index)):
        if a[k] == want_left and b[k] == want_right:
            return int(k)
    return int(min(a.index))


def text(ax, x: float, y: float, s: str, size: float = 10, color: str = INK, **kw) -> None:
    ax.text(x, y, s, fontsize=size, color=color, **{"va": "top", "linespacing": 1.15, **kw})


def section(ax, y: float, title: str) -> None:
    ax.plot([LEFT, RIGHT], [y + 0.16, y + 0.16], color=RULE, linewidth=1)
    text(ax, LEFT, y, title, 14, fontweight="semibold")


def rest_example(ax, x: float, y: float) -> None:
    """Two plans of the same week: league game on Sunday (one day short) or on Monday."""
    days = ("Thu", "Fri", "Sat", "Sun", "Mon")
    step, x0 = 0.5, x + 0.15
    for i, d in enumerate(days):
        text(ax, x0 + i * step, y, d, 9, GRAPHITE, ha="center")
    rows = ((3, "3 days of rest, 4 required", "1 point", 1), (4, "4 days of rest", "0 points", 0))
    for r, (day, label, points, p) in enumerate(rows):
        yy = y - 0.46 - r * 0.72
        ax.plot([x0, x0 + day * step], [yy, yy], color=RULE, linewidth=1.5, zorder=1)
        ax.plot(x0, yy, marker="D", markersize=8, color="white", markeredgecolor=EUROPE, mew=1.6)
        ax.add_patch(
            FancyBboxPatch(
                (x0 + day * step - 0.08, yy - 0.15),
                0.16,
                0.3,
                boxstyle="round,pad=0,rounding_size=0.02",
                facecolor=colour(p),
                edgecolor="none",
                zorder=2,
            )
        )
        text(ax, x0, yy - 0.22, label, 9, GRAPHITE)
        text(ax, x0 + 4 * step + 0.22, yy, points, 11, fontweight="semibold", va="center")


def pipeline(ax, y: float) -> None:
    """The four steps as boxes from left to right; y is the top of the boxes."""
    steps = (
        (
            "1  Draw design",
            "An integer program\nreserves slots for groups\nof teams, so the league's\n"
            "hard rules hold for\nevery possible draw.",
            INK,
        ),
        (
            "2  Public draw",
            "The draw stays random:\nteams draw slots inside\ntheir group. This fixes\n"
            "who plays whom in\neach week.",
            GRAPHITE,
        ),
        (
            "3  Match days",
            "An integer program picks\nthe days. It minimizes the\npenalty of the worst team\n"
            "first, then the total of\nall teams.",
            INK,
        ),
        (
            "4  Reschedule",
            "When a European date\nchanges, only unplayed\nweeks are planned again,\n"
            "with as few changed\ngames as possible.",
            MOVED,
        ),
    )
    gap, h = 0.2, 1.42
    w = (RIGHT - LEFT - 3 * gap) / 4
    for i, (title, body, c) in enumerate(steps):
        x = LEFT + i * (w + gap)
        ax.add_patch(
            FancyBboxPatch(
                (x, y - h),
                w,
                h,
                boxstyle="round,pad=0,rounding_size=0.07",
                facecolor="white",
                edgecolor=c,
                linewidth=1.4,
            )
        )
        text(ax, x + 0.1, y - 0.12, title, 11.5, c, fontweight="semibold")
        text(ax, x + 0.1, y - 0.42, body, 9, GRAPHITE)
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


def bars(ax, p: list[int], title: str, top: int, axis: bool) -> None:
    """Penalty points per team, sorted, with the worst team marked."""
    ax.set_facecolor(PAPER)
    ax.bar(range(len(p)), p, width=0.74, color=[colour(x) for x in p], linewidth=0)
    for i, x in enumerate(p):
        if x == 0:
            ax.plot([i - 0.3, i + 0.3], [0, 0], color=QUIET, linewidth=1.2)
    ax.axhline(max(p), color=INK, linewidth=0.8, linestyle=(0, (3, 2)))
    ax.text(
        len(p) - 0.4,
        max(p) + 0.2,
        f"worst team {max(p)}",
        ha="right",
        va="bottom",
        color=INK,
        fontsize=10,
        fontweight="semibold",
    )
    ax.set_ylim(0, top)
    ax.set_xlim(-0.8, len(p) - 0.2)
    ax.set_xticks([])
    ax.set_yticks(range(0, top + 1, 2))
    ax.tick_params(colors=GRAPHITE, labelsize=8.5, length=0, labelleft=axis)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(RULE)
    ax.grid(axis="y", color=RULE, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_title(title, loc="left", color=INK, fontsize=10.5, fontweight="semibold", pad=5)
    ax.set_xlabel(f"total {sum(p)} points", color=GRAPHITE, fontsize=9)
    if axis:
        ax.set_ylabel("penalty points", color=GRAPHITE, fontsize=9)


def legend(ax, x: float, y: float) -> None:
    text(ax, x, y, "Each bar is one team. Penalty points:", 9, GRAPHITE, va="center")
    x += 1.95
    for c, label in zip(FATIGUE, ("1", "2", "3", "4 or more"), strict=True):
        ax.add_patch(FancyBboxPatch((x, y - 0.06), 0.12, 0.12, boxstyle="square,pad=0", fc=c, ec=c))
        text(ax, x + 0.17, y, label, 9, GRAPHITE, va="center")
        x += 0.42


def key_numbers(ax, n: dict[str, str], y: float) -> None:
    """Three results over many runs, side by side."""
    arrow = r" $\rightarrow$ "
    items = (
        (
            n["EoneHardDzeroCzeroMax"] + arrow + n["EoneHardCOneMax"],
            f"mean penalty of the worst team over\n{n['NDraws'].replace('{,}', ',')} draws, "
            "manual-like planning\nvs. our method",
        ),
        (
            f"{n['EsixCertN']} of {n['EsixCertN']}",
            "sampled plans proven optimal by the\nlinear programming bound alone",
        ),
        (
            n["EfiveBNothingMax"] + arrow + n["EfiveBReschedMax"],
            "the same mean when European dates\nchange late: keep the old days vs.\n"
            f"reschedule {n['EfiveBChanges']} games on average",
        ),
    )
    for i, (big, small) in enumerate(items):
        x = LEFT + i * (RIGHT - LEFT) / 3
        text(ax, x, y, big, 19, fontweight="semibold")
        text(ax, x, y - 0.4, small, 9, GRAPHITE)


def real_penalties(method: str) -> list[int]:
    raw = read_raw(RESULTS / "e7" / "raw.csv")
    r = raw[(raw.setting == REAL) & (raw.method == method)].iloc[0]
    return sorted((int(x) for x in str(r.penalties).split(";")), reverse=True)


def make(dest: Path, draw: int | None) -> Path:
    raw = read_raw(RESULTS / "e1" / "raw.csv")
    raw = raw[(raw.group == "main") & (raw.season == SEASON)]
    n = compute_numbers()
    k = (
        draw
        if draw is not None
        else pick_draw(
            raw, round(float(n["EoneHardDzeroCzeroMax"])), round(float(n["EoneHardCOneMax"]))
        )
    )
    panels = (
        ("Manual-like planning", penalties(raw, "D0/C0", k)),
        ("Our method", penalties(raw, "D2/C1", k)),
        ("Real match days", real_penalties("real")),
        ("Same games, our days", real_penalties("real/C1")),
    )
    top = max(max(p) for _, p in panels) + 2

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        plt.rcParams["font.family"] = load_font(Path(tmp))
        plt.rcParams["mathtext.fontset"] = "dejavusans"
        fig = plt.figure(figsize=(W, H), facecolor=PAPER)
        page = fig.add_axes((0, 0, 1, 1))
        page.set_axis_off()
        page.set_xlim(0, W)
        page.set_ylim(0, H)

        text(page, LEFT, 11.2, "Fair match days for a drawn football fixture", 23, weight=600)
        text(
            page,
            LEFT,
            10.73,
            "Integer programming for the Turkish Süper Lig  ·  Zayimhan Korkmaz  ·  "
            "CSE 413, Akdeniz University",
            10,
            GRAPHITE,
        )

        section(page, 10.2, "The problem")
        text(
            page,
            LEFT,
            9.83,
            "A public draw decides who plays whom in each week.\n"
            "The league still chooses the day of every game, from\n"
            "Friday to Monday. Some clubs also play in Europe in\n"
            "midweek, and for them a badly chosen day means too\n"
            "little rest. Monday would often solve it, but only a\n"
            "few games fit on a Monday.",
            10.5,
        )
        text(
            page,
            LEFT,
            8.48,
            "Can the days be chosen so that no team carries much\nmore of the short rest than "
            "the others?",
            10.5,
            fontweight="semibold",
        )
        text(page, 4.75, 9.83, "A European away game on Thursday, then a league game", 9, GRAPHITE)
        rest_example(page, 4.75, 9.55)

        section(page, 7.72, "The method")
        pipeline(page, 7.32)

        section(page, 5.55, "The results")
        mid = LEFT + (RIGHT - LEFT) / 2 + 0.1
        text(page, LEFT, 5.2, "Synthetic stress season, one typical draw", 10, GRAPHITE)
        text(page, mid + 0.12, 5.2, "Real Süper Lig, first half of 2025–26", 10, GRAPHITE)
        xs = (LEFT + 0.35, LEFT + 2.05, mid + 0.12, mid + 1.87)
        for i, (x, (title, p)) in enumerate(zip(xs, panels, strict=True)):
            ax = fig.add_axes((x / W, 3.42 / H, 1.5 / W, 1.35 / H))
            bars(ax, p, title, top, axis=i == 0)
        legend(page, LEFT, 2.98)
        key_numbers(page, n, 2.68)

        section(page, 1.5, "What we learned")
        text(
            page,
            LEFT,
            1.17,
            "•  Choosing the days well matters more than how the draw is designed.\n"
            "•  The short rests that remain come from the calendar: with two Monday games per "
            "week\n    instead of one, the worst team's mean penalty falls from "
            f"{n['EsixBaseMax']} to {n['EsixMonTwoMax']} (200 draws).\n"
            f"•  One optimal plan takes about {float(n['EoneHardCOneSecondsMed']):.1f} s on a "
            "laptop, so the league can try many options.",
            10,
        )
        text(page, RIGHT, 0.22, f"Code: {CODE_URL}", 8.5, GRAPHITE, ha="right", va="center")
        text(
            page,
            LEFT,
            0.22,
            "Manual-like: plain lottery, greedy days, same seed. "
            "Real season: postponed games fixed.",
            8.5,
            GRAPHITE,
            va="center",
        )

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
    ap.add_argument("--draw", type=int, default=None, help="draw seed (default: a typical one)")
    a = ap.parse_args(argv)
    out = make(a.dest.resolve(), a.draw)
    print(
        f"written {out} ({out.stat().st_size / 1e3:.0f} kB); preview results/graphical_abstract.png"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
