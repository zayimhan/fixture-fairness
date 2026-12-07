"""Fixed parameters (MODEL §1) and Season helpers."""

import datetime as dt
from pathlib import Path

import pytest

from fixture_opt.inputs.load import load_season
from fixture_opt.params import DEFAULT_PARAMS, Params, phi

ROOT = Path(__file__).resolve().parents[1]


def test_phi_table():
    assert [phi(k) for k in range(-1, 5)] == [0, 0, 1, 3, 6, 10]
    assert [phi(k, "linear") for k in range(-1, 5)] == [0, 0, 1, 2, 3, 4]
    assert [Params(penalty_table="linear").phi(k) for k in range(4)] == [0, 1, 2, 3]
    assert DEFAULT_PARAMS.penalty_table == "increasing"
    with pytest.raises(ValueError):
        Params(penalty_table="quadratic")


def test_default_parameters_match_model():
    p = DEFAULT_PARAMS
    assert (
        p.rest_after_eu_home,
        p.rest_after_eu_away,
        p.rest_before_eu,
        p.rest_league,
    ) == (3, 4, 3, 5)
    assert p.rest_after_eu("home") == 3 and p.rest_after_eu("away") == 4


def test_season_dates_and_lookups():
    s = load_season(ROOT / "seasons" / "synth-18" / "season.yaml")
    assert s.date(0, "Fri") == dt.date(2025, 8, 8)
    assert s.date(0, "Mon") == dt.date(2025, 8, 11)
    assert s.date(4, "Sat") == dt.date(2025, 9, 13)  # after the first international break
    assert s.capacity("Sat") == 4 and s.stadium("Team 06") == s.stadium("Team 05")


def test_to_dict_is_json_safe():
    import json

    s = load_season(ROOT / "seasons" / "synth-8" / "season.yaml")
    assert json.loads(json.dumps(s.to_dict()))["weeks"][0] == "2025-08-08"
