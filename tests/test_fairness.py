"""Hand-computed penalty examples and hard-rule checks for fairness.penalties (MODEL §2).

Default parameters: r_A^home = 3, r_A^away = 4, r_B = 3, r_L = 5, β = 1,
φ(1) = 1, φ(2) = 3, φ(3) = 6.

Calendar of the test seasons (match days Fri, Sat, Sun, Mon; international break after
week 2):
    week 1: Fri 2025-08-08, Sat 08-09, Sun 08-10, Mon 08-11
    week 2: Fri 2025-08-15, Sat 08-16, Sun 08-17, Mon 08-18
    (no league weekend 08-22..08-25)
    week 3: Fri 2025-08-29, Sat 08-30, Sun 08-31, Mon 09-01
"""

import datetime as dt
from pathlib import Path

import pytest

from fixture_opt.calendar import league_rest_cost, rest_eu
from fixture_opt.classes import RULES
from fixture_opt.domain import EuropeGame, Fixture, Game, Schedule
from fixture_opt.fairness import city_cap_weeks, fixture_violations, penalties, penalty_items
from fixture_opt.inputs.load import load_season, season_from_dict
from fixture_opt.params import Params
from fixture_opt.template import circle_template


def D(month: int, day: int) -> dt.date:
    return dt.date(2025, month, day)


def make_season(n_teams=4, europe=(), big=(), groups=(), stadium=None, capacity=2):
    names = [chr(ord("A") + i) for i in range(n_teams)]
    stadium = stadium or {}
    weeks, d = [], D(8, 8)
    for w in range(n_teams + n_teams % 2 - 1):
        weeks.append(d)
        d += dt.timedelta(days=14 if w == 1 else 7)
    return season_from_dict(
        {
            "name": "test",
            "teams": [{"name": t, "stadium": stadium.get(t, f"S{t}")} for t in names],
            "big_teams": list(big),
            "city_groups": [
                {"name": g, "teams": ts, "max_home_per_week": c} for g, ts, c in groups
            ],
            "match_days": [{"day": x, "capacity": capacity} for x in ("Fri", "Sat", "Sun", "Mon")],
            "weeks": weeks,
            "europe": [
                {"team": t, "date": e, "venue": v, "competition": "UEL"} for t, e, v in europe
            ],
        }
    )


def schedule(rows) -> Schedule:
    """rows: (week 1-based, home, away, date)."""
    games = tuple(Game(w - 1, h, a) for w, h, a, _ in rows)
    return Schedule(Fixture(games), tuple(d for *_, d in rows))


# ---- European rest ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "league_date, expected",
    [
        (D(8, 15), 3),  # Thu home → Fri: 1 day, r_A^home − 1 = 2 short → φ(2) = 3
        (D(8, 16), 1),  # Thu home → Sat: 2 days, 1 short → φ(1) = 1
        (D(8, 17), 0),  # Thu home → Sun: 3 days = r_A^home → 0
    ],
)
def test_after_european_home_game(league_date, expected):
    s = make_season(europe=[("A", D(8, 14), "home")])
    r = penalties(s, schedule([(2, "A", "B", league_date)]))
    assert r.of("A").eu == expected
    assert r.of("B").eu == 0  # B has no European game


@pytest.mark.parametrize(
    "league_date, expected",
    [
        (D(8, 16), 3),  # Thu away → Sat: 2 days, r_A^away − 2 = 2 short → φ(2) = 3
        (D(8, 17), 1),  # Thu away → Sun: 3 days, 1 short → φ(1) = 1
        (D(8, 18), 0),  # Thu away → Mon: 4 days = r_A^away → 0
    ],
)
def test_after_european_away_game(league_date, expected):
    s = make_season(europe=[("A", D(8, 14), "away")])
    assert penalties(s, schedule([(2, "B", "A", league_date)])).of("A").eu == expected


@pytest.mark.parametrize(
    "league_date, expected",
    [
        (D(8, 11), 3),  # Mon → Tue: 1 day, r_B − 1 = 2 short → φ(2) = 3
        (D(8, 10), 1),  # Sun → Tue: 2 days, r_B − 2 = 1 short → φ(1) = 1
        (D(8, 9), 0),  # Sat → Tue: 3 days = r_B → 0
    ],
)
def test_before_european_game(league_date, expected):
    s = make_season(europe=[("A", D(8, 12), "home")])
    assert penalties(s, schedule([(1, "A", "B", league_date)])).of("A").eu == expected


