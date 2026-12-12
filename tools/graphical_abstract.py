"""Graphical abstract of the paper, in the visual language of the app (docs/DESIGN.md).

Left: one synth-18-hard draw planned the manual way (plain lottery, greedy days D0/C0):
penalty points per team, sorted. Middle: the pipeline (draw design, draw, match days,
reschedule). Right: a D2/C1 draw with the same seed (same position in the seed sequence),
plus the key numbers of the paper (from `results/`, through the same code as numbers.tex).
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


def bars(ax, p: list[int], title: str, sub: str, top: int) -> None:
    ax.set_facecolor(PAPER)
    ax.bar(range(len(p)), p, width=0.72, color=[colour(x) for x in p], linewidth=0)
    for i, x in enumerate(p):
        if x == 0:
            ax.plot([i - 0.3, i + 0.3], [0, 0], color=QUIET, linewidth=1.2)
    ax.axhline(max(p), color=INK, linewidth=0.8, linestyle=(0, (3, 2)))
    ax.text(
        len(p) - 0.5,
        max(p) + 0.25,
        f"worst team {max(p)}",
        ha="right",
        va="bottom",
        color=INK,
        fontsize=9,
        fontweight="semibold",
    )
    ax.set_ylim(0, top)
    ax.set_xlim(-0.8, len(p) - 0.2)
    ax.set_xticks([])
    ax.set_yticks(range(0, top + 1, 2))
    ax.tick_params(colors=GRAPHITE, labelsize=8, length=0)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(RULE)
    ax.grid(axis="y", color=RULE, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="semibold", pad=16)
    ax.text(0, 1.02, sub, transform=ax.transAxes, color=GRAPHITE, fontsize=8.5, va="bottom")
    ax.set_xlabel(f"18 teams, sorted · total {sum(p)} points", color=GRAPHITE, fontsize=8.5)
    ax.set_ylabel("penalty points $P_i$", color=GRAPHITE, fontsize=8.5)


def pipeline(ax) -> None:
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    steps = (
        ("1  Draw design", "ILP reserves slots: hard rules\nhold for every draw", INK),
        ("2  Random draw", "teams draw slots\ninside their class", GRAPHITE),
        ("3  Match days", "ILP: min worst penalty,\nthen total; LP-certified", INK),
        ("4  Reschedule", "new European dates:\nfewest changed games", MOVED),
    )
    ys = (0.83, 0.59, 0.35, 0.11)
    for (head, body, c), y in zip(steps, ys, strict=True):
        ax.add_patch(
            FancyBboxPatch(
                (0.04, y - 0.085),
                0.92,
                0.17,
                boxstyle="round,pad=0,rounding_size=0.03",
                facecolor="white",
                edgecolor=c,
                linewidth=1.3,
            )
        )
        ax.text(0.09, y + 0.035, head, color=c, fontsize=10, fontweight="semibold", va="center")
        ax.text(0.09, y - 0.035, body, color=GRAPHITE, fontsize=7.8, va="center", linespacing=1.1)
    for y0, y1 in zip(ys[:-1], ys[1:], strict=True):
        ax.add_patch(
            FancyArrowPatch(
                (0.5, y0 - 0.088),
                (0.5, y1 + 0.088),
                arrowstyle="-|>",
                mutation_scale=9,
                color=GRAPHITE,
                linewidth=1,
            )
        )


def key_numbers(fig, n: dict[str, str], x: float) -> None:
    lines = (
        (
            f"{n['EoneHardDzeroCzeroMax']} $\\rightarrow$ {n['EoneHardCOneMax']}",
            f"mean worst-team penalty\nover {n['NDraws'].replace('{,}', ',')} draws",
        ),
        (f"{n['EsixCertN']} / {n['EsixCertN']}", "draws whose optimum the\nLP bound alone proves"),
        (
            f"{n['EsevenCurRealMax']} $\\rightarrow$ {n['EsevenCurRealCOneMax']}",
            "real Süper Lig 2025-26:\nsame pairings, new days",
        ),
    )
    for i, (big, small) in enumerate(lines):
        y = 0.80 - i * 0.27
        fig.text(x, y, big, color=INK, fontsize=17, fontweight="semibold", va="center")
        fig.text(x, y - 0.1, small, color=GRAPHITE, fontsize=8.5, va="center")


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
    left, right = penalties(raw, "D0/C0", k), penalties(raw, "D2/C1", k)
    top = max(max(left), max(right)) + 2

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        plt.rcParams["font.family"] = load_font(Path(tmp))
        plt.rcParams["mathtext.fontset"] = "dejavusans"
        fig = plt.figure(figsize=(10, 4), facecolor=PAPER)
        ax_l = fig.add_axes((0.06, 0.18, 0.22, 0.62))
        ax_m = fig.add_axes((0.30, 0.09, 0.19, 0.82))
        ax_r = fig.add_axes((0.52, 0.18, 0.2, 0.62))
        bars(ax_l, left, "Manual-like planning", "plain lottery, greedy match days", top)
        pipeline(ax_m)
        bars(ax_r, right, "Our method", "rules guaranteed, fair match days", top)
        ax_r.set_ylabel("")
        key_numbers(fig, n, 0.76)
        fig.text(
            0.05,
            0.955,
            "Fair match days for a drawn round-robin fixture",
            color=INK,
            fontsize=14,
            fontweight="semibold",
            va="center",
        )
        fig.text(
            0.05,
            0.035,
            f"{SEASON}, draw {k}: the same seed for both plans. "
            "Short rest around European games is penalized; colors = points of a team.",
            color=GRAPHITE,
            fontsize=7.5,
        )
        dest.mkdir(parents=True, exist_ok=True)
        out = dest / "graphical_abstract.pdf"
        fig.savefig(out, facecolor=PAPER, metadata={"CreationDate": None})
        fig.savefig(RESULTS / "graphical_abstract.png", facecolor=PAPER, dpi=150)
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
