# Mathematical model

Source of truth for every formula in the code and for Section III of the paper.
Code docstrings use the same symbols.

## 1. Data

All data except the fixed parameters comes from the season input file
(`docs/INPUT_SCHEMA.md`).

| Symbol | Meaning |
| --- | --- |
| T | teams; n = \|T\|. If n is odd a dummy team `BYE` is added (n becomes even); a game against `BYE` means "no game" |
| W = {1, …, n−1} | league weeks of the first half, in calendar order |
| D = (d_1, …, d_K) | match days of a week in calendar order, e.g. (Fri, Sat, Sun, Mon) |
| C_d | capacity: maximum number of games on day d of a week |
| C_{wd} | capacity of day d in week w: 0 if (w, d) is a **closed day** (e.g. no Monday games in the week before an international break), else the **week capacity** of (w, d) if the season file gives one (`week_capacities`, e.g. a published fixture's games per day), else C_d |
| date(w, d) | calendar date of day d in week w (week start date + weekday offset) |
| B ⊆ T | big teams |
| G | city groups; group g has teams T_g ⊆ T and weekly home cap c_g |
| σ(i) | stadium of team i (exactly one per team) |
| S_2 | stadiums shared by exactly two teams (handled in the draw) |
| S_3 | stadiums shared by three or more teams (handled on match days) |
| E_i | European games of team i: pairs (e, v), date e, venue v ∈ {home, away} |
| Π | **postponed games** of the published fixture: (h, a, w, t) = game h–a of week w is played on the fixed date t, which lies between league weeks (entered by hand, like E_i) |

International breaks need no symbol: those weekends are simply not in the week list, so
the gap between the surrounding weeks is long and produces no penalty.

### Fixed parameters (`fixture_opt/params.py`, not user input)

| Symbol | Default | Meaning |
| --- | --- | --- |
| r_A^home | 3 | minimum days from a European home game to the next league game |
| r_A^away | 4 | minimum days from a European away game to the next league game |
| r_B | 3 | minimum days from a league game to the next European game |
| r_L | 5 | minimum days between two league games of the same team |
| φ(k) | k(k+1)/2 | penalty for a rest that is k days short: φ(1)=1, φ(2)=3, φ(3)=6, … ("increasing" table; the sensitivity analysis E6 also uses the "linear" table φ(k) = k) |

There is no break weight: breaks are counted and reported, but they are not a penalty
(DECISIONS #26).

A "gap" between two games is the difference of their dates in days. Two games of one team
on the same date are never allowed (hard).

## 2. Penalty points of a team (`fixture_opt/fairness.py`)

For a dated schedule, the penalty of team i is

```
P_i = P_i^EU + P_i^L                                   (rest penalties only)

P_i^EU = Σ_{league games of i on date t} Σ_{(e,v) ∈ E_i}  rest_EU(t, e, v)
           rest_EU(t, e, v) = φ(r_A^v − (t − e))   if 0 < t − e < r_A^v        (league after European)
                            = φ(r_B − (e − t))     if 0 < e − t < r_B          (league before European)
                            = 0                    otherwise
P_i^L  = Σ_{j=1}^{|L_i|−1}  φ(max(0, r_L − (t_{i,(j+1)} − t_{i,(j)})))
```

**Breaks (separate metric, not a penalty; DECISIONS #26):**

```
BR_i = #{w : i plays in w and w+1 and is at home in both or away in both}
```

BR_i is reported per team and in total (`FairnessReport.breaks`, `total_breaks`) but is
not part of P_i, max_i P_i, Σ_i P_i or any Stage C objective: a break is not fatigue, and
Stage C cannot change it (it is fixed by the draw). With a break weight in P_i the
min–max pushed European penalties onto the two break-free teams. The draw design keeps the
identity round order, whose n − 2 breaks are the minimum (§5, DECISIONS #29).

Here t_{i,(1)} ≤ t_{i,(2)} ≤ … are the dates of the league games L_i of team i sorted
**by date** (chronologically consecutive league games), not by week. For schedules built
by our models the two readings are identical: a team plays at most once per week, weeks
do not overlap and follow in calendar order, so date order = week order; a week without a
game for i (a `BYE` week) only makes the gap longer (≥ 8 days, no penalty). For real
fixtures with postponed games the date order is the correct one (the postponed game is
rest-relevant where it was actually played).

Breaks are defined on **consecutive weeks** (the home/away pattern of the fixture):
BR_i counts weeks w with games of i in both w and w+1 and the same venue in both.

Penalties are computed from game **dates** only (plus the week of each game for breaks),
so a real fixture is scored by the same function as a model schedule.

Hard rules checked by `fairness.py` and reported as violations (not penalty points): a
team with two games on one date or two games in one week, a league game on the date of a
European game of that team, day capacity C_{wd} (0 on a closed day), S_3 stadium twice on
one date, both teams of an S_2 pair at home in one week, big-team spacing, city-group home
cap. A game whose date is not a match day of its week (e.g. a postponed real game) is
reported separately as `off_week` (marked "postponed in the season file" if it is in Π),
which is information, not an error of the model; it is outside the day capacity.

`fairness.penalties(season, schedule)` returns the vector (P_i) with its two components
and the breaks BR_i.
It is the single definition of penalty: every model below reproduces it exactly and tests
assert equality on solved instances. `BYE` has no penalty.

**Fairness criterion (lexicographic min–max):** a schedule is better if its largest team
penalty max_i P_i is smaller; among schedules with the same maximum, the one with the
smaller total Σ_i P_i is better.

## 3. Template

Circle (Berger) method for even n: slot p ∈ {1..n} plays slot opp(p, w) in round w,
at home iff home(p, w) = 1. Properties (checked by tests for every even n in 4..30):
every pair meets once, n − 2 breaks in total, every slot p has a complementary slot comp(p)
with the opposite home/away pattern in every round.

A **round order** π is a permutation of the rounds; week w plays round π(w). The identity
order is the standard template. Changing π changes breaks and which weeks are adjacent.

## 4. Stage A — draw design (ILP), given a round order π

A **design** is a set of draw-level rules and a round order π (the identity for every
design, §5):

| Design | Rules guaranteed for every draw | Classes |
| --- | --- | --- |
| D0 | none (plain lottery) | one class with all padded teams |
| D1 | big-team spacing | big / non-big |
| D2 | big-team spacing, city home cap, S_2 pairs | full signature (below) |

In D2, teams with the same membership signature (big?, city group, S_2-pair) form a
**class** k with n_k teams. For an S_2 pair {a, b}:

- if a and b have the same other memberships (big?, city group), they form **one class k
  of size 2**; the draw decides which team gets which of its two slots;
- only if their other memberships differ are they split into two classes k1 ∋ a, k2 ∋ b.

The S_2 constraint is the rule itself: in every week at most one of the pair's two slots
is at home. (A complementary pair {p, comp(p)} always satisfies it, but it is not the
only one: in the circle template the slots 1 and n−1 of the 0-based code have opposite
venues in every round except the last, where both are away, so they are never at home
together either.)

`BYE` is a class of its own in D2; in D0 and D1 it is drawn like any non-big team.

Variables: a_{kp} ∈ {0,1}, slot p reserved for class k (a **slot layout**).
Shorthands: u_p = Σ_{k big} a_{kp}, v_p^g = Σ_{k ⊆ T_g} a_{kp}, home_π(p,w) = home(p, π(w)),
opp_π(p,w) = opp(p, π(w)).

```
Σ_p a_{kp} = n_k                                              ∀k        (class size)
Σ_k a_{kp} = 1                                                ∀p        (one class per slot)
u_{opp_π(p,w)} + u_{opp_π(p,w+1)} ≤ 1                         ∀p, w<W   (big-team spacing; D1, D2)
Σ_p home_π(p,w) · v_p^g ≤ c_g                                 ∀g, w     (city home cap; D2)
Σ_{p : home_π(p,w)=1} a_{k,p} ≤ 1                             ∀w, joint S_2 class k        (D2)
Σ_{p : home_π(p,w)=1} (a_{k1,p} + a_{k2,p}) ≤ 1               ∀w, split S_2 classes (k1,k2)
```

Objective of draw k: max Σ_{k,p} w_{kp} a_{kp} with random weights w_{kp} ~ U(0,1) drawn
from `random.Random(k)` (§6). The layout is therefore part of the draw: no team's slot is
fixed before the draw (DECISIONS #25).

Reported metric (former tie-break, no longer optimised): the number of (g, w) with
Σ_p home_π(p,w) v_p^g = c_g, i.e. weeks in which a city group sits at its cap.

Because every constraint is written on slots, **every draw that respects the layout
satisfies the hard rules** (guarantee, not expectation). If the ILP is infeasible,
`diagnose` re-solves with rules dropped one at a time and with relaxed caps and reports
which rule causes it.

The big-team spacing constraint is applied to every slot, including the one that
`BYE` will occupy; this is slightly stronger than needed and is stated in the paper.

## 5. Why the round order is not optimised (DECISIONS #29)

An earlier plan chose π by simulated annealing to reduce expected unfairness (design
"D3"). It was dropped after a measurement on synth-18 (n = 18, 17 rounds):

- every single swap of two rounds raises the total breaks above n − 2 = 16 (136 of 136
  swaps); random round orders give 74–202 breaks (median 136), and none of 6 tested was
  feasible for Stage A;
- only cyclic shifts (16 or 18 breaks) and the reversal (16) keep the template's
  structure; among cyclic shifts the mean C1 max_i P_i on synth-18-hard over 20 draws was
  4.60–4.85 (identity 4.65), i.e. no meaningful effect;
- the European calendar (days, venues) is not known when the fixture is drawn, so an
  order tuned to it could not be used in practice.

Roles therefore: the **draw** gives every team an equal chance (random layout + random
lottery, §6) and guarantees the hard rules (§4); **match-day assignment** (§7)
distributes the rest penalties fairly. All designs use the identity order; the round
order check of E2 (identity vs all cyclic shifts and their reversals) documents this.
Design names: **D0** plain lottery (one class), **D1** big-team rule only, **D2** all
hard rules (proposed).

## 6. Stage B — draw

Draw k uses one generator `rng = random.Random(k)`:

1. **Random layout:** draw w_{kp} ~ U(0,1) from rng and solve the Stage A ILP with
   objective max Σ w_{kp} a_{kp} → a random feasible slot layout. (If the design has a
   single class, the layout is unique and no ILP is solved.)
2. **Lottery inside classes:** shuffle the teams of each class over its slots with the
   same rng.

Slot p's games in week w are those of template round π(w); games against `BYE` are
dropped. The result is a fixture: for every week the games (home, away).

Every feasible layout has positive probability: every feasible 0-1 point of the Stage A
polytope is a vertex of the convex hull of the feasible points, so an open cone of weight
vectors makes it the unique optimum, and w has a positive density on that cone. The
distribution over layouts is **not uniform** (layouts with larger normal cones are more
likely); the experiments report how many distinct layouts and slots per team appear.

## 7. Stage C — match-day assignment

Input: a fixture (games m with week w(m), home h(m), away a(m)). M_w = games of week w.
M_i = games of team i.

**Postponed games.** A game m ∈ Π (same week, home and away as an entry of the season
file) gets one extra day index K+1 with t(m, K+1) = its fixed date, and only that day is
allowed (y_{m,K+1} = 1). It is in no capacity or S_3 row (outside the day capacity), and
its costs c^EU and ℓ count in P_i like those of any other game. Π describes the published
fixture: a new draw (`plan`, or `assign_days(postponed=False)`) ignores it.

### C1 — fairness ILP (all weeks in one model)

Variables: y_{md} ∈ {0,1}, game m on day d. Let t(m,d) = date(w(m), d).

Hard constraints:

```
Σ_d y_{md} = 1                                         ∀m             (one day per game)
Σ_{m ∈ M_w \ Π} y_{md} ≤ C_{wd}                        ∀w, d          (day capacity)
Σ_{m ∈ M_w : σ(h(m)) = s} y_{md} ≤ 1                   ∀s ∈ S_3, w, d (shared stadium, 3+ teams)
y_{md} = 0      if t(m,d) is the date of a European game of h(m) or a(m)
```

European penalty is linear: c^EU_{i,m,d} = Σ_{(e,v) ∈ E_i} rest_EU(t(m,d), e, v) is a
constant, contributing Σ_{m ∈ M_i, d} c^EU_{imd} y_{md} to P_i.

All costs are taken from `calendar.py` (`eu_cost`, `league_rest_cost`) on the dates
t(m,d); the model re-implements no penalty formula.

League rest needs the pair of days of two consecutive games m, m' of team i in date
order: a week is ordered by its first match day, a postponed game by its fixed date
(which lies between weeks, so the order is known before the days are chosen). Only day pairs with a positive cost
ℓ(d,d') = φ(max(0, r_L − (t(m',d') − t(m,d)))) need a variable; a pair whose cost is 0 for
every allowed day pair (a `BYE` week or an international break in between) gets none.
Two linearisations are implemented (ablation in the experiments):

```
(weak)    z_{i,w,d,d'} ≥ y_{md} + y_{m'd'} − 1,  z ≥ 0
(strong)  Σ_{d'} z_{i,w,d,d'} = y_{md}  ∀d,   Σ_d z_{i,w,d,d'} = y_{m'd'}  ∀d',   z ≥ 0
          (all K×K pairs get a variable; z is a transport plan between the two days)
```

The weak form lets the LP relaxation set y = 1/K and z = 0 (bound 0 on league rest); the
strong form is exact for integer y and its LP bound is at least as high. On synth-18-hard
the two bounds are equal for r_L ≤ 6 (league rest does not bind) and the strong one is
higher for r_L = 7 (E6).

Breaks are fixed by the draw and are not a penalty (DECISIONS #26), so Stage C has no
break term; they are reported with `fairness.fixture_breaks`.

Before solving, every game must have an allowed day (C_{wd} > 0 and no European game
of either team on t(m,d)); otherwise the result is "infeasible" with the game, the reason
per day and the advice "Postpone this game: add it to `postponed` in the season file"
(no solver call). An infeasible ILP (e.g. more S_3 home games in a week than match days)
is reported with an explanation as well.

```
P_i(y) = Σ_{m ∈ M_i, d} c^EU_{imd} y_{md} + Σ_{w,d,d'} ℓ(d,d') z_{i,w,d,d'}
```

Objective, solved in two steps (lexicographic):

```
step 1:  min Z         s.t. P_i(y) ≤ Z  ∀i,  hard constraints                → Z*
step 2:  min Σ_i P_i(y)  s.t. P_i(y) ≤ Z*  ∀i,  hard constraints             → schedule
```

Penalties are integers, so every Stage C objective (Z, Σ_i P_i) is integer at integer y.
Z is therefore an integer variable, and both steps (and C1-sum) are solved with an
absolute gap of 0.99: a stop with incumbent − bound < 1 proves optimality, because no
integer lies strictly between them (DECISIONS #27). Z* and P_i are taken from the model
values, rounded. Default linearisation: weak; strong is kept for the ablation
(DECISIONS #28).
If step 1 stops on the time limit, step 2 uses its incumbent Z and the result records that
Z* is not proven (`z_proven = False`).

Ablation **C1-sum**: only step 2 without the Z* bound (minimise total penalty). It shows
what the fairness objective changes.

### Greedy baselines C0, C0-prio, C0-fair

All three go week by week (postponed games: their fixed date, placed in date order after
the week before it, outside the capacity) and give each game one day among the days with
capacity left,
no S_3 clash and no European same-date clash; if there is none, the first day with
capacity left, and the game is listed as a hard-rule fallback. The **added penalty** of
day d for game m and its team i ∈ {h(m), a(m)} is

    a_i(m, d) = c^EU_{i,m,d} + ℓ(d', d)   (d' = day of the previous game of i, already fixed)

and A_i is the penalty of team i accumulated over the games placed so far, so after the
last game A_i = P_i.

- **C0 — manual planning as done in practice:** games in fixture order; the day with the
  least a_h + a_a, ties → earliest day. Myopic: early games of a week take the scarce
  days (e.g. Monday) before the constrained games of the European teams come.
- **C0-prio — a careful planner:** inside each week, games ordered by the number of
  allowed days with a_h + a_a = 0 at the start of the week (fewest first, ties → fixture
  order); then the day rule of C0.
- **C0-fair — a fairness-aware planner:** the same order, ties → the game whose teams
  have the higher max(A_h, A_a) first; the day that minimises max(A_h + a_h, A_a + a_a),
  then a_h + a_a, then the earliest day.

None of them proves anything about max_i P_i; they are the baselines C1 is compared
with (E1).

## 8. Reschedule — European date changes after publication

Input: the published schedule y⁰ (day d⁰(m) of every game), the new season (new European
games), the number of played weeks w₀. Pairings never change. Games of weeks ≤ w₀ are
fixed to y⁰ (only y_{m,d⁰(m)} exists, so their costs are constants of P_i); penalties are
counted over the whole first half, so later weeks can balance earlier penalties. For
weeks > w₀ the C1 model (§7, same code) is solved with the new data in three
lexicographic steps, each with an absolute gap < 1 (all objectives are integer, DECISIONS
#27). Stability comes before the total (DECISIONS #30): a published game is moved to
protect the worst-off team, not for a small gain in the total.

```
step 1: min Z                                        s.t. P_i ≤ Z ∀i                  (fairness)
step 2: min C = Σ_{m : w(m) > w₀} (1 − y_{m,d⁰(m)})   s.t. P_i ≤ Z* ∀i  → C*          (changed games)
step 3: min Σ_i P_i                                  s.t. P_i ≤ Z* ∀i, C ≤ C*         (total)
```

A game whose published day is no longer allowed (a European game of one of its teams now
falls on that date) has no variable y_{m,d⁰(m)}: it is a **forced change** and counts as
the constant 1.

Variant with a change budget k (for the fairness–stability curve): add
C ≤ k as a hard constraint, then min Z, then min Σ_i P_i (no change step: within the
budget, moves may also lower the total). max_i P_i is non-increasing in k; the smallest k
at which it reaches the unlimited Z* equals C*, and at k = C* the budget model is the
unlimited step 3, so Σ is equal too (tested). An
infeasible budget is explained, not hidden: if the forced changes alone exceed k, they
are listed with the European game that blocks them; otherwise one more model
(min changes subject to the hard rules only) gives the smallest feasible k.

A postponed game (Π) keeps its fixed date: its only day is K+1, so it is never moved.

Input errors: a published schedule that does not belong to the new season (unknown team,
a team twice in a week, a pair met twice, a date that is not a match day of its week nor
the fixed date of a postponed game),
and — when the published season is given, as the CLI always does — a European game added,
removed or moved on or before the last match day of week w₀.

## 9. R1 — no-draw reference model

Fixture and days decided together: x_{ijwd} ∈ {0,1} (i hosts j in week w on day d,
i ≠ j), not created on a European date of i or j (same-date ban) or a day with
C_{wd} = 0. For odd n, `BYE` is a team of R1 as in the draw: a game against `BYE` has
one variable x_{ijw} per week and no day, no capacity and no penalty; the indices i, j
below run over the n + 1 teams. Π is ignored (it belongs to a published fixture). Derived: plays_{iwd} = Σ_j (x_{ijwd} +
x_{jiwd}), home_{iw} = Σ_{j,d} x_{ijwd}.

```
Σ_{j,d} (x_{ijwd} + x_{jiwd}) = 1                    ∀i, w        (one game per week)
Σ_{w,d} (x_{ijwd} + x_{jiwd}) = 1                    ∀i < j       (every pair once)
Σ_{i≠j} x_{ijwd} ≤ C_d                               ∀w, d        (capacity)
Σ_{i∈s, j} x_{ijwd} ≤ 1                              ∀s ∈ S_3, w, d
big_{iw} + big_{i,w+1} ≤ 1,  big_{iw} = Σ_{b∈B,d} (x_{ibwd} + x_{biwd})   ∀i, w   (big spacing)
Σ_{i∈T_g} home_{iw} ≤ c_g                            ∀g, w        (city cap)
home_{aw} + home_{bw} ≤ 1                            ∀{a,b} ∈ S_2, w
br_{iw} ≥ home_{iw} + home_{i,w+1} − 1,  br_{iw} ≥ 1 − home_{iw} − home_{i,w+1},  br ≥ 0
Σ_w br_{iw} ≤ 1  ∀i,     Σ_{i,w} br_{iw} = n − 2                  (break structure)
```

**Break structure (DECISIONS #31).** br may be larger than the real number of breaks, but
a single round robin of even n has at least n − 2 breaks (de Werra 1981). So the real
total is exactly n − 2 and every team has at most one break — the structure of the
circle template. Every D2 draw satisfies all constraints of R1, hence R1's optimum is a
bound for every draw, and R1 cannot buy rest with extra breaks (which DECISIONS #26
does not count as a penalty).

**Odd n (BYE).** home_{iw} counts hosting `BYE`, and the break rows include `BYE`
(Σ br = (n+1) − 2): the structure of the (n+1)-team circle template that every D2 draw
comes from. The city cap, S_2 and big-team rows count real games only, a relaxation of D2
(whose slot rules also count games against `BYE`), so R1 stays a bound for every draw.
Every team has exactly one bye; the real breaks (`fairness.fixture_breaks`, which skips
the bye week) are at most the template breaks. A warm start from a D2 schedule needs the
venues of the dropped games against `BYE`; `reference.bye_venues` finds them with a small
feasibility ILP over the break rows.

Penalty (rest only, DECISIONS #26), from the cost helpers of `calendar.py`:

```
P_i = Σ_{w,d} c^EU_i(date(w,d)) · plays_{iwd} + Σ_{w,d,d'} ℓ(date(w,d), date(w+1,d')) · z_{iwdd'}
z_{iwdd'} ≥ plays_{iwd} + plays_{i,w+1,d'} − 1   (weak linearisation, only where ℓ > 0)
```

Consecutive games are those of consecutive weeks (one game per week, weeks in date
order). Objective as C1: step 1 min Z (Z integer) s.t. P_i ≤ Z, step 2 min Σ_i P_i s.t.
P_i ≤ Z*, each with an absolute gap < 1 (DECISIONS #27). A warm start (e.g. the best
D2/C1 schedule) sets every variable and is passed to CBC as a MIP start; step 2 starts
from the step 1 solution. Each step reports incumbent, best bound, gap and proof.

R1 is large (n = 18: ≈ 20,000 binaries) and solved under a time limit. It is a
reference that measures the **price of the draw**, not a production method.

## 10. Certification (learning outcome 3, `certify.py`)

- Solver facts (`solver.py`): true status, incumbent, best bound, gap
  |incumbent − bound| / max(1, |incumbent|), nodes and whether the MIP start was
  accepted, all read from the CBC log. Integer-valued objectives are certified with an
  absolute gap < 1 (DECISIONS #27).
- Stage C: LP relaxation bound of step 1 (weak and strong); if ⌈LP⌉ = Z*, the integer
  optimum is **certified by the LP bound alone** (e.g. synth-18-hard draw 0: LP 4.6,
  Z* = 5).
- Stage A: LP relaxation value of max Σ w_{kp} a_{kp} of draw k vs the ILP value and the
  best of the exhaustively enumerated feasible layouts (synth-8: 38 layouts).
- Day capacities: LP duals of the capacity rows of the step 1 relaxation, summed over
  weeks per match day (C_d is one number for all weeks), next to the actual change of
  the integer (Z*, Σ P) when C_d is increased by 1 (re-solve). Duals of an LP relaxation
  are not prices of the integer problem; they are an *indicator* only (the paper says
  so). Parameter sweeps (E6) re-solve.

## 11. Problem class (for the paper)

Stage A: pure 0-1 ILP (feasibility; random linear objective per draw).
Stage C, reschedule, R1: mixed 0-1 linear programs with a min–max (bottleneck) objective,
solved lexicographically by branch and bound (CBC). The fairness criterion keeps all
models linear; a variance-based criterion would make them MIQPs. Breaks are a separate
reported metric, not part of the objective (DECISIONS #26).
