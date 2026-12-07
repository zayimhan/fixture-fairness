"""Reschedule after a European date change (docs/MODEL.md §8, docs/PLAN.md step 7).

Hand-built 4-team case (penalties computed by hand below) and synth-18-hard: unchanged
calendar, one moved European game, the change-budget curve, input errors, the JSON
round trip of a published plan and the CLI.
"""

import datetime as dt
import json
from functools import cache
from pathlib import Path

import pytest

from fixture_opt import api, cli
from fixture_opt.domain import Fixture, Game
from fixture_opt.inputs.load import season_from_dict

ROOT = Path(__file__).resolve().parents[1]
HARD = ROOT / "seasons" / "synth-18-hard" / "season.yaml"
D = dt.date


# ---- hand-built case ----------------------------------------------------------------------


def small(europe_date: D):
    """4 teams, 3 weeks starting Fri 2025-08-08, match days Fri (1) / Sat (2) / Sun (2);
    A plays a UEL home game on `europe_date`."""
    return season_from_dict(
        {
            "name": "small",
            "teams": [{"name": t, "stadium": f"S{t}"} for t in "ABCD"],
            "match_days": [
                {"day": "Fri", "capacity": 1},
                {"day": "Sat", "capacity": 2},
                {"day": "Sun", "capacity": 2},
            ],
            "weeks": [D(2025, 8, 8), D(2025, 8, 15), D(2025, 8, 22)],
            "europe": [{"team": "A", "date": europe_date, "venue": "home", "competition": "UEL"}],
        }
    )


AD = Game(2, "A", "D")
PUBLISHED_ROWS = [  # (game, date)
    (Game(0, "A", "B"), D(2025, 8, 9)),  # Sat
    (Game(0, "C", "D"), D(2025, 8, 9)),  # Sat
    (Game(1, "C", "A"), D(2025, 8, 17)),  # Sun
    (Game(1, "D", "B"), D(2025, 8, 16)),  # Sat
    (AD, D(2025, 8, 22)),  # Fri
    (Game(2, "B", "C"), D(2025, 8, 23)),  # Sat
]


def published():
    games, dates = zip(*PUBLISHED_ROWS, strict=True)
    return api.Schedule(Fixture(games), dates)


def test_hand_case_one_moved_european_game():
    """Published with A's UEL home game on Thu 08-14: A's next game C–A is on Sun 08-17
    (3 days, r_A^home = 3 → 0), all league rests ≥ 5 days → every P_i = 0.

    UEFA moves the game to Thu 08-21; week 1 is played (N = 1). Unchanged, A–D on Fri
    08-22 is 1 day after it: φ(3 − 1) = 3 for A. Moving A–D to Sat (2 days) costs φ(1) = 1,
    to Sun 08-24 (3 days) 0; C–A on Sun 08-17 is 4 days before the new date (r_B = 3 → 0)
    and D's rest Sat 08-16 → Sun 08-24 is 8 days. So step 1 gives Z* = 0, step 2 (changes)
    one change: A–D Fri 08-22 → Sun 08-24 (Sun capacity 2, B–C stays on Sat), step 3 Σ = 0.
    With budget k = 0 nothing may move: max = Σ = 3 (A)."""
    old, new = small(D(2025, 8, 14)), small(D(2025, 8, 21))
    assert api.evaluate(old, published()).total == 0
    assert api.evaluate(new, published()).of("A").total == 3

    r = api.reschedule(new, published(), 1, season_published=old)
    assert r.feasible and (r.z_star, r.total, r.changes) == (0, 0, 1)
    assert [(m.game, m.old, m.new) for m in r.moves] == [(AD, D(2025, 8, 22), D(2025, 8, 24))]
    assert api.evaluate(new, r.schedule).total == 0
    assert [s.name for s in r.steps] == ["max", "changes", "total"]

    k0 = api.reschedule(new, published(), 1, max_changes=0, season_published=old)
    assert k0.feasible and (k0.z_star, k0.total, k0.changes) == (3, 3, 0)
    assert [s.name for s in k0.steps] == ["max", "total"]  # budget: no change step


def test_hand_case_budget_too_small_is_explained():
    """UEL moved onto Fri 08-22, the published date of A–D: A–D must move (forced change).
    k = 0 → infeasible with the reason; unlimited → A–D on Sun 08-24, 2 days after a home
    game: φ(3 − 2) = 1 for A (Sat would be 1 day: φ(2) = 3)."""
    old, new = small(D(2025, 8, 14)), small(D(2025, 8, 22))
    r = api.reschedule(new, published(), 1, max_changes=0, season_published=old)
    assert not r.feasible and r.schedule is None
    assert "budget of 0 is too small" in r.reason
    assert "A–D (week 3) is published on Fri 2025-08-22: A plays UEL" in r.reason
    free = api.reschedule(new, published(), 1, season_published=old)
    assert [(m.game, m.new) for m in free.moves] == [(AD, D(2025, 8, 24))]
    assert (free.z_star, free.total) == (1, 1)


def test_european_change_inside_played_weeks_is_an_input_error():
    """Week 1 ends Sun 08-10: moving the UEL game onto 08-10 changes a played week."""
    old, new = small(D(2025, 8, 14)), small(D(2025, 8, 10))
    with pytest.raises(api.InputError) as e:
        api.reschedule(new, published(), 1, season_published=old)
    assert "already played" in str(e.value)
    api.reschedule(new, published(), 0, season_published=old)  # nothing played: allowed


