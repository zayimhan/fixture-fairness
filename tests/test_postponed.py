"""Step 10b: closed days, postponed games and the real seasons (docs/MODEL.md §7,
docs/INPUT_SCHEMA.md).

* closed day: capacity 0 in one week only;
* postponed game: fixed to its date (extra day index K), outside the day capacity, its
  rest costs count where it is played (date order), in C1, the greedy baselines and the
  reschedule; ignored by a new draw (`plan`, `postponed=False`);
* a game without an allowed day gets "Postpone this game" instead of "infeasible";
* the real seasons 2024-25 (19 teams, BYE) and 2025-26 (18 teams) load and run.

Step 10d: `week_capacities` (C_{wd} of single weeks), `same_slots`, the reveal scenario
(`europe_on_weekday`, `played_weeks_before`, `reveal`) and the CLI command `reveal`.
"""

import copy
import csv
import datetime as dt
from functools import cache
from pathlib import Path

import pytest

from fixture_opt import api
from fixture_opt.days.data import day_data
from fixture_opt.days.greedy import assign_greedy
from fixture_opt.domain import Fixture, Game
from fixture_opt.inputs.load import read_raw, season_from_dict, season_to_yaml

ROOT = Path(__file__).resolve().parents[1]
REAL = {"2024-25": (19, 19, 3), "2025-26": (18, 17, 6)}  # teams, weeks, postponed games
TUE = dt.date(2025, 8, 19)  # synth-8: between week 2 (Fri 15 – Mon 18) and week 3 (Fri 22)


@cache
def synth8_raw() -> dict:
    return read_raw(ROOT / "seasons" / "synth-8" / "season.yaml")


def raw() -> dict:
    return copy.deepcopy(synth8_raw())


@cache
def draw0() -> Fixture:
    season = season_from_dict(raw())
    return api.run_draw(season, api.design_draw(season, "D2"), 0)


def postponed_game() -> Game:
    """A week-1 game of draw 0 whose teams also play in weeks 2 and 3 (always true)."""
    return draw0().games_of_week(0)[0]


def season_with_postponed(date: dt.date = TUE) -> api.Season:
    g = postponed_game()
    r = raw()
    r["postponed"] = [{"home": g.home, "away": g.away, "week": 1, "date": date.isoformat()}]
    return season_from_dict(r)


# ---- schema ------------------------------------------------------------------------------


def test_closed_day_has_capacity_zero_in_that_week_only():
    r = raw()
    r["closed_days"] = [{"week": 2, "day": "fri", "note": "before a break"}]
    season = season_from_dict(r)
    assert season.capacity("Fri", 1) == 0
    assert season.capacity("Fri", 0) == season.capacity("Fri") == 1
    a = api.assign_days(season, draw0())
    assert a.feasible
    assert dt.date(2025, 8, 15) not in a.schedule.dates  # Fri of week 2
    moved = list(a.schedule.dates)
    w2 = [j for j, g in enumerate(draw0().games) if g.week == 1]
    moved[w2[0]] = dt.date(2025, 8, 15)
    report = api.evaluate(season, api.Schedule(draw0(), tuple(moved)))
    assert any(v.kind == "capacity" and v.week == 1 for v in report.violations)


def _issues(r: dict) -> dict[str, str]:
    return {i.path: i.message for i in api.validate(r) if i.severity == "error"}


@pytest.mark.parametrize(
    "field, value, path, text",
    [
        ("closed_days", [{"week": 9, "day": "Fri"}], "closed_days[0].week", "not in 1..7"),
        ("closed_days", [{"week": 1, "day": "Tue"}], "closed_days[0].day", "not a match day"),
        (
            "closed_days",
            [{"week": 1, "day": "Sat"}, {"week": 1, "day": "Sun"}],
            "closed_days",
            "below 4 games",
        ),
        (
            "week_capacities",
            [{"week": 0, "day": "Fri", "capacity": 1}],
            "week_capacities[0].week",
            "not in 1..7",
        ),
        (
            "week_capacities",
            [{"week": 1, "day": "Wed", "capacity": 1}],
            "week_capacities[0].day",
            "not a match day",
        ),
        (
            "week_capacities",
            [{"week": 1, "day": "Sat", "capacity": -1}],
            "week_capacities[0].capacity",
            "negative",
        ),
        (
            "week_capacities",
            [{"week": 1, "day": "Sat", "capacity": 1}, {"week": 1, "day": "sat", "capacity": 2}],
            "week_capacities[1]",
            "two capacities",
        ),
        (
            "week_capacities",
            [{"week": 1, "day": "Sat", "capacity": 0}, {"week": 1, "day": "Sun", "capacity": 0}],
            "week_capacities",
            "below 4 games",
        ),
        (
            "postponed",
            [{"home": "Team 01", "away": "Team 99", "week": 1, "date": "2025-08-19"}],
            "postponed[0].away",
            "unknown team",
        ),
        (
            "postponed",
            [{"home": "Team 01", "away": "Team 02", "week": 1, "date": "2025-08-17"}],
            "postponed[0].date",
            "lies on the match days of week 2",
        ),
        (
            "postponed",
            [
                {"home": "Team 01", "away": "Team 02", "week": 1, "date": "2025-08-19"},
                {"home": "Team 03", "away": "Team 01", "week": 1, "date": "2025-08-20"},
            ],
            "postponed[1]",
            "two postponed games in week 1",
        ),
    ],
)
def test_broken_closed_days_and_postponed_games(field, value, path, text):
    r = raw()
    r[field] = value
    issues = _issues(r)
    assert text in issues.get(path, ""), issues


