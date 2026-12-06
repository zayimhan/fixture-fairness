"""Season input: loading, validation issues, name matching, round trip (docs/INPUT_SCHEMA.md)."""

import copy
import datetime as dt
import json
from pathlib import Path

import pytest

from fixture_opt.domain import name_key
from fixture_opt.inputs.issues import InputError
from fixture_opt.inputs.load import (
    dump_season,
    load_season,
    read_raw,
    season_from_dict,
    season_to_yaml,
    validate,
)

ROOT = Path(__file__).resolve().parents[1]
SYNTH_FILES = [
    ROOT / "seasons" / "synth-18" / "season.yaml",
    ROOT / "seasons" / "synth-8" / "season.yaml",
    ROOT / "seasons" / "synth-18-hard" / "season.yaml",
]


@pytest.fixture
def raw() -> dict:
    """A valid raw season (synth-8) to break in the tests below."""
    return copy.deepcopy(read_raw(SYNTH_FILES[1]))


def errors_of(raw: dict) -> dict[str, str]:
    """Error messages by field path (several errors on one path are joined)."""
    out: dict[str, str] = {}
    for i in validate(raw):
        if i.severity == "error":
            out[i.path] = f"{out[i.path]}; {i.message}" if i.path in out else i.message
    return out


# ---- valid files -------------------------------------------------------------------------


@pytest.mark.parametrize("path", SYNTH_FILES, ids=lambda p: p.parent.name)
def test_synthetic_files_load_without_issues(path):
    season = load_season(path)
    assert season.n_weeks == season.n - 1
    assert validate(read_raw(path)) == []


def test_json_is_accepted(raw, tmp_path):
    path = tmp_path / "season.json"
    path.write_text(json.dumps(raw, default=str), encoding="utf-8")
    assert load_season(path) == season_from_dict(raw)


def test_round_trip_season_yaml_season(tmp_path):
    for path in SYNTH_FILES:
        season = load_season(path)
        out = tmp_path / f"{season.name}.yaml"
        dump_season(season, out)
        assert load_season(out) == season
        assert season_to_yaml(load_season(out)) == season_to_yaml(season)


def test_round_trip_keeps_turkish_characters(raw, tmp_path):
    raw["teams"][0] = {"name": "Başakşehir", "stadium": "Fatih Terim Stadı"}
    raw["big_teams"][0] = "BAŞAKŞEHİR"
    raw["city_groups"][0]["teams"][0] = "başakşehir"
    for e in raw["europe"]:
        if e["team"] == "Team 01":
            e["team"] = "BAŞAKŞEHIR"
    season = season_from_dict(raw)
    dump_season(season, tmp_path / "s.yaml")
    assert "Başakşehir" in (tmp_path / "s.yaml").read_text(encoding="utf-8")
    assert load_season(tmp_path / "s.yaml") == season


# ---- name matching (docs/DECISIONS.md #24) ----------------------------------------------


@pytest.mark.parametrize(
    "a, b",
    [
        ("Başakşehir", "BAŞAKŞEHİR"),
        ("Başakşehir", "BAŞAKŞEHIR"),
        ("  Team   01 ", "team 01"),
        ("Gençlerbirliği", "GENÇLERBİRLİĞİ"),
        ("Kasımpaşa", "KASIMPAŞA"),
    ],
)
def test_name_key_matches_spellings(a, b):
    assert name_key(a) == name_key(b)


def test_references_are_stored_with_team_list_spelling(raw):
    raw["teams"][0]["name"] = "Fenerbahçe"
    raw["big_teams"][0] = "FENERBAHÇE"
    raw["city_groups"][0]["teams"][0] = " fenerbahçe "
    for e in raw["europe"]:
        if e["team"] == "Team 01":
            e["team"] = "fenerbahçe"
    season = season_from_dict(raw)
    assert season.big_teams[0] == "Fenerbahçe"
    assert season.city_groups[0].teams[0] == "Fenerbahçe"
    assert {e.team for e in season.europe} >= {"Fenerbahçe"}


# ---- broken inputs: every case gives the expected issue path and a readable message ------


def _set(path_value):
    """Helper: mutation that sets raw[key][...] = value."""

    def mutate(raw):
        *keys, last = path_value[0]
        target = raw
        for k in keys:
            target = target[k]
        target[last] = path_value[1]

    return mutate


