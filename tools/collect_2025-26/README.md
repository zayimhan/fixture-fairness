# Data collection for `seasons/2025-26`

TFF season page id 1768 (18 teams, weeks 1-17); UEFA season year 2026. Cross-check: the result equals the verified files of the earlier attempt (`../superlig-fixture-opt/seasons/2025-26/`: same 153 games and dates, same 32 European games), a third, independent run of the same sources.

Everything is done by `tools/collect_common.py` (standard library only) with
`config.json` from this folder: the TFF season page, the number of weeks and teams,
the download windows, and the spelling of every team in each source (TFF club id, ESPN
display name, UEFA international name → canonical name without sponsor prefixes).

```bash
DL=/some/empty/folder   # downloads (untrusted data) stay outside the repo
python -I tools/collect_common.py fetch tools/collect_2025-26/config.json $DL/2025-26
python -I tools/collect_common.py build tools/collect_2025-26/config.json $DL/2025-26 seasons/2025-26
```

| Fact | Source 1 | Source 2 |
| --- | --- | --- |
| league games (week, date, home, away, score) | TFF week pages | ESPN scoreboard API `tur.1` |
| stadium and city of every league game | TFF match pages ("STADIUM - CITY - DISTRICT") | ESPN venue (name, address city) |
| European games of Turkish clubs (first league date − 7 days … last + 7) | UEFA match API | ESPN scoreboard API `uefa.*` (incl. qualifiers) |
| international breaks | TFF week dates (no week that weekend) | ESPN `tur.1` (no game Fri–Mon) |

Output in `seasons/2025-26/`: `real_fixture.csv` (week,date,home,away), `teams.csv`,
`europe.csv`, `weeks.csv`, `sources.csv` (every fact with both sources and status
verified / conflict / single-source) and `report.md` (match days per week, games without
an allowed day, postponed games, conflicts, notes).

`season.yaml` (step 10b) holds modelling decisions as well as facts. It is written by
`tools/season_yaml.py` from the csv files above and the key `season_file` of
`config.json` (big teams, city group and cap, match days and capacities, closed days,
European venue overrides with their two sources; docs/DECISIONS.md #32–#35):

```bash
python -I tools/season_yaml.py tools/collect_2025-26/config.json seasons/2025-26
```

Build rules:
- A league game is verified if TFF and ESPN give the same date and score (dates in Turkish
  time, UTC+3).
- Home stadium = the TFF stadium of most first-half home games. ESPN keeps several
  records for one ground (renamed, English/Turkish names), so its venues are grouped by
  name tokens; verified if one ESPN ground covers more than half of those games and all
  are in the TFF city. A game is a stadium conflict only if its ESPN venue is used for
  games that TFF puts at an unrelated stadium.
- Shared stadiums: teams with the same home stadium, compared between the sources.
- The city of a stadium whose TFF label has no city is taken from the UEFA match API
  (stadium of the club's home European games).
- A European game is verified if ESPN has the same competition, date and Turkish club.
