"""Team classes, BYE padding, S_2 pairs and S_3 stadiums (docs/MODEL.md §1, §4)."""

import datetime as dt
from pathlib import Path

from fixture_opt.classes import (
    BYE,
    RULES,
    class_index,
    padded_teams,
    pair_classes,
    s2_pairs,
    s3_stadiums,
    stadium_groups,
    team_classes,
)
from fixture_opt.inputs.load import load_season, season_from_dict


def season(teams: list[tuple[str, str]], big=(), groups=()) -> object:
    n = len(teams) + len(teams) % 2
    return season_from_dict(
        {
            "name": "t",
            "teams": [{"name": a, "stadium": s} for a, s in teams],
            "big_teams": list(big),
            "city_groups": [
                {"name": g, "teams": ts, "max_home_per_week": c} for g, ts, c in groups
            ],
            "match_days": [{"day": "Sat", "capacity": 10}],
            "weeks": [dt.date(2025, 8, 9) + dt.timedelta(days=7 * w) for w in range(n - 1)],
        }
    )


def test_bye_padding_for_odd_number_of_teams():
    s = season([(f"T{i}", f"S{i}") for i in range(5)])
    assert s.n_teams == 5 and s.n == 6 and s.n_weeks == 5
    assert padded_teams(s)[-1] == BYE
    classes = team_classes(s)
    assert classes[-1].is_bye and classes[-1].teams == (BYE,)


def test_even_number_of_teams_has_no_bye():
    s = season([(f"T{i}", f"S{i}") for i in range(4)])
    assert BYE not in padded_teams(s)


def test_shared_stadiums_split_into_s2_and_s3():
    s = season(
        [
            ("A", "Arena"),
            ("B", " arena "),
            ("C", "Dome"),
            ("D", "DOME"),
            ("E", "dome"),
            ("F", "Field"),
        ]
    )
    assert stadium_groups(s) == {"Arena": ("A", "B"), "Dome": ("C", "D", "E")}
    assert s2_pairs(s) == (("A", "B"),)
    assert s3_stadiums(s) == {"Dome": ("C", "D", "E")}


def test_classes_partition_teams_by_signature():
    s = season(
        [
            ("A", "a"),
            ("B", "b"),
            ("C", "c"),
            ("D", "x"),
            ("E", "x"),
            ("F", "f"),
            ("G", "g"),
            ("H", "h"),
        ],
        big=["A", "B", "F"],
        groups=[("City", ["A", "B", "C", "D", "E"], 3)],
    )
    classes = {c.name: c.teams for c in team_classes(s)}
    assert classes == {
        "big+City": ("A", "B"),
        "big": ("F",),
        "City": ("C",),
        "City+pair1": ("D", "E"),  # same memberships -> one class of size 2
        "other": ("G", "H"),
    }
    every = [t for ts in classes.values() for t in ts]
    assert sorted(every) == sorted(padded_teams(s))  # a partition


def test_pair_with_same_memberships_is_one_class():
    s = season([("A", "x"), ("B", "x"), ("C", "c"), ("D", "d")])
    classes = team_classes(s)
    ((k1, k2),) = pair_classes(s, classes)
    assert k1 == k2
    assert classes[k1].teams == ("A", "B") and classes[k1].size == 2
    assert classes[k1].pair == 0 and classes[k1].side == "ab"
    assert class_index(classes)["A"] == class_index(classes)["B"] == k1


def test_pair_with_different_memberships_is_split():
    s = season(
        [("A", "x"), ("B", "x"), ("C", "c"), ("D", "d")],
        big=["A"],
        groups=[("City", ["B", "C"], 1)],
    )
    classes = team_classes(s)
    ((k1, k2),) = pair_classes(s, classes)
    assert k1 != k2
    assert classes[k1].teams == ("A",) and classes[k1].side == "a"
    assert classes[k2].teams == ("B",) and classes[k2].side == "b"
    assert classes[k1].name == "big+pair1a" and classes[k2].name == "City+pair1b"


def test_synth_18_pair_is_one_class():
    s = load_season(Path(__file__).resolve().parents[1] / "seasons" / "synth-18" / "season.yaml")
    classes = team_classes(s)
    ((k1, k2),) = pair_classes(s, classes)
    assert k1 == k2 and classes[k1].teams == ("Team 05", "Team 06")


def test_class_order_is_deterministic():
    s = season([(f"T{i}", f"S{i}") for i in range(6)], big=["T5", "T1"])
    assert team_classes(s) == team_classes(s)
    assert team_classes(s)[0].teams == ("T1", "T5")  # season order inside a class


def test_classes_depend_on_the_design():
    """D0: one class of all padded teams; D1: big / non-big (BYE with non-big);
    D2: full signature with BYE apart."""
    s = season(
        [("A", "a"), ("B", "x"), ("C", "x"), ("D", "d"), ("E", "e")],
        big=["A"],
        groups=[("City", ["A", "D"], 1)],
    )
    d0 = team_classes(s, RULES["D0"])
    assert [(c.name, c.teams) for c in d0] == [("all", ("A", "B", "C", "D", "E", BYE))]
    d1 = team_classes(s, RULES["D1"])
    assert [(c.name, c.teams) for c in d1] == [
        ("big", ("A",)),
        ("non-big", ("B", "C", "D", "E", BYE)),
    ]
    assert pair_classes(s, d0) == pair_classes(s, d1) == ()
    d2 = {c.name: c.teams for c in team_classes(s, RULES["D2"])}
    assert d2 == {
        "big+City": ("A",),
        "City": ("D",),
        "pair1": ("B", "C"),
        "other": ("E",),
        "BYE": (BYE,),
    }
