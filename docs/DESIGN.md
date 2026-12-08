# Design plan — user interface (step 11b)

The brief is DECISIONS #37 and docs/PLAN.md step 11. This plan fixes colours, type,
layout and principles before any screen beyond the Plan screen is built. Section 6 is
the review of a first draft against the "avoid" list of the brief, with what changed.

The audience: a lecturer and classmates watching a 3-minute live demo on a projector or
a laptop, and a federation planner who has to trust the result. The screen must answer
one question at a glance: **who gets the short rest, when, and why.**

## 1. Principles

1. **The season map is the only thing that is loud.** Every other element (header,
   controls, table, explanation) is set in ink on paper with rules and alignment, no
   fills, no boxes around boxes.
2. **Structure from the grid itself.** Team rows run through the map *and* the numbers
   of the team table, so a row is read left to right as one line: name, 17 weeks, its
   penalty. No cards; sections are separated by space and one hairline rule.
3. **Every colour also has a number or a shape.** Penalty marks carry their points as a
   digit, European games are a diamond (not just blue), the selected game has a ring,
   the selected team a bold name and a row band. Fill means home, outline means away,
   for league bars and European diamonds alike.
4. **Explain, don't decorate.** Summary values are written as one sentence, not as
   tiles. Hover and the explanation panel say the reason in words with the rule:
   "3 days of rest, 4 required".
5. **Motion only for meaning.** The one animation (11c) is a moved game travelling from
   its old slot to its new one after a reschedule; nothing fades in, nothing bounces on
   hover; `prefers-reduced-motion` turns it into an instant swap with the old slot
   outlined.
