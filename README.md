# fixture-fairness

Fair fixture design and match-day scheduling for a double round-robin football league,
case study: Turkish Süper Lig. Term project of CSE 413 Optimization Theory and
Applications (Akdeniz University).

The tool keeps the random draw. It guarantees user-defined hard rules for every draw
outcome, then assigns match days so that penalty points (short rest around European
games and between league games) are distributed as fairly as possible across
teams; breaks (two home or two away games in a row) are reported separately. When a European date changes, it re-optimises the remaining match days while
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

The slow tests (thousands of draws, LP bounds) run with `python -m pytest -q -m slow`.

### User interface (step 11)

The server is part of `requirements.txt`. The web client needs Node.js LTS (22 or newer,
https://nodejs.org); its dependencies are pinned in `app/web/package-lock.json`.

Build the client once, then one command serves everything:

```bash
cd app/web && npm ci && npm run build   # writes app/web/dist (once, and after changes)
python -m app.server                    # from the repository root: the app at
                                        # http://127.0.0.1:8000/ (opens the browser),
                                        # API at /api, API docs at /docs
```

Development (two terminals; the client reloads on save and Vite forwards `/api` to the
server):

```bash
python -m app.server --no-browser       # terminal 1, repository root: API on :8000
cd app/web && npm run dev               # terminal 2: client on http://127.0.0.1:5173
```

Checks of the client (in `app/web`):

```bash
npm run typecheck      # TypeScript, strict
npm run lint           # ESLint
npm test               # unit tests of the data transforms (Vitest)
npm run check:types    # fails if src/api/schema.d.ts is stale
npm run e2e            # Playwright smoke test of the four screens (starts both servers;
                       # first time: npx playwright install chromium)
npm run screenshots    # docs/design/11-map/*.png
# API_PORT=8002 npm run e2e   runs the tests against their own API server when one of
#                             yours already listens on :8000
npm run demo           # build, then the live demo flow of docs/DEMO.md against
                       # python -m app.server on :8000 (start it first)
```

The live demo script (under 3 minutes, with what to say and what you should see) is
[`docs/DEMO.md`](docs/DEMO.md).

After changing `app/server/models.py`: `python -m app.server.openapi` (OpenAPI file),
then `npm run gen:types` in `app/web` (TypeScript types).

## Run

Check a season file (prints every error and warning; exit code 1 on errors):

```bash
python -m fixture_opt.cli validate seasons/synth-18/season.yaml
```

Plan one draw: draw design (Stage A) → draw `--seed` k (Stage B) → match days (Stage C):

```bash
python -m fixture_opt.cli plan seasons/synth-18-hard/season.yaml --design D2 --seed 1
python -m fixture_opt.cli plan seasons/synth-18-hard/season.yaml --method C0 --json plan.json
```

Options: `--design D0|D1|D2` (default D2), `--seed k`,
`--method C0|C0-prio|C0-fair|C1|C1-sum` (greedy baselines, lexicographic min-max then sum, sum only; default C1),
`--linearisation weak|strong` (default weak), `--time-limit` seconds per solver step,
`--json PATH` (`-` = standard output) writes the full result.

The output lists the fixture week by week with the day and date of every game, then a
per-team table: P^EU (short rest around European games), P^L (short rest between league
games), P = P^EU + P^L, and the number of breaks in a separate column (not part of P).
Below it: max_i P_i, sum_i P_i, total breaks, hard-rule violations and the solver status.
If the draw design is infeasible, the message says which rule to relax (e.g. "cap 3 is too
small, 4 would work"). Exit codes: 0 plan found, 1 invalid season file, 2 no plan.

Reschedule after a European date change (MODEL §8): weeks 1..N are played, the match
days of the later weeks are re-optimised (pairings never change), first for fairness,
then the fewest changed games, then the total. The published plan is the JSON written by
`plan --json`; `--move-europe` moves one European game of the season file first:

```bash
python -m fixture_opt.cli plan seasons/synth-18-hard/season.yaml --json published.json
python -m fixture_opt.cli reschedule seasons/synth-18-hard/season.yaml published.json --played-weeks 5 --move-europe "Team 03,2025-09-18,2025-09-19"
python -m fixture_opt.cli reschedule seasons/synth-18-hard/season.yaml published.json --played-weeks 5 --move-europe "Team 03,2025-09-18,2025-09-19" --max-changes 1
```

It prints the moved games (old -> new date) and the per-team table with dP, the change of
each team's P against the published schedule. `--max-changes k` is a hard change budget;
if k is too small, the reason says which games must move.

Live demo on the real 2025-26 calendar ("UEFA reveal", E7): plan D2 draw 5 with every
league-phase European game (from 2025-09-18) assumed on Thursday, reveal the real days
after the 5 weeks played before it, reschedule (do nothing 3 / 8 → 3 changed games → 2 / 7):

```bash
python -m fixture_opt.cli reveal seasons/2025-26/season.yaml --from 2025-09-18 --seed 5 --budget-curve
python -m fixture_opt.cli reveal seasons/2025-26/season.yaml --from 2025-09-18 --real seasons/2025-26/real_fixture.csv
```

`seasons/demo-2026-27/` is a fictional demo season (not official data; opponents are
placeholders), also offered as an example in the app: reveal from 2026-09-15 with draw 2
gives do nothing 3 / 10 → 2 changed games → 2 / 7:

```bash
python -m fixture_opt.cli reveal seasons/demo-2026-27/season.yaml --from 2026-09-15 --seed 2 --budget-curve
```

## Paper

The paper is not in this repository: it lives in `../paper-overleaf/`, a local replica of
its Overleaf project (DECISIONS #38). After the experiments, copy the tables and figures,
the season-map screenshots and `numbers.tex` (every number quoted in the text) there:

```bash
python tools/export_paper_assets.py               # tables, figures, numbers.tex + checks
python tools/export_paper_assets.py --screenshots # also re-take the map screenshots (Playwright)
python tools/export_paper_assets.py --check-only  # only check table widths and figure fonts
python tools/check_paper_build.py                 # compile a temporary copy (Tectonic)
python tools/graphical_abstract.py                # graphical_abstract.pdf
```

## Experiments

One script per experiment in `experiments/` (`docs/EXPERIMENTS.md`). Raw rows go to
`results/<experiment>/raw.csv` (resumable), tables to `paper/tables/`, figures to
`paper/figures/`. Each script prints an estimate of its run time:

```bash
python -m experiments.e1_manual_vs_method --quick            # < 1 min, into results/e1-quick
python -m experiments.e1_manual_vs_method --workers 4        # full run (1,000 draws per season)
python -m experiments.e2_draw_design --workers 4
python -m experiments.e2_draw_design --report-only           # tables/figures from raw.csv
python -m experiments.e3_lexicographic --workers 4
python -m experiments.e4_reference --workers 4 --r1-limit 1800 # R1: about 1 h
python -m experiments.e5_reschedule --workers 4                # reschedule scenarios
python -m experiments.e6_sensitivity --workers 4               # sensitivity + certification
python -m experiments.e7_real --workers 4 --r1-limit 1800      # real seasons: up to 2 h
```

From Python, use `fixture_opt.api` (`plan`, `design_draw`, `run_draw`, `assign_days`,
`evaluate`, `reschedule`, `move_europe_game`; see `docs/ARCHITECTURE.md` §3).

## AI usage

Parts of this project were planned and written with the help of AI assistants (Claude).
All design decisions were discussed and approved by the author; the use is declared in
the paper as required by the course syllabus.
