"""Export the paper's assets into the local Overleaf replica (DECISIONS #38).

The paper lives in `../paper-overleaf/` (synced with Overleaf by a VS Code extension), never
in this repository. This script is the only bridge:

* copies `paper/tables/*.tex` -> `<dest>/tables/` and `paper/figures/*.pdf` ->
  `<dest>/figures/` (only files whose bytes changed are written);
* `--screenshots`: re-takes the season-map screenshots of the system figure with Playwright
  (`app/web/e2e/paper.spec.ts`, 2x scale, cropped to the map) into the gitignored
  `results/paper-screens/`, then copies them to `<dest>/figures/` (PNG, at most 1 MB);
* writes `<dest>/numbers.tex`: one `\\newcommand` per number quoted in the text, computed
  from `results/*/raw.csv` and `results/*/summary.json`;
* checks every table (full `table` environment, caption above the label, `tab:` label,
  estimated width within `\\columnwidth` or `\\textwidth` for `table*`) and every figure
  (width, smallest font, only the app's palette colours);
* prints what changed. Nothing else is written into `<dest>` (no build artefacts).

    python tools/export_paper_assets.py [--dest ../paper-overleaf] [--screenshots]
        [--api-port 8000] [--check-only]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.common import PALETTE, paired, read_raw, stats  # noqa: E402

SRC = ROOT / "paper"
RESULTS = ROOT / "results"
SCREENS = RESULTS / "paper-screens"
DEFAULT_DEST = ROOT.parent / "paper-overleaf"
MAX_BYTES = 1_000_000  # every file copied into the paper folder
COLUMN_PT, TEXT_PT = 252.0, 516.0  # IEEEtran conference \columnwidth, \textwidth
COLUMN_IN = COLUMN_PT / 72.27
MIN_FONT_PT = 7.0  # figure text at its printed size
MIN_SCRIPT_PT = 5.5  # math sub-/superscripts (70 % of an 8 pt label)
BS = "\\"


# ---- copying ----------------------------------------------------------------------------------


def copy_if_changed(src: Path, dst: Path, log: list[str]) -> None:
    """Copy `src` to `dst` unless the bytes are equal; log new/changed files."""
    data = src.read_bytes()
    if len(data) > MAX_BYTES:
        raise SystemExit(f"{src.name}: {len(data) / 1e6:.2f} MB, over the 1 MB limit")
    rel = dst.relative_to(dst.parents[1])
    if dst.exists() and dst.read_bytes() == data:
        return
    log.append(f"{'changed' if dst.exists() else 'new':7s} {rel} ({len(data) / 1e3:.0f} kB)")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)


def copy_assets(dest: Path, log: list[str]) -> None:
    for sub, pattern in (("tables", "*.tex"), ("figures", "*.pdf")):
        for src in sorted((SRC / sub).glob(pattern)):
            copy_if_changed(src, dest / sub / src.name, log)


# ---- screenshots ------------------------------------------------------------------------------


def take_screenshots(api_port: str) -> list[Path]:
    """Run app/web/e2e/paper.spec.ts (starts or reuses the API and Vite servers)."""
    SCREENS.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PAPER_SCREENS": str(SCREENS), "API_PORT": api_port}
    npx = shutil.which("npx") or "npx"
    cmd = [npx, "playwright", "test", "e2e/paper.spec.ts", "--reporter=list"]
    r = subprocess.run(cmd, cwd=ROOT / "app" / "web", env=env, check=False)
    if r.returncode:
        raise SystemExit("paper screenshots failed (see the Playwright output above)")
    return sorted(SCREENS.glob("*.png"))


def shrink_png(path: Path) -> None:
    """Re-encode a PNG over 1 MB with an adaptive 256-colour palette (the map uses few
    colours), keeping its size in pixels."""
    if path.stat().st_size <= MAX_BYTES:
        return
    from PIL import Image

    with Image.open(path) as im:
        im.convert("RGB").quantize(256, dither=Image.Dither.NONE).save(path, optimize=True)


MAP_ROWS = 8  # teams shown in the two-part map of the paper (the four European teams first)


def _grid_lines(profile, threshold: float) -> list[int]:
    """Pixel positions where a grid line runs (share of dark pixels over `threshold`),
    one position per line."""
    hits = [i for i, v in enumerate(profile) if v > threshold]
    return [x for k, x in enumerate(hits) if k == 0 or x - hits[k - 1] > 1]


def split_map(src: Path, dst: Path, rows: int = MAP_ROWS) -> Path:
    """The season map at text width is too small to read. Keep the header and the first
    `rows` teams, cut the weeks at the column line nearest the middle and stack the two
    parts; the second part repeats the team names. Text in the result is about 1.7 times
    larger in the paper."""
    import numpy as np
    from PIL import Image

    with Image.open(src) as im:
        img = im.convert("RGB")
    grey = np.asarray(img.convert("L")).astype(int)
    h_lines = _grid_lines((grey[:, grey.shape[1] // 6 :] < 238).mean(axis=1), 0.8)
    header, bottom = h_lines[0], h_lines[rows]
    v_lines = _grid_lines((grey[header + 2 : bottom] < 225).mean(axis=0), 0.9)
    first, last = v_lines[0], v_lines[-1]  # week 1 starts, the last week ends
    cut = min(v_lines, key=lambda x: abs(x - (first + last) / 2))
    names = int(first * 0.78)  # team names without the pre-season column
    top = img.crop((0, 0, cut, bottom))
    rest = img.crop((cut, 0, img.width, bottom))
    gap = 24
    width = max(top.width, names + rest.width)
    out = Image.new("RGB", (width, 2 * bottom + gap), img.getpixel((5, 5)))
    out.paste(top, (0, 0))
    out.paste(img.crop((0, 0, names, bottom)), (0, bottom + gap))
    out.paste(rest, (names, bottom + gap))
    out.save(dst, optimize=True)
    return dst


def copy_screenshots(pngs: list[Path], dest: Path, log: list[str]) -> None:
    for p in pngs:
        shrink_png(p)
        copy_if_changed(p, dest / "figures" / p.name, log)
        if p.stem.startswith("map-reveal"):
            two = split_map(p, p.with_name(f"{p.stem}-two-part.png"))
            shrink_png(two)
            copy_if_changed(two, dest / "figures" / two.name, log)


# ---- numbers.tex -------------------------------------------------------------------------------


def f2(x: float) -> str:
    return f"{x:.2f}".replace("-0.00", "0.00")


def f1(x: float) -> str:
    return f"{x:.1f}".replace("-0.0", "0.0")


def f0(x: float) -> str:
    return f"{x:.0f}".replace("-0", "0")


def thousands(n: int) -> str:
    return f"{n:,}".replace(",", "{,}")


def ok_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df.status.astype(str).str.startswith("infeasible")]


def as_bool(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower() == "true"


SEASON_TAGS = {"synth-18": "Base", "synth-18-hard": "Hard"}


def put_paired(n: dict[str, str], prefix: str, r: dict[str, float]) -> None:
    """Mean paired difference, its CI and the share of draws where the method is lower."""
    if not r.get("n"):
        return
    n[f"{prefix}Delta"] = f2(r["mean"])
    n[f"{prefix}Lo"] = f2(r["lo"])
    n[f"{prefix}Hi"] = f2(r["hi"])
    n[f"{prefix}Lower"] = f1(100 * r["lower"])
    n[f"{prefix}Equal"] = f1(100 * r["tie"])
    n[f"{prefix}P"] = "<10^{-4}" if r["p"] < 1e-4 else f"={r['p']:.2g}"  # use as $p\Macro$


def numbers_meta(n: dict[str, str]) -> None:
    s = json.loads((RESULTS / "e1" / "summary.json").read_text(encoding="utf-8"))
    n["HwCpus"] = str(s["cpus"])
    n["HwPython"] = s["python"]
    n["HwPulp"] = s["pulp"]
    # measured solve time of R1 (summary.json has only the last, possibly resumed, run)
    solve = 0.0
    for e in ("e4", "e7"):
        raw = read_raw(RESULTS / e / "raw.csv")
        r1 = raw[raw.method == "R1"]
        solve += float(r1.z_seconds.astype(float).sum() + r1.t_seconds.astype(float).sum())
    n["RoneHours"] = f1(solve / 3600)
    # every C1 / C1-sum solve of the experiments: how many, and are they all proven?
    solves = proven = 0
    for e in ("e1", "e2", "e3", "e6", "e7"):
        raw = read_raw(RESULTS / e / "raw.csv")
        if raw.empty:
            continue
        c = ok_rows(raw[raw.method.isin(["D0/C1", "D1/C1", "D2/C1", "D2/C1-sum"])])
        solves += len(c)
        proven += int(as_bool(c.z_proven).sum())
    n["NCOneSolves"] = thousands(solves)
    n["NCOneProven"] = thousands(proven)


E1_METHODS = {
    "D0/C0": "DzeroCzero",
    "D2/C0": "DtwoCzero",
    "D2/C0-prio": "Prio",
    "D2/C0-fair": "Fair",
    "D2/C1": "COne",
}


def numbers_e1(n: dict[str, str]) -> None:
    raw = ok_rows(read_raw(RESULTS / "e1" / "raw.csv"))
    main = raw[raw.group == "main"]
    n["NDraws"] = thousands(int(main[main.method == "D2/C1"].groupby("season").size().min()))
    for season, s in SEASON_TAGS.items():
        df = main[main.season == season]
        for m, tag in E1_METHODS.items():
            d = df[df.method == m]
            st = stats(d["max"])
            n[f"Eone{s}{tag}Max"] = f2(st["mean"])
            n[f"Eone{s}{tag}Worst"] = f0(st["worst"])
            n[f"Eone{s}{tag}Total"] = f2(d.total.mean())
            n[f"Eone{s}{tag}Viol"] = f1(100 * (d.v_draw > 0).mean())
            if m != "D2/C1":
                put_paired(n, f"Eone{s}Vs{tag}", paired(df, "D2/C1", m))
        n[f"Eone{s}Breaks"] = f0(df.breaks.median())
        t = df[df.method == "D2/C1"].t_days.astype(float)
        n[f"Eone{s}COneSecondsMed"] = f2(t.median())
        n[f"Eone{s}COneSecondsMax"] = f2(t.max())
    europe = raw[raw.group == "europe"]
    if not europe.empty:
        n["EoneSweepN"] = thousands(int(europe[europe.method == "D2/C1"].shape[0]))
        for m, tag in E1_METHODS.items():
            if m != "D2/C1":
                put_paired(n, f"EoneSweepVs{tag}", paired(europe, "D2/C1", m))


def numbers_e2(n: dict[str, str]) -> None:
    raw = read_raw(RESULTS / "e2" / "raw.csv")
    design = raw[(raw.part == "design") & (raw.status == "optimal")]
    for season, s in SEASON_TAGS.items():
        df = design[design.season == season]
        for m, tag in (("D0/C1", "Dzero"), ("D1/C1", "Done"), ("D2/C1", "Dtwo")):
            d = df[df.method == m]
            n[f"Etwo{s}{tag}Max"] = f2(d["max"].mean())
            n[f"Etwo{s}{tag}Viol"] = f1(100 * (d.v_draw > 0).mean())
            if m != "D2/C1":
                r = paired(df, "D2/C1", m)
                put_paired(n, f"Etwo{s}Vs{tag}", r)
    order = raw[(raw.part == "order") & (raw.status == "optimal")]
    if not order.empty:
        means = order.groupby("setting")["max"].mean()
        n["EtwoOrderN"] = str(order.setting.nunique())
        n["EtwoOrderMin"] = f2(means.min())
        n["EtwoOrderMax"] = f2(means.max())


def numbers_e3(n: dict[str, str]) -> None:
    raw = ok_rows(read_raw(RESULTS / "e3" / "raw.csv"))
    for season, s in SEASON_TAGS.items():
        df = raw[raw.setting == season]
        d = df[df.method == "D2/C1-sum"]
        n[f"Ethree{s}SumMax"] = f2(d["max"].mean())
        n[f"Ethree{s}SumWorst"] = f0(d["max"].max())
        n[f"Ethree{s}SumTotal"] = f2(d.total.mean())
        put_paired(n, f"Ethree{s}VsSum", paired(df, "D2/C1", "D2/C1-sum"))
        put_paired(n, f"Ethree{s}VsSumTotal", paired(df, "D2/C1", "D2/C1-sum", "total"))


def z_floor(r: pd.Series) -> int:
    b = r.z_bound if pd.notna(r.z_bound) else r.z_inc
    return int(math.ceil(float(b) - 1e-6))


def numbers_e4(n: dict[str, str]) -> None:
    raw = read_raw(RESULTS / "e4" / "raw.csv")
    draws = raw[(raw.method == "D2/C1") & (raw.status == "optimal")]
    r1 = raw[raw.method == "R1"].set_index("setting")
    for setting, s in (("small", "Small"), ("hard", "Hard")):
        if setting not in r1.index:
            continue
        r = r1.loc[setting]
        d = draws[draws.setting == setting]
        lb = z_floor(r)
        n[f"Efour{s}Limit"] = f0(r.time_limit)
        n[f"Efour{s}Inc"] = f0(r.z_inc)
        n[f"Efour{s}LB"] = str(lb)
        n[f"Efour{s}Gap"] = f0(100 * float(r.z_gap)) if pd.notna(r.z_gap) else "0"
        n[f"Efour{s}TotalInc"] = f0(r.t_inc)
        n[f"Efour{s}TotalBound"] = f0(r.t_bound)
        n[f"Efour{s}AtLB"] = f1(100 * (d["max"] <= lb).mean())
        n[f"Efour{s}AtLBOne"] = f1(100 * (d["max"] == lb + 1).mean())
        n[f"Efour{s}AboveLBTwo"] = f1(100 * (d["max"] >= lb + 2).mean())
        n[f"Efour{s}Binaries"] = thousands(int(r.binaries))
        n[f"Efour{s}Constraints"] = thousands(int(r.constraints))


E5_SETTINGS = {"A-w3": "Athree", "A-w8": "Aeight", "A-w12": "Atwelve", "B": "B"}


def numbers_e5(n: dict[str, str]) -> None:
    raw = read_raw(RESULTS / "e5" / "raw.csv")
    seconds = []
    for setting, s in E5_SETTINGS.items():
        d = raw[raw.setting == setting]
        nothing = d[d.method == "nothing"].set_index("draw")
        unl = d[d.method == "unlimited"].set_index("draw")
        if unl.empty:
            continue
        seconds.append(unl.seconds.astype(float))
        n[f"Efive{s}N"] = str(len(unl))
        n[f"Efive{s}NothingMax"] = f2(nothing["max"].mean())
        n[f"Efive{s}NothingTotal"] = f1(nothing["total"].mean())
        n[f"Efive{s}ReschedMax"] = f2(unl["max"].mean())
        n[f"Efive{s}ReschedTotal"] = f1(unl["total"].mean())
        n[f"Efive{s}Changes"] = f1(unl.changes.mean())
        n[f"Efive{s}ChangesMax"] = f0(unl.changes.max())
        n[f"Efive{s}Improved"] = f0(100 * (unl["max"] < nothing.loc[unl.index, "max"]).mean())
    if seconds:
        n["EfiveSecondsMax"] = f1(pd.concat(seconds).max())
    from experiments.e5_reschedule import curve

    c = curve(raw, "B")
    for k, word in ((2, "Two"), (4, "Four"), (6, "Six")):
        ck = c[c.k == k]
        if not ck.empty:
            n[f"EfiveBBudget{word}Max"] = f2(ck["max"].mean())


E6_SENS = {
    "base": "Base",
    "r_away=3": "RawayThree",
    "r_away=5": "RawayFive",
    "r_L=4": "RlFour",
    "r_L=6": "RlSix",
    "mon=2": "MonTwo",
    "mon=3": "MonThree",
    "city=+1": "CityPlus",
    "phi=linear": "PhiLinear",
}
E6_DAYS = {"Fri": "Fri", "Sat": "Sat", "Sun": "Sun", "Mon": "Mon"}


def numbers_e6(n: dict[str, str]) -> None:
    raw = read_raw(RESULTS / "e6" / "raw.csv")
    sens = raw[raw.kind == "sens"]
    for setting, s in E6_SENS.items():
        df = ok_rows(sens[sens.setting == setting])
        if df.empty:
            continue
        c1 = df[df.method == "D2/C1"]
        n[f"Esix{s}Max"] = f2(c1["max"].mean())
        n[f"Esix{s}Worst"] = f0(c1["max"].max())
        n[f"Esix{s}FairMax"] = f2(df[df.method == "D2/C0-fair"]["max"].mean())
        put_paired(n, f"Esix{s}VsFair", paired(df, "D2/C1", "D2/C0-fair"))
    n["EsixCityMinusInfeasible"] = "1" if ok_rows(sens[sens.setting == "city=-1"]).empty else "0"
    cert = raw[raw.setting.astype(str).str.startswith("cert-")]
    n["EsixCertN"] = str(len(cert))
    n["EsixCertAll"] = f1(100 * (as_bool(cert.cert_weak) & as_bool(cert.cert_strong)).mean())
    for season, s in SEASON_TAGS.items():
        d = raw[raw.setting == f"cert-{season}"]
        if d.empty:
            continue
        n[f"EsixCert{s}N"] = str(len(d))
        n[f"EsixCert{s}Weak"] = f1(100 * as_bool(d.cert_weak).mean())
        n[f"EsixCert{s}Strong"] = f1(100 * as_bool(d.cert_strong).mean())
        n[f"EsixCert{s}LP"] = f2(d.lp_weak.astype(float).mean())
        n[f"EsixCert{s}Z"] = f2(d.z_star.astype(float).mean())
    lin = raw[raw.setting == "lin"]
    for m, s in (("weak", "Weak"), ("strong", "Strong")):
        d = lin[lin.method == m]
        if d.empty:
            continue
        n[f"EsixLin{s}StepSeconds"] = f2(d.s1_seconds.astype(float).mean())
        n[f"EsixLin{s}Seconds"] = f2(d.seconds.astype(float).mean())
        n[f"EsixLin{s}Nodes"] = f0(d.s1_nodes.astype(float).max())
    rl = raw[raw.setting == "lp_rl"]
    for r, s in (("4", "Four"), ("5", "Five"), ("6", "Six"), ("7", "Seven")):
        d = rl[rl.method == f"r_L={r}"]
        if d.empty:
            continue
        n["EsixLpRlN"] = str(len(d))
        n[f"EsixLpRl{s}Weak"] = f2(d.lp_weak.astype(float).mean())
        n[f"EsixLpRl{s}Strong"] = f2(d.lp_strong.astype(float).mean())
        tighter = d.lp_strong.astype(float) > d.lp_weak.astype(float) + 1e-6
        n[f"EsixLpRl{s}Tighter"] = f0(100 * tighter.mean())
    for design in ("D1", "D2"):
        d = raw[raw.setting == f"stage_a-{design}"]
        if d.empty:
            continue
        tag = "Done" if design == "D1" else "Dtwo"
        n[f"EsixStageA{tag}N"] = str(len(d))
        n[f"EsixStageA{tag}Layouts"] = f0(d.layouts.astype(float).max())
        n[f"EsixStageA{tag}Match"] = f0(100 * as_bool(d.ilp_eq_enum).mean())
        n[f"EsixStageA{tag}GapMax"] = f"{d.lp_gap.astype(float).max():.3f}"
    duals = raw[raw.setting == "duals"]
    for day, s in E6_DAYS.items():
        d = duals[duals.method == day]
        if d.empty:
            continue
        dz = d.z_plus.astype(float) - d.z_star.astype(float)
        n[f"EsixDual{s}"] = f2(d.dual.astype(float).mean())
        n[f"EsixDual{s}Cap"] = f0(float(d.capacity.iloc[0]))
        n[f"EsixDual{s}DeltaZ"] = f2(dz.mean())
        n[f"EsixDual{s}Lower"] = f0(100 * (dz < 0).mean())
        n[f"EsixDual{s}DeltaTotal"] = f2(
            (d.total_plus.astype(float) - d.total.astype(float)).mean()
        )
        n["EsixDualN"] = str(len(d))


E7_SEASONS = {"2024-25": "Prev", "2025-26": "Cur"}
E7_METHODS = {
    "real": "Real",
    "real/C0-fair": "RealFair",
    "real/C1": "RealCOne",
    "real/C1-sameslots": "SameSlots",
    "real/C1-inweek": "InWeek",
}


def numbers_e7(n: dict[str, str]) -> None:
    raw = read_raw(RESULTS / "e7" / "raw.csv")
    for season, s in E7_SEASONS.items():
        df = raw[raw.setting == season]
        if df.empty:
            continue
        n[f"Eseven{s}Teams"] = f0(float(df.teams.dropna().iloc[0]))
        n[f"Eseven{s}Weeks"] = f0(float(df.weeks.dropna().iloc[0]))
        for m, tag in E7_METHODS.items():
            d = df[df.method == m]
            if d.empty:
                continue
            r = d.iloc[0]
            n[f"Eseven{s}{tag}Max"] = f0(r["max"])
            n[f"Eseven{s}{tag}Total"] = f0(r.total)
            n[f"Eseven{s}{tag}Teams"] = f0(r.teams_pos)
        d = ok_rows(df[df.method == "D2/C1"])
        n[f"Eseven{s}DrawMax"] = f2(d["max"].mean())
        n[f"Eseven{s}DrawMaxLow"] = f0(d["max"].min())
        n[f"Eseven{s}DrawMaxHigh"] = f0(d["max"].max())
        n[f"Eseven{s}DrawTotal"] = f1(d.total.mean())
        n[f"Eseven{s}DrawAtLow"] = f1(100 * (d["max"] == d["max"].min()).mean())
        n[f"Eseven{s}DrawSecondsMed"] = f2(d.t_days.astype(float).median())
        real = df[df.method == "real"]
        if not real.empty:
            n[f"Eseven{s}Postponed"] = f0(float(real.off_week.iloc[0]))
        r1 = df[df.method == "R1"]
        if not r1.empty:
            r = r1.iloc[0]
            n[f"Eseven{s}ROneMax"] = f0(r.z_inc)
            n[f"Eseven{s}ROneLB"] = str(z_floor(r))
            n[f"Eseven{s}ROneTotal"] = f0(r.t_inc)
            n[f"Eseven{s}ROneTotalLB"] = f0(math.ceil(float(r.t_bound) - 1e-6))
            n[f"Eseven{s}ROneProven"] = "1" if r.z_status == "optimal" else "0"
            n[f"Eseven{s}ROneBinaries"] = thousands(int(r.binaries))
    rv = raw[raw.method.astype(str).str.startswith("reveal/")]
    if not rv.empty:
        unl = rv[rv.method == "reveal/unlimited"]
        n["EsevenRevealN"] = str(len(unl))
        n["EsevenRevealChanged"] = str(int((unl.changes.astype(float) > 0).sum()))
        n["EsevenRevealMovedEu"] = f0(rv.moved_eu.astype(float).max())
        n["EsevenRevealPlayed"] = f0(rv.w0.astype(float).max())
        # the published schedule the reveal hurts most (most changed games)
        u = unl.loc[unl.changes.astype(float).idxmax()]
        nothing = rv[rv.method == "reveal/nothing"]
        worse = nothing["max"].astype(float) > nothing.plan_max.astype(float)
        n["EsevenRevealWorse"] = str(int(worse.sum()))
        old = nothing[(nothing["pub"] == u["pub"]) & (nothing.draw == u.draw)].iloc[0]
        n["EsevenRevealPlanMax"] = f0(float(old.plan_max))
        n["EsevenRevealNothingMax"] = f0(float(old["max"]))
        n["EsevenRevealReschedMax"] = f0(float(u["max"]))
        n["EsevenRevealGames"] = f0(float(u.changes))


SIZE_DRAWS = 20  # D2 draws of synth-18-hard whose C1 model size is reported


def numbers_model_size(n: dict[str, str]) -> None:
    """Size of the C1 step 1 model (weak linearisation) on synth-18-hard: binaries y,
    continuous z, constraints; one value if equal for every draw, else min--max."""
    from fixture_opt import api

    season = api.synth_season("synth-18-hard")
    design = api.design_draw(season, "D2")
    sizes = []
    for k in range(SIZE_DRAWS):
        step = api.assign_days(season, api.run_draw(season, design, k)).steps[0]
        variables, integers, constraints = step.size
        sizes.append((integers - 1, variables - integers, constraints))  # Z is the integer
    for name, values in zip(
        ("Binaries", "Continuous", "Rows"), zip(*sizes, strict=True), strict=True
    ):
        lo, hi = min(values), max(values)
        n[f"CModel{name}"] = thousands(lo) if lo == hi else f"{thousands(lo)}--{thousands(hi)}"
    n["CModelDraws"] = str(SIZE_DRAWS)


NUMBER_SOURCES: tuple[Callable[[dict[str, str]], None], ...] = (
    numbers_meta,
    numbers_model_size,
    numbers_e1,
    numbers_e2,
    numbers_e3,
    numbers_e4,
    numbers_e5,
    numbers_e6,
    numbers_e7,
)


def compute_numbers() -> dict[str, str]:
    n: dict[str, str] = {}
    for source in NUMBER_SOURCES:
        try:
            source(n)
        except FileNotFoundError as e:  # an experiment not run yet
            print(f"numbers: skipped {source.__name__} ({e.filename})")
    bad = [k for k in n if not re.fullmatch(r"[A-Za-z]+", k)]
    if bad:
        raise SystemExit(f"macro names must be letters only: {bad}")
    nan = [k for k, v in n.items() if "nan" in v.lower()]
    if nan:
        raise SystemExit(f"NaN in numbers: {nan}")
    return n


def numbers_tex(n: dict[str, str]) -> str:
    lines = [
        "% generated by tools/export_paper_assets.py from results/*/raw.csv and",
        "% results/*/summary.json in the fixture-fairness repository -- do not edit",
    ]
    lines += [f"{BS}newcommand{{{BS}{k}}}{{{v}}}" for k, v in n.items()]
    return "\n".join(lines) + "\n"


def read_numbers(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pat = re.compile(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}$")
    return {
        m.group(1): m.group(2)
        for line in path.read_text("utf-8").splitlines()
        if (m := pat.match(line))
    }


def write_numbers(dest: Path, log: list[str]) -> None:
    n = compute_numbers()
    path = dest / "numbers.tex"
    old = read_numbers(path)
    for k, v in n.items():
        if k not in old:
            log.append(f"new     \\{k} = {v}") if old else None
        elif old[k] != v:
            log.append(f"changed \\{k}: {old[k]} -> {v}")
    for k in old.keys() - n.keys():
        log.append(f"removed \\{k}")
    if not old:
        log.append(f"new     numbers.tex ({len(n)} macros)")
    text = numbers_tex(n)
    if not path.exists() or path.read_text("utf-8") != text:
        path.write_text(text, encoding="utf-8", newline="\n")


# ---- checks -----------------------------------------------------------------------------------


def _times() -> Callable[[str, float], float] | None:
    """Width in pt of a string in Times Roman (PIL), or None without the font."""
    try:
        from PIL import ImageFont

        font = ImageFont.truetype("times.ttf", 1000)
    except OSError:
        return None
    return lambda s, pt: font.getlength(s) / 1000 * pt


def _plain(c: str) -> str:
    """Rough printed text of a table cell (for its width)."""
    c = re.sub(r"\\(textbf|emph|textit|mathrm|text|mathit)\{([^}]*)\}", r"\2", c)
    c = c.replace(BS + ",", " ").replace(BS + "%", "%").replace("{", "").replace("}", "")
    c = c.replace("$", "")
    c = re.sub(r"\\(Sigma|sum)", "S", c)
    c = re.sub(r"\\(le|ge|geq|leq|neq|to|times|pm|approx|infty|varphi|Delta)", "x", c)
    c = re.sub(r"\\[a-zA-Z]+", "", c)
    return c.replace("^", "").replace("_", "").replace("~", " ").strip()


def table_width(tex: str, width: Callable[[str, float], float]) -> float:
    """Estimated natural width (pt) of the tabular: widest cell per column + 2 tabcolsep."""
    pt = 8.0 if BS + "footnotesize" in tex else 7.0 if BS + "scriptsize" in tex else 10.0
    m = re.search(r"tabcolsep\}\{([\d.]+)pt", tex)
    sep = float(m.group(1)) if m else 6.0

    def longest(mm: re.Match) -> str:
        return max(mm.group(1).split(BS + BS), key=lambda s: width(_plain(s), pt))

    t = re.sub(r"\\begin\{tabular\}\[b\]\{@\{\}[lrc]@\{\}\}(.*?)\\end\{tabular\}", longest, tex)
    t = re.sub(r"\{\\itshape (.*?)\}(?= &| \\\\)", r"\1", t)
    body = t.split(BS + "toprule")[1].split(BS + "bottomrule")[0]
    body = re.sub(r"\\(midrule|cmidrule(\([lr]+\))?\{[^}]*\})", "", body)
    rows = [r for r in body.split(BS + BS) if "&" in r]
    ncol = max(r.count("&") + 1 for r in rows)
    cols = [0.0] * ncol
    for r in rows:
        cells = r.split("&")
        if any("multicolumn" in c for c in cells):
            continue
        for i, c in enumerate(cells):
            cols[i] = max(cols[i], width(_plain(c), pt))
    return sum(cols) + 2 * sep * ncol


def check_table(
    path: Path, width: Callable[[str, float], float] | None
) -> tuple[list[str], list[str]]:
    tex = path.read_text("utf-8")
    wide = BS + "begin{table*}" in tex
    issues = []
    if not (BS + "begin{table" in tex and BS + "end{table" in tex):
        issues.append("no table environment")
    cap, lab, tab = (tex.find(BS + s) for s in ("caption{", "label{", "begin{tabular}"))
    if cap < 0 or lab < 0 or not cap < lab < tab:
        issues.append("caption and label must come before the tabular, caption first")
    if not re.search(r"\\label\{tab:[^}]+\}", tex):
        issues.append("label without tab: prefix")
    note = ""
    if width is not None and BS + "toprule" in tex:
        w = table_width(tex, width)
        limit = TEXT_PT if wide else COLUMN_PT
        note = f"~{w:.0f}/{limit:.0f} pt"
        if w > limit:
            issues.append(f"too wide: about {w:.0f} pt > {limit:.0f} pt")
    status = "; ".join(issues) or "ok"
    return [f"{path.name:24s} {'table*' if wide else 'table':6s} {note:14s} {status}"], issues


def _in_palette(c: tuple[int, ...]) -> bool:
    """A palette colour, or one blended with white (a transparent fill)."""
    for hexc in PALETTE:
        p = [int(hexc[i : i + 2], 16) for i in (1, 3, 5)]
        k = max(range(3), key=lambda i: 255 - p[i])
        t = (255 - c[k]) / (255 - p[k])  # 1: the colour itself, 0: white
        if 0 < t <= 1.01 and all(abs(c[i] - (255 - t * (255 - p[i]))) <= 3 for i in range(3)):
            return True
    return False


def check_figure(path: Path) -> tuple[list[str], list[str]]:
    """Width (column or text), smallest font at printed size, colours: greys and the
    app's palette (experiments/common.py) only, also with transparency."""
    try:
        import pymupdf
    except ImportError:
        return [f"{path.name:24s} (pymupdf not installed: figure not checked)"], []
    issues = []
    with pymupdf.open(path) as doc:
        page = doc[0]
        w_in = page.rect.width / 72
        scale = 1.0  # the figures are made at their printed size (included unscaled)
        sizes = []
        colours: set[tuple[float, ...]] = set()
        for b in page.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for span in line["spans"]:
                    if span["text"].strip():
                        sizes.append(span["size"] * scale)
                        c = span["color"]
                        colours.add(((c >> 16) & 255, (c >> 8) & 255, c & 255))
        for d in page.get_drawings():
            for key in ("color", "fill"):
                c = d.get(key)
                if c:
                    colours.add(tuple(round(255 * x) for x in c[:3]))
    smallest = min(sizes) if sizes else float("nan")
    small = [s for s in sizes if s < MIN_FONT_PT - 0.05]
    coloured = [c for c in colours if max(c) - min(c) > 8 and not _in_palette(c)]
    if w_in > 7.2:
        issues.append(f"wider than \\textwidth ({w_in:.2f} in)")
    elif w_in > COLUMN_IN + 0.05 and w_in < 6.5:
        issues.append(f"width {w_in:.2f} in: neither column nor text width")
    if smallest < MIN_SCRIPT_PT:
        issues.append(f"font {smallest:.1f} pt < {MIN_SCRIPT_PT} pt")
    if coloured:
        issues.append(f"{len(coloured)} colours outside the palette")
    note = f"{w_in:.2f} in, min font {smallest:.1f} pt ({len(small)} spans < 7 pt: subscripts)"
    return [f"{path.name:24s} {note}  {'; '.join(issues) or 'ok'}"], issues