def test_week_capacity_and_closed_day_on_the_same_day():
    r = raw()
    r["closed_days"] = [{"week": 1, "day": "Fri"}]
    r["week_capacities"] = [{"week": 1, "day": "Fri", "capacity": 1}]
    assert "also in closed_days" in _issues(r)["week_capacities[0]"]


def test_week_capacity_replaces_the_day_capacity_in_one_week():
    r = raw()
    days = [m["day"] for m in r["match_days"]]
    r["week_capacities"] = [{"week": 2, "day": days[0], "capacity": 0}]
    season = season_from_dict(r)
    assert season.capacity(days[0], 1) == 0
    assert season.capacity(days[0], 0) == season.capacity(days[0])
    for method in ("C0", "C0-fair", "C1"):
        a = api.assign_days(season, draw0(), method)
        assert a.feasible and season.date(1, days[0]) not in a.schedule.dates
    import yaml

    assert season_from_dict(yaml.safe_load(season_to_yaml(season))) == season


def test_round_trip_with_closed_days_and_postponed_games():
    r = raw()
    r["closed_days"] = [{"week": 2, "day": "Fri", "note": "x"}]
    season = season_with_postponed()
    season = season_from_dict({**season.to_dict(), "closed_days": r["closed_days"]})
    import yaml

    again = season_from_dict(yaml.safe_load(season_to_yaml(season)))
    assert again == season and again.postponed and again.closed


# ---- Stage C -----------------------------------------------------------------------------


def test_postponed_game_is_fixed_outside_the_capacity():
    season, fixture, g = season_with_postponed(), draw0(), postponed_game()
    m = fixture.games.index(g)
    data = day_data(season, fixture)
    K = len(season.day_names)
    assert data.allowed[m] == (K,) and data.dates[m][K] == TUE
    for method in ("C0", "C0-fair", "C1"):
        a = api.assign_days(season, fixture, method)
        assert a.feasible and a.schedule.date_of(g) == TUE
        report = api.evaluate(season, a.schedule)
        assert (a.z_star, a.total) == (report.max, report.total)  # model = fairness
        assert report.feasible, report.hard_violations  # outside the capacity
        assert [v.kind for v in report.violations] == ["off_week"]
        assert "postponed in the season file" in report.violations[0].message


def test_rest_pairs_follow_the_date_order():
    """Team order: week 2, the postponed week-1 game (Tue 19), week 3. Pairs to and from
    the postponed game exist; a pair week 1 → week 2 of that team does not."""
    season, fixture, g = season_with_postponed(), draw0(), postponed_game()
    m = fixture.games.index(g)
    data = day_data(season, fixture)
    for team in (g.home, g.away):
        pairs = [(p.m1, p.m2) for p in data.pairs if p.team == team]
        before = next(
            j for j, x in enumerate(fixture.games) if x.week == 1 and team in (x.home, x.away)
        )
        after = next(
            j for j, x in enumerate(fixture.games) if x.week == 2 and team in (x.home, x.away)
        )
        assert (before, m) in pairs and (m, after) in pairs  # Tue → Fri is 3 days < r_L


