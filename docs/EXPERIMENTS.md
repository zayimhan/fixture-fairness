# Experiments

Every table and figure of the paper is produced by one script in `experiments/`, through
`fixture_opt.api` only, with fixed seeds (draw k = `random.Random(k)`).

Experiments E1–E6 run on **synthetic seasons** (developed first, no real-data fitting):
`synth-18` ("easy": rest penalties are rare) and `synth-18-hard` (stress season with
more European teams, qualifiers and tighter capacities, where rest penalties are
frequent and the draw matters). E7 compares with **real seasons** (2025-26 and 2024-25,
step 10).

## Rules for every experiment script

1. **Raw results first.** A script solves and writes one CSV row per (setting, draw,
   method) to `results/<experiment>/raw.csv` (gitignored): seed, solver status, times
   and every metric. Tables (`paper/tables/*.tex`, booktabs) and figures
   (`paper/figures/*.pdf`, IEEE single-column width 3.5 in, in the app's font and colours
   with one colour per method (`METHOD_COLOR` in `experiments/common.py`), and still
   readable in grayscale through line styles and markers) are
   made from the raw CSV by a separate `report` function, without re-solving
   (`--report-only`). The generated `paper/tables/` and `paper/figures/` are committed
   (small; the paper is built from the repo), `results/` is not.
2. **Resumable and parallel.** A rerun skips rows already in raw.csv; rows are appended
   as they finish. `--workers N` runs draws in N processes (one CBC process each).
3. **Quick mode.** `--quick` (a few draws, short time limits) runs in under a minute; the
   test suite runs every script in quick mode into a temp dir and checks that the tables
   and figures are produced. Full runs are started by the user; every script prints an
   estimate of the full run time at start.
4. **Paired statistics.** Methods are compared on the same draw seeds. Every "D2/C1 vs
   X" comparison reports the paired mean difference of max_i P_i with a 95 % percentile
   bootstrap CI (10,000 resamples, seed 0) and the two-sided Wilcoxon signed-rank
   p-value (scipy, pinned in `requirements.txt`; zero differences dropped), plus the
   shares of draws where D2/C1 is lower / equal / higher.
5. **Provenance.** `results/<experiment>/summary.json` records machine, Python, PuLP,
   git commit, arguments and total time (Section V of the paper).

Full run of one experiment (example):

```bash
python -m experiments.e1_manual_vs_method --workers 4
python -m experiments.e1_manual_vs_method --report-only
```

## Methods compared

