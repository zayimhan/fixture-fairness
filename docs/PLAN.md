# Plan

Ordered steps. Work on **one step at a time**; a step is finished only when its
"done when" list holds and `python -m pytest -q` passes. Then commit
(`Step N: <what>`), update the Status section at the bottom, and stop.

How the user starts a step in Claude Code:

> Read CLAUDE.md and docs/PLAN.md. Do step N. Before writing code, tell me (in Turkish)
> your plan for this step in a few bullets and wait for my OK.

Deliverables of the course (`../proje_yonergesi.txt`): IEEE paper ≤ 10 pages with AI
usage statement, the code that produces every result, a graphical abstract, a 15-minute
presentation with a live demo.

---

## Step 0 — Project setup

- `pyproject.toml` (package `fixture_opt`, Python ≥ 3.11), `requirements.txt`
  (`pulp==2.9.0`, `pydantic>=2`, `pyyaml`, `numpy`, `pandas`, `matplotlib`, `pytest`,
  `ruff`), `.gitignore` (`results/`, caches, `*.lp`, `*.mps`, solver temp files).
- Empty package skeleton exactly as in `docs/ARCHITECTURE.md` §1 (modules with
  docstrings only), `tests/test_smoke.py`, import-direction test.
- `git init -b main`, first commit. Ask the user before creating a GitHub repository.

**Done when:** `pip install -r requirements.txt` works, `pytest` runs green,
`python -c "import pulp; print(pulp.listSolvers(onlyAvailable=True))"` shows CBC.

## Step 1 — Domain, input schema, validation, synthetic seasons

- `domain.py`, `params.py`, `inputs/` (schema, load, issues) per `docs/INPUT_SCHEMA.md`.
- `classes.py`: BYE padding, team classes, S_2 pairs, S_3 stadiums.
- `synth.py`: generator with parameters (teams, big teams, city groups, shared stadiums,
  number of European teams and competitions with typical weekdays, international breaks,
  seed) writing a normal season file; `seasons/synth-18/season.yaml` and a small
  `seasons/synth-8/season.yaml` for tests.

**Done when:** both synthetic files load; a test suite of broken inputs (unknown team,
team in two groups, wrong number of weeks, capacity too small, wrong weekday, …) returns
the expected `Issue`s with readable messages; Season → YAML → Season round-trips.

## Step 2 — Template, calendar, fairness

- `template.py`: circle template, round orders, breaks, complements.
- `calendar.py`: `date(w, d)`, `eu_cost`, `league_rest_cost` (MODEL §2).
- `fairness.py`: `penalties(season, schedule) -> FairnessReport` incl. hard-rule checks.

**Done when:** template properties hold for every even n in 4..30; at least 10
hand-computed penalty examples (European home/away before/after, league rest across a
normal week and across an international break, breaks, BYE) match exactly.

## Step 3 — Stage A (ILP) and Stage B (draw)

- `solver.py` (basic version: status, time limit, log parsing).
- `draw/design_ilp.py` with designs D0, D1, D2 for a given round order; `draw/enumerate.py`;
  `draw/diagnose.py`; `draw/lottery.py`.

**Done when:** for D1/D2 on synth-18 and synth-8, 5,000 draws each satisfy every hard
rule; on synth-8 the ILP optimum equals exhaustive enumeration; an infeasible input
(city cap too small) gets a correct diagnosis.

## Step 4 — Stage C: match days

- `days/greedy.py` (C0), `days/ilp.py` (C1 lexicographic, C1-sum; weak and strong
  linearisation).

**Done when:** for 50 draws on synth-18 the C1 objective equals `fairness.penalties`;
C1 is never worse than C0 on max_i P_i; strong and weak give the same optimum; hard
constraints (capacity, S_3 stadium, European same date) never violated.

## Step 4b — Breaks out of the penalty, stress season

