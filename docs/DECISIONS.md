# Decisions and rationale

Taken with the user on 2026-12-06 when the project was re-planned from scratch. Useful for
the Introduction, Method and Discussion of the paper. Do not re-open without asking the
user.

| # | Topic | Decision | Why |
| --- | --- | --- | --- |
| 1 | Topic | Süper Lig fixture, but a league- and season-independent tool | user choice; generality makes it a "configurable constraint-based scheduling tool" (computer-engineering framing) |
| 2 | Earlier attempt | `../superlig-fixture-opt` kept only as a reference | restart with a planned architecture; reuse ideas and verified 2025-26 data |
| 3 | Draw | Kept and random; optimisation before it (slot reservation; round order dropped, #29) and after it (match days) | matches how the TFF really builds the fixture; a pure optimiser would not be realistic |
| 4 | Goal | **Fairness**: penalty points per team, spread as equally as possible | user's main idea: e.g. 3 instead of 4 rest days after a European away game is a penalty |
| 5 | Penalised events | short rest around European games, short rest between league games (breaks: reported only, see #26) | user choice; league rest also affects teams not in Europe |
| 6 | Penalty growth | increasing in missing days, φ(k) = k(k+1)/2 | severe cases count disproportionately |
| 7 | Fairness measure | lexicographic: min max_i P_i, then min Σ P_i | protects the worst-off team and stays linear (ILP, LP bounds); variance would need MIQP |
| 8 | Where fairness is optimised | in match days (ILP); the round-order part (SA in the draw design) is replaced by #29 | user choice; revised 2026-12-07 |
| 9 | Rest days and penalty table | fixed parameters in code, not user input | user decision; varied only in the sensitivity analysis |
| 10 | User inputs | teams + stadiums, big teams, city groups + home cap, match days + capacities, week dates (international breaks left out), European games | everything that differs between leagues/seasons is input; nothing hard-coded |
| 11 | Shared stadiums | derived from equal stadium names; 2 teams → draw level, 3+ → day level; the draw-level constraint is the rule itself (per week at most one of the two slots at home, MODEL §4) | one stadium per team; per-opponent exceptions would memorise one season. The earlier complementary-slot version (a_{k,p} = a_{k,comp(p)}) was stricter than the rule and excluded 6 of 38 feasible designs on synth-8 D2; found by the enumeration check (step 3, 2026-12-06) |
| 12 | Scope | first half (n − 1 weeks) | second half mirrors it; stated as a limitation |
| 13 | Match days | decided by the model | European rest only exists at day level |
| 14 | Reschedule | when a European date changes, re-optimise days of unplayed weeks; priority fairness → fewest changed games → total (order revised by #30); change budget variant | user idea; realistic (UEFA days known after the TFF draw, TFF announces days in blocks); strong live-demo scenario |
| 15 | Model first, seasons later | develop and test on synthetic seasons, compare with real seasons at the end | avoids fitting the model to one season (user decision) |
| 16 | Real seasons | 2025-26 and 2024-25 (19 teams → BYE) | two seasons show season independence |
| 17 | Real data | every fact from ≥ 2 independent sources (`sources.csv`) | user requirement from the earlier attempt |
| 18 | Input format | one YAML/JSON file per season, pydantic validation | the UI produces the same object; readable errors |
| 19 | UI | later; technology not decided; `api.py` is the only entry point | keeps the library independent of the UI |
| 20 | Coding | the user drives Claude Code step by step (`docs/PLAN.md`) | user choice |
| 21 | Solver | PuLP 2.9.0 + bundled CBC | course labs use PuLP/CBC; PuLP 3+ needs a separate solver |
| 22 | Travelling tournament problem | not used | teams return home after every away game; travel is fixed |
| 23 | Layer of `synth.py` | same layer as `draw/`, `days/`, `reference`, `certify` (may use `domain`, `inputs`, …; used by `api`) | it was missing from the dependency graph; it builds season objects/files, so it needs `inputs` but nothing above `api` (step 0, 2026-12-06) |
| 24 | Team name matching | names, not numbers; references (`big_teams`, `city_groups`, `europe`) match the team list by a key: NFC, whitespace trimmed/collapsed, case-folded, Turkish İ/I/ı/i as one letter; the displayed name is the spelling in `teams` | plain `upper()` breaks Turkish names ("Başakşehir".upper() = "BAŞAKŞEHIR" ≠ "BAŞAKŞEHİR"); numeric references make hand-edited YAML unreadable and fragile; the UI will use drop-downs anyway (step 1, 2026-12-06) |
| 25 | Slot layout is drawn too | draw k = random Stage A layout (ILP with objective max Σ w_{kp} a_{kp}, w ~ U(0,1) from `random.Random(k)`) + shuffle inside classes with the same generator; no team's slot is fixed before the draw; the former tie-break (weeks at the city cap) is only reported | with one fixed layout, singleton classes (e.g. the only big team outside a city group) would get their slot before the draw; every feasible layout now has positive probability (not uniform, stated in MODEL §6) (user, step 3, 2026-12-06) |
| 26 | Breaks are not a penalty | P_i = P_i^EU + P_i^L (rest only); breaks are counted and reported per team and in total (`FairnessReport.breaks`), but are not in max_i P_i, Σ_i P_i or any Stage C objective; β removed from `params.py`; the draw design keeps the identity round order (n − 2 breaks, #29) | a break is not fatigue, and Stage C cannot change it (fixed by the draw); with β = 1 the min–max pushed European penalties onto the two break-free teams (user, step 4b, 2026-12-06) |
| 27 | Absolute gap for integer objectives | `solver.solve(..., gap_abs)` (CBC `gapAbs`); every Stage C step and C1-sum uses gap_abs = 0.99; Z is an integer variable; Z* and P_i are read from the model values, rounded | all Stage C objectives are integer at integer y, so incumbent − bound < 1 proves optimality; measured by the reviewer on synth-18-hard draws 0–3: weak 0.1–13.9 s → 0.1 s, strong 1–120 s (twice unproven at 120 s) → 0.9–1.2 s, identical Z* and Σ P, all proven (step 4b fix, 2026-12-07) |
| 28 | Default linearisation | weak; strong stays available for the ablation (E6) | same Z* and Σ P on every tested draw, about 7× faster on both synthetic seasons (0.15 s vs 1 s per C1 solve with the absolute gap) (step 4b fix, 2026-12-07) |
| 29 | No fairness optimisation in the draw design | design D3 and Stage A' (SA over round orders) are dropped; every design uses the identity round order; proposed method D2/C1. Roles: the draw = equal chance (random layout + random lottery, #25) + guaranteed hard rules; match-day assignment = fair distribution of rest penalties. SA may return only for Stage C (optional step 10b) | reviewer measurement on synth-18: every swap of two rounds raises the breaks above 16 (136/136); random orders give 74–202 breaks (median 136) and none of 6 tested was feasible for Stage A; only cyclic shifts (16 or 18 breaks) and the reversal (16) keep the structure, and among cyclic shifts the mean C1 max_i P_i on synth-18-hard (20 draws) was 4.60–4.85 vs 4.65 for the identity; the European calendar is not known when the fixture is drawn (user, 2026-12-07) |
| 30 | Reschedule: stability before total | lexicographic order of reschedule: (1) min max_i P_i, (2) min number of changed games with Z ≤ Z*, (3) min Σ_i P_i with Z ≤ Z* and changes ≤ changes*; budget variant unchanged (changes ≤ k hard, then min Z, then min Σ P) | with total before stability, a 1-point gain in Σ P cost 10 moved games in a synth-18-hard scenario; in practice a published game is moved only to protect the worst-off team, not for a small total gain (user, step 7 fix, 2026-12-07) |
| 31 | R1 keeps the template's break structure | R1 has break variables with Σ_w br_{iw} ≤ 1 per team and Σ br = n − 2 (with de Werra's lower bound n − 2 the real breaks are exactly n − 2, at most one per team); hard rules = D2 draw rules + day-level rules; objective rest penalty only (P = P^EU + P^L), lexicographic min Z then min Σ P, gap_abs 0.99; weak linearisation on plays; even n only until step 10 (BYE) | every D2 draw is then R1-feasible, so R1 is a true bound for the draw (price of the draw), and R1 cannot reduce rest penalties by adding breaks, which are not penalised (#26) (user, step 8, 2026-12-07) |

## Lessons from the earlier attempt (`../superlig-fixture-opt`)

- The circle template has n − 2 breaks and perfect complementary slot pairs → two-team
  shared stadiums can be guaranteed in the draw.
- The Stage A ILP is tiny (≈ 90 binaries for 18 teams) and its LP bound was tight.
- Without extra terms the match-day problem of one week is a capacitated assignment
  problem whose LP relaxation is integral.
- Greedy day assignment caused most rest violations through day capacity (teams with a
  Thursday away game can only play Monday, Monday holds 2 games); the ILP removed them.
- The R1 warm start was silently ignored on Windows (`.\C:\...` path) and PuLP reported
  "Optimal" on a time-limit stop; the true result must be read from the CBC log.
- With 2025-26 data the best draw already reached R1's LP bound: a strong "price of the
  draw" result is likely — verify it properly this time.