def run_checks() -> int:
    width = _times()
    if width is None:
        print("check: Times font not found, table widths not estimated")
    lines: list[str] = []
    problems = 0
    for p in sorted((SRC / "tables").glob("*.tex")):
        out, issues = check_table(p, width)
        lines += out
        problems += bool(issues)
    for p in sorted((SRC / "figures").glob("*.pdf")):
        out, issues = check_figure(p)
        lines += out
        problems += bool(issues)
    print("checks:")
    print("\n".join("  " + s for s in lines))
    return problems


# ---- main -------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="local Overleaf replica")
    ap.add_argument("--screenshots", action="store_true", help="re-take the map screenshots")
    ap.add_argument("--api-port", default="8000", help="API port for the Playwright run")
    ap.add_argument("--check-only", action="store_true", help="only check tables and figures")
    a = ap.parse_args(argv)
    problems = run_checks()
    if a.check_only:
        return 1 if problems else 0
    dest = a.dest.resolve()
    if not dest.is_dir():
        raise SystemExit(f"{dest} does not exist (the Overleaf replica is not synced?)")
    log: list[str] = []
    copy_assets(dest, log)
    if a.screenshots:
        copy_screenshots(take_screenshots(a.api_port), dest, log)
    elif SCREENS.exists():  # the last screenshots, e.g. after a change of split_map
        pngs = [p for p in sorted(SCREENS.glob("map-*.png")) if not p.stem.endswith("two-part")]
        copy_screenshots(pngs, dest, log)
    write_numbers(dest, log)
    print(f"export to {dest}:")
    print("\n".join("  " + s for s in log) if log else "  nothing changed")
    if problems:
        print(f"{problems} table(s)/figure(s) need attention (see checks)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
