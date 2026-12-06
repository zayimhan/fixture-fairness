"""Synthetic season generator (docs/PLAN.md step 1).

`make_season(params) -> Season` is a pure function: all randomness comes from
`random.Random(params.seed)` and the result is validated by `inputs.load` exactly like a
hand-written season file, so every code path is identical for synthetic and real
seasons. Writing the file is done by `inputs.load.dump_season`; the command line

    python -m fixture_opt.synth --preset synth-18 --out seasons/synth-18/season.yaml

calls both. Layer: same as draw/ and days/ (docs/DECISIONS.md #23).

Structure of a generated season:

* teams `Team 01..Team n`, one stadium each; `shared_stadiums` gives the sizes of
  shared stadiums (2 -> S_2 pair, 3+ -> S_3), filled first with non-big members of the
  first city group;
* big teams `Team 01..Team n_big`; `big_in_first_city` of them belong to the first city
  group, which is then filled with the following teams; further city groups take the
  next unused teams;
* weeks start every 7 days from `start`; after each week in `intl_breaks_after` one
  weekend is skipped (international break);
* European teams: `europe_big` big teams and the rest drawn from the other teams; each
  competition has `europe_games` match days in the midweeks between two league weeks
  (never across an international break), on the competition's weekdays, alternating
  home and away;
* qualifiers (`qualifier_weeks` = q > 0): the first q such midweeks are reserved for
  qualifiers, every European team plays one game in each (competition weekdays,
  alternating venues), and the competition rounds are drawn from the later midweeks.
  With q = 0 the generator is unchanged (synth-18 stays byte-identical).
"""

from __future__ import annotations

import argparse
import datetime as dt
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

from .domain import WEEKDAYS, Season, weekday_offset
from .inputs.load import dump_season, season_from_dict


@dataclass(frozen=True)
class SynthParams:
    name: str = "synth"
    n_teams: int = 18
    n_big: int = 4
    city_groups: tuple[tuple[int, int], ...] = ((7, 4),)  # (size, max_home_per_week)
    big_in_first_city: int = 3
    shared_stadiums: tuple[int, ...] = (2,)  # team count of each shared stadium
    competitions: tuple[str, ...] = ("UCL", "UEL", "UECL", "UEL", "UECL")  # one per European team
    europe_big: int = 3  # European teams taken from the big teams
    europe_games: int = 8  # match days per competition in the first half
    competition_days: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("UCL", ("Tue", "Wed")),
        ("UEL", ("Thu",)),
        ("UECL", ("Thu",)),
    )
    match_days: tuple[tuple[str, int], ...] = (("Fri", 1), ("Sat", 4), ("Sun", 4), ("Mon", 2))
    start: dt.date = dt.date(2025, 8, 8)  # a Friday
    intl_breaks_after: tuple[int, ...] = (4, 8, 12)  # 1-based weeks followed by a break
    qualifier_weeks: int = 0  # first midweeks with qualifiers for every European team
    seed: int = 0


PRESETS: dict[str, SynthParams] = {
    # "easy" season: rest penalties are rare, C1 reaches a low max_i P_i in every draw
    "synth-18": SynthParams(name="synth-18", seed=1),
    # stress season (step 4b): 7 European teams (4 big), 4 qualifier midweeks, UCL always
    # on Tuesday (short rest before it after a Sunday/Monday game), UEL/UECL on Thursday
    # (Thursday away → Monday is the only full-rest day), and capacities without slack
    # (Fri 2, Sat 3, Sun 3, Mon 1 = 9 games = n/2): rest penalties are frequent, max_i P_i
    # under C1 varies between draws, so the draw design (step 6) has a signal
    "synth-18-hard": SynthParams(
        name="synth-18-hard",
        competitions=("UCL", "UCL", "UEL", "UEL", "UECL", "UECL", "UEL"),
        europe_big=4,
        competition_days=(("UCL", ("Tue",)), ("UEL", ("Thu",)), ("UECL", ("Thu",))),
        match_days=(("Fri", 2), ("Sat", 3), ("Sun", 3), ("Mon", 1)),
        qualifier_weeks=4,
        seed=1,
    ),
    "synth-8": SynthParams(
        name="synth-8",
        n_teams=8,
        n_big=2,
        city_groups=((3, 2),),
        big_in_first_city=1,
        shared_stadiums=(2,),
        competitions=("UCL", "UEL"),
        europe_big=1,
        europe_games=4,
        match_days=(("Fri", 1), ("Sat", 2), ("Sun", 2), ("Mon", 1)),
        intl_breaks_after=(3,),
        seed=1,
    ),
}


def _team(i: int, width: int) -> str:
    return f"Team {i + 1:0{width}d}"


def _week_dates(p: SynthParams) -> list[dt.date]:
    n = p.n_teams + p.n_teams % 2
    dates, d = [], p.start
    for w in range(1, n):
        dates.append(d)
        d += dt.timedelta(days=14 if w in p.intl_breaks_after else 7)
    return dates


