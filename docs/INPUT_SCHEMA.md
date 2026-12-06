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

General rules:

- **Team names** in `big_teams`, `city_groups` and `europe` are matched to `teams`
  ignoring case, surrounding/repeated whitespace and the Turkish İ/I/ı/i difference
  (`domain.name_key`, DECISIONS #24); they are stored with the spelling used in `teams`.
  Two teams whose names match this way are duplicates. An unknown name gets a
  "did you mean …?" hint. `BYE` is reserved.
- **Match days** may be written `Fri`, `fri` or `Friday`; venues `home`/`HOME`.
- **Unknown fields** are errors (catches typos such as `big_team`).
- Validation returns all issues at once; warnings do not stop loading.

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
| `sources.csv` | `file,key,field,value,source1,source2,source3,status,note` — provenance of real data (step 10); `status` ∈ verified / conflict / single-source |

Synthetic seasons (`python -m fixture_opt.synth ...`) are written in exactly the same
format, so every code path is identical for synthetic and real seasons.
