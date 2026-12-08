"""HTTP API of the UI (`app/server`, docs/PLAN.md step 11a): every endpoint with
FastAPI's TestClient, the 422 issue format, the web fallback and the OpenAPI file. The
import rule (the server uses `fixture_opt.api` only) is in tests/test_imports.py."""

from __future__ import annotations

import datetime as dt
from functools import cache
from pathlib import Path

from fastapi.testclient import TestClient

from app.server import create_app
from app.server import openapi as openapi_file
from fixture_opt import api

ROOT = Path(__file__).resolve().parents[1]


@cache
def client() -> TestClient:
    return TestClient(create_app(web_dist=None))


@cache
def example(name: str) -> dict:
    r = client().get(f"/api/season/examples/{name}")
    assert r.status_code == 200
    return r.json()


def published(name: str, seed: int = 0) -> dict:
    r = client().post("/api/plan", json={"season": example(name)["season"], "seed": seed})
    assert r.status_code == 200 and r.json()["ok"]
    return r.json()


def rows(games: list[dict]) -> list[dict]:
    return [{k: g[k] for k in ("week", "date", "home", "away")} for g in games]


def assert_issues(r, path: str, text: str) -> None:
    """422 with {issues: [{path, severity, message, hint}]} and the expected issue."""
    assert r.status_code == 422
    issues = r.json()["issues"]
    assert all(set(i) == {"path", "severity", "message", "hint"} for i in issues)
    assert any(i["path"] == path and text in i["message"] for i in issues), issues


# ---- season ------------------------------------------------------------------------------


def test_examples_list_every_shipped_season():
    r = client().get("/api/season/examples")
    info = {e["name"]: e for e in r.json()}
    assert set(info) == {
        "synth-8",
        "synth-18",
        "synth-18-hard",
        "2024-25",
        "2025-26",
        "demo-2026-27",
    }
    assert (info["2024-25"]["teams"], info["2024-25"]["weeks"]) == (19, 19)
    assert info["2025-26"]["has_real_fixture"] and not info["synth-8"]["has_real_fixture"]
    assert client().get("/api/season/examples/nope").status_code == 404


def test_example_round_trips_through_the_library():
    ex = example("2025-26")
    season = api.season_from_dict(ex["season"])
    assert season == api.load_season(ROOT / "seasons" / "2025-26" / "season.yaml")
    assert len(ex["real_fixture"]) == 153 and example("synth-8")["real_fixture"] is None


def test_validate_returns_all_issues_with_200():
    s = example("synth-8")["season"]
    ok = client().post("/api/season/validate", json={"season": s}).json()
    assert ok["ok"] and ok["season"]["name"] == "synth-8"
    bad = {**s, "teams": [*s["teams"][:-1], {"name": "", "stadium": ""}]}
    r = client().post("/api/season/validate", json={"season": bad})
    assert r.status_code == 200
    body = r.json()
    assert not body["ok"] and body["season"] is None
    assert {"path": "teams[7].name", "severity": "error"}.items() <= body["issues"][0].items()


def test_yaml_export_and_import():
    s = example("2024-25")["season"]
    text = client().post("/api/season/to-yaml", json={"season": s}).json()["text"]
    back = client().post("/api/season/from-yaml", json={"text": text}).json()["season"]
    assert api.season_from_dict(back) == api.season_from_dict(s)
    assert_issues(
        client().post("/api/season/from-yaml", json={"text": "teams: [a"}), "", "not valid YAML"
    )
    assert_issues(
        client().post("/api/season/to-yaml", json={"season": {**s, "name": ""}}),
        "name",
        "empty",
    )


# ---- plan --------------------------------------------------------------------------------


def test_plan_matches_the_library():
    p = published("synth-8", seed=3)
    season = api.season_from_dict(example("synth-8")["season"])
    lib = api.plan(season, "D2", 3, "C1")
    assert (p["report"]["max"], p["report"]["total"]) == (lib.report.max, lib.report.total)
    assert len(p["games"]) == 28 and {g["week"] for g in p["games"]} == set(range(1, 8))
    assert all(g["day"] in season.day_names for g in p["games"])
    for t in p["report"]["teams"]:  # the terms add up to P_i^EU and P_i^L
        items = [i for i in p["report"]["items"] if i["team"] == t["team"]]
        assert sum(i["points"] for i in items if i["kind"] != "league") == t["eu"]
        assert sum(i["points"] for i in items if i["kind"] == "league") == t["league"]
    assert p["solve"]["method"] == "C1" and p["solve"]["z_proven"]


def test_penalty_items_explain_every_point():
    p = published("2025-26", seed=5)
    items = p["report"]["items"]
    assert sum(i["points"] for i in items) == p["report"]["total"]
    for i in items:
        assert 0 < i["rest"] < i["required"] and i["points"] > 0


def test_plan_errors():
    s = example("synth-8")["season"]
    assert_issues(
        client().post("/api/plan", json={"season": {**s, "weeks": s["weeks"][:3]}}),
        "weeks",
        "",
    )
    assert_issues(client().post("/api/plan", json={"season": s, "seed": "x"}), "seed", "integer")
    assert_issues(
        client().post("/api/plan", json={"season": s, "time_limit": 10_000}), "time_limit", ""
    )
    assert_issues(client().post("/api/plan", json={}), "season", "required")


def test_infeasible_design_is_a_result_not_an_error():
    s = example("synth-18")["season"]
    tight = {**s, "city_groups": [{**g, "max_home_per_week": 1} for g in s["city_groups"]]}
    r = client().post("/api/plan", json={"season": tight, "time_limit": 10})
    assert r.status_code == 200
    body = r.json()
    assert not body["ok"] and body["message"] and body["games"] is None


