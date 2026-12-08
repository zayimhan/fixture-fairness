# Live demo (step 11d)

Under 3 minutes, two parts: the **real 2025-26 Süper Lig** (a calm, correct reaction to
the real UEFA days) and the **synthetic hard season** (a large effect). Every number
below is what the app shows; the Playwright test `app/web/e2e/demo.spec.ts` runs this
exact flow and checks every number (`npm run demo` in `app/web`).

## Before the talk (once, not part of the 3 minutes)

```bash
pip install -r requirements.txt
cd app/web && npm ci && npm run build && cd ../..
python -m app.server            # opens http://127.0.0.1:8000/ in the browser
```

- Browser window 1440 × 900 (or 1280 × 800), zoom 100 %, light mode.
- Open **Season**, choose example **2025-26**, press **Load example** (this also resets
  any earlier edits kept by the browser).
- Open **Plan** once, so draw 5 is already computed (the first plan takes a few
  seconds; afterwards it comes from the cache).
- Fallback if the laptop has no network: nothing in the demo needs the internet (fonts
  are bundled, the solver is CBC inside PuLP).

## Part 1 — 2025-26, the real UEFA days (about 1 min 45 s)

| Time | Screen and action | Say | You should see |
| --- | --- | --- | --- |
| 0:00 | **Season** (2025-26 loaded) | "The real first half: 18 teams, 17 weeks, 32 European games, every fact from two independent sources. Everything the model needs is in this one file." | "The season is valid." |
| 0:15 | **Plan**: draw design *D2 · all hard rules*, draw seed *5*, **Run draw** | "A fair draw, then match days by an ILP that first minimises the most tired team's penalty, then the total." | Summary: most tired team **2 penalty points**; **6 points** in total, on **4 teams**; H/A breaks 16 |
| 0:35 | Click **Fenerbahçe** in the map | "Each mark is a game, filled at home, outlined away; the digit is its penalty. Why does Fenerbahçe have two points?" | Its row opens week by week (opponent, H/A, day, points); Selected team: two terms, e.g. "3 days of rest after the European game on 6 Nov (Viktoria Plzeň, away), 4 required: 1 point." |
| 0:55 | **Calendar change** → tab *Reveal of the UEFA days*: first date **Thu 18 Sep**, seed **5**, change budget empty → **Reveal real UEFA days** | "In reality the league is planned before UEFA fixes its days. We planned every European game from 18 September as a Thursday; after 5 weeks the real days come out." | "After 5 weeks played, the real days of 6 European games turned out different." |
| 1:10 | Comparison table | "Doing nothing makes it worse: 3 points for the most tired team. Recomputing the remaining match days brings it back to 2, changing only 3 games." | Published plan 2 / 6 / 4; Do nothing **3 / 8** / 4 / 0; Reschedule **2 / 7** / 4 / **3** |
| 1:20 | Map | "The three moved games travel to their new day; the dashed box is where they were." | 3 moved games = 6 marks, one per team (green outline, dashed old slot); first moved game explained below |
| 1:35 | Change budget chart | "If the federation allows fewer changes: with 0, 1 or 2 changes the worst team stays at 3; the third change is what brings it to 2." | k = 0, 1, 2 → 3; k = 3 (unlimited) → 2; total 8, 7, 7, 7 |

## Part 2 — synth-18-hard, a large effect (about 1 min)

| Time | Screen and action | Say | You should see |
| --- | --- | --- | --- |
| 1:45 | **Season**: example **synth-18-hard** → **Load example** | "A synthetic season with many more European games: 84, seven teams in Europe." | "The season is valid." |
| 1:55 | **Calendar change** → *Reveal of the UEFA days*: first date **Thu 18 Sep**, seed **1** → **Reveal real UEFA days** | "Same experiment, harder calendar." | "After 5 weeks played, the real days of 16 European games turned out different." |
| 2:05 | Comparison table | "Doing nothing: the most tired team goes from 6 to 9 points. Rescheduling with 7 changes brings it to 5, below the original plan." | Published plan **6 / 35**; Do nothing **9 / 44**; Reschedule **5 / 35**, **7** changed games |
| 2:20 | Change budget chart | "Each extra allowed change buys fairness: 9, 9, 7, 7, 6, 6, 6, and 5 with all 7." | k = 0 … 6 → 9, 9, 7, 7, 6, 6, 6; k = 7 (unlimited) → 5 |
| 2:35 | Map, toggle **Do nothing** / **Reschedule** | "Here is the do-nothing schedule, and here the rescheduled one: the moved games travel again." | Map switches; 7 moved games = 14 marks animate |
| 2:50 | end | "The same library runs the experiments of the paper; the app only calls its API." | |

## Optional part — demo-2026-27, a fictional season (about 45 s)

A spare or replacement part (e.g. for questions, or instead of part 1 if the audience
prefers a "next season" story). `seasons/demo-2026-27/season.yaml` is a **fictional**
calendar (teams and stadiums as in 2025-26, plausible 2026-27 weeks and European dates,
opponents as placeholders): say so on screen. It has no real fixture, so the **Real
fixture** screen does not apply.

| Time | Screen and action | Say | You should see |
| --- | --- | --- | --- |
| 0:00 | **Season**: example **demo-2026-27** → **Load example** | "A fictional next season: five clubs in Europe, the calendar is our assumption, not official data." | "The season is valid." |
| 0:10 | **Calendar change** → *Reveal of the UEFA days*: first date **Tue 15 Sep** (not the default), seed **2** → **Reveal real UEFA days** | "We plan every European game from 15 September on a Thursday; after 5 weeks UEFA puts Galatasaray's Champions League games on Tuesdays and Wednesdays." | "After 5 weeks played, the real days of 6 European games turned out different." (all Galatasaray) |
| 0:25 | Comparison table | "Doing nothing: 3 points for the most tired team, 10 in total. Two changed games bring it back to 2 and 7." | Published plan 2 / 9; Do nothing **3 / 10**; Reschedule **2 / 7**, **2** changed games |
| 0:35 | Change budget chart and map | "With one change it stays at 3; the second change is what brings it to 2." | k = 0, 1 → 3 (total 10, 10); k = 2 (unlimited) → 2 (total 7); 2 moved games = 4 marks |

## Rehearsal log

| Date | Machine | Flow time (Playwright, `npm run demo`) | Notes |
| --- | --- | --- | --- |
| 2026-12-08 | development laptop (Windows 11, Chromium) | 5.9 s (plan 1.9 s, part 1 3.6 s, part 2 2.4 s) | all numbers as above; spoken timing of the script 2 min 50 s (to be rehearsed aloud on the presentation laptop) |

The Playwright run measures the app only (no talking); the spoken timings above leave
about 2 minutes of the 3 for explanation. Measured app times on the development laptop
(Playwright, clicks included): plan 2025-26 draw 5 ≈ 1.9 s, reveal 2025-26 with budget
curve ≈ 1.6 s, load synth-18-hard + reveal seed 1 with budget curve ≈ 2.4 s. The
optional part has its own Playwright test in the same file (`demo-2026-27`, ≈ 2 s).
`DEMO_URL=http://127.0.0.1:8001 npm run demo` runs the tests against another server.

## If something goes wrong

- **"Cannot reach the server"**: the terminal with `python -m app.server` was closed;
  start it again and press **Retry**.
- **A different number than in this script**: the browser kept an edited season; load
  the example again on the **Season** screen.
- **A screen stays on "Recomputing…" for more than 30 s**: CBC is slow on this
  machine; wait (time limit 60 s per step) or skip to the next part.