def test_week_hit_before_and_after_european_games():
    """A: away Thu 08-14, home Tue 08-19. League Sun 08-17:
    after Thu away: 3 days < 4 → φ(1) = 1; before Tue: 2 days < 3 → φ(1) = 1; P^EU = 2."""
    s = make_season(europe=[("A", D(8, 14), "away"), ("A", D(8, 19), "home")])
    assert penalties(s, schedule([(2, "A", "B", D(8, 17))])).of("A").eu == 2


# ---- league rest --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "first, second, expected",
    [
        (D(8, 11), D(8, 15), 1),  # Mon → Fri: 4 days, r_L − 4 = 1 → φ(1) = 1
        (D(8, 11), D(8, 16), 0),  # Mon → Sat: 5 days = r_L → 0
        (D(8, 10), D(8, 15), 0),  # Sun → Fri: 5 days → 0
    ],
)
def test_league_rest_across_a_normal_week(first, second, expected):
    s = make_season()
    r = penalties(s, schedule([(1, "A", "B", first), (2, "C", "A", second)]))
    assert r.of("A").league == expected
    assert r.of("B").league == r.of("C").league == 0  # one game each


def test_no_league_rest_penalty_across_international_break():
    """Mon 08-18 (week 2) → Fri 08-29 (week 3): 11 days → 0."""
    s = make_season()
    r = penalties(s, schedule([(2, "A", "B", D(8, 18)), (3, "C", "A", D(8, 29))]))
    assert r.of("A").league == 0


def test_league_rest_uses_date_order_for_postponed_game():
    """A's week-1 game is postponed to Wed 08-20. By date: Sat 08-16 (week 2) →
    Wed 08-20 (week 1) is 4 days → φ(1) = 1; Wed 08-20 → Fri 08-29 is 9 days → 0.
    The postponed game is reported as off_week (information, still feasible)."""
    s = make_season()
    r = penalties(
        s,
        schedule(
            [
                (1, "A", "B", D(8, 20)),
                (2, "C", "A", D(8, 16)),
                (3, "A", "D", D(8, 29)),
            ]
        ),
    )
    assert r.of("A").league == 1
    assert [v.kind for v in r.violations] == ["off_week"]
    assert r.feasible


# ---- breaks -------------------------------------------------------------------------------


def test_breaks_home_home_and_away_away():
    """A: home, home, away → 1 break; B: away, away, home → 1 break;
    C: away (week 2), home (week 3) → 0; D: home (week 2), away (week 3) → 0.
    Breaks are reported separately and are not part of P_i (DECISIONS #26)."""
    s = make_season()
    r = penalties(
        s,
        schedule(
            [
                (1, "A", "B", D(8, 9)),
                (2, "A", "C", D(8, 16)),
                (2, "D", "B", D(8, 16)),
                (3, "B", "A", D(8, 30)),
                (3, "C", "D", D(8, 30)),
            ]
        ),
    )
    assert r.breaks_of("A") == 1  # H H A
    assert r.breaks_of("B") == 1  # A A H
    assert r.breaks_of("C") == 0  # A H
    assert r.breaks_of("D") == 0  # H A
    assert r.total_breaks == 2
    assert r.total == 0 and r.max == 0  # no rest penalty at all
    assert r.to_dict()["total_breaks"] == 2


def test_bye_week_breaks_no_chain():
    """5 teams → BYE padding; E has a bye in week 2. E: home week 1, home week 3 →
    not consecutive weeks → 0 breaks; gap Sat 08-09 → Sat 08-30 → 0 league rest.
    BYE gets no entry in the report."""
    s = make_season(n_teams=5)
    r = penalties(s, schedule([(1, "E", "A", D(8, 9)), (3, "E", "B", D(8, 30))]))
    assert r.of("E").total == 0 and r.breaks_of("E") == 0
    assert [t for t, _ in r.penalties] == ["A", "B", "C", "D", "E"]


# ---- totals -------------------------------------------------------------------------------