6. **Plain English, sentence case** (DECISIONS #37; Turkish until the 11c fix). Buttons
   say what they do ("Run draw", "Recompute match days", "Reveal real UEFA days"); errors
   say what is wrong and how to fix it. All strings live in `app/web/src/strings.ts`;
   library issue and solver messages are shown as they come (already English). Team and
   stadium names are data and stay Turkish; stadiums are displayed in title case with
   Turkish casing (`toLocaleLowerCase("tr")`, then each word capitalised:
   "ALİ SAMİ YEN SPOR KOMPLEKSİ" → "Ali Sami Yen Spor Kompleksi"), the stored text is
   unchanged (the editor shows it while the field has focus).
7. **Penalties first.** In the map an ordinary game recedes (a thin light-grey bar) and a
   penalised game is the strongest mark (full slot, full-colour fill, digit 12 px), so
   at 1280 × 800 the eye finds the tired teams before anything else. A penalised away
   game keeps a 2 px outline in its fatigue colour and a light tint of it, so it stays
   stronger than every ordinary bar.
8. **The map explains itself** (step 11 fix): one sentence above it says how to read it;
   the header names every column (week, first date, match-day letters, "Intl. break",
   "Pre-season"); every mark has a tooltip in words; a team's row opens into its
   week-by-week strip. Every addition encodes information, none decorates.

## 2. Colour

Light theme first. Seven named colours plus one sequential scale. Contrast ratios are
against Paper (#F3F4F1).

| Name | Hex | Use | Contrast |
| --- | --- | --- | --- |
| Ink | `#1B2129` | text, rules of the selected state, focus ring | 14.7 : 1 |
| Graphite | `#56606A` | secondary text, axis dates; ordinary game marks use the light tint `#9AA3AA` (2.3 : 1, see below) | 5.8 : 1 |
| Rule | `#D3D7D1` | hairlines, week separators, row bands use Ink at 5 % | — |
| Paper | `#F3F4F1` | page background (cool light grey, not cream) | — |
| Europe | `#1A64A6` | European game diamonds and their legend | 5.6 : 1 |
| Moved | `#0B7A61` | reschedule: moved games and their path (11c) | 4.8 : 1 |
| Break | `#7A4FB0` | H/A break: the line between a team's two home or two away games in a row (step 11 fix) | 5.3 : 1 |

**Fatigue scale** (sequential, light → strong, one hue family; the digit inside the mark
is the primary carrier, the colour the secondary one; every step has a darker outline so
the mark itself has ≥ 3 : 1 against Paper):

| Points | Fill | Outline | Digit |
| --- | --- | --- | --- |
| 1 | `#EFB23A` | `#8A6508` | Ink (8.6 : 1) |
| 2 | `#E07B24` | `#8A4A0E` | Ink (5.4 : 1) |
| 3 | `#C2412F` | `#8E2D1A` | white (5.1 : 1) |
| 4+ | `#8F1D2C` | `#5A0F19` | white (8.8 : 1) |

Ordinary (unpenalised) games are thin bars (40 % of the slot, 12 px shorter than a row)
in `#9AA3AA`: present, quiet. History: full Graphite in the first build outweighed the
1-point marks; `#7C868F` (11b) was still as wide as a penalty mark; the 11c fix made
them thin and lighter and the first two fatigue steps more saturated (`#F6D77A` →
`#EFB23A`, `#F0A04B` → `#E07B24`), with the penalty mark one pixel wider than its slot.
The light bar is below 3 : 1 on purpose: it is secondary information that is also in
the week list, the tooltip and every mark's accessible name; all penalty marks keep a
≥ 3 : 1 outline. The scale avoids the purple/indigo
range, and Europe blue and Moved green are far from it and from each other in hue and
lightness; Break violet sits in exactly that free range, so a break line is never read
as a penalty, a European game or a move.

## 3. Type

One family: **Barlow Semi Condensed** (Jeremy Tribby, OFL), self-hosted through
`@fontsource/barlow-semi-condensed`, subsets latin + latin-ext (ç ğ ı İ ö ş ü).
Semi-condensed fits 17 weeks and long club names ("Gençlerbirliği") without a second
family. All numbers use tabular figures (`font-variant-numeric: tabular-nums`) so
columns of points line up; no monospace anywhere.

| Role | Size / line | Weight | Use |
| --- | --- | --- | --- |
| Screen title | 28 / 32 | 600 | "Plan" |
| Section | 19 / 24 | 600 | "Season map", "Selected game" |
| Body | 15 / 22 | 400 | summary sentence, explanations |
| Label | 13 / 16 | 500 | column heads, legend, inputs, nav |
| Axis | 12 / 14 | 400 | week dates ("10 Aug"), "break" |
| Map digit | 12 / 12 | 600 | points inside a penalty mark |

Sentence case everywhere; no letter-spacing tricks, no uppercase labels.

## 4. Layout (Plan screen, 1440 × 900; 1280 × 800 is the same with narrower weeks)

The wireframe below is the 11b draft (Turkish labels); since the 11c fix the labels are
English ("Season map", "Run draw", "Week 6 · Sun 21 Sep") with the same layout.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ Adil fikstür    Sezon   Plan   Takvim değişikliği   Gerçek fikstür          2025-26    │ 52
│                         ‾‾‾‾                                                           │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ Plan                                Kura tasarımı [D2 ▾]  Kura no [  5 ]  [Kurayı çek] │
│ En yorgun takımın cezası 2 puan; toplam 6 puan, 4 takım ceza aldı. Seri sayısı 16.      │ 84
├────────────────────────────────────────────────────────────────────────────────────────┤
│ Sezon haritası     ▮ maç (hafta içinde Cu Ct Pz Pt sırası)  ◆ Avrupa  1 2 3 4+ ceza    │ 28
│              1     2     3     4  ara  5     6   …    17         Avrupa Lig Toplam Seri │
│              8 Ağu 15 Ağu 22 Ağu 29 Ağu 12 Eyl …      19 Ara                            │ 36
│ Fenerbahçe ◆ ▮···◆ ···▮ ◆··▮· ···▮ ◆ │ ▮··· …                       2    0    2     1  │
│ Başakşehir ◆ ··▮·◆ ▮··· ◆··[1] ···▮  │ …                            2    0    2     1  │ 18 rows
│ Galatasaray  ·▮··  ▮··· ··▮·  ·▮··   │ …  ◆ ··[1]·                  1    0    1     1  │ × 24–26
│ …                                                                                       │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ Seçili maç  Hafta 6 · Pazar 21 Eylül · Fenerbahçe – Galatasaray                        │
│ Galatasaray: 18 Eylül'deki Avrupa maçından (Frankfurt, deplasman) sonra 3 gün           │ rest
│ dinlenme, 4 gerekli. 1 puan.                                                            │
│ Fenerbahçe: bu maç için ceza yok.                                                       │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

Map geometry (computed from the container width, `ResizeObserver`):

```
 week w column                     between weeks w and w+1: a midweek gutter
 ┌─────┬─────┬─────┬─────┐ ┌──┐    (European games of that midweek, ◆ filled =
 │ Cu  │ Ct  │ Pz  │ Pt  │ │◆ │     home, ◇ = away); an international break adds
 └─────┴─────┴─────┴─────┘ └──┘    a wider gap labelled "ara" in the header
   ▮ = the team's game on that day; digit inside when it costs points
```

- label column 132 px, table columns 52 / 52 / 52 / 72 px (the last is "H/A breaks"),
  week width = (rest − gutters) / weeks, clamped to 40–96 px; header 54 px (week number,
  first date, match-day letters); an international break is a 28 px hatched column; a
  pre-season column (10 px per European game before week 1, at least 36 px) only when
  the season has such games; row height 26 px (24 px below 860 px viewport height);
- rows sorted by P_i (highest first, ties by name, Turkish collation), so the teams
  that paid are on top; the table columns are the same rows;
- the explanation panel sits under the map; with nothing selected it explains the most
  expensive game.

Tablet (≥ 768 px): the map scrolls horizontally inside its own region with the team
column sticky; the explanation drops under it.

## 5. Interaction (Plan screen)

- Hover or focus a game → a small tooltip: "Pazar 21 Eylül · Fenerbahçe – Galatasaray
  (deplasman) · 1 puan: 3 gün dinlenme, 4 gerekli".
- Click / Enter on a game → selects it (Ink ring), explanation panel shows both teams.
- Click / Enter on a team name → selects the team (bold name, 5 % Ink row band); the
  panel lists all its penalty terms in date order. Escape clears.
- Keyboard: one game is in the tab order (roving tabindex); arrow keys move between
  weeks and teams; the focus ring is a 2 px Ink outline, always visible.

## 5b. The other screens (step 11c)

All screens share the Plan screen's grammar: title row with the controls on the right,
then sections separated by one hairline rule, each a row with its title in a 160 px
column and the content on the right (like the explanation panel). No cards anywhere.

- **Season** (`/season`): every field of the season file as plain inputs in tables (one row per
  team, European game, closed day, …); "Remove" and "Add …" are text buttons. The server's
  issues sit directly under the row they belong to (matched by path, e.g.
  `teams[0].stadium`), with a 3 px left bar and the words "Error:" / "Warning:"; the field
  itself gets `aria-invalid` and a crimson border. A status sentence under the title
  ("The season is valid." / "1 error: no plan can be computed until the errors are fixed.") replaces any badge.
- **Calendar change** (`/calendar`): Radix tabs styled like the header navigation (2 px Ink
  underline). The outcome is a comparison **table** (published plan / do nothing /
  reschedule × worst team, total, teams, changed games), the reschedule column in weight
  600, not three tiles. A segmented toggle (Radix toggle group, 1 px Ink outline, the
  chosen item filled Ink) switches the map between the rescheduled and the do-nothing
  schedule.
- **Moved games** (the one motion): a moved game's mark gets a 2 px Moved outline and a
  dashed Moved outline stays at its old match day; after a new result every moved mark
  travels from the old day to the new one (900 ms, `cubic-bezier(0.2, 0, 0, 1)`, rows
  25 ms apart). Under `prefers-reduced-motion: reduce` nothing moves; outline, ghost
  and the list "Moved games" carry the same information.
- **Change-budget curve:** a step line in Ink (k on x, worst team's penalty on y), the
  value above each point, the do-nothing level as a dashed crimson reference line
  labelled at its end; a visually hidden table gives the same numbers to screen readers.
- **Real fixture** (`/real`): the five schedules in one table; the D2 draws as two strip plots
  (one Ink dot per draw, equal values stacked) with the real fixture's value as a
  labelled crimson line; the same segmented toggle picks the schedule shown in the map.
- **Off-week (postponed) games** are drawn on their real date: a narrow mark in the
  midweek gutter they fall in (European diamonds of the same gutter stack around it),
  with its points; the legend explains it only when the map has one.
- **Change-budget curve (11c fix):** step chart of max_i P_i over k; the do-nothing
  value is a dashed crimson line across the whole plot, drawn over the step line and
  labelled at its right end ("Do nothing (3)"); the unlimited reschedule is ringed and
  labelled "unlimited" under its k; a value after a drop sits below its dot so it never
  touches the vertical step. Σ_i P_i is the quieter second series in a three-row table
  under the chart (k / most tired team / total, total in Graphite), which is also the
  text alternative. The plot height follows the range (22 px per point, 66–150 px), so
  there is no empty area under a small curve.
- **Waiting:** a plain status sentence ("Drawing the fixture and computing match days…");
  while a new plan is computed the old map stays, dimmed to 45 %. No spinners, no
  skeletons: they would be motion outside the map.

Added to the review (§6) for these screens: summary tiles for the reveal and the real
season → tables; coloured method pills → plain row labels; a spinner → the status
sentence; a legend box for the draws → direct labels on the lines.

## 5c. Explanatory season map (step 11 fix)

User feedback on the demo season: the map needed its legend to be read. Changes, each
carrying information:

1. **Home / away:** league games are filled bars at home and outlined bars away (Paper
   fill, 1.5 px `#9AA3AA` outline; ordinary bars are at least 5 px wide so the hollow
   shows), the same logic as the European diamonds. Legend: "league game: filled home,
   outlined away".
2. **H/A breaks:** a 1.5 px Break-violet line joins the two games of every break (two
   home or two away games in consecutive weeks, as `fixture_breaks` counts them), drawn
   under the marks in the team's row. Legend: "break: two home or two away games in a
   row". The table column and the summary say "H/A breaks".
3. **International breaks:** a narrow hatched column (Rule-coloured 45° hatching)
   labelled "Intl. break" in the header, tooltip "International break, no league
   games". The word "break" alone is never used for both meanings.
4. **Match days:** the day letters of the slots (F S S M) under every week's date,
   10 px Graphite at 80 %, aligned with the slot centres; the legend no longer lists
   the days.
5. **Tooltips:** every game: "Week 3 · Sat 22 Aug · home vs Fenerbahçe · Başakşehir: no
   penalty" (or "1 point, 3 days of rest, 4 required"), then the stadium ("at Başakşehir
   Fatih Terim") and, after a reschedule, the old day. European diamonds: "UEL away, Thu
   6 Aug" and the opponent on a second line when the season has one.
6. **Team focus:** clicking a team name (▸ / ▾ after it) expands its row into a 54 px
   strip under it: per week the opponent's unique short name ("FEN", "T03" in synthetic
   seasons), "H Sat" / "A Sun" and the penalty points as a small fatigue chip; the
   team's breaks as Break lines along the strip's bottom; on the left its total penalty
   and number of H/A breaks and "Esc closes". The rows below move down; the explanation
   panel lists the penalty terms as before. Escape or a second click closes it.
7. **Pre-season:** European games before week 1 sit in a "Pre-season" column, one place
   per game in date order (10 px apart), instead of all on one spot left of week 1.
8. **Intro sentence** above the map: "Each row is a team's first half: one mark per
   game, placed on its match day; colour shows rest penalties."

Screenshots: `docs/design/11-map/` (demo-2026-27, draw 2, at 1440 × 900 and 1920 × 1080,
team focus, European and international-break tooltips; 2025-26 views as before).

## 6. Review of the first draft against the "avoid" list

The first draft (my sketch before this document) had seven things the brief rules out
or that drift towards a generated look. Changes:

| First draft | Rule | Change |
| --- | --- | --- |
| Three summary tiles "2 / En yüksek ceza", "6 / Toplam", "4 / Cezalı takım" | no decorative "big number + small label" tiles | one sentence under the title with the numbers in weight 600 |
| Map, table and explanation each in a white rounded card with a soft shadow | no identical rounded cards with soft shadows | no cards: one hairline rule between header, map and panel; the table is part of the map rows |
| Column heads "AVRUPA · LİG · TOPLAM" in small caps with letter-spacing | no ALL-CAPS eyebrow labels | sentence-case labels at 13 px weight 500 |
| Europe in a violet (#6D4BC4) to stand apart from the warm fatigue scale | no purple / indigo | Europe blue `#1A64A6`, plus a diamond shape so colour is not the only cue |
| Points in a monospace font for alignment | no monospace for labels | tabular figures of Barlow Semi Condensed |
| "Kurayı çek →" (now "Run draw") and a fade-in of the map on load | no "→" in buttons; no fade-in on every section | a plain label; no entrance motion at all |
| Warm off-white page (#F7F1E6) behind the orange–red scale | no cream + terracotta | cool light grey Paper `#F3F4F1`; the scale's darkest steps are crimson, not terracotta |

Also checked and kept out: gradients (none: all fills flat), emoji (none), black + acid
green (Moved is a deep green on a light page, used only for moved games), hover
animation on every element (only the tooltip appears, without transition).

## 7. Accessibility and quality floor

- WCAG AA: body text Ink on Paper 14.7 : 1, secondary Graphite 5.8 : 1, digits on the
  fatigue fills ≥ 5.1 : 1 (table in §2); mark outlines ≥ 3.6 : 1 against Paper. The
  first palette had step 3 at `#D8573C`, whose white digit measured 3.9 : 1; it was
  darkened to `#C2412F`.
- Colour is never alone: digits for points, diamond for Europe, ring for selection,
  weight and band for the selected team.
- Visible focus on every interactive element; the map is operable by keyboard.
- Target 1280–1440 px wide; usable on a tablet (horizontal scroll of the map only).
- Numbers in the map, the table and the summary come from the same API response
  (`PlanOut`), so they always agree with `fixture_opt.fairness`.