def _stadiums(p: SynthParams, names: list[str], city_members: list[str]) -> dict[str, str]:
    stadium = {t: f"Stadium {t.split()[-1]}" for t in names}
    big = set(names[: p.n_big])
    pool = [t for t in city_members if t not in big] + [
        t for t in names if t not in big and t not in city_members
    ]
    for size in p.shared_stadiums:
        if size < 2 or size > len(pool):
            raise ValueError(f"cannot build a shared stadium of {size} teams")
        group, pool = pool[:size], pool[size:]
        for t in group[1:]:
            stadium[t] = stadium[group[0]]
    return stadium


def _city_groups(p: SynthParams, names: list[str]) -> list[dict]:
    big, rest = names[: p.n_big], names[p.n_big :]
    groups = []
    for g, (size, cap) in enumerate(p.city_groups):
        if g == 0:
            members = big[: p.big_in_first_city] + rest[: size - p.big_in_first_city]
            rest = rest[size - p.big_in_first_city :]
        else:
            members, rest = rest[:size], rest[size:]
        groups.append({"name": f"City {g + 1}", "teams": members, "max_home_per_week": cap})
    return groups


def _europe(
    p: SynthParams, names: list[str], weeks: list[dt.date], rng: random.Random
) -> list[dict]:
    first, last = p.match_days[0][0], p.match_days[-1][0]
    span = weekday_offset(first, last)
    # midweeks between two consecutive league weeks without an international break
    gaps = [w for w in range(len(weeks) - 1) if (weeks[w + 1] - weeks[w]).days == 7]
    big, others = names[: p.n_big], names[p.n_big :]
    n_eu = len(p.competitions)
    teams = big[: p.europe_big] + sorted(rng.sample(others, n_eu - min(p.europe_big, n_eu)))
    weekdays = dict(p.competition_days)
    # dict.fromkeys keeps first-appearance order; a set's order changes between processes
    # (string hashing is randomised), which would make the same seed give another season
    main_gaps = gaps[p.qualifier_weeks :]
    rounds = {
        c: sorted(rng.sample(main_gaps, min(p.europe_games, len(main_gaps))))
        for c in dict.fromkeys(p.competitions)
    }
    games = []
    for team, comp in zip(teams, p.competitions, strict=False):
        venue = rng.choice(("home", "away"))
        for j, w in enumerate(rounds[comp]):
            game = _midweek_game(
                team,
                comp,
                f"{comp} opponent {j + 1}",
                venue,
                w,
                weeks,
                span,
                rng.choice(weekdays[comp]),
            )
            if game is None:
                continue
            games.append(game)
            venue = "away" if venue == "home" else "home"
    # qualifiers last, so that q = 0 consumes exactly the random numbers of before
    for team, comp in zip(teams, p.competitions, strict=False):
        venue = rng.choice(("home", "away"))
        for j, w in enumerate(gaps[: p.qualifier_weeks]):
            game = _midweek_game(
                team,
                comp,
                f"{comp} qualifier {j + 1}",
                venue,
                w,
                weeks,
                span,
                rng.choice(weekdays[comp]),
            )
            if game is not None:
                games.append(game)
                venue = "away" if venue == "home" else "home"
    return sorted(games, key=lambda g: (g["date"], g["team"]))


def _midweek_game(
    team: str,
    comp: str,
    opponent: str,
    venue: str,
    w: int,
    weeks: list[dt.date],
    span: int,
    day: str,
) -> dict | None:
    """European game on the first `day` after the last match day of week w (None if it
    would fall into week w + 1)."""
    after_last = weeks[w] + dt.timedelta(days=span + 1)
    date = after_last + dt.timedelta(days=(WEEKDAYS.index(day) - after_last.weekday()) % 7)
    if date >= weeks[w + 1]:
        return None
    return {"team": team, "date": date, "venue": venue, "competition": comp, "opponent": opponent}


def make_season(params: SynthParams) -> Season:
    """Generate and validate a synthetic season (pure: randomness from params.seed only)."""
    rng = random.Random(params.seed)
    width = max(2, len(str(params.n_teams)))
    names = [_team(i, width) for i in range(params.n_teams)]
    groups = _city_groups(params, names)
    city_members = groups[0]["teams"] if groups else []
    stadium = _stadiums(params, names, city_members)
    weeks = _week_dates(params)
    raw = {
        "name": params.name,
        "league": "Synthetic league",
        "teams": [{"name": t, "stadium": stadium[t]} for t in names],
        "big_teams": names[: params.n_big],
        "city_groups": groups,
        "match_days": [{"day": d, "capacity": c} for d, c in params.match_days],
        "weeks": weeks,
        "europe": _europe(params, names, weeks, rng),
    }
    return season_from_dict(raw)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Write a synthetic season file.")
    ap.add_argument("--preset", choices=sorted(PRESETS), required=True)
    ap.add_argument("--out", required=True, help="path of the season.yaml to write")
    ap.add_argument("--seed", type=int, default=None, help="override the preset's seed")
    a = ap.parse_args(argv)
    params = PRESETS[a.preset] if a.seed is None else replace(PRESETS[a.preset], seed=a.seed)
    header = (
        f"Synthetic season, generated by:\n"
        f"python -m fixture_opt.synth --preset {a.preset} --seed {params.seed} --out {a.out}"
    )
    dump_season(make_season(params), a.out, header)
    print(f"written {a.out}")


if __name__ == "__main__":
    main()
