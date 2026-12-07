"""THE penalty function (docs/MODEL.md §2): penalties(season, schedule) ->
FairnessReport with P_i = P_i^EU + P_i^L per team, max_i P_i, Σ_i P_i, the hard-rule
checks and the breaks per team (a separate metric, not a penalty: DECISIONS #26).

* P_i^EU: for every league game of i on date t, Σ_{(e,v) ∈ E_i} rest_EU(t, e, v).
* P_i^L: φ(max(0, r_L − gap)) over chronologically consecutive league games of i
  (sorted by date, not by week, so postponed real games count where they were played).
* breaks (reported only): weeks w in which i plays in w and w+1 with the same venue
  (`fixture_breaks`, a property of the undated fixture).

Hard rules come in two levels. `fixture_violations(season, fixture, rules)` checks the
draw-level rules on an undated fixture (one game per team per week, and the design's
rules: big-team spacing, city home cap, S_2 pairs); Stage A guarantees them for every
draw. `penalties` adds the date-level rules (two games on one date, European same date,
day capacity, S_3 stadium, off-week games as information).

Only game dates (and the week of each game, for breaks and the weekly rules) are used,
so model schedules and real fixtures are scored by the same function. Every model
objective must reproduce these numbers exactly; tests check this.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict

from .calendar import eu_cost, europe_games_of, league_rest_cost
from .classes import ALL_RULES, DrawRules, s2_pairs, s3_stadiums
from .domain import (
    FairnessReport,
    Fixture,
    Game,
    PenaltyItem,
    Schedule,
    Season,
    TeamPenalty,
    Violation,
)
from .params import DEFAULT_PARAMS, Params


def penalties(
    season: Season, schedule: Schedule, params: Params = DEFAULT_PARAMS
) -> FairnessReport:
    """Score a dated schedule: per-team penalties (MODEL §2) and hard-rule violations."""
    draw_level = fixture_violations(season, schedule.fixture)  # also checks the teams
    games_of: dict[str, list[tuple[dt.date, Game]]] = {t: [] for t in season.team_names}
    for g, d in schedule.dated_games():
        games_of[g.home].append((d, g))
        games_of[g.away].append((d, g))

    breaks = fixture_breaks(season, schedule.fixture)
    result = tuple((t, _team_penalty(season, t, games_of[t], params)) for t in season.team_names)
    date_level = _team_calendar(season, games_of) + _days(season, schedule)
    return FairnessReport(
        result, draw_level + tuple(date_level), tuple((t, breaks[t]) for t in season.team_names)
    )


def fixture_violations(
    season: Season, fixture: Fixture, rules: DrawRules = ALL_RULES
) -> tuple[Violation, ...]:
    """Draw-level hard rules of an undated fixture (docs/MODEL.md §4):

    one game per team per week ("two_games_one_week") always; and, as far as `rules`
    asks, "big_spacing" (no team meets big teams in two consecutive weeks), "city_cap"
    (home games of a city group per week ≤ c_g) and "s2_pair" (the two teams of an S_2
    stadium never both at home in one week). Raises ValueError for unknown teams or weeks.
    """
    _check_teams(season, fixture)
    return tuple(_one_game_per_week(season, fixture) + _weekly_rules(season, fixture, rules))


def fixture_breaks(season: Season, fixture: Fixture) -> dict[str, int]:
    """Breaks of every team: weeks w with games of i in w and w+1 at the same venue
    (home–home or away–away). A metric, not a penalty (DECISIONS #26).

    Depends only on the weeks and venues of the fixture, not on days; if a team has two
    games in one week (a violation), its first game in fixture order counts.
    """
    home_in: dict[str, dict[int, bool]] = {t: {} for t in season.team_names}
    for g in fixture.games:
        home_in[g.home].setdefault(g.week, True)
        home_in[g.away].setdefault(g.week, False)
    return {t: sum(h[w] == h[w + 1] for w in h if w + 1 in h) for t, h in home_in.items()}


# ---- penalty of one team ----------------------------------------------------------------


def _team_penalty(
    season: Season, team: str, games: list[tuple[dt.date, Game]], params: Params
) -> TeamPenalty:
    europe = europe_games_of(season, team)
    by_date = sorted(games, key=lambda x: (x[0], x[1].week))
    eu = sum(eu_cost(d, europe, params) for d, _ in by_date)
    league = sum(
        league_rest_cost(d1, d2, params)
        for (d1, _), (d2, _) in zip(by_date, by_date[1:], strict=False)
    )
    return TeamPenalty(eu=eu, league=league)


def penalty_items(
    season: Season, schedule: Schedule, params: Params = DEFAULT_PARAMS
) -> tuple[PenaltyItem, ...]:
    """The non-zero terms of every P_i, one per (team, game, cause), in team and date
    order. Same rules and helpers as `_team_penalty` (rest_EU via the rest limits of
    `params`, ℓ = `league_rest_cost`), so Σ points per team and kind = P_i^EU, P_i^L."""
    items: list[PenaltyItem] = []
    games_of: dict[str, list[tuple[dt.date, Game]]] = {t: [] for t in season.team_names}
    for g, d in schedule.dated_games():
        games_of[g.home].append((d, g))
        games_of[g.away].append((d, g))
    for team in season.team_names:
        europe = europe_games_of(season, team)
        by_date = sorted(games_of[team], key=lambda x: (x[0], x[1].week))
        for d, g in by_date:
            for e in europe:
                after, before = (d - e.date).days, (e.date - d).days
                r_a = params.rest_after_eu(e.venue)
                if 0 < after < r_a:
                    items.append(
                        PenaltyItem(
                            team, g, d, "eu_after", e.date, after, r_a, params.phi(r_a - after)
                        )
                    )
                elif 0 < before < params.rest_before_eu:
                    r_b = params.rest_before_eu
                    items.append(
                        PenaltyItem(
                            team, g, d, "eu_before", e.date, before, r_b, params.phi(r_b - before)
                        )
                    )
        for (d1, _), (d2, g2) in zip(by_date, by_date[1:], strict=False):
            cost = league_rest_cost(d1, d2, params)
            if cost:
                gap = (d2 - d1).days
                items.append(PenaltyItem(team, g2, d2, "league", d1, gap, params.rest_league, cost))
    return tuple(items)


# ---- hard rules -------------------------------------------------------------------------


def _check_teams(season: Season, fixture: Fixture) -> None:
    known = set(season.team_names)
    for g in fixture.games:
        unknown = {g.home, g.away} - known
        if unknown:
            raise ValueError(f"game {g} has teams not in the season: {sorted(unknown)}")
        if g.home == g.away:
            raise ValueError(f"game {g} has the same team twice")
        if not 0 <= g.week < season.n_weeks:
            raise ValueError(f"game {g} has week {g.week}, season has {season.n_weeks}")


def _one_game_per_week(season: Season, fixture: Fixture) -> list[Violation]:
    played: Counter[tuple[int, str]] = Counter()
    for g in fixture.games:
        played[(g.week, g.home)] += 1
        played[(g.week, g.away)] += 1
    return [
        Violation("two_games_one_week", f"{team} has {k} games in week {w + 1}", (team,), w)
        for team in season.team_names
        for w in range(season.n_weeks)
        if (k := played[(w, team)]) > 1
    ]


def _team_calendar(
    season: Season, games_of: dict[str, list[tuple[dt.date, Game]]]
) -> list[Violation]:
    """Two games on one date, league game on a European date."""
    out = []
    for team, games in games_of.items():
        for d, k in sorted(Counter(d for d, _ in games).items()):
            if k > 1:
                out.append(
                    Violation("two_games_one_date", f"{team} has {k} games on {d}", (team,), date=d)
                )
        eu_dates = {e.date: e for e in europe_games_of(season, team)}
        for d, g in sorted(games, key=lambda x: x[0]):
            if d in eu_dates:
                comp = eu_dates[d].competition or "European"
                out.append(
                    Violation(
                        "europe_same_date",
                        f"{team} plays a league game ({g.home}–{g.away}) on {d}, "
                        f"the date of its {comp} game",
                        (team,),
                        g.week,
                        d,
                    )
                )
    return out


def _days(season: Season, schedule: Schedule) -> list[Violation]:
    """Off-week games (postponed ones marked), day capacity C_d of the week (0 on a
    closed day; off-week games are outside it), S_3 stadium at most once per date."""
    out = []
    on_day: Counter[tuple[int, str]] = Counter()
    for g, d in schedule.dated_games():
        day = next((x for x in season.day_names if season.date(g.week, x) == d), None)
        if day is None:
            declared = season.postponed_date(g) == d
            out.append(
                Violation(
                    "off_week",
                    f"{g.home}–{g.away} of week {g.week + 1} is played on {d}, "
                    f"not on a match day of that week"
                    + (" (postponed in the season file)" if declared else ""),
                    (g.home, g.away),
                    g.week,
                    d,
                )
            )
        else:
            on_day[(g.week, day)] += 1
    for (w, day), k in sorted(on_day.items()):
        cap = season.capacity(day, w)
        if k > cap:
            out.append(
                Violation(
                    "capacity",
                    f"week {w + 1}: {k} games on {day} {season.date(w, day)}, capacity {cap}",
                    week=w,
                    date=season.date(w, day),
                )
            )
    for stadium, teams in s3_stadiums(season).items():
        hosts: dict[dt.date, list[Game]] = defaultdict(list)
        for g, d in schedule.dated_games():
            if g.home in teams:
                hosts[d].append(g)
        for d, games in sorted(hosts.items()):
            if len(games) > 1:
                out.append(
                    Violation(
                        "s3_stadium",
                        f"{stadium} hosts {len(games)} games on {d}",
                        tuple(g.home for g in games),
                        games[0].week,
                        d,
                    )
                )
    return out


def _weekly_rules(season: Season, fixture: Fixture, rules: DrawRules) -> list[Violation]:
    """S_2 pairs, big-team spacing and city home caps (the rules of the draw, by week)."""
    out = []
    home_teams: dict[int, list[str]] = defaultdict(list)
    opponents: dict[str, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for g in fixture.games:
        home_teams[g.week].append(g.home)
        opponents[g.home][g.week].append(g.away)
        opponents[g.away][g.week].append(g.home)

    for a, b in s2_pairs(season) if rules.s2_pairs else ():
        for w in range(season.n_weeks):
            if {a, b} <= set(home_teams[w]):
                out.append(
                    Violation(
                        "s2_pair",
                        f"week {w + 1}: {a} and {b} share a stadium and are both at home",
                        (a, b),
                        w,
                    )
                )

    big = set(season.big_teams) if rules.big_spacing else set()
    for team in season.team_names if big else ():
        for w in range(season.n_weeks - 1):
            b1 = [o for o in opponents[team][w] if o in big]
            b2 = [o for o in opponents[team][w + 1] if o in big]
            if b1 and b2:
                out.append(
                    Violation(
                        "big_spacing",
                        f"{team} meets big teams in weeks {w + 1} and {w + 2} ({b1[0]}, {b2[0]})",
                        (team,),
                        w,
                    )
                )

    for group in season.city_groups if rules.city_cap else ():
        for w in range(season.n_weeks):
            hosts = sorted(t for t in home_teams[w] if t in group.teams)
            if len(hosts) > group.max_home_per_week:
                out.append(
                    Violation(
                        "city_cap",
                        f"week {w + 1}: {len(hosts)} home games in {group.name}, "
                        f"cap {group.max_home_per_week}",
                        tuple(hosts),
                        w,
                    )
                )
    return out


def city_cap_weeks(season: Season, fixture: Fixture) -> int:
    """Reported metric of a fixture (former Stage A tie-break, MODEL §4): the number of
    (g, w) in which the home games of city group g reach its cap c_g."""
    hosts: Counter[tuple[str, int]] = Counter()
    group_of = {t: g.name for g in season.city_groups for t in g.teams}
    for g in fixture.games:
        if g.home in group_of:
            hosts[(group_of[g.home], g.week)] += 1
    return sum(
        hosts[(g.name, w)] == g.max_home_per_week
        for g in season.city_groups
        for w in range(season.n_weeks)
    )
