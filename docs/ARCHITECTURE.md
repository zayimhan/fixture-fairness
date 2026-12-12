# Architecture

Goals: the model is easy to follow in the code, every user input enters through one
validated schema, and the UI (`app/`: FastAPI + React, DECISIONS #37) is attached without
changing the library.

## 1. Layout

```
fixture-fairness/
  fixture_opt/                 # the library — league- and season-independent
    __init__.py
    domain.py                  # frozen dataclasses: Team, Season, Game, Fixture, Schedule, ...
    params.py                  # fixed parameters: rest days, penalty table φ (breaks are not a penalty, DECISIONS #26)
    inputs/
      schema.py                # pydantic models of the season file (docs/INPUT_SCHEMA.md)
      load.py                  # YAML/JSON -> schema -> validated Season; Season -> YAML
      issues.py                # Issue(path, severity, message, hint) collected by validation
      published.py             # published plan JSON (`plan --json`) -> (Season, Schedule)
    template.py                # circle template, round orders, breaks, complements
    classes.py                 # team classes, S_2 pairs, S_3 stadiums, BYE padding
    calendar.py                # date(w,d), European rest costs c^EU, league rest costs ℓ(d,d')
    fairness.py                # THE penalty function P_i (MODEL §2) + FairnessReport
    solver.py                  # the only place that calls PuLP/CBC: runs CBC in its temp dir (relative
                               # names → working MIP start on Windows), status/bound/gap/nodes from the log
    draw/
      design_ilp.py            # Stage A ILP (MODEL §4)
      enumerate.py             # exhaustive Stage A check for small instances
      diagnose.py              # why Stage A is infeasible
      lottery.py               # Stage B draw (MODEL §6)
    days/
      greedy.py                # C0, C0-prio, C0-fair (MODEL §7)
      ilp.py                   # C1 and C1-sum, weak/strong linearisation (MODEL §7)
      reschedule.py            # MODEL §8
    reference.py               # R1 no-draw model (MODEL §9)
    certify.py                 # LP bounds, enumeration checks, duals (MODEL §10)
    synth.py                   # synthetic season generator (pure: returns a Season; its CLI writes the file via inputs/load.py)
    api.py                     # public facade — see section 3
    cli.py                     # command line on top of api.py
  experiments/                 # one script per experiment (docs/EXPERIMENTS.md); use api.py
  tools/                       # real-data collection (stdlib, `python -I`): collect_common.py,
                               # collect_<season>/config.json, season_yaml.py (season.yaml
                               # from the verified csv files + the modelling decisions);
                               # export_paper_assets.py (tables, figures, map screenshots and
                               # numbers.tex into ../paper-overleaf/, DECISIONS #38);
                               # check_paper_build.py (compile in a temp copy);
                               # graphical_abstract.py
  seasons/                     # season input folders (synthetic, real, fictional demo-2026-27)
  results/                     # generated, gitignored
  paper/                       # tables/*.tex and figures/*.pdf written by experiments/
  tests/
  app/                         # UI (step 11, DECISIONS #37); imports fixture_opt.api only
    server/                    # FastAPI: main.py (create_app, serves web/dist at /),
                               # models.py (request/response models = OpenAPI schema),
                               # convert.py (api results -> models, weeks 1-based),
                               # errors.py (InputError / bad request -> 422 + issues),
                               # routers/ season, plan, reschedule (+ reveal), real;
                               # openapi.py writes web/openapi.json; __main__ runs it
    web/                       # Vite + React + TypeScript client (section 3, "Web client");
                               # openapi.json and the generated types src/api/schema.d.ts
  docs/
```

Dependency direction (no cycles, enforced by a test that inspects imports):

```
domain, params  <-  inputs, template, classes, calendar  <-  fairness, solver
                <-  draw/*, days/*, reference, certify, synth  <-  api  <-  cli, experiments, app
```

## 2. Architecture rules

1. **Single definition of penalty.** `fairness.py` computes P_i from a dated schedule.
   Models build their objective from the same cost helpers in `calendar.py`
   (`eu_cost`, `league_rest_cost`), and tests assert
   `model objective == fairness.penalties(...)` on every solved test instance.
2. **Pure stages.** Every stage is a function `inputs -> result dataclass`. No file I/O,
   printing or global state inside `fixture_opt/` except `inputs/load.py` (reading the
   season file) and `solver.py` (solver log files in a temp dir it manages).
3. **Explicit randomness.** Functions that use randomness take a `seed: int` or a
   `random.Random`; draw k always uses `random.Random(k)`.
4. **One solver wrapper.** `solver.solve(problem, time_limit, warm_start, msg) -> SolveInfo`
   with `status`, `proven_optimal`, `objective`, `best_bound`, `gap`, `seconds`,
   `nodes`, `log_path`. Known pitfalls from the earlier attempt:
   - PuLP reports "Optimal" even when CBC stops on the time limit → read the true result,
     bound and gap from the CBC log.
   - On Windows CBC printed `opening mipstart file .\C:\...` and silently ignored the warm
     start (absolute path prefixed with `.\`). The wrapper must make the warm start work
     (e.g. run CBC with relative file names in its own temp dir) and a test must prove it
     is used (first incumbent = warm-start objective).
   - The bundled CBC 2.10.3 hung with `-threads 1`; pass `threads` only when > 1.
   - The bundled CBC 2.10.3 can crash (access violation, exit code 0xC0000005) when
     the time limit runs out while it completes a MIP start; the moment depends on the
     machine's load. A warm-started solve with a time limit that crashes is run once more
     with twice the limit, and the log says so (seen with R1's 5 s limit in quick runs).
5. **Results are data.** Every result dataclass has `to_dict()` (JSON-safe: dates as ISO
   strings) so the CLI, experiments and UI can store or show it.
6. **Errors are explained.** Invalid input → list of `Issue`s, never a stack trace.
   Infeasible model → `Infeasible` result with the `diagnose` explanation.
7. **Small, documented functions.** Each model function's docstring lists its variables,
   constraints and objective in `docs/MODEL.md` notation and cites the section.

## 3. Public API (`fixture_opt/api.py`)

The contract used by experiments, the CLI and the future UI. Signatures may gain optional
keyword arguments; existing ones do not change without updating this document.

```python
load_season(path) -> Season                        # raises InputError(issues)
validate(raw: dict) -> list[Issue]                 # for the UI: check before saving
validate_file(path) -> list[Issue]                 # also reports unreadable / bad YAML

design_draw(season, design="D2", order=None) -> DrawDesign
    # D0 | D1 | D2; contains rules, round order (identity, DECISIONS #29), classes, Stage A
    # feasibility (solve info); the slot layout itself is drawn per draw (DECISIONS #25)
run_draw(season, design, draw_seed) -> Fixture     # random layout (Stage A) + lottery (Stage B)
assign_days(season, fixture, method="C1", linearisation="weak",
            time_limit=60, params=None, postponed=True) -> DayAssignment
                                                   # C0[-prio|-fair] | C1 | C1-sum;
                                                   # .schedule, z_star, total, steps (status,
                                                   # objective, seconds, nodes), feasible/reason;
                                                   # postponed games fixed to their dates
                                                   # (postponed=False: ignored, for new draws)
without_postponed(season) -> Season                # the season without its postponed list
evaluate(season, schedule, params=None) -> FairnessReport   # per-team P_i and components,
                                                   # max, total, breaks, hard-rule checks
load_published(path) -> (Season, Schedule)       # JSON of `plan --json` / `reschedule --json`
move_europe_game(season, team, old_date, new_date) -> Season   # validated new season
europe_on_weekday(season, first_date, day="Thu") -> Season     # European games from a
                                                   # date assumed on one weekday (planning)
played_weeks_before(season, date) -> int           # w₀: weeks whose last match day < date
reveal(season, first_date, day="Thu", fixture=None, draw_seed=0, max_changes=None,
       budget_curve=False, time_limit=60) -> RevealResult
    # plan on the assumed days (D2/C1 draw, or C1 days for `fixture`), reveal the real
    # days after w₀ weeks, reschedule: moved European games, planned / do-nothing
    # reports, RescheduleResult, budget curve (E5-B, E7, CLI `reveal`)
same_slots(season, schedule) -> Season             # week_capacities = the schedule's games
                                                   # per day and week (E7 same-slots)
reschedule(season_new, published: Schedule, last_played_week, max_changes=None,
           season_published=None, linearisation="weak", time_limit=60) -> RescheduleResult
    # MODEL §8: new schedule, moves (game, old, new), Z*, Σ P, changes, steps, reason;
    # InputError if `published` does not fit or a played week's European games changed
plan(season, design="D2", draw_seed=0, method="C1", linearisation="weak",
     time_limit=60, params=None) -> PlanResult     # A -> B -> C in one call; ok, message,
                                                   # fixture, assignment, report, diagnosis;
                                                   # a new draw ignores the postponed list
solve_reference(season, time_limit=600, warm_start=None) -> ReferenceResult
    # R1 (MODEL §9): schedule, Z*, Σ P, model size, per step incumbent / bound / gap /
    # proven / warm start used; odd n with BYE as a template team (MODEL §9)
certify_days(season, fixture, params=None) -> dict          # MODEL §10 (a): Z*, LP bounds
lp_bounds(season, fixture, params=None) -> dict             # MODEL §10 (a): LP bounds only
                                                   # weak/strong, ⌈LP⌉ = Z* certified
certify_draw(season, design="D2", ks=range(5)) -> list[dict] # §10 (b): LP / ILP / enumerated
capacity_duals(season, fixture, linearisation="weak", params=None) -> list[dict]
    # §10 (c): per match day the summed LP dual and (Z*, Σ P) with C_d and C_d + 1
# params: a Params (rest days, penalty table "increasing" | "linear"); default
# DEFAULT_PARAMS; varied only in the sensitivity analysis (DECISIONS #9)
synth_params(preset) -> SynthParams                # synthetic presets (experiments)
synth_season(preset, **overrides) -> Season       # e.g. competitions, europe_big, seed
real_schedule(season, rows) -> Schedule            # rows {week (1-based), date, home, away}
load_real_fixture(season, path) -> Schedule        # real_fixture.csv; InputError per bad row
score_fixture(season, rows, params=None) -> FairnessReport   # a real fixture, same metrics
penalty_details(season, schedule, params=None) -> tuple[PenaltyItem, ...]
    # every non-zero term of P_i: team, game, kind (eu_after | eu_before | league),
    # other date, rest, required, points; same helpers as `evaluate` (UI explanations)
season_from_dict(raw) -> Season                    # raises InputError(issues) (UI input)
raw_from_yaml(text) -> dict                        # uploaded YAML -> raw dict, unvalidated
season_to_yaml(season) -> str                      # download as a season file
```

### HTTP API (`app/server`, step 11a)

Stateless: every request carries the raw season dict (and, for a reschedule, the
published games); nothing is stored on the server. Weeks are 1-based. Invalid input →
422 `{issues: [{path, severity, message, hint}]}` (library issues and request-model
errors alike); an infeasible design or budget is a normal result with a message. Sync
endpoints, so solves run in FastAPI's worker thread pool; `time_limit` ≤ 120 s per step.

| Endpoint | Does |
| --- | --- |
| `GET /api/season/examples`, `GET /api/season/examples/{name}` | shipped seasons (raw dict + real fixture rows) |
| `POST /api/season/validate` | all issues (200), normalised season if no error |
| `POST /api/season/from-yaml`, `POST /api/season/to-yaml` | upload / download the season file |
| `POST /api/plan` | `api.plan`: games with day, report with per-team P_i and the terms (`penalty_details`), solve steps |
| `POST /api/reschedule` | published games + played weeks (+ moved European game / new season, budget) → moves, do nothing vs new schedule |
| `POST /api/reveal` | `api.reveal` (draw seed or real pairings), budget curve |
| `POST /api/real` | real fixture vs same pairings (C0-fair, C1, real slots, in-week) vs `draws` D2/C1 draws |

The OpenAPI schema is written to `app/web/openapi.json` (`python -m app.server.openapi`;
a test fails if it is stale) and turned into TypeScript types (`npm run gen:types`;
`npm run check:types` fails if they are stale).

### Web client (`app/web`, steps 11b–11c)

Vite + React 19 + TypeScript (strict, `noUncheckedIndexedAccess`,
`exactOptionalPropertyTypes`), TanStack Query, react-router, Radix primitives (tabs,
toggle group) styled in `styles.css`; no UI kit, no chart library (hand-written SVG).
Design: `docs/DESIGN.md`.

| Folder / file | Holds |
| --- | --- |
| `src/api/` | `schema.d.ts` (generated), `types.ts` (names + `SeasonDict`), `client.ts` (fetch, `ApiError` with the 422 issues), `hooks.ts` (one TanStack Query hook per endpoint; the query key is the whole request, results never go stale, solver calls survive leaving a screen) |
| `src/state/store.tsx` | shared state: the loaded season (+ real fixture, kept in localStorage), plan controls, last calendar / real requests |
| `src/season/` | `edit.ts` (normalise a season dict, rename/remove a team with its references, issues ↔ field paths, date helpers, stadium title case), `SeasonScreen.tsx` (editor of every field) |
| `src/plan/` | `transform.ts` (season + games + report → map rows, week games, moved games), `layout.ts` (map geometry), `explain.ts` (penalty terms → sentences), `SeasonMap.tsx` (the SVG map), `MapPanel.tsx` (map + legend + explanation + week games), `PlanScreen.tsx` |
| `src/calendar/` | `CalendarScreen.tsx` (UEFA reveal, move one European game), `Outcome.tsx` (do nothing vs reschedule, moved games), `BudgetChart.tsx` |
| `src/real/` | `RealScreen.tsx` (real fixture vs same pairings vs draws), `DrawStrip.tsx`, `stats.ts` |
| `src/strings.ts` | every UI string (English) and date format (DECISIONS #37) |
| `src/**/*.test.ts` | Vitest unit tests of the pure transforms (on the real 2025-26 plan, `src/data/plan-2025-26-d2-5.json`, written by `python -m app.server.snapshot`) |
| `e2e/` | Playwright: `smoke.spec.ts` (four screens against the real API), `screens.spec.ts` (screenshots, `docs/design/11-map/`; `API_PORT` selects the API server's port), `demo.spec.ts` (the flow of `docs/DEMO.md` against the built client on :8000, every quoted number checked; `npm run demo`) |

Routes: `/season`, `/plan`, `/calendar`, `/real` (the server returns `index.html` for
them). The client never computes a penalty: every number on screen comes from an API
response, so it agrees with `fixture_opt.fairness`.

## 4. Main data types (`domain.py`)

| Type | Fields (main) |
| --- | --- |
| `Team` | name, stadium |
| `EuropeGame` | team, date, venue, competition, opponent |
| `ClosedDay` | week, day, note: no league games on that day in that week |
| `PostponedGame` | home, away, week, date, note: a game of the published fixture played on a fixed date between weeks |
| `Season` | name, teams, big_teams, city_groups, match_days (day, capacity), weeks, europe, closed, postponed, week_capacities; helpers `date(w, d)`, `capacity(day, week=None)` (C_{wd}: 0 on a closed day, else the week capacity, else C_d), `postponed_date(game)`, `n`, `n_weeks` |
| `Game` | week, home, away |
| `Fixture` | games per week (no days), the draw seed and design that produced it |
| `Schedule` | fixture + **date** of every game (penalties use dates only, so real fixtures with postponed games fit); `Schedule.from_days(season, fixture, days)` for model schedules; helper `date_of(game)` |
| `PenaltyItem` | team, game, date, kind (eu_after / eu_before / league), other date, rest, required, points: one term of P_i |
| `FairnessReport` | per team `TeamPenalty` (P^EU, P^L, total); breaks per team and `total_breaks` (separate metric); max, total, teams with P > 0, `Violation`s (hard rules + informational `off_week`), `feasible`, lexicographic `key()` |

## 5. Tests (`tests/`)

- unit tests per module; hand-computed penalty examples for `fairness.py`;
- property tests over many seeds: every D1/D2 draw satisfies the hard rules;
- model–metric consistency: objective of C1 / reschedule / R1 equals `fairness`;
- template properties for every even n in 4..30;
- solver wrapper: time-limit status, gap parsing, warm start used;
- import-direction test (section 1), including `app/` → `fixture_opt.api` only;
- HTTP API with FastAPI's TestClient (`tests/test_app.py`): every endpoint, 422 format,
  OpenAPI file up to date;
- end-to-end on a small synthetic season through `api.plan`.
