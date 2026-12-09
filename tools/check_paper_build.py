"""Compile the paper in a temporary copy and report what matters (DECISIONS #38).

The paper folder (default `../paper-staging/`) is copied to a temporary folder outside it;
Tectonic compiles there, so no build artefact (.aux, .log, .pdf, ...) is ever written into
the paper folder. Reported: pages, overfull/underfull boxes, undefined references and
citations, float placement (page of every figure and table), LaTeX warnings.

    python tools/check_paper_build.py [--paper ../paper-staging] [--tectonic PATH]
        [--keep DIR]   (copy the PDF to DIR, e.g. results/paper-build)
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PAPER = ROOT.parent / "paper-staging"
DEFAULT_TECTONIC = Path(os.environ.get("LOCALAPPDATA", "")) / "tectonic" / "tectonic.exe"
MAX_PAGES = 10


def compile_copy(paper: Path, tectonic: Path, work: Path) -> subprocess.CompletedProcess:
    shutil.copytree(paper, work, dirs_exist_ok=True)
    cmd = [str(tectonic), "-X", "compile", "--keep-logs", "--keep-intermediates", "main.tex"]
    return subprocess.run(cmd, cwd=work, capture_output=True, text=True, errors="replace")


def float_pages(work: Path) -> list[str]:
    """Page of every labelled figure and table, from main.aux (\\newlabel ... {page})."""
    aux = work / "main.aux"
    if not aux.exists():
        return []
    out = []
    pat = re.compile(r"\\newlabel\{((?:fig|tab):[^}]*)\}\{\{([^}]*)\}\{(\d+)\}")
    for m in pat.finditer(aux.read_text(encoding="utf-8", errors="replace")):
        out.append(f"{m.group(1)} ({m.group(2)}) on page {m.group(3)}")
    return out


def report(work: Path, result: subprocess.CompletedProcess) -> int:
    log_path = work / "main.log"
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    pdf = work / "main.pdf"
    if not pdf.exists():
        print(result.stdout[-3000:], result.stderr[-3000:])
        print("build FAILED: no PDF")
        return 1
    from pypdf import PdfReader

    pages = len(PdfReader(pdf).pages)
    overfull = []
    for m in re.finditer(r"Overfull \\[hv]box \(([\d.]+)pt too \w+\)[^\n]*lines? (\d+)", log):
        opened = re.findall(r"\((tables/[\w-]+)", log[: m.start()])
        closed_after = opened and log.rfind(")", log.rfind(opened[-1]), m.start()) > 0
        where = opened[-1] + ".tex" if opened and not closed_after else "main.tex"
        overfull.append((m.group(1), f"{where} line {m.group(2)}"))
    underfull = re.findall(r"Underfull \\[hv]box \(badness (\d+)\)[^\n]*lines? (\d+)", log)
    undef_ref = sorted(set(re.findall(r"Reference `([^']+)' on page", log)))
    undef_cit = sorted(set(re.findall(r"Citation `([^']+)' on page", log)))
    warnings = sorted(
        set(re.findall(r"LaTeX Warning: ([^\n]+)", log))
        - {w for w in re.findall(r"LaTeX Warning: ([^\n]+)", log) if "Reference" in w}
    )
    print(f"pages: {pages} (limit {MAX_PAGES}) {'OK' if pages <= MAX_PAGES else 'OVER'}")
    print(f"overfull boxes: {len(overfull)}")
    for size, line in overfull:
        print(f"  {size} pt in {line}")
    print(f"underfull boxes: {len(underfull)}")
    print(f"undefined references: {undef_ref or 'none'}")
    print(f"undefined citations: {undef_cit or 'none'}")
    print("floats:")
    for f in float_pages(work):
        print(f"  {f}")
    if warnings:
        print("other LaTeX warnings:")
        for w in warnings:
            print(f"  {w}")
    bad = pages > MAX_PAGES or overfull or undef_ref or undef_cit
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--paper", type=Path, default=DEFAULT_PAPER, help="paper folder (read only)")
    ap.add_argument("--tectonic", type=Path, default=DEFAULT_TECTONIC, help="tectonic binary")
    ap.add_argument("--keep", type=Path, default=None, help="copy the PDF to this folder")
    a = ap.parse_args(argv)
    if not (a.paper / "main.tex").exists():
        raise SystemExit(f"{a.paper / 'main.tex'} not found")
    with tempfile.TemporaryDirectory(prefix="paper-build-") as tmp:
        work = Path(tmp) / "paper"
        result = compile_copy(a.paper.resolve(), a.tectonic, work)
        code = report(work, result)
        if a.keep is not None and (work / "main.pdf").exists():
            a.keep.mkdir(parents=True, exist_ok=True)
            shutil.copy2(work / "main.pdf", a.keep / "main.pdf")
            print(f"PDF copied to {a.keep / 'main.pdf'}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
