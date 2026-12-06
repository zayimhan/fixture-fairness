"""Synthetic season generator: pure, deterministic, valid, files reproducible."""

from dataclasses import replace
from pathlib import Path

import pytest

from fixture_opt.classes import s2_pairs, s3_stadiums
from fixture_opt.inputs.load import load_season, season_to_yaml
from fixture_opt.synth import PRESETS, SynthParams, make_season

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("preset", sorted(PRESETS))
def test_committed_files_are_reproduced_by_the_generator(preset):
    assert load_season(ROOT / "seasons" / preset / "season.yaml") == make_season(PRESETS[preset])


def test_same_seed_same_season_other_seed_other_europe():
    p = PRESETS["synth-18"]
    assert season_to_yaml(make_season(p)) == season_to_yaml(make_season(p))
    assert make_season(p).europe != make_season(replace(p, seed=p.seed + 1)).europe


def test_synth_18_structure():
    s = make_season(PRESETS["synth-18"])
    assert s.n_teams == 18 and s.n_weeks == 17
    assert len(s.big_teams) == 4
    assert len(s.city_groups) == 1 and len(s.city_groups[0].teams) == 7
    assert s.city_groups[0].max_home_per_week == 4
    assert len(s2_pairs(s)) == 1 and not s3_stadiums(s)
    assert len({e.team for e in s.europe}) == 5
    gaps = [(b - a).days for a, b in zip(s.weeks, s.weeks[1:], strict=False)]
    assert gaps.count(14) == 3  # three international breaks


def test_european_games_are_midweek_between_league_weeks():
    s = make_season(PRESETS["synth-18"])
    last_day = s.match_days[-1].day
    for e in s.europe:
        w = max(k for k in range(s.n_weeks) if s.weeks[k] <= e.date)
        assert s.date(w, last_day) < e.date < s.weeks[w + 1]
        assert e.date.strftime("%a") in {"Tue", "Wed", "Thu"}


def test_european_venues_alternate_per_team():
    s = make_season(PRESETS["synth-18"])
    for team in {e.team for e in s.europe}:
        venues = [e.venue for e in s.europe if e.team == team]
        assert all(a != b for a, b in zip(venues, venues[1:], strict=False))


def test_odd_team_count_and_three_team_stadium():
    s = make_season(
        SynthParams(
            n_teams=9,
            n_big=2,
            city_groups=((4, 2),),
            big_in_first_city=1,
            shared_stadiums=(3,),
            competitions=("UEL",),
            europe_big=1,
            europe_games=3,
            intl_breaks_after=(),
            seed=5,
        )
    )
    assert s.n == 10 and s.n_weeks == 9
    assert list(s3_stadiums(s).values()) == [("Team 03", "Team 04", "Team 05")]


def test_hard_preset_structure():
    """synth-18-hard: 7 European teams (4 big), 4 qualifier midweeks for every European
    team, UCL on Tuesday, UEL/UECL on Thursday, capacities Fri 2, Sat 3, Sun 3, Mon 1."""
    s = make_season(PRESETS["synth-18-hard"])
    teams = sorted({e.team for e in s.europe})
    assert len(teams) == 7 and set(s.big_teams) <= set(teams)
    assert [(m.day, m.capacity) for m in s.match_days] == [
        ("Fri", 2),
        ("Sat", 3),
        ("Sun", 3),
        ("Mon", 1),
    ]
    assert sum(m.capacity for m in s.match_days) == s.n // 2
    quals = [e for e in s.europe if "qualifier" in e.opponent]
    assert len(quals) == 7 * 4
    assert max(e.date for e in quals) < min(
        e.date for e in s.europe if "qualifier" not in e.opponent
    )
    for e in s.europe:
        expected = "Tue" if e.competition == "UCL" else "Thu"
        assert e.date.strftime("%a") == expected