# ---- reschedule and reveal -----------------------------------------------------------------


def test_reschedule_after_moving_a_european_game():
    p = published("synth-18-hard")
    e = next(e for e in p["season"]["europe"] if e["date"] > "2025-09-15")
    move = {"team": e["team"], "old_date": e["date"], "new_date": e["date"]}
    body = {"season": p["season"], "games": rows(p["games"]), "played_weeks": 5}
    same = client().post("/api/reschedule", json={**body, "move_europe": move}).json()
    assert same["feasible"] and same["changes"] == 0 and same["moves"] == []
    assert same["published"]["max"] == p["report"]["max"]
    r = client().post("/api/reschedule", json={**body, "max_changes": 0}).json()
    assert r["feasible"] and r["changes"] == 0


def test_reschedule_errors():
    p = published("synth-8")
    body = {"season": p["season"], "games": rows(p["games"]), "played_weeks": 2}
    bad = {**body, "games": [{**body["games"][0], "home": "Nobody"}, *body["games"][1:]]}
    assert_issues(client().post("/api/reschedule", json=bad), "rows[0]", "")
    move = {"team": "Nobody", "old_date": "2025-08-01", "new_date": "2025-08-02"}
    assert_issues(
        client().post("/api/reschedule", json={**body, "move_europe": move}), "europe", "no"
    )
    assert_issues(
        client().post("/api/reschedule", json={**body, "played_weeks": -1}), "played_weeks", ""
    )


def test_reveal_is_the_demo_scenario():
    """2025-26, D2 draw 5, league phase planned on Thursday: 3 / 8 → 2 / 7 with 3 moves."""
    s = example("2025-26")["season"]
    r = client().post("/api/reveal", json={"season": s, "from_date": "2025-09-18", "seed": 5})
    body = r.json()
    assert body["ok"] and body["played_weeks"] == 5 and len(body["moved_europe"]) == 6
    assert (body["planned"]["max"], body["nothing"]["max"], body["nothing"]["total"]) == (2, 3, 8)
    res = body["result"]
    assert (res["changes"], res["report"]["max"], res["report"]["total"]) == (3, 2, 7)
    assert len(res["moves"]) == 3 and all(m["week"] > 5 for m in res["moves"])
    assert [b["k"] for b in body["budget"]] == [0, 1, 2]


def test_reveal_of_the_demo_season():
    """demo-2026-27 (fictional calendar, opponents as placeholders), D2 draw 2, European
    games from 15 Sep planned on Thursday: 6 Galatasaray games move, 3 / 10 → 2 / 7 with
    2 changes; every moved game is paired with its own assumed date (same calendar week)."""
    s = example("demo-2026-27")["season"]
    body = (
        client()
        .post("/api/reveal", json={"season": s, "from_date": "2026-09-15", "seed": 2})
        .json()
    )
    assert body["ok"] and body["played_weeks"] == 5 and len(body["moved_europe"]) == 6
    assert (body["nothing"]["max"], body["nothing"]["total"]) == (3, 10)
    for m in body["moved_europe"]:
        planned, real = dt.date.fromisoformat(m["planned"]), dt.date.fromisoformat(m["real"])
        assert (
            m["team"] == "Galatasaray"
            and planned.weekday() == 3
            and 1 <= (planned - real).days <= 2
        )
    res = body["result"]
    assert (res["changes"], res["report"]["max"], res["report"]["total"]) == (2, 2, 7)


def test_reveal_with_the_real_pairings():
    ex = example("2025-26")
    r = (
        client()
        .post(
            "/api/reveal",
            json={
                "season": ex["season"],
                "from_date": "2025-09-18",
                "real_fixture": ex["real_fixture"],
                "budget_curve": False,
            },
        )
        .json()
    )
    assert r["ok"] and r["result"]["changes"] == 0 and r["budget"] == []
    assert sum(g["postponed"] for g in r["published_games"]) == 6


# ---- real season --------------------------------------------------------------------------


def test_real_season_comparison():
    ex = example("2025-26")
    r = (
        client()
        .post(
            "/api/real",
            json={"season": ex["season"], "real_fixture": ex["real_fixture"], "draws": 2},
        )
        .json()
    )
    got = {s["method"]: (s["report"]["max"], s["report"]["total"]) for s in r["schedules"]}
    assert got == {  # docs/EXPERIMENTS.md E7
        "real": (5, 30),
        "real/C0-fair": (5, 24),
        "real/C1": (3, 16),
        "real/C1-sameslots": (3, 22),
        "real/C1-inweek": (2, 5),
    }
    assert [d["seed"] for d in r["draws"]] == [0, 1] and all(d["ok"] for d in r["draws"])
    real = next(s for s in r["schedules"] if s["method"] == "real")
    assert sum(not v["hard"] for v in real["report"]["violations"]) == 6  # off-week info


# ---- web, OpenAPI, imports ------------------------------------------------------------------


def test_web_fallback_without_a_build(tmp_path):
    assert "npm run build" in client().get("/").text
    (tmp_path / "index.html").write_text("<p>app</p>", encoding="utf-8")
    (tmp_path / "app.js").write_text("x", encoding="utf-8")
    web = TestClient(create_app(web_dist=tmp_path))
    assert web.get("/plan").text == "<p>app</p>"  # client-side route
    assert web.get("/app.js").text == "x"
    assert web.get("/api/nope").status_code == 404
    assert web.get("/api/health").json() == {"status": "ok"}


def test_openapi_file_is_up_to_date():
    assert openapi_file.PATH.read_text(encoding="utf-8") == openapi_file.schema_text(), (
        "run python -m app.server.openapi, then npm run gen:types in app/web"
    )
