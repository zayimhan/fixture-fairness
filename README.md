# fixture-fairness

Fair fixture design and match-day scheduling for a double round-robin football league,
case study: Turkish Süper Lig. Term project of CSE 413 Optimization Theory and
Applications (Akdeniz University).

The tool keeps the random draw. It guarantees user-defined hard rules for every draw
outcome, then assigns match days so that penalty points (short rest around European
games and between league games, breaks) are distributed as fairly as possible across
teams. When a European date changes, it re-optimises the remaining match days while
changing as few published days as possible.

Nothing in the code is specific to a league or season: a season is one input file.

Project documentation:

| File | Content |
| --- | --- |
| `docs/PLAN.md` | ordered steps, "done when" criteria, status |
| `docs/MODEL.md` | mathematical model |
| `docs/ARCHITECTURE.md` | modules and public API |
| `docs/INPUT_SCHEMA.md` | season input file |
| `docs/EXPERIMENTS.md` | experiments for the paper |
| `docs/DECISIONS.md` | decisions and rationale |

## Install and test

Python 3.11 or newer.

```bash
pip install -r requirements.txt
python -m pytest -q
python -m ruff check .
```

Run instructions are added in step 5 of `docs/PLAN.md`.

## AI usage

Parts of this project were planned and written with the help of AI assistants (Claude).
All design decisions were discussed and approved by the author; the use is declared in
the paper as required by the course syllabus.
