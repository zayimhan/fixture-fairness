# CLAUDE.md — fixture-fairness

Term project for **CSE 413 Optimization Theory and Applications** (Akdeniz University,
Fall 2026, Dr. Taha Yiğit Alkan). Individual project.

**Language:** talk to the user in **Turkish**. Code, comments, docstrings, commit
messages, docs and the paper are in **English**.

## Read before doing anything

1. `docs/PLAN.md` — the ordered steps and their "done when" criteria. Work on **one step
   at a time**, the one the user names. Do not start the next step on your own.
2. `docs/MODEL.md` — the mathematical model. Source of truth for every formula.
3. `docs/ARCHITECTURE.md` — modules, public API, architecture rules.
4. `docs/INPUT_SCHEMA.md` — the season input file the user (and later the UI) fills in.
5. `docs/EXPERIMENTS.md` — experiments, metrics, tables and figures for the paper.
6. `docs/DECISIONS.md` — decisions already taken and why. Do not re-open them without
   asking the user.

Course material (syllabus, lecture PDFs, labs, assignment text `proje_yonergesi.txt`) is
in the parent folder `../`. The folder `../superlig-fixture-opt` is an **earlier attempt**:
use it only as a reference (ideas, pitfalls, verified 2025-26 data). Never import from it
and never copy code from it without reading and adapting it to this architecture.

## What the project is

A league-independent tool that builds a **fair** first-half fixture for a double
round-robin league and assigns match days, case study Turkish Süper Lig.

1. **Draw design (Stage A):** hard rules entered by the user (big-team spacing, city-group
   home cap, two-team shared stadiums) are guaranteed for every draw outcome by reserving
   template slots per team class (ILP). The draw itself is not optimised for fairness
   (DECISIONS #29): it gives every team an equal chance.
2. **Draw (Stage B):** a random slot layout, then teams draw slots at random inside their
   class.
3. **Match days (Stage C):** every game gets a day (ILP, all weeks in one model) so that
   penalty points (short rest around European games and between league games) are spread
   as **fairly** as possible: first minimise the worst team's penalty, then the total.
   Breaks are reported, not penalised.
4. **Reschedule:** when a European date changes, only the match days of unplayed weeks are
   re-optimised, changing as few published days as possible.

## Hard rules for working on this repo

- **League- and season-independent code.** Nothing team-, city- or season-specific in
  `fixture_opt/`. Everything comes from the season input file (`docs/INPUT_SCHEMA.md`).
  If something seems to need a special case, change the schema and ask the user first.
- **Fixed parameters** (rest days, penalty table) live only in
  `fixture_opt/params.py`. They are not user input.
- **One penalty function.** All penalty points are computed by `fixture_opt/fairness.py`.
  Every optimisation model must reproduce it exactly; tests check this.
- **Public API only.** Experiments, tests of whole flows, the CLI and the future UI use
  `fixture_opt/api.py` only.
- **Pure functions, explicit seeds.** No global state, no hidden randomness, no file I/O
  inside the algorithms. Draw k uses `random.Random(k)`.
- **Reproducibility.** Every table/figure of the paper comes from a script in
  `experiments/` with fixed seeds.
- **Tests pass before every commit:** `python -m pytest -q`.
- **Solver:** PuLP pinned to `2.9.0` (bundles CBC). Do not upgrade or switch solvers
  without asking. All solver calls go through `fixture_opt/solver.py`.
- **Real data:** every fact from at least two independent sources, recorded in the
  season's `sources.csv` (step 10). Never fill a value from memory.
- **Model and docs in sync.** When code changes a formula, update `docs/MODEL.md` in the
  same commit. At the end of every step update the "Status" section of `docs/PLAN.md`.
- The paper must contain an **AI usage statement** (syllabus: undeclared AI use counts as
  plagiarism).

## Paper (DECISIONS #38)

- The paper lives in `../paper-overleaf/` (local replica of an Overleaf project, synced by
  the Overleaf Workshop VS Code extension). No .tex/.bib/PDF of the paper in this
  repository; nothing from `../paper-overleaf/` is committed or pushed.
- Assets go there only through `tools/` scripts: `python tools/export_paper_assets.py
  [--screenshots]` (tables, figures, map screenshots, `numbers.tex`). Every number in the
  text comes from `numbers.tex` or a table.
- Never touch the Overleaf credentials or the extension's settings. Never write build
  artefacts (.aux, .log, .pdf, …) into `../paper-overleaf/`: compile in a temporary copy
  outside it (`python tools/check_paper_build.py`). Every figure there < 1 MB.
- Until the user confirms the Overleaf replica is set up again, the paper is written into
  `../paper-staging/` (`--dest ../paper-staging` for the tools; also outside the repo).
- Graphical abstract: `python tools/graphical_abstract.py`.

## Git

- One commit per completed step (or sub-step): `Step N: <what>` + bullet list.
- Commits carry **no** Claude / `Co-Authored-By` trailer (user decision).
- Never commit generated results (`results/` is gitignored); commit the scripts.
- Ask before force-pushing, rewriting history or creating a remote repository.

## Style

- Python 3.11+, type hints everywhere, `dataclass(frozen=True)` for value objects,
  pydantic v2 only for input parsing/validation.
- Small functions; docstrings state the model being solved (variables, constraints,
  objective) in the same notation as `docs/MODEL.md`.
- Readability over cleverness: this code is graded and shown live.
- No notebooks in the package. `ruff` for linting and formatting.