def test_greedy_places_the_postponed_game_in_date_order():
    """The greedy baselines place the postponed game after week 2 (whose day decides its
    rest cost), so every predecessor in a team's date order is placed first."""
    from fixture_opt.days.greedy import greedy_days

    season, fixture, g = season_with_postponed(), draw0(), postponed_game()
    data = day_data(season, fixture)
    for method in ("C0", "C0-prio", "C0-fair"):
        choice, fallbacks = greedy_days(data, method)
        assert -1 not in choice and not fallbacks
        assert choice[fixture.games.index(g)] == len(season.day_names)
        a = assign_greedy(season, fixture, method=method)
        assert a.schedule.date_of(g) == TUE


def test_blocked_game_asks_to_be_postponed():
    """European games on every match day of a week: C1 explains which game to postpone;
    with that game in `postponed` the season is solvable again."""
    g = postponed_game()
    r = raw()
    r["europe"] = [
        {
            "team": g.home,
            "date": (dt.date(2025, 8, 8) + dt.timedelta(days=k)).isoformat(),
            "venue": "home",
            "competition": "X",
        }
        for k in range(4)
    ]
    a = api.assign_days(season_from_dict(r), draw0())
    assert not a.feasible
    assert f"{g.home}–{g.away} (week 1) has no allowed match day" in a.reason
    assert "Postpone this game" in a.reason
    r["postponed"] = [{"home": g.home, "away": g.away, "week": 1, "date": "2025-08-19"}]
    assert api.assign_days(season_from_dict(r), draw0()).feasible


def test_reschedule_keeps_a_postponed_game():
    season, fixture, g = season_with_postponed(), draw0(), postponed_game()
    published = api.assign_days(season, fixture).schedule
    r = api.reschedule(season, published, last_played_week=1)
    assert r.feasible and r.schedule.date_of(g) == TUE and not r.moves


def test_a_new_draw_ignores_the_postponed_list():
    season, g = season_with_postponed(), postponed_game()
    p = api.plan(season, "D2", 0)  # draw 0 contains g, but in a new draw it is not postponed
    assert p.ok and p.schedule.date_of(g) != TUE
    a = api.assign_days(season, draw0(), postponed=False)
    assert a.schedule.date_of(g) != TUE


# ---- real seasons ------------------------------------------------------------------------