BROKEN = [
    # (id, mutation, expected path, words expected in the message)
    ("unknown big team", _set((["big_teams", 0], "Team 99")), "big_teams[0]", "unknown team"),
    (
        "unknown europe team",
        _set((["europe", 0, "team"], "Nobody FC")),
        "europe[0].team",
        "unknown team",
    ),
    (
        "team in two groups",
        lambda r: r["city_groups"].append(
            {"name": "City 2", "teams": ["Team 01"], "max_home_per_week": 1}
        ),
        "city_groups[1].teams[0]",
        "already in group",
    ),
    ("duplicate team", _set((["teams", 1, "name"], "TEAM 01")), "teams[1].name", "duplicate team"),
    ("empty stadium", _set((["teams", 2, "stadium"], "  ")), "teams[2].stadium", "empty"),
    ("too few teams", lambda r: r.update(teams=r["teams"][:3]), "teams", "at least 4"),
    ("wrong number of weeks", lambda r: r["weeks"].pop(), "weeks", "6 weeks given, 7 needed"),
    (
        "weeks not increasing",
        lambda r: r["weeks"].__setitem__(2, r["weeks"][1]),
        "weeks[2]",
        "not after",
    ),
    ("wrong weekday", _set((["weeks", 0], dt.date(2025, 8, 9))), "weeks[0]", "is a Sat, not a Fri"),
    (
        "capacity too small",
        lambda r: [m.update(capacity=0) for m in r["match_days"][1:]],
        "match_days",
        "below 4 games",
    ),
    (
        "negative capacity",
        _set((["match_days", 0, "capacity"], -1)),
        "match_days[0].capacity",
        "≥ 0",
    ),
    (
        "not a weekday",
        _set((["match_days", 0, "day"], "Fryday")),
        "match_days[0].day",
        "not a weekday",
    ),
    (
        "duplicate match day",
        _set((["match_days", 1, "day"], "Fri")),
        "match_days[1].day",
        "listed twice",
    ),
    ("days out of order", lambda r: r["match_days"].reverse(), "match_days", "calendar order"),
    (
        "cap below one",
        _set((["city_groups", 0, "max_home_per_week"], 0)),
        "city_groups[0].max_home_per_week",
        "at least 1",
    ),
    ("bad venue", _set((["europe", 0, "venue"], "neutral")), "europe[0].venue", "not a venue"),
    (
        "two european games one date",
        lambda r: r["europe"].append(dict(r["europe"][0], opponent="X")),
        "europe[8].date",
        "already has a European game",
    ),  # synth-8 has 8 European games
    ("reserved name BYE", _set((["teams", 7, "name"], "bye")), "teams[7].name", "reserved"),
    ("unknown field", lambda r: r.update(big_team=[]), "big_team", "unknown field"),
    ("missing field", lambda r: r.pop("weeks"), "weeks", "required"),
    ("bad date", _set((["weeks", 0], "2025-13-40")), "weeks[0]", "date"),
]


@pytest.mark.parametrize("case", BROKEN, ids=[c[0] for c in BROKEN])
def test_broken_input_reports_issue(raw, case):
    _, mutate, path, words = case
    mutate(raw)
    errs = errors_of(raw)
    assert path in errs, f"expected an error at {path!r}, got {errs}"
    assert words in errs[path]
    with pytest.raises(InputError) as exc:
        season_from_dict(raw)
    assert path in str(exc.value)


def test_overlapping_weeks(raw):
    """Week 2 starting on the Sunday of week 1 (Fri..Mon) overlaps it."""
    raw["weeks"][1] = raw["weeks"][0] + dt.timedelta(days=2)
    message = errors_of(raw)["weeks[1]"]
    assert "overlaps the previous week" in message
    assert "not a Fri" in message


def test_match_days_may_wrap_around_the_week_end(raw):
    """Sat, Sun, ..., Fri is a 7-day week; consecutive Saturdays do not overlap."""
    raw["match_days"] = [
        {"day": "Sat", "capacity": 4},
        {"day": "Sun", "capacity": 4},
        {"day": "Fri", "capacity": 1},
    ]
    raw["weeks"] = [dt.date(2025, 8, 9) + dt.timedelta(days=7 * w) for w in range(7)]
    raw["europe"] = []
    assert errors_of(raw) == {}
    season = season_from_dict(raw)
    assert season.date(0, "Fri") == dt.date(2025, 8, 15)


def test_all_problems_are_collected_at_once(raw):
    raw["big_teams"][0] = "Team 99"
    raw["weeks"].pop()
    raw["europe"][0]["venue"] = "neutral"
    assert {"big_teams[0]", "weeks", "europe[0].venue"} <= set(errors_of(raw))


def test_unknown_team_gets_a_suggestion(raw):
    raw["big_teams"][0] = "Taem 01"
    issue = next(i for i in validate(raw) if i.path == "big_teams[0]")
    assert "Team 01" in issue.hint


def test_europe_on_match_day_is_a_warning(raw):
    raw["europe"][0]["date"] = dt.date(2025, 8, 9)  # Saturday of week 1
    issues = validate(raw)
    assert not [i for i in issues if i.severity == "error"]
    warn = [i for i in issues if i.severity == "warning"]
    assert warn and warn[0].path == "europe[0].date" and "week 1" in warn[0].message
    season_from_dict(raw)  # warnings do not stop loading


def test_unreadable_file_is_an_input_error(tmp_path):
    with pytest.raises(InputError, match="cannot read"):
        load_season(tmp_path / "missing.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: [unclosed", encoding="utf-8")
    with pytest.raises(InputError, match="not valid YAML"):
        load_season(bad)


def test_day_names_and_venues_are_normalised(raw):
    raw["match_days"][0]["day"] = "friday"
    raw["europe"][0]["venue"] = "HOME"
    season = season_from_dict(raw)
    assert season.match_days[0].day == "Fri"
    assert season.europe[0].venue in ("home", "away")