def test_published_schedule_must_belong_to_the_season():
    s = small(D(2025, 8, 14))
    rows = list(PUBLISHED_ROWS)
    rows[0] = (Game(0, "A", "X"), D(2025, 8, 9))
    rows[1] = (Game(0, "C", "D"), D(2025, 8, 12))  # a Tuesday: not a match day
    games, dates = zip(*rows, strict=True)
    with pytest.raises(api.InputError) as e:
        api.reschedule(s, api.Schedule(Fixture(games), dates), 1)
    text = str(e.value)
    assert "team 'X' is not in season small" in text
    assert "not a match day of week 1" in text
    with pytest.raises(api.InputError):
        api.reschedule(s, published(), 4)  # only 3 weeks


def test_move_europe_game():
    s = small(D(2025, 8, 14))
    moved = api.move_europe_game(s, "a", D(2025, 8, 14), D(2025, 8, 21))
    assert [(e.team, e.date, e.venue) for e in moved.europe] == [("A", D(2025, 8, 21), "home")]
    with pytest.raises(api.InputError):
        api.move_europe_game(s, "B", D(2025, 8, 14), D(2025, 8, 21))


# ---- synth-18-hard ------------------------------------------------------------------------

N = 5  # played weeks
MOVE = ("Team 03", D(2025, 9, 18), D(2025, 9, 19))  # UEL Thu → Fri, week 6


@cache
def hard():
    return api.load_season(HARD)


@cache
def hard_plan():
    return api.plan(hard(), draw_seed=0)


@cache
def moved_season():
    return api.move_europe_game(hard(), *MOVE)


@cache
def budget(k: int | None):
    return api.reschedule(moved_season(), hard_plan().schedule, N, k, hard())


def test_unchanged_calendar_moves_nothing():
    s, p = hard(), hard_plan()
    r = api.reschedule(s, p.schedule, N, season_published=s)
    assert r.feasible and r.moves == () and r.changes == 0
    assert r.schedule == p.schedule
    assert api.evaluate(s, r.schedule).penalties == p.report.penalties
    assert (r.z_star, r.total) == (p.report.max, p.report.total)


def test_one_moved_european_game():
    s, pub = moved_season(), hard_plan().schedule
    r = budget(None)
    assert r.feasible and r.changes > 0 and r.z_proven
    for g, old, new in zip(pub.games, pub.dates, r.schedule.dates, strict=True):
        if g.week < N:
            assert new == old  # played weeks never change
    assert all(m.game.week >= N for m in r.moves)  # 0-based: week > N
    report = api.evaluate(s, r.schedule)
    assert (r.z_star, r.total) == (report.max, report.total)  # model = fairness
    assert report.feasible
    unchanged = api.evaluate(s, pub)
    assert (r.z_star, r.total) <= (unchanged.max, unchanged.total)


def test_budget_curve():
    """Stability before total (DECISIONS #30): max_i P_i is non-increasing in k, and the
    smallest k at which it reaches the unlimited Z* equals the number of changes of the
    unlimited run (its step 2). At that k the budget model solves the same problem as
    step 3 (min Σ with Z ≤ Z*, changes ≤ changes*), so Σ is equal too; a larger k may
    lower Σ further (more moves for the total)."""
    free = budget(None)
    curve = [budget(k) for k in range(free.changes + 3)]
    assert all(r.feasible and r.changes <= k for k, r in enumerate(curve))
    maxes = [r.z_star for r in curve]
    assert maxes == sorted(maxes, reverse=True)
    reached = [k for k, r in enumerate(curve) if r.z_star == free.z_star]
    assert reached[0] == free.changes
    assert reached == list(range(free.changes, len(curve)))
    assert curve[free.changes].total == free.total
    totals = [r.total for r in curve[free.changes :]]
    assert totals == sorted(totals, reverse=True)
    for r in curve:
        report = api.evaluate(moved_season(), r.schedule)
        assert (r.z_star, r.total) == (report.max, report.total)


def test_published_json_round_trip(tmp_path):
    path = tmp_path / "published.json"
    path.write_text(json.dumps(hard_plan().to_dict()), encoding="utf-8")
    season, schedule = api.load_published(path)
    assert season == hard()
    assert schedule.games == hard_plan().schedule.games
    assert schedule.dates == hard_plan().schedule.dates
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"assignment": None}), encoding="utf-8")
    with pytest.raises(api.InputError) as e:
        api.load_published(bad)
    assert "has no season" in str(e.value)


def test_cli_reschedule(capsys, tmp_path):
    pub = tmp_path / "published.json"
    pub.write_text(json.dumps(hard_plan().to_dict()), encoding="utf-8")
    move = ",".join(str(x) for x in MOVE)
    out_json = tmp_path / "r.json"
    code = cli.main(
        [
            "reschedule",
            str(HARD),
            str(pub),
            "--played-weeks",
            str(N),
            "--move-europe",
            move,
            "--json",
            str(out_json),
        ]
    )
    out = capsys.readouterr().out
    assert code == 0 and out.isascii()
    assert f"Moved games: {budget(None).changes}" in out
    assert " -> " in out and "dP" in out and "new calendar without changes" in out
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["changes"] == budget(None).changes and data["report"]["max"] == data["z_star"]

    code = cli.main(
        ["reschedule", str(HARD), str(pub), "--played-weeks", "8", "--move-europe", move]
    )
    assert code == 1 and "already played" in capsys.readouterr().out
