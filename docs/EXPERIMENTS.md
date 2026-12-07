# Experiments

Every table and figure of the paper is produced by one script in `experiments/`, through
`fixture_opt.api` only, with fixed seeds. Raw outputs go to `results/<season>/`
(gitignored); tables to `paper/tables/*.tex`, figures to `paper/figures/*.pdf`.
Each script prints the hardware/time summary used in Section V of the paper.

Experiments E1–E6 run on **synthetic seasons** (developed first, no real-data fitting):
`synth-18` ("easy": rest penalties are rare, C1 reaches max_i P_i = 2 in every draw) and
`synth-18-hard` (stress season with more European teams, qualifiers and tighter
capacities, where rest penalties are frequent and the draw matters).
E7 compares with **real seasons** (2025-26 and 2024-25, step 10).

## Methods compared

| Name | Draw design | Match days |
| --- | --- | --- |
| D0/C0 | plain lottery | greedy (manual-like) — main baseline |
| D0/C1 | plain lottery | fairness ILP |
| D1/C1 | big-team rule only | fairness ILP |
| D2/C1 | all hard rules | fairness ILP — proposed method |
| D2/C1-sum | as above | total-penalty ILP (ablation of the fairness objective) |
| R1 | no draw | joint ILP — reference / bound |

## Metrics (from `fairness.py`)

Per schedule: max_i P_i (main), Σ_i P_i, range max − min, number of teams with P_i > 0,
components P^EU / P^L, hard-rule violations (big spacing, city cap, shared
stadium; must be 0 for D2), solve time. **Breaks** are a separate metric (per team and total; not part of P_i,
DECISIONS #26) and are reported next to the penalty metrics. Over draws: mean, median, 95th percentile,
worst, and the share of draws reaching the best known value.

## E1 — Does the method beat manual-like planning?

D0/C0 vs D2/C1 on synthetic seasons (18 teams; 3, 5 and 7 teams in Europe; 3 seeds each),
1,000 draws per setting. Output: Table (mean (worst) of the metrics), box plot of max_i P_i.

## E2 — What does each part of the draw design contribute?

D0/C1, D1/C1, D2/C1, same draws. Output: table + per-team penalty distribution plot.

**Round order check** (MODEL §5, DECISIONS #29): D2/C1 with the identity order vs all
cyclic shifts and their reversals (2 · (n − 1) = 34 orders for n = 18) on synth-18-hard,
same draws: Stage A feasibility, total breaks, mean / worst max_i P_i and mean Σ_i P_i
per order. Shows why the round order is not optimised.

## E3 — Fairness objective vs total objective

D2/C1 vs D2/C1-sum on the same draws: max, total, range, Lorenz-style plot of sorted team
penalties. Expected story: a small increase in total buys a large decrease of the worst
team's penalty.

## E4 — Price of the draw

R1 (time limit, warm start from the best D2/C1 schedule) vs the distribution of D2/C1
over 1,000 draws, same objective. Report incumbent, best bound, gap, and where the draws
fall relative to the bound. Ablation of the n − 2 break cut only if R1 keeps break variables (decided in step 8,
DECISIONS #26).

## E5 — Reschedule: fairness vs stability

Start from a published D2/C1 schedule. Perturb European dates (move a game by ±1 day,
Tue↔Wed↔Thu; 100 random scenarios per setting; last played week w₀ ∈ {3, 8, 12}).
Run reschedule with change budget k = 0, 1, 2, …, unlimited. Output: curve of max_i P_i
(and Σ P_i) vs number of changed games; share of scenarios where k = 0 is infeasible;
solve times (should be seconds → live demo).

## E6 — Sensitivity and certification

- Parameter sweeps: r_A^away ∈ {3, 4, 5}, r_L ∈ {4, 5, 6}, Monday capacity ∈ {1, 2, 3},
  city cap ∈ {cap−1, cap, cap+1}, number of teams in Europe ∈ {3, …, 7}, penalty table
  (linear vs increasing). Output: one sensitivity figure (max_i P_i vs parameter).
- Certification: LP bound and gap for each lexicographic step; weak vs strong
  linearisation (LP bound, nodes, time); Stage A ILP vs exhaustive enumeration on small
  instances; LP duals of capacity / city cap constraints as indicators.

## E7 — Real seasons

For 2025-26 and 2024-25 (step 10 data):
1. Score the real TFF first half with `score_fixture` (same metrics, hard-rule checks;
   rescheduled games listed separately).
2. Run D2/C1 (1,000 draws) and R1 on the same season input and compare with the real
   fixture.
3. Run the whole pipeline unchanged on both seasons (18 and 19 teams, BYE) — evidence
   that the tool is season-independent.

Report organiser-type rules (rest, big spacing, stadium clashes) separately from our own
preferences (day capacities, city caps), because the real organiser may not use the latter.