| Name | Draw design | Match days |
| --- | --- | --- |
| D0/C0 | plain lottery | greedy in fixture order (today's manual practice) |
| D2/C0 | all hard rules | greedy in fixture order |
| D2/C0-prio | all hard rules | greedy, constrained games first (careful planner) |
| D2/C0-fair | all hard rules | greedy, constrained games first, day keeping the worse-off team lowest (fairness-aware planner) — strongest baseline |
| D0/C1 | plain lottery | fairness ILP |
| D1/C1 | big-team rule only | fairness ILP |
| D2/C1 | all hard rules | fairness ILP — **proposed method** |
| D2/C1-sum | all hard rules | total-penalty ILP (ablation of the fairness objective) |
| R1 | no draw | joint ILP — reference / bound (MODEL §9) |

The draw is not optimised for fairness (DECISIONS #29): every design uses the identity
round order. Stage C uses the weak linearisation (DECISIONS #28) unless stated. The
greedy rules are in MODEL §7.

## Metrics (from `fairness.py`)

Per schedule: max_i P_i (main), Σ_i P_i, range max − min, number of teams with P_i > 0,
components ΣP^EU / ΣP^L, hard-rule violations (big spacing, city cap, shared stadium,
same-date; must be 0 for D2), solve time and status. P_i is the **rest penalty only**
(P^EU + P^L); **breaks** are a separate metric (per team and total, DECISIONS #26) and
are reported next to the penalty metrics. Over draws: mean, median, 95th percentile,
worst, and the share of draws reaching the best known value.

## E1 — Does the method beat manual-like planning? (step 9a)

D0/C0, D2/C0, D2/C0-prio, D2/C0-fair vs D2/C1 on the same draw seeds, 1,000 draws each
on synth-18 and synth-18-hard. Sweep over the number of European teams m ∈ {3, …, 7}
(synth-18-hard with the first m of its competitions, season seeds 1–3), 200 draws per
setting. Output: table (mean (worst) of the metrics), paired table (D2/C1 vs each
baseline, rule 4), box plot of max_i P_i per method, mean max_i P_i vs m.

Story: today's practice (C0 in fixture order) is far off; a smart planner (C0-prio)
gets close on the total Σ_i P_i but not on the worst-off team; a fairness-aware planner
(C0-fair) gets close on average, yet C1 is never worse on max_i P_i, is strictly better
in a large share of the draws and has a lower total — and C1 *proves* its max_i P_i is
the best possible for the drawn fixture, which no greedy rule can.

## E2 — What does each part of the draw design contribute? (step 9a)

D0/C1, D1/C1, D2/C1 on the same draw seeds, 1,000 draws each on both seasons. Output:
table (fairness metrics and hard-rule violations: the rules D2 guarantees and what they
cost in fairness), paired table (D2 vs D0 and D1, rule 4) + distribution of the
per-team penalties on synth-18-hard.

**Round order check** (MODEL §5, DECISIONS #29): D2/C1 with the identity order vs all
cyclic shifts and their reversals (2 · (n − 1) = 34 orders for n = 18) on synth-18-hard,
200 draws each: Stage A feasibility, total breaks, mean / worst max_i P_i and mean
Σ_i P_i per order; the figure shows each mean with its 95 % bootstrap CI on an axis from
0, so differences of about 0.1 are not exaggerated. Shows why the round order is not
optimised.

## E3 — Fairness objective vs total objective (step 9b)

`experiments/e3_lexicographic.py`. D2/C1 vs D2/C1-sum on the same draws (1,000 per
season, synth-18 and synth-18-hard), with D2/C0-fair (the strongest greedy) as a
reference. Output: table (max mean (worst), p95, Σ_i P_i, teams sharing the max (the
range equals the max: some team always has P_i = 0), teams with P_i > 0,
Σ P^L), paired table (D2/C1 vs C1-sum and vs C0-fair, on max_i P_i and on Σ_i P_i,
rule 4) and a sorted-penalty figure on synth-18-hard: mean penalty of the k-th worst-off
team and the Lorenz-style share of Σ_i P_i carried by the k worst-off teams. Expected
story: a small increase in total buys a decrease of the worst team's penalty.
Result (6,000 rows, 4 workers, ≈ 9.5 min): on synth-18-hard D2/C1 has mean max 4.75
(worst 6) vs C1-sum 6.58 (11) and C0-fair 5.22 (7); Σ_i P_i is 25.23 vs 25.21 (equal in
98.6 % of draws) and 27.61. Paired D2/C1 − C1-sum: Δ max −1.83 [−1.90, −1.76], Δ Σ
+0.01 [0.01, 0.02]; vs C0-fair Δ Σ −2.38 [−2.48, −2.29]. On synth-18 Δ max −0.65 at
Δ Σ 0.00. Fairness first is almost free in total; C1-sum piles the penalty onto 1–2
teams (1.36 teams at the max vs 3.85 for C1).

## E4 — Price of the draw (step 9b)

`experiments/e4_reference.py`. Per season, 1,000 D2/C1 draws, then R1 warm-started from
the best draw (min max_i P_i, then min Σ_i P_i), `--r1-limit` seconds per lexicographic
step (default 1,800 = 30 min; R1 runs in the main process after the draws; the script
prints the expected wall time, ≈ 1 h). Seasons: synth-18-hard (R1 not expected to be
proven; its bound is what counts) and the 8-team hard variant of step 8 (4 European
teams, one game per match day, 2 qualifier midweeks), where R1 is proven optimal.
Report: R1 incumbent, best bound and gap per step; the share of draws whose max_i P_i is
at the proven lower bound ⌈bound⌉, one above, two or more above; the mean Σ_i P_i of the
draws that reach R1's max_i P_i vs R1's total. R1 keeps the template's break structure
(DECISIONS #31), so its bound holds for every draw; no break-cut ablation.
Result (8 workers, R1 1,800 s per step, ≈ 60 min): synth-8-hard R1 proven (1, 1) in
< 1 s per step, equal to the best draw; 64.9 % of the draws reach max 1, 30.4 % max 2,
4.7 % max 3. synth-18-hard: step 1 time limit, incumbent 4 = warm start (draw 452,
(4, 19)), bound 3 (gap 0.25); step 2 incumbent 19, bound 12. Two separate claims:

- (a) **Best draw.** The best of 1,000 draws equals R1's incumbent (max 4); with R1's
  bound 3, the price of the *best* draw is at most 1 point of max_i P_i.
- (b) **Typical draw** — the main statement of the paper, because the league plays the
  fixture that is actually drawn, not the best of 1,000. A D2/C1 draw has mean max_i P_i
  4.75: on average 0.75 above the best known solution (4) and at most 1.75 above the
  bound (3). Only 25.3 % of the draws reach 4, 74.7 % are at 5 or 6, none at 3.

The 3–4 gap cannot be closed with a simple per-team bound (each team alone on its own
allowed days, ignoring opponents and capacities): it is 0 for every team on
synth-18-hard (checked on 20 D2 draws), so the bound 3 comes from the interaction of
teams through pairings and capacities.

## E5 — Reschedule: fairness vs stability (step 9c)

`experiments/e5_reschedule.py`. Published schedules: D2/C1 of synth-18-hard, draws 0–9.
Reschedule order min Z → min changed games → min Σ P (DECISIONS #30).

- **A — one game moves:** after w₀ ∈ {3, 8, 12} played weeks one European game after
  week w₀ moves by one day (Tue → Wed, Thu → Wed, Wed → Tue or Thu; venue unchanged).
  100 scenarios per w₀; scenario j uses published draw j mod 10 and
  `random.Random(100000 + 1000 w₀ + j)`.
- **B — "UEFA reveal":** the schedule is planned with every league-phase European game on
  the Thursday of its midweek (qualifier midweeks unchanged); then the season's real days
  are revealed at once (UCL Thu → Tue: 16 games move by 2 days); w₀ = the last week
  before the first league-phase game (6 on synth-18-hard). One scenario per published
  draw.

Per scenario: "do nothing" (published days under the new calendar), the unlimited
reschedule (changes, max_i P_i, Σ_i P_i, time) and the budget curve k = 0, 1, … below
the unlimited number of changes (at that number the budget result equals the unlimited
one). Output: main table (do nothing vs reschedule, changes, share improved, share with
k = 0 infeasible, time), budget table (share infeasible, mean max and Σ per k) and the
figure mean max_i P_i vs k, one curve per w₀ (and one for B) with the do-nothing level
dashed.

Result (8 workers, 26 s, every solve proven optimal, no hard violation): **A** a one-day
move rarely matters — do nothing keeps mean max 4.76–4.79 (Σ ≈ 25.2), the reschedule
lowers max_i P_i in only 4–6 % of the scenarios (mean 0.2 changes, at most 8), k = 0 is
never infeasible, ≈ 0.3 s per reschedule (max 0.9 s). **B** the reveal hurts: do nothing
7.90 / Σ 40.8, the unlimited reschedule 5.00 / Σ 32.2 with 8.1 changes on average (5–12),
improved in 10 of 10; the curve falls steadily (k = 2: 6.6, k = 4: 6.3, k = 6: 5.7,
k = 10: 5.2). For comparison, planning the same fixtures with the real days known (E1,
draws 0–9) gives 4.70 / Σ 25.2: the reschedule recovers the worst team almost fully,
the total only partly (weeks 1–6 are already played).

## E6 — Sensitivity and certification (step 9c)

`experiments/e6_sensitivity.py`.

- **Sensitivity** on synth-18-hard, 200 D2 draws per setting, D2/C1 and D2/C0-fair, one
  parameter at a time: r_A^away ∈ {3, 4, 5}, r_L ∈ {4, 5, 6}, Monday capacity ∈ {1, 2, 3},
  city cap ∈ {3, 4, 5} (default 4), penalty table φ increasing k(k+1)/2 vs linear k
  (`Params.penalty_table`). Rest days and φ go in through `api.Params` (not user input,
  DECISIONS #9); capacities and the city cap through `synth_season` overrides. City cap 3
  makes the D2 design infeasible ("cap 3 is too small, 4 would work"): skipped, reported.
  Output: table (mean (worst) max_i P_i of both methods, mean Σ, paired Δ max with CI and
  p) and a small-multiples figure (mean max_i P_i with 95 % CI per parameter value).
- **Certification** (MODEL §10), one table in four blocks: (a) share of draws whose Z* is
  certified by ⌈LP⌉ = Z*, weak and strong LP, 200 draws each of synth-18 and
  synth-18-hard; (b) C1 weak vs strong on 50 synth-18-hard draws (LP bound, step 1 nodes
  and time, total C1 time); (c) Stage A ILP vs enumeration of all feasible layouts on
  synth-8, D1 and D2, 100 weight vectors each (LP gap); (d) summed LP duals of the day
  capacities (step 1 relaxation) vs the integer change of Z* and Σ P after C_d + 1, 20
  synth-18-hard draws (indicator only). In addition (text only, `numbers.tex`): step 1 LP
  bounds of both linearisations for r_L ∈ {4, 5, 6, 7}, 50 synth-18-hard draws.

Result (8 workers, 196 s; 4,780 rows). **Sensitivity** (C1 vs C0-fair, mean max (worst),
paired Δ max, all p < 10⁻⁴): default 4.71 (6) vs 5.21 (7), Δ −0.49; r_A^away 3 / 5:
1.66 vs 1.85 (Δ −0.20) / 14.19 vs 15.13 (Δ −0.95); r_L 4 = default (league rest never
binds below 5), r_L 6: 4.88 vs 6.14 (Δ −1.27, Σ 30.4 vs 49.2); Monday capacity 2 / 3:
2.38 vs 2.74 / 2.16 vs 2.25; city cap 5: 4.78 vs 5.25, city cap 3: D2 infeasible; φ
linear: 4.71 vs 5.13. C1 is better in every setting, and the gap grows when rest is
scarcer (r_A^away 5, r_L 6). **Certification:** ⌈LP⌉ = Z* in 100 % of 200 + 200 draws
(weak = strong LP bound, mean 0.80 / 4.32); C1 needs 0 branch-and-bound nodes, weak 0.24 s
vs strong 1.84 s per draw (same LP bound; mean LP weak / strong for r_L 4: 4.31 / 4.31,
5: 4.31 / 4.31, 6: 4.43 / 4.43, 7: 5.06 / 6.37, strong higher in 100 % of 50 draws); Stage A ILP = enumeration in 100 % (D1 8, D2
38 layouts, max LP gap 0.39 / 0.60); capacity +1: Fri and Sat duals 0 and no integer
change, Sun dual −1.23 (Z* −0.70, lower in 70 %), Mon dual −3.15 (Z* −2.20, lower in
100 %, Σ −12.3) — the duals rank the days correctly but overstate Sun.

## E7 — Real seasons (step 10c)

`experiments/e7_real.py`. Seasons 2024-25 (19 teams, BYE) and 2025-26 (18 teams), the
season files of step 10b; the same code and file format for both (evidence of season
independence). Per season:

1. **real**: the real TFF first half scored with `api.score_fixture` (rest penalties
   from the real dates, breaks, hard-rule checks, off-week games listed).
2. **Same pairings, new days**: the real fixture with only the match days re-assigned,
   C0-fair and C1, postponed games fixed to their real dates. The season capacities are
   the maxima per weekday over all weeks (2025-26: Fri 2, Sat 5, Sun 4, Mon 3 = 14 slots
   for 9 games), so this has more freedom than the TFF had in any single week; hence
   also **C1 with the real slots** (real/C1-sameslots, step 10d): in every week exactly
   the real number of games per day (`api.same_slots` → `week_capacities`, DECISIONS
   #36). Plus **C1 with the postponed games played in their own week**
   (`postponed=False`), which shows what the postponements cost under our rest model and
   is the setting of a new draw.
3. **D2/C1**, 1,000 draws (a new draw ignores the postponed list, DECISIONS #32), then
   **R1** warm-started from the best draw, `--r1-limit` seconds per step (default 1,800;
   R1 ignores the postponed list too).
4. **Reveal on the real calendar** (2025-26, step 10d). The collected data (10a) holds
   the final European dates only, with no record of a changed date, so there is no real
   date-change scenario. Instead, the UEFA reveal of E5-B on the real calendar
   (`api.reveal`): plan with every league-phase European game on the Thursday of its
   week (venue kept), reveal the real days (`europe.csv`) after w₀ = the weeks played
   before the first league-phase game (2025-09-18, w₀ = 5), reschedule. Published
   schedules: the real pairings with C1 days (postponed games fixed) and D2/C1 draws
   0–9. Reported like E5-B: do nothing, unlimited reschedule (changes, max, Σ), budget
   curve. The same scenario is the CLI command `reveal` (live demo, README).

Hard rules are reported in two groups: organiser-type rules (one game per team and date
or week, league game on a European date, stadium clash, big-team spacing) and our own
preferences (day capacities incl. closed days, city-group home cap). The preferences are
taken from the real fixtures (capacities and city cap = their maxima, DECISIONS #35), so
the real fixtures meet them by construction. Output: `e7_main.tex` (all schedules per
season, share of draws below / equal to / above the real max_i P_i), `e7_real.tex`
(off-week games), `e7_reveal.tex` (reveal scenario), `e7_draws.pdf` (draw distribution
with the real fixture, the real pairings with C1 days (season / real slots / postponed
games in their week) and R1's bound), `e7_teams.pdf` (sorted P_i per team).

**Results** (full run, commit f4d1035 + 10c code, 10 workers; draws ≈ 3 min, R1 1,800 s
per step, ≈ 60 min in total; same-slots and reveal rows added in 10d, < 1 min; every C1
solve proven optimal), max_i P_i / Σ_i P_i:

| schedule | 2024-25 (19 teams) | 2025-26 (18 teams) |
|---|---|---|
| real (TFF) | 6 / 18 | 5 / 30 |
| real pairings, C0-fair days | 4 / 17 | 5 / 24 |
| real pairings, C1 days | 4 / 17 | 3 / 16 |
| same, real games per day and week | 4 / 17 | 3 / 22 |
| same, postponed games in their week | 2 / 6 | 2 / 5 |
| D2/C1, 1,000 draws | 2.06 (2–3) / 6.8 | 2.00 (2–2) / 5.3 |
| R1 | 2 (bound 1) / 4 (bound 3) | 2 (proven) / 5 (proven) |

* Both real fixtures break no organiser-type rule and no preference; the only notes are
  the postponed games (3 in 2024-25, 6 in 2025-26, `e7_real.tex`), each involving a club
  in a UEFA qualifier or play-off.
* The postponements were not forced by our rules: with the postponed list removed, no
  game of either real fixture has zero allowed days (every game keeps ≥ 3 allowed days).
* Most of the real penalty is league rest around these midweek games: league rest is
  14 of 18 points in 2024-25 (all 14 in rest pairs that contain a postponed game) and
  26 of 30 in 2025-26 (23 in such pairs). Under our rest model the postponements made the
  first half less fair: with the same pairings played in their own week the worst team
  has 2 points instead of 6 (2024-25) and 5 (2025-26). The real decisions may reflect
  factors outside the model (club requests, travel, UEFA scheduling); the comparison
  says what they cost in rest, not that they were wrong.
* Keeping the real pairings and the real postponement dates, C1 lowers the worst team's
  penalty 6 → 4 and 5 → 3 (C0-fair: 6 → 4, 5 → 5). With exactly the real number of
  games per day and week the max is the same (4 and 3; Σ 17 and 22), so the gain does not
  come from the extra slots of the season capacities.
* Every one of the 1,000 D2/C1 draws has a lower max than the real fixture (2024-25:
  93.7 % at 2, 6.3 % at 3; 2025-26: all at 2), at ≈ 0.3 s of Stage C per draw.
* R1: 2025-26 proven optimal in ≈ 5 s, (2, 5) = the best draw, so the price of the draw
  is 0 there; 2024-25 hit the time limit in both steps (23,940 binaries): the warm
  start (draw 30, (2, 4)) was not improved and the bounds are 1 / 3, so a draw's max 2
  is at most 1 above any fixture with the same rules.
* Reveal (2025-26, `e7_reveal.tex`): 6 league-phase games are on another day than the
  assumed Thursday (Fenerbahçe once on Wednesday, Galatasaray five times on Tuesday or
  Wednesday). Real pairings with C1 days: planned 3 / 16, do nothing 3 / 17, no change
  helps (0 changes). D2/C1 draws 0–9 (planned max 2, Σ 6): do nothing keeps max 2 in 9
  of 10 (Σ +0 or +1); draw 5 goes to 3 / 8 and the reschedule brings it back to 2 / 7
  with 3 changed games (budget k = 0, 1, 2: 3 / 8, 3 / 7, 3 / 7). No published day
  becomes forbidden (0 hard violations when doing nothing). Planning on Thursday is
  therefore cheap on this calendar; the reschedule repairs the one draw where the
  revealed days raise the worst team's penalty. ≈ 0.4 s per scenario (≤ 1.1 s with
  the budget curve).
* The pipeline runs unchanged on 19 teams (BYE) and 18 teams.