@cache
def real(name: str) -> tuple[api.Season, api.Schedule]:
    season = api.load_season(ROOT / "seasons" / name / "season.yaml")
    with (ROOT / "seasons" / name / "real_fixture.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    fixture = Fixture(tuple(Game(int(x["week"]) - 1, x["home"], x["away"]) for x in rows))
    return season, api.Schedule(fixture, tuple(dt.date.fromisoformat(x["date"]) for x in rows))


@pytest.mark.parametrize("name", REAL)
def test_real_season_files(name):
    teams, weeks, postponed = REAL[name]
    path = ROOT / "seasons" / name / "season.yaml"
    assert api.validate_file(path) == []
    season, schedule = real(name)
    assert (season.n_teams, season.n_weeks, len(season.postponed)) == (teams, weeks, postponed)
    assert len(season.closed) == 6
    report = api.evaluate(season, schedule)
    assert report.feasible, report.hard_violations  # organiser rules hold, off-week = info
    assert sum(v.kind == "off_week" for v in report.violations) == postponed


def test_neutral_venue_home_game_counts_as_away():
    season, _ = real("2024-25")
    e = next(e for e in season.europe if e.date == dt.date(2024, 11, 28) and e.team == "Beşiktaş")
    assert e.venue == "away"


@pytest.mark.parametrize("name", REAL)
def test_pipeline_runs_on_the_real_seasons(name):
    """Same code path for 19 teams (BYE) and 18 teams: new days for the real pairings with
    the postponed games fixed, and one D2 draw with C1."""
    season, schedule = real(name)
    a = api.assign_days(season, schedule.fixture, "C1")
    assert a.feasible and a.z_proven
    report = api.evaluate(season, a.schedule)
    assert (a.z_star, a.total) == (report.max, report.total) and report.feasible
    assert a.z_star <= api.evaluate(season, schedule).max
    for g in schedule.games:
        if season.postponed_date(g):
            assert a.schedule.date_of(g) == season.postponed_date(g)
    p = api.plan(season, "D2", 0)
    assert p.ok and p.report.feasible


def test_score_fixture_matches_evaluate():
    season, schedule = real("2025-26")
    rows = [
        {"week": g.week + 1, "date": d.isoformat(), "home": g.home.upper(), "away": g.away}
        for g, d in schedule.dated_games()
    ]
    report = api.score_fixture(season, rows)  # names matched like the season file
    assert report == api.evaluate(season, schedule)
    path = ROOT / "seasons" / "2025-26" / "real_fixture.csv"
    assert api.load_real_fixture(season, path).dates == schedule.dates


def test_real_schedule_reports_every_bad_row():
    season, _ = real("2025-26")
    rows = [
        {"week": 1, "date": "2025-08-08", "home": "Galatasaray", "away": "Nobody"},
        {"week": 40, "date": "2025-08-08", "home": "Galatasaray", "away": "Fenerbahçe"},
        {"week": 1, "date": "8 Aug", "home": "Galatasaray", "away": "Fenerbahçe"},
    ]
    with pytest.raises(api.InputError) as e:
        api.real_schedule(season, rows)
    paths = [i.path for i in e.value.issues]
    assert paths == ["rows[0]", "rows[1].week", "rows[2]"]


# ---- step 10d ----------------------------------------------------------------------------


@pytest.mark.parametrize("name", REAL)
def test_same_slots_reproduce_the_real_games_per_day(name):
    """Week capacities = the real games per day: the real fixture fits them exactly, and
    C1 on the same pairings keeps the real number of games on every day of every week."""
    season, schedule = real(name)
    same = api.same_slots(season, schedule)
    assert api.evaluate(same, schedule).feasible
    a = api.assign_days(same, schedule.fixture, "C1")
    assert a.feasible and a.z_proven

    def per_day(s: api.Schedule) -> dict:
        out: dict = {}
        for g, t in s.dated_games():
            if not season.postponed_date(g):
                out[g.week, t] = out.get((g.week, t), 0) + 1
        return out

    assert per_day(a.schedule) == per_day(schedule)
    assert a.z_star <= api.evaluate(season, schedule).max


def test_europe_on_weekday_and_played_weeks():
    season, _ = real("2025-26")
    first = dt.date(2025, 9, 18)
    planned = api.europe_on_weekday(season, first, "Thu")
    assert len(planned.europe) == len(season.europe)
    for e in planned.europe:
        assert e.date < first or e.date.weekday() == 3
    assert {e for e in planned.europe if e.date < first} == {
        e for e in season.europe if e.date < first
    }
    w0 = api.played_weeks_before(season, first)
    last = season.day_names[-1]
    assert season.date(w0 - 1, last) < first <= season.date(w0, last)


def test_reveal_on_the_real_pairings():
    """Plan on Thursday, reveal the real days: the published days under the real calendar
    are "do nothing"; the reschedule is never worse and keeps the played weeks."""
    season, schedule = real("2025-26")
    r = api.reveal(season, dt.date(2025, 9, 18), fixture=schedule.fixture, budget_curve=True)
    assert r.ok and r.last_played_week == 5 and len(r.moved) == 6
    assert all(new.weekday() in (1, 2) and old.weekday() == 3 for _, old, new in r.moved)
    assert r.nothing == api.evaluate(season, r.published)
    assert r.result.z_star <= r.nothing.max
    assert all(mv.game.week >= r.last_played_week for mv in r.result.moves)
    assert len(r.budget) == r.result.changes


def test_reveal_moved_games_without_opponents():
    """The moved list pairs every European game with its own assumed date, also when the
    games have no opponent (team, competition and venue alone repeat within a season)."""
    season, schedule = real("2025-26")
    raw = season.to_dict()
    for e in raw["europe"]:
        del e["opponent"]
    bare = api.season_from_dict(raw)
    first = dt.date(2025, 9, 18)
    r = api.reveal(bare, first, fixture=schedule.fixture)
    with_opponents = api.reveal(season, first, fixture=schedule.fixture)
    assert r.moved == with_opponents.moved and len(r.moved) == 6
    assert all(new - old in (dt.timedelta(-2), dt.timedelta(-1)) for _, old, new in r.moved)
    assumed = sorted((e.team, e.date) for e in r.season_planned.europe)
    assert sorted((e.team, e.date) for e in bare.europe if e.date < first) == [
        x for x in assumed if x[1] < first
    ]


def test_cli_reveal(capsys):
    """The live demo: a D2/C1 draw planned on Thursday, real days revealed, rescheduled."""
    from fixture_opt import cli

    path = ROOT / "seasons" / "2025-26" / "season.yaml"
    code = cli.main(["reveal", str(path), "--from", "2025-09-18", "--seed", "5", "--budget-curve"])
    out = capsys.readouterr().out
    assert code == 0
    assert "played weeks 1..5" in out and "European games on another day than planned: 6" in out
    assert "Do nothing, real calendar:" in out and "Budget curve" in out
    assert "(= unlimited)" in out