def test_report_totals_max_and_key():
    """A: P^EU = 3 (Thu home → Fri), P^L = 1 (Mon → Fri) → P_A = 4; A is at home in
    weeks 1 and 2 → 1 break, reported but not in P_A. B, C: one game each → 0."""
    s = make_season(europe=[("A", D(8, 14), "home")])
    r = penalties(
        s,
        schedule([(1, "A", "B", D(8, 11)), (2, "A", "C", D(8, 15))]),
    )
    a = r.of("A")
    assert (a.eu, a.league, a.total) == (3, 1, 4)
    assert r.breaks_of("A") == 1 and r.total_breaks == 1
    assert r.max == 4 and r.total == 4 and r.key() == (4, 4)
    assert r.teams_with_penalty == ("A",)
    assert r.to_dict()["teams"]["A"] == {"eu": 3, "league": 1, "total": 4, "breaks": 1}


def test_parameters_change_the_penalty():
    """With r_L = 6, Mon → Sat (5 days) is 1 short → φ(1) = 1."""
    assert league_rest_cost(D(8, 11), D(8, 16), Params(rest_league=6)) == 1
    assert league_rest_cost(D(8, 11), D(8, 16)) == 0
    e = EuropeGame("A", D(8, 14), "home")
    assert rest_eu(D(8, 14), e) == 0  # same date: a hard violation, not a penalty


def test_schedule_from_days_uses_season_calendar():
    s = make_season()
    f = Fixture((Game(0, "A", "B"), Game(2, "C", "D")))
    sch = Schedule.from_days(s, f, ["Mon", "Fri"])
    assert sch.dates == (D(8, 11), D(8, 29))
    assert sch.date_of(Game(2, "C", "D")) == D(8, 29)
    with pytest.raises(ValueError):
        Schedule(f, (D(8, 11),))


# ---- hard rules ---------------------------------------------------------------------------


def kinds(report) -> list[str]:
    return sorted(v.kind for v in report.violations)


def test_league_game_on_european_date_is_a_violation():
    s = make_season(europe=[("A", D(8, 9), "home")])
    r = penalties(s, schedule([(1, "B", "A", D(8, 9))]))
    assert kinds(r) == ["europe_same_date"]
    assert r.of("A").eu == 0 and not r.feasible
    assert "UEL" in r.violations[0].message


def test_two_games_one_date_and_one_week():
    s = make_season()
    r = penalties(s, schedule([(1, "A", "B", D(8, 9)), (1, "A", "C", D(8, 9))]))
    assert kinds(r) == ["two_games_one_date", "two_games_one_week"]


def test_capacity():
    s = make_season(n_teams=6, capacity=2)
    r = penalties(
        s,
        schedule([(1, "A", "B", D(8, 8)), (1, "C", "D", D(8, 8)), (1, "E", "F", D(8, 8))]),
    )
    assert kinds(r) == ["capacity"]
    assert "3 games on Fri" in r.violations[0].message


def test_shared_stadiums():
    """A, B share an S_2 stadium (both home in week 1); C, D, E share an S_3 stadium
    (C and D host on the same date)."""
    stadium = {"A": "Arena", "B": "Arena", "C": "Dome", "D": "Dome", "E": "Dome"}
    s = make_season(n_teams=6, stadium=stadium, capacity=3)
    r = penalties(
        s,
        schedule(
            [
                (1, "A", "F", D(8, 9)),
                (1, "B", "E", D(8, 10)),
                (2, "C", "A", D(8, 16)),
                (2, "D", "F", D(8, 16)),
                (2, "E", "B", D(8, 17)),
            ]
        ),
    )
    assert kinds(r) == ["s2_pair", "s3_stadium"]


def test_big_team_spacing_and_city_cap():
    s = make_season(n_teams=6, big=["A", "B"], groups=[("City", ["C", "D", "E"], 1)])
    r = penalties(
        s,
        schedule(
            [
                (1, "C", "A", D(8, 9)),  # C meets big A in week 1 …
                (1, "D", "E", D(8, 9)),  # two City hosts in week 1 (cap 1)
                (2, "B", "C", D(8, 16)),  # … and big B in week 2
            ]
        ),
    )
    assert kinds(r) == ["big_spacing", "city_cap"]
    spacing = next(v for v in r.violations if v.kind == "big_spacing")
    assert spacing.teams == ("C",) and spacing.week == 0


