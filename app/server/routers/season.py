"""Season: example seasons, validation, YAML import and export."""

from __future__ import annotations

import csv
from pathlib import Path

from fastapi import APIRouter, HTTPException

from fixture_opt import api

from ..convert import issues_out
from ..errors import ERROR_RESPONSES
from ..models import ExampleInfo, ExampleOut, GameRow, SeasonIn, ValidateOut, YamlIn, YamlOut

SEASONS = Path(__file__).resolve().parents[3] / "seasons"
EXAMPLES = ("synth-8", "synth-18", "synth-18-hard", "2024-25", "2025-26", "demo-2026-27")

router = APIRouter(prefix="/api/season", tags=["season"], responses=ERROR_RESPONSES)


def _folder(name: str) -> Path:
    if name not in EXAMPLES:
        raise HTTPException(404, f"unknown example season {name!r}")
    return SEASONS / name


def real_rows(name: str) -> list[GameRow] | None:
    path = _folder(name) / "real_fixture.csv"
    if not path.exists():
        return None
    with path.open(encoding="utf-8", newline="") as f:
        return [
            GameRow(week=int(r["week"]), date=r["date"], home=r["home"], away=r["away"])
            for r in csv.DictReader(f)
        ]


@router.get("/examples", response_model=list[ExampleInfo])
def examples() -> list[ExampleInfo]:
    """The example seasons shipped with the project (synthetic and real)."""
    out = []
    for name in EXAMPLES:
        season = api.load_season(_folder(name) / "season.yaml")
        title = f"{season.league} {name}".strip() if season.league else name
        out.append(
            ExampleInfo(
                name=name,
                title=title,
                teams=season.n_teams,
                weeks=season.n_weeks,
                has_real_fixture=(_folder(name) / "real_fixture.csv").exists(),
            )
        )
    return out


@router.get("/examples/{name}", response_model=ExampleOut)
def example(name: str) -> ExampleOut:
    """One example season as a raw season dict, with its real fixture if there is one."""
    season = api.load_season(_folder(name) / "season.yaml")
    return ExampleOut(name=name, season=season.to_dict(), real_fixture=real_rows(name))


@router.post("/validate", response_model=ValidateOut)
def validate(body: SeasonIn) -> ValidateOut:
    """All issues of a season (errors and warnings); 200 even if there are errors."""
    issues = api.validate(body.season)
    ok = not any(i.severity == "error" for i in issues)
    season = api.season_from_dict(body.season).to_dict() if ok else None
    return ValidateOut(ok=ok, issues=issues_out(issues), season=season)


@router.post("/from-yaml", response_model=SeasonIn)
def from_yaml(body: YamlIn) -> SeasonIn:
    """An uploaded YAML file as a raw season dict (validate it with /validate)."""
    return SeasonIn(season=api.raw_from_yaml(body.text))


@router.post("/to-yaml", response_model=YamlOut)
def to_yaml(body: SeasonIn) -> YamlOut:
    """The season as YAML text of the season file (422 if it has errors)."""
    return YamlOut(text=api.season_to_yaml(api.season_from_dict(body.season)))
