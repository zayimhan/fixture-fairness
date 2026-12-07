# Season input file

One season = **one YAML file** (`seasons/<name>/season.yaml`). It holds everything the user
enters by hand; the future UI produces exactly the same object. It is parsed and
validated by pydantic models in `fixture_opt/inputs/` and converted into the frozen
domain object `Season` (`fixture_opt/domain.py`). JSON with the same structure is also
accepted.

Fixed parameters (rest days, penalty table, break penalty) are **not** part of this file;
they live in `fixture_opt/params.py` (see `docs/MODEL.md`, section 1).

## Example

```yaml
name: synth-18                 # free text, used for output folders
league: Example League         # free text
teams:                         # every team has exactly one home stadium
  - {name: Team 01, stadium: Stadium A}
  - {name: Team 02, stadium: Stadium A}     # shares Stadium A with Team 01
  - {name: Team 03, stadium: Stadium C}
  # ...
big_teams: [Team 03, Team 04, Team 05, Team 06]
city_groups:
  - name: City 1
    teams: [Team 01, Team 02, Team 03, Team 07]
    max_home_per_week: 2
match_days:                    # in calendar order within a week
  - {day: Fri, capacity: 1}
  - {day: Sat, capacity: 4}
  - {day: Sun, capacity: 4}
  - {day: Mon, capacity: 2}
weeks:                         # date of the FIRST match day of each league week, in order.
  - 2025-08-08                 # International breaks: simply leave those weekends out.
  - 2025-08-15
  # ... (n − 1 dates for the first half)
europe:                        # every European game of the league's teams in the period
  - {team: Team 03, date: 2025-09-16, venue: away, competition: UCL, opponent: Club X}
  # ...
closed_days:                   # optional: a match day without league games in one week
  - {week: 4, day: Mon, note: week before an international break}
week_capacities:               # optional: capacity of one match day in one week only
  - {week: 2, day: Sat, capacity: 3}   # (replaces C_d there; e.g. a published fixture's slots)
postponed:                     # optional: games of the PUBLISHED fixture played on a
                               # fixed date between league weeks (entered by hand)
  - {home: Team 03, away: Team 09, week: 1, date: 2025-09-17, note: European play-off}
```

## Fields and validation rules

Validation collects **all** problems and returns them as a list of readable messages
(field path + what is wrong + how to fix), so the UI can show them next to the inputs.

| Field | Type | Rules |
| --- | --- | --- |
| `name` | str | non-empty |
| `league` | str | optional |
| `teams` | list of {name, stadium} | ≥ 4 teams; names unique (case-insensitive, trimmed); stadium non-empty |
| `big_teams` | list of team names | every name in `teams`; no duplicates; may be empty |
| `city_groups` | list of {name, teams, max_home_per_week} | group names unique; every team in `teams`; a team in at most one group; `max_home_per_week` ≥ 1 |
| `match_days` | list of {day, capacity} | day ∈ Mon..Sun, no duplicates, in calendar order starting from the first match day; capacity ≥ 0; Σ capacity ≥ ⌊n/2⌋ games per week |
| `weeks` | list of dates | exactly n − 1 dates, n = number of teams after BYE padding (17 for 18 teams, 19 for 19 teams); strictly increasing; consecutive weeks do not overlap; weekday of each date = first match day |
| `europe` | list of {team, date, venue, competition?, opponent?} | team in `teams`; venue ∈ {home, away}; date not equal to any match-day date of a week (warning, not error: such a team simply cannot play that day); no team with two European games on one date |
| `closed_days` | optional list of {week, day, note?} | week in 1..number of weeks (1-based); day is one of `match_days`; no (week, day) twice; every week keeps room for its games: Σ capacity of its open days ≥ ⌊n/2⌋ − postponed games of that week |
| `week_capacities` | optional list of {week, day, capacity} | week in 1..number of weeks (1-based); day is one of `match_days`; capacity ≥ 0; no (week, day) twice; not also in `closed_days`; every week keeps room for its games (as for `closed_days`, with these capacities) |
| `postponed` | optional list of {home, away, week, date, note?} | teams in `teams`, different; week in 1..number of weeks (1-based); date **not** on the match days of any week (it lies between weeks, e.g. a Wednesday); a team at most once per week; a European game of either team on that date is a warning |

General rules:

- **Team names** in `big_teams`, `city_groups` and `europe` are matched to `teams`
  ignoring case, surrounding/repeated whitespace and the Turkish İ/I/ı/i difference
  (`domain.name_key`, DECISIONS #24); they are stored with the spelling used in `teams`.
  Two teams whose names match this way are duplicates. An unknown name gets a
  "did you mean …?" hint. `BYE` is reserved.
- **Match days** may be written `Fri`, `fri` or `Friday`; venues `home`/`HOME`.
- **Unknown fields** are errors (catches typos such as `big_team`).
- Validation returns all issues at once; warnings do not stop loading.
- **Closed days** give a match day capacity 0 in one week only (e.g. no Monday games in
  the week before an international break, no Friday games in the week after one).
- **Postponed games** belong to a published fixture (e.g. the real one). Stage C fixes
  such a game to its date when the fixture contains it (same week, home, away); it counts
  in the penalties where it is played and is outside the day capacity. A new draw
  ignores the list. When Stage C finds a game with no allowed match day, its message
  says to postpone that game here.

Derived automatically, never entered:

- **Shared stadiums:** teams with the same `stadium` string. Two teams → draw level
  (never both at home in one week, guaranteed by the draw design, MODEL §4). Three or more → day level (MODEL §7).
- **BYE:** added when the number of teams is odd.
- **Team classes** for the draw: from `big_teams`, `city_groups` and shared stadiums.

Feasibility pre-checks (warnings with explanation, the models report the details):

- hard rules that no draw design can satisfy together (e.g. a city cap that is too small):
  detected by solving Stage A, explained by `diagnose` (which rule, which cap would work);
- team-weeks in which no match day is free of a European same-date clash.

## Optional files next to `season.yaml`

| File | Used for |
| --- | --- |
| `real_fixture.csv` | `week,date,home,away` — the real first half, only for comparison (experiment E7) |
| `teams.csv`, `europe.csv`, `weeks.csv`, `report.md` | collected real data and its report (step 10a, `tools/collect_common.py`); `season.yaml` of a real season is written from them by `tools/season_yaml.py` |
| `sources.csv` | `file,key,field,value,source1,source2,source3,status,note` — provenance of real data (step 10); `status` ∈ verified / conflict / single-source |

Synthetic seasons (`python -m fixture_opt.synth ...`) are written in exactly the same
format, so every code path is identical for synthetic and real seasons.