def test_unknown_team_raises():
    with pytest.raises(ValueError, match="not in the season"):
        penalties(make_season(), schedule([(1, "A", "Z", D(8, 9))]))


# ---- whole template fixture -----------------------------------------------------------------


def test_template_fixture_breaks_match_template():
    """Slot p → p-th team of synth-8 in the identity order: the breaks of every team equal the
    template's slot breaks (n − 2 = 6 in total); one game per team and week, no clash."""
    s = load_season(Path(__file__).resolve().parents[1] / "seasons" / "synth-8" / "season.yaml")
    t = circle_template(s.n)
    names = s.team_names
    games = tuple(Game(w, names[h], names[a]) for w, h, a in t.slot_games())
    days = [s.day_names[1]] * len(games)  # all on Saturday: only capacity can be violated
    r = penalties(s, Schedule.from_days(s, Fixture(games), days))
    assert [r.breaks_of(x) for x in names] == list(t.slot_breaks())
    assert r.total_breaks == s.n - 2
    assert {v.kind for v in r.violations} <= {
        "capacity",
        "big_spacing",
        "city_cap",
        "s2_pair",
        "europe_same_date",
    }
    assert not [v for v in r.violations if v.kind.startswith("two_games")]


# ---- draw-level rules on a fixture --------------------------------------------------------


def test_fixture_violations_follow_the_rules():
    """Same fixture: D2 rules see the S_2 pair, big spacing and city cap; D1 only big
    spacing; D0 only the one-game-per-week rule (always on)."""
    stadium = {"A": "Arena", "B": "Arena"}
    s = make_season(n_teams=6, big=["E", "F"], groups=[("City", ["C", "D"], 1)], stadium=stadium)
    f = Fixture(
        (
            Game(0, "A", "E"),  # A meets big E in week 1 …
            Game(0, "B", "D"),  # A and B (same stadium) both at home
            Game(0, "C", "F"),  # C at home (cap 1 reached, not exceeded)
            Game(1, "F", "A"),  # … and big F in week 2
            Game(1, "C", "B"),
            Game(1, "D", "E"),  # C and D both at home: city cap 1
        )
    )
    kinds_of = {
        d: sorted(v.kind for v in fixture_violations(s, f, RULES[d])) for d in ("D0", "D1", "D2")
    }
    assert kinds_of["D0"] == []
    assert kinds_of["D1"] == ["big_spacing"]
    assert kinds_of["D2"] == ["big_spacing", "city_cap", "s2_pair"]
    twice = Fixture(f.games + (Game(1, "A", "C"),))
    assert "two_games_one_week" in [v.kind for v in fixture_violations(s, twice, RULES["D0"])]


def test_city_cap_weeks_metric():
    """City {C, D} with cap 1: week 1 has 1 home game (at the cap), week 2 has 0."""
    s = make_season(n_teams=6, groups=[("City", ["C", "D"], 1)])
    f = Fixture((Game(0, "C", "A"), Game(1, "A", "D")))
    assert city_cap_weeks(s, f) == 1


@pytest.mark.parametrize("table", ["increasing", "linear"])
@pytest.mark.parametrize("name", ["2024-25", "2025-26"])
def test_penalty_items_add_up_to_p_i(name, table):
    """The explained terms (UI) reproduce P_i^EU and P_i^L of THE penalty function."""
    import csv

    root = Path(__file__).resolve().parents[1] / "seasons" / name
    season = load_season(root / "season.yaml")
    with (root / "real_fixture.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    fixture = Fixture(tuple(Game(int(r["week"]) - 1, r["home"], r["away"]) for r in rows))
    schedule = Schedule(fixture, tuple(dt.date.fromisoformat(r["date"]) for r in rows))
    params = Params(penalty_table=table)
    report = penalties(season, schedule, params)
    items = penalty_items(season, schedule, params)
    assert items
    for team, p in report.penalties:
        mine = [i for i in items if i.team == team]
        assert sum(i.points for i in mine if i.kind != "league") == p.eu
        assert sum(i.points for i in mine if i.kind == "league") == p.league
    for i in items:
        assert i.points == params.phi(i.required - i.rest) and 0 < i.rest < i.required