- Breaks are not part of the fairness penalty (DECISIONS #26): P_i = P_i^EU + P_i^L;
  breaks are counted and reported separately (per team and total) in `FairnessReport`;
  no Stage C break term; MODEL §1/§2/§7/§9/§11 and EXPERIMENTS updated.
- `seasons/synth-18-hard` (new preset; `SynthParams` extended, e.g. qualifiers, UCL on
  Tuesday, Thursday-heavy competitions, tight capacities); `synth-18` unchanged ("easy").

**Done when:** on 20 D2 draws of synth-18-hard no game is blocked, max_i P_i under C1
takes at least two values, league-rest penalties occur under C0, C1 beats C0 on
max_i P_i; a C0 / C1 / C1-sum table for both seasons is in the Status.

## Step 5 — Public API and CLI

- `api.py` per `docs/ARCHITECTURE.md` §3 (without reschedule and R1 yet), `cli.py`:
  `python -m fixture_opt.cli plan seasons/synth-18/season.yaml --design D2 --seed 1`
  prints the fixture with days and the fairness report, `--json` writes `to_dict()`.
- README: install / run / test.

**Done when:** end-to-end test through `api.plan` passes; CLI output is readable.

## Step 6 — removed (DECISIONS #29)

The draw design is not optimised for fairness: no simulated annealing over round orders
(former design D3, Stage A'). Simulated annealing may return for Stage C as optional step
10d. The numbering of the other steps is kept.

## Step 7 — Reschedule

- `days/reschedule.py` (MODEL §8), `api.reschedule`, CLI command
  `reschedule <season_new.yaml> <published.json> --played-weeks N [--max-changes k]`.

**Done when:** an unchanged calendar gives 0 moved games; moving one European game moves
only games of the affected team-weeks (or none); played weeks never change; k = 0
infeasibility is reported with a reason.

## Step 8 — Solver wrapper, R1, certification

- `solver.py` complete (true status from the log, bound, gap, working warm start, threads
  pitfall), `reference.py` (R1 + break cut), `certify.py` (LP bounds, duals).

**Done when:** a test proves the warm start is used; a time-limited run reports
`proven_optimal=False` with the right gap; R1 on synth-8 solves to optimality and its
objective equals `fairness.penalties`.

## Step 9 — Experiments E1–E6 (synthetic)

- One script per experiment (`docs/EXPERIMENTS.md`), common helpers for LaTeX tables and
  figures in the course plot style.

**Done when:** every E1–E6 table/figure is regenerated from a clean clone by its script;
results summarised in the Status section below.

## Step 10 — Real seasons and E7

- `seasons/2025-26/` and `seasons/2024-25/`: `season.yaml`, `real_fixture.csv`,
  `sources.csv`; collection scripts in `tools/collect_<season>/` with a README. Verified
  2025-26 data in `../superlig-fixture-opt/seasons/2025-26/` may be converted (re-check
  the two-source rule).
- Validation of real data (fixture consistency, dates inside weeks, provenance complete).
- R1 supports an odd number of teams (`BYE`): a team with a bye week has no game that
  week, its consecutive games and breaks skip the bye (as in `fairness.py`), and the
  break structure is restated for the padded template (step 8 handles even n only).
- E7 script.

Sub-steps (user, 2026-12-07), one commit each: **10a** data only, reported before any
schema or model change; **10b** model changes (postponed games, closed days, R1 with
BYE, season files); **10c** E7.

**Done when:** both seasons validate with 0 errors; every data row has ≥ 2 independent
sources; E7 tables/figures exist; the pipeline runs unchanged on both seasons.

## Step 10d — Same-slot comparison, real reveal scenario, wording

(User, 2026-12-08, one commit.)

- Optional `week_capacities` in the season file (C_{wd} of single weeks; INPUT_SCHEMA,
  validation, `Season.capacity`, used by C0/C0-fair/C1, reschedule, R1; DECISIONS #36);
  E7 setting real/C1-sameslots (real pairings, postponed games fixed, exactly the real
  games per day in every week).
- Wording of E7: the postponements were not forced by our rules and, under our rest
  model, made the first half less fair; no claim that the organiser made an error.
- E7 part 4: UEFA reveal on the real 2025-26 calendar (league phase planned on Thursday,
  real days revealed before the first league-phase game, reschedule), also as the CLI
  command `reveal` (live demo).

**Done when:** the same-slots row and the reveal table are in E7; the demo command runs.

## Step 10e — optional: simulated annealing for Stage C (decided after step 10)

(Called 10b before step 10 was split into 10a data, 10b model changes, 10c E7, then 10d
after the step-10 follow-up took the name 10d.)

- `assign_days(method="SA")`: simulated annealing over match days, compared with C1 on the
  same draws (gap to the proven optimum max_i P_i and Σ_i P_i, time).

**Done when:** (only if chosen) same seed → same result; the comparison with C1 is a table
in the Status section.

## Step 11 — User interface (FastAPI + React, DECISIONS #37)

Decision (user, 2026-12-08): FastAPI + React, a clean architecture and a modern
interface that must not look generated or templated. Architecture, design direction and
quality floor: DECISIONS #37. Screens (English since the 11c fix, DECISIONS #37): (1) **Season** — edit every field of the
season file, issues next to the fields, example seasons, YAML upload/download; (2)
**Plan** — design + draw seed, the season map, per-team penalties, games per week; (3)
**Calendar change** — move one European date or run the UEFA reveal, do nothing vs
reschedule, moved games (animated in the map), budget curve; (4) **Real fixture** — real
TFF vs same pairings with C1 vs draws.

Sub-steps, one commit each:

- **11a** Backend: `app/server/` (factory, routers season / plan / reschedule + reveal /
  real, response models, 422 issue format, worker threads, serves the built client),
  `api.penalty_details` (terms of P_i for explanations), TestClient tests of every
  endpoint, import rule `app/` → `fixture_opt.api`; OpenAPI file + generated TypeScript
  types with stale checks. No UI yet.
- **11b** Design plan (4–6 named colours, type roles and scale, ASCII wireframes,
  principles, reviewed against DECISIONS #37) + a static Plan screen with real data
  (season map + team table); Playwright screenshots shown to the user with the plan;
  **wait for the user's OK** before the other screens.
- **11c** All four screens wired to the API (TanStack Query, react-router, Radix
  primitives, strings in one file); frontend type check, lint, unit tests of
  the data transforms; README: Node install, dev mode (Vite proxy), build, run.
- **11d** Demo script `docs/DEMO.md`: the live flow in under 3 minutes (load 2025-26 →
  plan draw 5 → reveal the real UEFA days → 3 moved games → budget curve; then
  synth-18-hard for the big effect), a rehearsal run, Playwright test of the flow.

**Done when:** `python -m app.server` (after one build) opens the app; the four screens
work on both real seasons and the synthetic ones; all tests (backend, frontend, the
Playwright demo flow) pass; the demo script runs start to finish in under 3 minutes on
the user's laptop.

## Step 12 — Paper, graphical abstract, presentation

- Paper (IEEEtran, English, ≤ 10 pages): Abstract + Index Terms; I Introduction;
  II Related Work (sports scheduling surveys, break minimisation, draw-based scheduling,
  fairness in sports timetabling, rescheduling); III Problem Formulation (`docs/MODEL.md`);
  IV Method; V Experimental Setup; VI Results and Discussion (E1–E7);
  VII Conclusion and Limitations; AI usage statement; References.
- Graphical abstract: left = manual-like schedule with unfair penalties, middle = the
  pipeline, right = fair schedule with 2–3 key numbers.
- Slides (15 min) + demo rehearsal; reproduce all results from a clean clone.

Where the paper lives and how assets get there: DECISIONS #38 (`../paper-overleaf/`,
`tools/export_paper_assets.py`). Phases: (1) assets, checks, `main.tex` skeleton, `refs.bib`;
(2) the text; (3) compile check in a temporary copy, graphical abstract. Stop after each.

**Done when:** the checklist in `../proje_yonergesi.txt` is fully ticked.

---

## Step 4b tables (20 D2 draws, mean (range); breaks are not part of P_i)

Re-run after the step 4b fix (absolute gap 0.99, default weak): all C1 solves proven
optimal with weak and with strong, weak = strong (Z*, Σ P) on all 40 draws; C1 time
(steps 1 + 2) per draw: synth-18 weak 0.12–0.17 s, strong 0.65–1.61 s; synth-18-hard weak
0.12–0.21 s, strong 0.73–1.81 s (before the fix: weak 3–77 s, strong often stopped at the
time limit on synth-18-hard).

synth-18 ("easy"):

| Method | max_i P_i | Σ_i P_i | breaks (total) |
| --- | --- | --- | --- |
| C0 | 2.00 (1–3) | 4.10 (2–6) | 16.0 |
| C1 | 1.05 (1–2) | 3.35 (2–5) | 16.0 |
| C1-sum | 1.65 (1–3) | 3.35 (2–5) | 16.0 |

C1 < C0 on max in 13/20 draws; C1-sum max > C1 max in 11/20. (C1-sum max was 1.60 with
strong before the fix: C1-sum only minimises the total, so its max depends on which of
several optimal schedules the solver returns; C0, C1 and all totals are unchanged.) League rest: 0 in every
schedule.

synth-18-hard (unchanged by the fix):

| Method | max_i P_i | Σ_i P_i | breaks (total) |
| --- | --- | --- | --- |
| C0 | 8.75 (5–14) | 31.80 (25–43) | 16.0 |
| C1 | 4.65 (4–5) | 24.95 (21–31) | 16.0 |
| C1-sum | 6.40 (4–10) | 24.95 (21–31) | 16.0 |

C1 < C0 on max in 20/20 draws; C1-sum max > C1 max in 15/20. League rest: 1 point in 1 of
20 C0 schedules, 0 under C1 and C1-sum. Breaks are 16 = n − 2 in every draw (identity
round order).

## Open points

- Ask the instructor early whether the topic counts as a "computer engineering problem"
  (framing: a configurable, constraint-based scheduling tool with a fairness objective).
- UI technology (step 11).

## Status

| Step | State | Notes |
| --- | --- | --- |
| 0 | done (2026-12-06) | package skeleton (27 modules, docstrings only), `pyproject.toml`, `requirements.txt`, `.gitignore`; `tests/test_smoke.py` (imports, PuLP 2.9.0, CBC solves a tiny ILP) and `tests/test_imports.py` (layer direction + no cycles, checker tested on fake input); 10 tests pass, `ruff check` clean; `synth.py` placed in layer 3 (DECISIONS #23); private GitHub repository github.com/zayimhan/fixture-fairness (pushed) |
| 1 | done (2026-12-06) | `params.py` (MODEL §1 defaults, φ), `domain.py` (frozen Season etc., `name_key`), `inputs/` (pydantic shape check + semantic checks collecting all `Issue`s with field paths and hints; YAML/JSON load; Season → YAML), `classes.py` (BYE, S_2/S_3 from stadium keys, classes per MODEL §4), `synth.py` (pure `make_season`; CLI writes via `inputs.load`); `seasons/synth-18`, `seasons/synth-8` (regenerated identically by tests); 66 tests (21 broken-input cases, round trip, Turkish names). Found and fixed: set iteration order made synth non-deterministic across processes. Name matching: DECISIONS #24 |
| 1 fix | done (2026-12-06) | S_2 pair with equal memberships = one class of size 2 (a_{k,p} = a_{k,comp(p)}, the draw decides who gets which slot), split only if memberships differ; MODEL §2: P^L over chronologically consecutive league games (by date), breaks on consecutive weeks |
| 2 | done (2026-12-06) | `template.py` (circle method, `reorder(π)`, breaks per slot, complements, `check_template`; properties tested for every even n in 4..30, round-order break counts by hand for n = 4), `calendar.py` (`rest_eu`, `eu_cost`, `league_rest_cost`, `break_cost`), `domain.py` (`Game`, `Fixture`, `Schedule` with dates, `TeamPenalty`, `Violation`, `FairnessReport`), `fairness.py` (`penalties` from dates only + hard-rule checks: two games one date/week, European same date, capacity, S_3, S_2, big-team spacing, city cap; `off_week` as information); 19 hand-computed penalty cases incl. postponed game and BYE; 157 tests |
| 3 | done (2026-12-06) | decision #25: the slot layout is drawn too (draw k = Stage A with random objective max Σ w_{kp} a_{kp}, w ~ U(0,1) from `random.Random(k)`, then shuffle inside classes with the same rng; city-cap weeks only reported); classes per design (`DrawRules`, D0 one class, D1 big / non-big, D2 full); `fairness.fixture_violations` (draw-level rules, also used by `penalties`); `solver.py` basic (true status from CBC log, no `-threads 1`); `draw/design_ilp.py` (π as input), `draw/lottery.py`, `draw/enumerate.py` (independent oracle via `fixture_violations`), `draw/diagnose.py`. Found by the enumeration check: the complementary-slot S_2 constraint was stricter than the rule (6 of 38 feasible synth-8 D2 layouts excluded) → replaced by the rule itself (DECISIONS #11). Results: no violation in 500 (synth-8) / 200 (synth-18) draws per design and in 5,000 per design (`-m slow`, 6 tests, ≈ 16 min); synth-8 feasible layouts D1 8, D2 38, ILP optimum = enumeration optimum for 20 random weight vectors each, 500 D2 draws hit all 38 layouts, every team gets 7–8 of 8 slots (former singletons Team 01, Team 02: 7); synth-18 D2: 200 distinct layouts in 200 draws, every team 17–18 slots; diagnose: synth-18 City 1 cap 3 → "4 would work"; ~40–60 ms per draw, normal suite ≈ 64 s, 183 tests (+ 6 slow) |
| 4 | done (2026-12-06) | (numbers in this row still include breaks in P_i; superseded by step 4b) `fairness.fixture_breaks` (P^BR of a fixture, used by `penalties` and as constant in Stage C); `days/data.py` (dates, allowed days, c^EU and ℓ from `calendar.py`, rest pairs only where ℓ > 0, blocked games with reason, `DayAssignment` result), `days/greedy.py` (C0), `days/ilp.py` (C1 lexicographic with rounded Z*, C1-sum, weak/strong, `lp_bound` for step 1 and for the total). Tests on 20 synth-18 D2 draws (weak = strong on 5; all 50 in `-m slow`): model objectives = `fairness.penalties`, C1 max ≤ C0 and ≤ C1-sum, C1-sum total ≤ C1, no hard violations; hand examples (European rest, game without allowed day, S_3). Results on 20 draws: max C0 2.7 (2–4) vs C1 2 (always), C1 better than C0 in 11/20; total C0 20.1, C1 = C1-sum 19.35, but C1-sum max worse than C1 in 10/20 (up to 4); league-rest penalty 0 in every C0 and C1 schedule of synth-18 (Fri capacity 1, Mon→Fri is the only short gap). LP bounds, draws 0–4, weak / strong: step 1 1.600/1.600, 1.200/1.200, 1.500/1.500, 1.667/1.667, 1.500/1.500 (integer Z* = 2, so ⌈LP⌉ certifies it); total 20/20, 19/19, 19/19, 19/19, 19/19 (= integer optimum). Weak and strong do not differ on synth-18 because league rest never binds there; an instance where it binds is needed for the paper's ablation. C1 ≈ 1 s per draw (strong), normal suite ≈ 100 s, 208 tests (+ 7 slow) |
| 4b | done (2026-12-06) | DECISIONS #26: breaks are no longer a penalty (P_i = P_i^EU + P_i^L; `FairnessReport.breaks` / `total_breaks` reported separately; β removed; no break term in Stage C); MODEL §1/§2/§7/§9/§11, EXPERIMENTS, ARCHITECTURE updated; R1 break variables and the n − 2 cut left to step 8. `SynthParams.qualifier_weeks` (q = 0 keeps synth-18 byte-identical); preset `synth-18-hard`: 7 European teams (4 big), 4 qualifier midweeks, UCL Tue, UEL/UECL Thu, capacities Fri 2 / Sat 3 / Sun 3 / Mon 1 (= 9 = n/2). Tables below: 20 D2 draws each, C1 / C1-sum strong on synth-18 and weak on synth-18-hard (all 20 C1 step 1 proven optimal). Done-when holds on synth-18-hard: no blocked game, C1 max ∈ {4, 5}, league rest under C0 in 1 of 20 draws (1 point), C1 < C0 in 20 of 20. Findings: (1) on synth-18-hard, step 1 of the **strong** form hit the 60 s limit on the draws tried while the **weak** form proved the same Z* in 3–77 s → default linearisation to be revisited (step 5/9); (2) league rest is still rare even on the hard season (Fri capacity 2, Mon 1: Mon → Fri is the only short gap) and never occurs under C1, so the weak/strong ablation needs another instance or calendar (step 9). Normal suite 2 draws of synth-18-hard (weak), 20 in `-m slow` |
| 4b fix | done (2026-12-07) | DECISIONS #27: `solver.solve(gap_abs=...)`, Stage C steps and C1-sum with gap_abs = 0.99, Z integer, Z* and P_i rounded from the model; DECISIONS #28: default linearisation weak. Tables re-run (above): C0, C1 and all totals unchanged, all solves proven, C1 ≈ 0.15 s (weak) / ≈ 1 s (strong) per draw on both seasons; strong compared with weak on all 20 + 5 draws of the normal suite |
| 5 | done (2026-12-07) | `api.py`: `load_season`, `validate`, `validate_file`, `design_draw` (D0–D2; D3 raises until step 6), `run_draw`, `assign_days` → `DayAssignment` (C0 / C1 / C1-sum, default weak), `evaluate`, `plan` → `PlanResult` (infeasible design → `diagnose` message; infeasible days → reason); ARCHITECTURE §3 updated. `cli.py`: `plan` (fixture week by week with day and date, per-team P^EU / P^L / P and breaks in a separate column, max, total, violations, solve status; `--json` writes `PlanResult.to_dict()`; ASCII output for Windows consoles), `validate`; exit codes 0 / 1 invalid input / 2 no plan; `cli` imports only `api` (tested). `tests/test_api.py`, `tests/test_cli.py`; README run section. Normal suite 230 passed in ≈ 107 s |
| plan update | done (2026-12-07) | DECISIONS #29: no fairness optimisation in the draw design; D3 / Stage A' / `draw/design_sa.py` removed, `api.design_draw(season, design, order)` (unknown design → ValueError); MODEL §5 replaced by "why the round order is not optimised" with the reviewer's numbers; proposed method D2/C1 in EXPERIMENTS, round-order check (identity vs cyclic shifts and reversals, 34 orders) added to E2; step 6 removed, optional step 10b (SA for Stage C) added |
| 6 | removed | DECISIONS #29 |
| 7 | done (2026-12-07) | `days/reschedule.py` on the C1 model of `days/ilp.py` (shared step helpers `minimise`, `minimise_max`, `bound_max`; `day_data(fixed=...)` fixes played weeks): steps max → total → changes, each gap_abs 0.99; budget k hard (step 3 also run, so only needed changes are reported); forced changes and infeasible budgets explained (forced games listed, else the minimum feasible number of changes); InputError for a schedule not of the season or a European change on/before the last played match day. `inputs/published.py` reads `plan --json` (now with the full season, `design_name`, `draw_seed`) and `reschedule --json` (chaining). API `reschedule`, `move_europe_game`, `load_published`; CLI `reschedule ... --played-weeks N [--max-changes k] [--move-europe TEAM,OLD,NEW] [--json]` with moved games and dP per team. Tests: hand-built 4-team case (moves and penalties by hand), synth-18-hard (draw 0, N = 5, Team 03 UEL Thu 09-18 → Fri: 4 changes, max 7 → 5 vs the unchanged schedule, ≈ 0.2 s for all three steps), budget curve (smallest k reaching the unlimited result = step 3 changes), JSON round trip, CLI. Observed: a 1-point gain in Σ P can cost many changes (up to 10 in one scenario), as the lexicographic order puts the total before stability; E5 shows this with the budget curve |
| 7 fix | done (2026-12-07) | DECISIONS #30: reschedule order max → changes → total (budget variant: changes ≤ k, then max, then total); MODEL §8, tests updated (budget curve: smallest k reaching the unlimited max = changes of the unlimited run, Σ equal at that k and non-increasing after). synth-18-hard, draw 0, N = 5, European game moved by one day (unchanged published schedule under the new calendar → old order → new order, as changes / max / Σ): Team 03 Thu 09-18 → Fri: unchanged 7 / 29; old 4 / 5 / 28; new 4 / 5 / 28. Team 04 Thu 09-25 → Fri: unchanged 7 / 29; old 10 / 5 / 28; new 6 / 5 / 30. Team 06 Thu 09-25 → Fri: unchanged 6 / 29; old 8 / 5 / 29; new 2 / 5 / 30. Team 06 Thu 09-25 → Wed: unchanged 5 / 27; old 4 / 5 / 25; new 0 / 5 / 27. Same max everywhere, far fewer moves for at most +2 in Σ; ≈ 0.3 s for the three steps |
| 8 | done (2026-12-07) | `solver.py` runs CBC itself in its temp dir with relative file names (`subprocess(cwd=...)`, PuLP's writers/readers): the MIP start is now read (`opening mipstart file .\start.mst`, "MIPStart provided solution with cost …") and used; `SolveInfo` gains best bound ("Lower/Upper bound" line, = objective when proven), gap = \|inc − bound\| / max(1, \|inc\|), nodes, warm-start cost, first incumbent; LP duals are read. `reference.py` R1 (MODEL §9, DECISIONS #31): D2 rules + day rules, break structure (≤ 1 per team, Σ = n − 2), rest penalty only, weak linearisation, lexicographic with gap_abs 0.99, warm start; even n only (BYE in step 10). `certify.py`: Stage C LP bound + ⌈LP⌉ = Z* check, Stage A LP / ILP / enumeration, capacity duals vs integer re-solve. `api.solve_reference`. Results: synth-8 R1 proven optimal (Z* = 0, ≈ 2 s, 1,568 binaries); 8-team hard variant (4 European teams, 1 game per match day) R1 (1, 1) vs best of 20 D2/C1 draws (1, 3), proven in ≈ 5 s; synth-18-hard draw 0: step 1 LP bound 4.6 (weak = strong) certifies Z* = 5; capacity duals Mon −3.2 / Sun −1.4 / Fri, Sat 0, integer Z* with one more slot Mon 5 → 3, Sun 5 → 4, Fri, Sat unchanged; synth-8 Stage A: ILP = enumeration on 5 draws, LP gap 0–0.13. **R1 on synth-18-hard** (slow test, 120 s per step, warm start from the best of 20 D2/C1 draws = (4, 21)): 20,808 binaries, 21,331 variables, 1,696 constraints; step 1 time limit, incumbent 4, bound 3, gap 0.25, 313 nodes; step 2 time limit, incumbent 21, bound 12, gap 0.43, 109 nodes; no better schedule than the best draw found, the price of the draw on max_i P_i is ≤ 1 (bound 3). Normal suite 251 passed in ≈ 118 s |
| 9a | done (2026-12-07) | EXPERIMENTS.md rewritten to the decisions (methods D0/C0, D0/C1, D1/C1, D2/C1 proposed, D2/C1-sum, R1; rest penalty only, breaks separate; no D3; reschedule Z → changes → total; script rules); step 10 note: R1 with BYE. `experiments/common.py`: tasks per (setting, draw), raw.csv appended per finished task and skipped on rerun, `--workers` (multiprocessing, one CBC per worker), `--quick`, `--report-only`, run-time estimate, summary.json (machine, Python, PuLP, git commit, time), booktabs tables, 3.5 in grayscale figures. `api.synth_params` / `api.synth_season`. E1 (`e1_manual_vs_method`: D0/C0 vs D2/C1 on both seasons, 1,000 draws; European teams m = 3..7 × season seeds 1–3, 200 draws) and E2 (`e2_draw_design`: D0/D1/D2 with C1, 1,000 draws; round order check, 34 orders × 200 draws). Estimated full runs on 1 worker: E1 ≈ 22 min, E2 ≈ 49 min (÷ workers). Tests: each script in quick mode (outputs, resume, report-only), experiments import only `fixture_opt.api`. Full runs not started yet (started by the user) |
| 9a results | done (2026-12-07) | Full runs, 10 workers, commit d1ae55e (E1 ≈ 3 min, 10,000 rows; E2 ≈ 9 min, 12,800 rows; every C1 solve proven optimal). **E1** (1,000 draws): synth-18 max_i P_i D0/C0 2.10 (worst 5) → D2/C1 1.05 (2), Σ P 4.47 → 3.40, D2/C1 better in 76 % of draws; synth-18-hard 9.08 (16) → 4.75 (6), Σ P 33.7 → 25.2, better in 99.6 %; D0 breaks a draw rule in 99.9 % of draws, D2 in 0 %. European teams m = 3..7 (200 draws × 3 season seeds): D2/C1 mean max 0.88 / 2.29 / 2.67 / 3.24 / 4.64, D0/C0 9.30 / 8.69 / 7.69 / 6.85 / 9.21, D2/C1 better in 98–100 %; D0/C0's max is not monotone in m (total European penalty grows 14 → 33, but the myopic greedy piles it onto one team even with m = 3). **E2** (1,000 draws): mean max D0 / D1 / D2 with C1: synth-18 1.05 / 1.04 / 1.05, synth-18-hard 4.74 / 4.77 / 4.75; draws breaking a draw rule 99.9 % / 98.5 % / 0 % → the D2 guarantee costs no fairness. Round order (synth-18-hard, 34 orders × 200 draws): all feasible, breaks 16–18, mean max 4.67–4.79 (identity 4.71, reversal 4.73), worst max 6 → confirms DECISIONS #29 |
| 9a fix | done (2026-12-07) | Stronger baselines (MODEL §7, `days/greedy.py`, `assign_days(method=...)`): **C0-prio** (inside a week, games with the fewest zero-cost allowed days first, then the C0 day rule) and **C0-fair** (same order, ties → higher accumulated penalty first; day minimising the larger accumulated penalty of the two teams, then the added penalty, then the earliest day); C0 unchanged (same days as before on 120 draws). Reviewer prototype reproduced exactly (synth-18-hard, 60 D2 draws: C0 8.93 (14) / Σ 33.2, C0-prio 6.70 (9) / 26.3, C0-fair 5.23 (6) / 28.1, C1 4.73 (5) / 25.4). Paired statistics for every "D2/C1 vs X" (mean Δ max with 95 % bootstrap CI, Wilcoxon p; scipy 1.18.1 pinned); `e1_paired.tex`, `e2_paired.tex`. Figures: integer ticks in `e1_europe`, 95 % CIs and an axis from 0 in `e2_round_order`; box plot per season with all methods. `paper/tables`, `paper/figures` committed. **E1 re-run** (10 workers, ≈ 15 min, 25,000 rows), mean max (worst) / Σ P: synth-18-hard D0/C0 9.08 (16) / 33.7, D2/C0 9.11 (19) / 33.9, D2/C0-prio 6.82 (10) / 26.1, D2/C0-fair 5.22 (7) / 27.6, D2/C1 4.75 (6) / 25.2; synth-18 2.10 / 2.10 / 1.74 / 1.13 / 1.05. Paired Δ max D2/C1 − X on synth-18-hard: D0/C0 −4.32 [−4.45, −4.20], D2/C0-prio −2.07 [−2.13, −2.01], D2/C0-fair −0.46 [−0.50, −0.43] (lower in 43 %, equal in 57 %, never higher), all p < 10⁻⁴; sweep m = 3..7 vs C0-fair −0.32 [−0.34, −0.30]. Story: the smart planner (C0-prio) nearly matches the total but not the worst-off team; C0-fair comes close on average, C1 is never worse, has the lower total and proves its max. E2 paired: D2 vs D0 / D1 Δ max within ±0.06, p 0.17–0.92 (no fairness cost of the draw rules) |
| 9b | done (2026-12-07) | `experiments/e3_lexicographic.py` (D2/C1 vs D2/C1-sum, D2/C0-fair reference, synth-18 and synth-18-hard, 1,000 draws; `e3_main.tex`, `e3_paired.tex`, `e3_sorted_penalties.pdf`) and `experiments/e4_reference.py` (1,000 D2/C1 draws per season, then R1 warm-started from the best draw, `--r1-limit` per step, default 1,800 s; `e4_reference.tex`, `e4_draws_vs_r1.pdf`); `run_experiment` gains `add_args` and `followup` hooks (follow-up rows written as soon as each finishes, so an interrupted R1 run keeps the rows already done). **E3** (≈ 9.5 min, 4 workers): synth-18-hard mean max (worst) / Σ: C1 4.75 (6) / 25.23, C1-sum 6.58 (11) / 25.21, C0-fair 5.22 (7) / 27.61; paired C1 − C1-sum Δ max −1.83 [−1.90, −1.76], Δ Σ +0.01 [0.01, 0.02] (equal in 98.6 %); synth-18 Δ max −0.65, Δ Σ 0.00. **E4** (8 workers, ≈ 64 min): synth-8-hard R1 proven (1, 1) = best draw, draws at max 1 / 2 / 3: 64.9 / 30.4 / 4.7 %; synth-18-hard R1 (warm start draw 452 = (4, 19)) step 1 incumbent 4, bound 3, gap 0.25, step 2 incumbent 19, bound 12, 20,808 binaries; draws at 4 / ≥ 5: 25.3 / 74.7 %, none at the bound. Two claims (9b fix): (a) the best draw = R1's incumbent 4, so the price of the best draw is ≤ 1 (bound 3); (b) main statement: a typical draw has mean max 4.75, on average 0.75 above the best known solution and at most 1.75 above the bound, only 25.3 % reach 4. A per-team bound (own allowed days only, no opponents or capacities) is 0 for every team on synth-18-hard (20 draws), so it cannot close the 3–4 gap |
| 9c | done (2026-12-07) | `Params.penalty_table` ("increasing" k(k+1)/2 default, "linear" k for E6; MODEL §1); `api.assign_days` / `plan` / `evaluate` take `params`; `api.certify_days`, `certify_draw`, `capacity_duals` (MODEL §10 through the API); `StepInfo.nodes`; ARCHITECTURE §3. `experiments/e5_reschedule.py` (A: one European game ±1 day after w₀ ∈ {3, 8, 12}, 100 scenarios each; B: league phase planned on Thursday, real days revealed before week 7 (w₀ = 6, 16 UCL games Thu → Tue); do nothing, unlimited reschedule, budget curve) and `experiments/e6_sensitivity.py` (one-at-a-time sweeps, 200 draws, C1 vs C0-fair; certification table in four blocks); `run_experiment(estimate=...)`, `save(rect=...)`. **E5** (26 s): A do nothing ≈ 4.77, reschedule ≈ 4.72, improved in 4–6 %, ≤ 8 changes, ≈ 0.3 s; B do nothing 7.90 / Σ 40.8 → 5.00 / Σ 32.2 with 8.1 changes (known days: 4.70 / 25.2). **E6** (196 s): C1 < C0-fair in every setting (Δ max −0.09 … −1.27, p < 10⁻⁴), city cap 3 infeasible for D2; ⌈LP⌉ = Z* in 100 % of 400 draws, 0 nodes, weak 0.24 s vs strong 1.84 s; Stage A ILP = enumeration 100 %; capacity duals: Fri/Sat 0 (no change), Sun −1.23 (ΔZ* −0.70), Mon −3.15 (ΔZ* −2.20) |
| 10a | done (2026-12-07) | Data only, no schema/model change. `tools/collect_common.py` (stdlib, run with `python -I`; downloads outside the repo) + `tools/collect_<season>/` (config.json, README): TFF week and match pages, ESPN scoreboard API (`tur.1`, `uefa.*` incl. qualifiers), UEFA match API. `seasons/2024-25/` (TFF pageID 1730, 19 teams, 19 weeks, 171 games, 38 European games, sources 272 verified) and `seasons/2025-26/` (pageID 1768, 18 teams, 17 weeks, 153 games, 32 European games, 243 verified + 1 conflict: the stadium of Eyüpspor–Alanyaspor, week 3, TFF Recep Tayyip Erdoğan vs ESPN Pendik; equal to the verified data of the earlier attempt): `real_fixture.csv`, `teams.csv`, `europe.csv`, `weeks.csv`, `sources.csv`, `report.md`. Findings: every in-week game on Fri–Mon (max per day 2024-25 Fri 2 / Sat 4 / Sun 4 / Mon 2, 2025-26 Fri 2 / Sat 5 / Sun 4 / Mon 3); no Monday game in the week before an international break and no Friday game in the week after one; no game without an allowed day under the same-date ban; postponed games (2024-25: 3 of week 3, 2025-26: 3 of week 1 and 3 of week 3) all involve clubs in European qualifiers/play-offs and were played on a Tue–Thu weeks later; shared stadium Eyüpspor + Kasımpaşa in both seasons; Beşiktaş' "home" UEL game 2024-11-28 at Debrecen (neutral) |
| 10b | done (2026-12-07) | Model and schema changes from the 10a findings. Season file: optional `closed_days` (week, day: capacity 0 in that week only, DECISIONS #33) and `postponed` (home, away, week, date: a game of the published fixture on a fixed date between weeks, DECISIONS #32), validated with path + hint (week range, day is a match day, date not on any week's match days, a team once per week, room left in every week). Stage C: a postponed game gets an extra day index K+1 (its date, the only allowed day) outside every capacity and S_3 row, its costs count where it is played; rest pairs in date order; greedy places postponed games in date order; reschedule keeps them; capacity C_{wd} per week everywhere (C1, greedy, R1, fairness); a game without an allowed day says "Postpone this game"; `plan` and `assign_days(postponed=False)` ignore the list (a new draw). R1 with odd n: BYE as a template team, break rows over n + 1 teams, real-game rows for city cap / S_2 / big spacing; warm-start venues against BYE by a small ILP (DECISIONS #34). `tools/season_yaml.py` writes `seasons/2024-25/season.yaml` (19 teams, 19 weeks, 38 European games, 6 closed days, 3 postponed) and `seasons/2025-26/season.yaml` (18 teams, 17 weeks, 32 European games, 6 closed days, 6 postponed) from the verified csv files and the decisions in `config.json` (DECISIONS #35: big teams GS/FB/BJK/TS, İstanbul cap 4, capacities = real maxima, Beşiktaş 2024-11-28 neutral venue = away, its two sources added to `sources.csv`). Both validate with 0 issues; the real fixtures break no hard rule (only the postponed games, as `off_week` information). Smoke check: real pairings with new C1 days 2024-25 max 6 → 4, 2025-26 max 5 → 3 (numbers for E7 in 10c); D2 feasible and `plan` runs on both seasons. Tests: `tests/test_postponed.py` (19), odd-n R1 in `tests/test_reference.py`. Optional SA step renamed 10d |
| 10c | done (2026-12-08) | `api.score_fixture`, `real_schedule`, `load_real_fixture` (`inputs/published.py`: `read_fixture_csv`, `schedule_from_rows`, names matched like the season file, every bad row reported); `experiments/e7_real.py` (`e7_main.tex`, `e7_real.tex`, `e7_draws.pdf`, `e7_teams.pdf`; hard rules split into organiser-type vs own preferences). **E7** (full run ≈ 60 min, R1 1,800 s per step), max / Σ: 2024-25 real 6 / 18, real pairings + C0-fair 4 / 17, + C1 4 / 17, postponed games in their week 2 / 6, D2/C1 2.06 (2–3) / 6.8, R1 (2, 4) with bounds (1, 3) at the time limit; 2025-26 real 5 / 30, C0-fair 5 / 24, C1 3 / 16, in-week 2 / 5, D2/C1 2.00 / 5.3, R1 (2, 5) proven. Real fixtures: 0 organiser / 0 preference violations, 3 and 6 postponed games; 100 % of the draws below the real max in both seasons; most of the real penalty comes from the postponed midweek games. No real European date change in the data → no real reschedule scenario. Same code on 19 (BYE) and 18 teams |
| 10d | done (2026-12-08) | `week_capacities` (week, day, capacity) in the season file: C_{wd} = 0 on a closed day, else the week capacity, else C_d (`Season.capacity(day, week)`; validated: week range, match day, ≥ 0, no duplicate, not also closed, room for the week's games; used by C0/C0-fair/C1, reschedule, R1 — R1's capacity rows now per week — and `fairness`; DECISIONS #36). API `same_slots`, `europe_on_weekday`, `played_weeks_before`, `reveal` → `RevealResult`; CLI `reveal <season> --from DATE [--day Thu] [--seed K \| --real CSV] [--max-changes k] [--budget-curve] [--json]`. **E7 same slots**: real pairings, C1 with the real games per day and week: 2024-25 4 / 17 (= C1 with season capacities), 2025-26 3 / 22 (C1: 3 / 16) → the lower max does not come from extra slots. **Wording**: no game of either real fixture has zero allowed days without the postponed list (≥ 3 each), so the postponements were not forced by our rules; league rest is 14 of 18 (2024-25, all in pairs with a postponed game) and 26 of 30 (2025-26, 23 in such pairs); under our rest model the postponements made the first half less fair (in-week max 2 vs real 6 / 5); real decisions may reflect factors outside the model. **Reveal** (2025-26, w₀ = 5, 6 league-phase games not on Thursday, all Galatasaray / Fenerbahçe on Tue/Wed): real pairings with C1 planned 3 / 16, do nothing 3 / 17, 0 changes; D2/C1 draws 0–9 planned 2 / 6, do nothing max 2 in 9 of 10, draw 5 do nothing 3 / 8 → reschedule 2 / 7 with 3 changes (budget k = 0..2: 3 / 8, 3 / 7, 3 / 7); ≈ 0.4 s per scenario. Live demo: `python -m fixture_opt.cli reveal seasons/2025-26/season.yaml --from 2025-09-18 --seed 5 --budget-curve`. Optional SA step renamed 10e |
| 11a | done (2026-12-08) | `app/server/` (FastAPI 0.165.2, uvicorn 0.46.0): `create_app(web_dist)` with routers season (examples, validate, from-yaml, to-yaml), plan, reschedule + reveal, real; pydantic request/response models (weeks 1-based, raw season dicts, stateless); `InputError` and request-model errors → 422 `{issues: [{path, severity, message, hint}]}`; infeasible design / budget = 200 with `ok` False and the reason; sync endpoints (worker thread pool), `time_limit` ≤ 120 s; built client served at `/` with an index.html fallback for client routes (a Turkish "not built yet" page otherwise); `python -m app.server [--port] [--no-browser]`. Library: `api.penalty_details` (`fairness.penalty_items`: every non-zero term of P_i with rest / required / points, same helpers as `penalties`, test: Σ = P^EU and P^L on both real seasons, both penalty tables), `api.season_from_dict`, `raw_from_yaml`, `season_to_yaml`. OpenAPI: `python -m app.server.openapi [--check]` → `app/web/openapi.json` (test: up to date); `app/web/package.json` (openapi-typescript 7.13.0, typescript 5.9.3, lockfile) with `gen:types` → `src/api/schema.d.ts` and `check:types` (fails on stale types). Tests: `tests/test_app.py` (every endpoint; plan = library numbers; reveal demo 2025-26 draw 5: 3 / 8 → 2 / 7 with 3 moves; real comparison = E7 numbers; 422 paths; web fallback), import rule `app/` → `fixture_opt.api` in `test_imports.py`. httpx2 instead of httpx (Starlette's TestClient deprecates httpx) |
| 11b | done (2026-12-08), waiting for the user's OK | `docs/DESIGN.md` (principles, 6 named colours + fatigue scale with measured contrasts, type roles and scale in Barlow Semi Condensed, ASCII wireframes, interaction, review against the avoid list with every change and why, accessibility); static Plan screen in `app/web/` (Vite 8, React 19, TS strict) with real data from `python -m app.server.snapshot` (2025-26, D2, draw 5): hand-written SVG season map (weeks × match-day slots, European diamonds in midweek gutters, international-break gaps, penalty digits on the fatigue scale), team table aligned with the rows, game and team explanations from `penalty_details`, tooltips, keyboard grid; all strings in `src/strings.ts`; Playwright screenshots in `docs/design/11b/` (1440×900, 1280×800, team selected) |
| 11c | done (2026-12-08) | The four screens wired to the API in `app/web/` (TanStack Query 5.108.6: one hook per endpoint, the whole request as query key, no stale results; react-router 8.5.3: `/sezon`, `/plan`, `/takvim`, `/gercek`; Radix tabs + toggle group; shared state with the season in localStorage). **Sezon**: every field of the season file, the server's issues under the row they belong to (path match), example seasons, YAML upload/download, team rename/remove keeps all references. **Plan**: design + seed → plan, map, explanation, games of the selected week. **Takvim değişikliği**: UEFA reveal (default from date = first Thursday European date after the first break; 2025-26 draw 5: 3 / 8 → 2 / 7 with 3 moves, budget curve k = 0…3) and moving one European game of the published plan; table do nothing vs reschedule; moved games travel in the map (reduced motion: none). **Gerçek fikstür**: the five schedules (2025-26: 5 / 30, 5 / 24, 3 / 16, 3 / 22, 2 / 5 = E7), D2 draws as strip plots. Off-week (postponed) games are now drawn on their real date in the gutter. Checks: `npm run typecheck`, `npm run lint` (ESLint 10, typescript-eslint strict, react-hooks 7), `npm test` (Vitest 5.1.2, 32 unit tests of the transforms on the real 2025-26 plan), `npm run e2e` (Playwright smoke test of the four screens against the real API, both servers started by the config); screenshots `docs/design/11c/`; README: Node install, dev mode, build, run; DESIGN §5b. Issue and solver messages are the library's (English); the UI around them is Turkish |
| 11c fix | done (2026-12-08) | **English UI** (user decision, DECISIONS #37 updated): `src/strings.ts` in English (`ui`), dates "Sun 10 Aug", routes `/season`, `/plan`, `/calendar`, `/real`, explanation "Başakşehir: 3 days of rest after the European game on 7 Aug (Viking, away), 4 required: 1 point."; library messages shown as they are. **Map hierarchy**: ordinary games thin light-grey bars, penalised games full slot + 1 px, saturated fills (`#EFB23A`, `#E07B24`), digit 12 px; "break" label moved to the week-number row. **Budget chart**: step chart sized to the data, do-nothing dashed reference over the line with its label at the right end, unlimited result ringed and labelled, value after a drop below its dot, k / max / total table under it. **Stadiums** displayed in title case with Turkish casing (`titleCaseTr`; data unchanged; also in the map tooltip). DESIGN §1, §2, §3, §5b updated; screenshots `docs/design/11c-fix/`; 36 unit tests |
| 11d | done (2026-12-08) | `docs/DEMO.md` (English): setup, part 1 2025-26 (D2 draw 5: max 2 / Σ 6 on 4 teams; Fenerbahçe explained; reveal from Thu 18 Sep: 6 European games differ, published 2 / 6 → do nothing 3 / 8 → reschedule 2 / 7 with 3 changes, budget k = 0…3: 3, 3, 3, 2), part 2 synth-18-hard seed 1 (16 games differ, 6 / 35 → 9 / 44 → 5 / 35 with 7 changes, budget 9, 9, 7, 7, 6, 6, 6, 5), what to say and what you should see per step, rehearsal log, troubleshooting. `app/web/e2e/demo.spec.ts` runs the flow against `python -m app.server` (built client) and checks every quoted number; `npm run demo`. Rehearsal (Windows 11, Chromium): app time 5.9 s (plan 1.9 s, part 1 3.6 s, part 2 2.4 s); script timed at 2 min 50 s with talking, the spoken rehearsal on the presentation laptop is left to the user |
| 11d fix | done (2026-12-08) | `api.reveal`: the moved European games were paired by (team, competition, opponent, venue); without opponents those keys repeat and games were paired wrongly (a season without opponents listed 38 moved games instead of 6). Now each game is paired with its own assumed date by position (`inputs.load.assumed_europe_dates`, aligned with `season.europe`; `europe_on_weekday` uses it). The optimisation was not affected, only the displayed list. Test: 2025-26 without opponents gives the same 6 moved games as with them. `seasons/demo-2026-27/season.yaml` (fictional calendar, user-supplied) added to the app's examples and to DEMO.md as an optional part: reveal from 2026-09-15, draw 2: published 2 / 9, do nothing 3 / 10 → reschedule 2 / 7 with 2 changes (6 Galatasaray games moved; budget k = 0, 1 → 3); server test and Playwright test; `DEMO_URL` selects another server for `npm run demo` |
| 11 map fix | done (2026-12-08) | Explanatory season map (user feedback on the demo season; DESIGN §5c): league games filled = home, outlined = away (penalised away games keep a tint and a 2 px outline in their fatigue colour); H/A breaks as a Break-violet line between the two games (client count = `fixture_breaks`, unit test), table column and summary "H/A breaks"; international breaks as hatched "Intl. break" columns with a tooltip; match-day letters under every week; tooltips "Week 6 · Mon 21 Sep · home vs Göztepe · Başakşehir: no penalty" and "UECL home, Thu 23 Jul"; clicking a team expands its row into a week-by-week strip (unique short names "FEN" / "T03", H/A, day, penalty chips, breaks; Esc closes); pre-season European games side by side in a "Pre-season" column (bug: demo-2026-27 drew them on one spot); one intro sentence. New colour Break `#7A4FB0` (5.3 : 1). Unit tests 42, Playwright smoke 5 (map features on 2025-26, demo season without overlapping markers), screenshots `docs/design/11-map/` (demo-2026-27 draw 2 at 1440 and 1920); `API_PORT` for the test servers |
| 12 phase 1 | done (2026-12-08), waiting for the user's OK | DECISIONS #38 (paper in `../paper-overleaf/`, never in this repo). Tables made to fit IEEE `\columnwidth` (252 pt, estimated with Times metrics: all 16 between 165 and 247 pt): season group rows instead of a season column, two-line headers, constant columns moved to the caption (breaks: 16 in every schedule; E5 k = 0 always feasible; E7 organiser/preference violations all 0), E4 transposed; E5 legend 8 pt; figure PDFs byte-stable (no CreationDate). `tools/export_paper_assets.py`: copies tables/figures (only changed bytes, ≤ 1 MB), `--screenshots` runs `app/web/e2e/paper.spec.ts` (2025-26 D2 draw 5: plan map and reveal map, 2× scale, 209/211 kB), writes `numbers.tex` (400 macros, letters only, checked against the tables) and checks tables (environment, caption above label, `tab:` label, width) and figures (3.5 in, smallest font 5.6 pt only on math subscripts, greyscale). `main.tex` skeleton and `refs.bib` (DOIs verified via Crossref) in `../paper-overleaf/` |
| 12 phases 2-3 | done (2026-12-09), waiting for the user's OK | User decisions on phase 1: author block, code "available to the instructor on request", two more references (Tuffaha et al. 2023, Goossens et al. 2020 pp. 213-244) with the differences stated in Related Work, novelty softened to "to our knowledge", PuLP and CBC as @misc, at most 7 tables and 5 figures (E1, E2, E4, E5, E6 certification, E6 sensitivity, E7; system map, E1 box plot, E3 sorted penalties, E5 budget curve, E7 teams; E3 and the paired tests in the text), and the paper written into `../paper-staging/` until the Overleaf replica is set up again. Paper text I-VII, AI usage statement and code availability; every number from `numbers.tex` (445 macros, new: p-values, C1 solve counts and times, E7 postponed games). Tables narrowed after a real compile (E5 without n/time columns, E6 certification without n column, E6 sensitivity without worst values, E7 without breaks); header lines starting with `[` fixed (`\\{}`); captions no longer refer to tables outside the paper. `tools/check_paper_build.py` compiles a temporary copy with Tectonic 0.17.0 (pages, overfull boxes, undefined references, float pages): 8 pages, 0 overfull boxes, no undefined references (Tectonic uses XeTeX with Latin Modern, Overleaf pdfLaTeX with Times, so widths there are smaller). `tools/graphical_abstract.py` -> `graphical_abstract.pdf` (app colours and Barlow Semi Condensed) |
| 12 look | done (2026-12-09), waiting for the user's OK | The user asked for a nicer look (figures, tables, layout). Figures: Barlow Semi Condensed and the app's palette (our method Europe blue, baselines from the fatigue scale to graphite), no top/right frame; the export check now allows only palette colours instead of only greys. Fig. 1: the season map in two stacked parts (weeks 1-8, 9-17), first 8 of 18 teams, text about 1.7 times larger (`split_map` in `tools/export_paper_assets.py`). Tables: one-line captions, the explanation as a small note below the table, space before group rows, clearer E7 header. Paper text: E5 percentages listed instead of a false range, line breaks allowed in confidence intervals |
| CBC crash fix | done (2026-12-11) | Intermittent test failure (E7 quick run): CBC 2.10.3 crashed in R1 when the 5 s limit ran out while it completed the MIP start (10 of 16 runs of the saved model crashed at 5 s, none at 2 s or 20 s, none without the MIP start). `solver.solve` now retries a crashed warm-started run once with twice the limit and notes it in the log; tests simulate the crash |
| 12 review | done (2026-12-11), waiting for the user's OK | Review of the paper text, all points fixed on the user's request: equal-chance claim limited to teams of one class; no unsourced claim about manual planning; seasons named; US spelling (text, tables); notation without clashes in the paper (class q, seed s, weights ω, city count γ, shortfall δ); ℓ, c^EU, index sets 𝓕 and 𝓩 defined; rest minima stated as assumptions; Stage C model size from `SolveInfo.size` (new, variables / integers / constraints) in `numbers.tex` (`numbers_model_size`: 612 binaries, 234 continuous, 473 rows on synth-18-hard); TFF, ESPN and UEFA data sources cited; AI-like phrasing rewritten |
| 12 review 2 | done (2026-12-12), waiting for the user's OK | Second review (external tool), claims checked first. Code: `DayAssignment.reason` now names every step stopped before its optimality proof (step 1 was missed), with a test; `api.lp_bounds`. E6: LP bounds of weak vs strong for r_L ∈ {4, 5, 6, 7} (equal up to 6, strong higher at 7). Paper: E7 reveal paragraph, reason for the equal LP bounds, meaning of the capacity duals, BYE slot in big-team spacing, Fig. 1 caption |
| 12 graphical abstract | done (2026-12-13), waiting for the user's OK | Redesigned on the user's request as one A4 page that explains the project: problem (rest example), method (four steps), results (penalty per team: stress draw and real 2025-26, key numbers), what we learned; code link in the paper |
| 12 graphical abstract 2 | done (2026-12-13), waiting for the user's OK | After an outside critique: real season first, with what the model ignores; penalty points defined; the single "typical" draw replaced by the distribution over 1,000 draws including the best greedy rule; evidence for days vs draw design (9.08 / 9.11 / 4.75); legend, one box colour, shorter texts |
| 12 completeness | done (2026-12-13), waiting for the user's OK | Paper checked against MODEL, DECISIONS and EXPERIMENTS; added: postponed games in Stage C, the rules of the real seasons (big teams, Istanbul cap, shared stadium, closed days), what the tool does (input file, reasons for infeasibility, web interface). Total run time (`RunHours`) removed from the paper: not asked for, and it summed only the last runs (too low). Graphical abstract names the three hard rules |
| 10e | not started | plan written 2026-12-06 |
