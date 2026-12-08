// A schedule from the API (season + games + report) → the season map's rows. Pure
// functions, unit-tested (transform.test.ts).
import type { GameOut, MoveOut, PenaltyItem, ReportOut } from "../api/types";
import { weekdayOf } from "../season/edit";

/** What the map needs of a season (a subset of SeasonDict, so the raw dicts of the
 * server's answers fit without conversion). */
export interface MapSeason {
  teams: { name: string; stadium?: string }[];
  match_days: { day: string }[];
  weeks: string[];
  europe: { team: string; date: string; venue: "home" | "away"; competition?: string; opponent?: string }[];
}

export interface WeekInfo {
  index: number; // 0-based
  number: number; // 1-based, as shown
  firstDay: string; // ISO date of the first match day
  breakBefore: boolean; // an international break lies between this week and the previous one
}

export interface EuropeMark {
  team: string;
  date: string;
  venue: "home" | "away";
  competition: string;
  opponent: string;
  after: number; // index of the week after which it is played (-1: before week 1)
  pre: number; // position among the team's pre-season games (after = -1), else -1
}

export interface Cell {
  key: string; // game key, the same for both teams of the game
  week: number; // 1-based
  date: string;
  dayIndex: number; // position among the match days, -1 = off-week
  home: string;
  away: string;
  venue: "home" | "away"; // of the row's team
  opponent: string;
  points: number; // of the row's team in this game
  items: PenaltyItem[]; // of the row's team in this game
}

export interface TeamRow {
  team: string;
  eu: number;
  league: number;
  total: number;
  breaks: number;
  cells: (Cell | undefined)[]; // by week index
  europe: EuropeMark[];
  breakWeeks: number[]; // week indices w with a break between w and w + 1
}

export interface MapModel {
  days: string[]; // match-day codes in order (Fri, Sat, ...)
  weeks: WeekInfo[];
  rows: TeamRow[]; // sorted: highest P_i first, ties by name (Turkish collation)
  europeOf: (team: string, date: string) => EuropeMark | undefined;
  stadiumOf: (team: string) => string; // as in the season file ("" if unknown)
  shortOf: (team: string) => string; // unique short name ("FEN", "T03")
  preSeason: number; // most pre-season European games of one team (0: no pre-season column)
}

const DAY_MS = 86_400_000;

export function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / DAY_MS);
}

export function gameKey(g: { week: number; home: string; away: string }): string {
  return `${g.week}|${g.home}|${g.away}`;
}

/** Week indices w in which the team has games in w and w + 1 at the same venue (home–home
 * or away–away): its breaks, as `fixture_breaks` of the library counts them. */
export function breakWeeks(cells: readonly (Cell | undefined)[]): number[] {
  const out: number[] = [];
  for (let w = 0; w + 1 < cells.length; w++) {
    const a = cells[w];
    const b = cells[w + 1];
    if (a && b && a.venue === b.venue) out.push(w);
  }
  return out;
}

/** A unique short name per team, at most 3–4 characters: the first three letters
 * ("Fenerbahçe" → "FEN"), else first letter + digits or last letters ("Team 03" → "T03"),
 * else the name itself. */
export function shortNames(teams: readonly string[]): Map<string, string> {
  const up = (s: string) => s.toLocaleUpperCase("tr");
  const candidates = (name: string): string[] => {
    const letters = [...name.replace(/[^\p{L}\p{N}]/gu, "")];
    const digits = name.replace(/\D/g, "");
    const first = letters[0] ?? "";
    return [
      up(letters.slice(0, 3).join("")),
      ...(digits ? [up(first) + digits.slice(-2)] : []),
      up(letters.slice(0, 2).join("") + (letters.at(-1) ?? "")),
      up(first + letters.slice(-2).join("")),
      name,
    ];
  };
  const level = new Map(teams.map((t) => [t, 0]));
  const pick = (t: string) => candidates(t)[Math.min(level.get(t) ?? 0, candidates(t).length - 1)] ?? t;
  for (let round = 0; round < 5; round++) {
    const seen = new Map<string, string[]>();
    for (const t of teams) seen.set(pick(t), [...(seen.get(pick(t)) ?? []), t]);
    const clash = [...seen.values()].filter((g) => g.length > 1).flat();
    if (clash.length === 0) break;
    for (const t of clash) level.set(t, (level.get(t) ?? 0) + 1);
  }
  return new Map(teams.map((t) => [t, pick(t)]));
}

export function buildWeeks(season: MapSeason): WeekInfo[] {
  return season.weeks.map((firstDay, index) => ({
    index,
    number: index + 1,
    firstDay,
    breakBefore: index > 0 && daysBetween(season.weeks[index - 1] ?? firstDay, firstDay) > 7,
  }));
}

/** Week after which a European game is played: the last week whose first match day is
 * before its date (-1 = before the first week). */
export function weekBefore(weeks: WeekInfo[], date: string): number {
  let after = -1;
  for (const w of weeks) if (w.firstDay < date) after = w.index;
  return after;
}

/** The map of one schedule: `games` played under `season`'s calendar, scored by `report`. */
export function buildMap(season: MapSeason, games: readonly GameOut[], report: ReportOut | null | undefined): MapModel {
  const days = season.match_days.map((m) => m.day);
  const weeks = buildWeeks(season);
  const items = report?.items ?? [];

  const europe: EuropeMark[] = season.europe.map((e) => ({
    team: e.team,
    date: e.date,
    venue: e.venue,
    competition: e.competition ?? "",
    opponent: e.opponent ?? "",
    after: weekBefore(weeks, e.date),
    pre: -1,
  }));
  // pre-season games: one place each in the pre-season column, in date order
  const preCount = new Map<string, number>();
  for (const e of [...europe].sort((a, b) => a.date.localeCompare(b.date)))
    if (e.after < 0) {
      e.pre = preCount.get(e.team) ?? 0;
      preCount.set(e.team, e.pre + 1);
    }
  const rows: TeamRow[] = season.teams.map((t) => {
    const total = report?.teams.find((x) => x.team === t.name);
    return {
      team: t.name,
      eu: total?.eu ?? 0,
      league: total?.league ?? 0,
      total: total?.total ?? 0,
      breaks: total?.breaks ?? 0,
      cells: weeks.map(() => undefined),
      europe: europe.filter((e) => e.team === t.name),
      breakWeeks: [],
    };
  });
  const byTeam = new Map(rows.map((r) => [r.team, r]));

  for (const g of games) {
    const key = gameKey(g);
    for (const venue of ["home", "away"] as const) {
      const team = venue === "home" ? g.home : g.away;
      const row = byTeam.get(team);
      if (!row) continue;
      const mine = items.filter((i) => i.team === team && gameKey(i) === key);
      row.cells[g.week - 1] = {
        key,
        week: g.week,
        date: g.date,
        dayIndex: g.day ? days.indexOf(g.day) : -1,
        home: g.home,
        away: g.away,
        venue,
        opponent: venue === "home" ? g.away : g.home,
        points: mine.reduce((s, i) => s + i.points, 0),
        items: mine,
      };
    }
  }

  for (const row of rows) row.breakWeeks = breakWeeks(row.cells);
  const collator = new Intl.Collator("tr");
  rows.sort((a, b) => b.total - a.total || collator.compare(a.team, b.team));
  const europeOf = (team: string, date: string) =>
    europe.find((e) => e.team === team && e.date === date);
  const stadiums = new Map(season.teams.map((t) => [t.name, t.stadium ?? ""]));
  const stadiumOf = (team: string) => stadiums.get(team) ?? "";
  const shorts = shortNames(season.teams.map((t) => t.name));
  const shortOf = (team: string) => shorts.get(team) ?? team;
  const preSeason = Math.max(0, ...preCount.values());
  return { days, weeks, rows, europeOf, stadiumOf, shortOf, preSeason };
}

/** The game shown when nothing is selected: the most expensive term (ties: earliest). */
export function defaultGame(model: MapModel): Cell | undefined {
  let best: Cell | undefined;
  for (const row of model.rows)
    for (const c of row.cells)
      if (c && c.points > 0 && (!best || c.points > best.points || (c.points === best.points && c.date < best.date)))
        best = c;
  return best;
}

/** Both teams' cells of one game. */
export function cellsOfGame(model: MapModel, key: string): Cell[] {
  const out: Cell[] = [];
  for (const row of model.rows) for (const c of row.cells) if (c?.key === key) out.push(c);
  return out.sort((a, b) => (a.venue === "home" ? -1 : 1) - (b.venue === "home" ? -1 : 1));
}

/** Fatigue step of a mark: 0 (none), 1, 2, 3, 4 (4 or more points). */
export function fatigueStep(points: number): 0 | 1 | 2 | 3 | 4 {
  return points <= 0 ? 0 : points >= 4 ? 4 : (points as 1 | 2 | 3);
}

/** Moved games of a reschedule: game key → match-day index it had before. */
export function movedFrom(model: MapModel, moves: readonly MoveOut[]): Map<string, number> {
  const out = new Map<string, number>();
  for (const m of moves) out.set(gameKey(m), model.days.indexOf(weekdayOf(m.old_date)));
  return out;
}

export interface WeekGame {
  key: string;
  date: string;
  dayIndex: number;
  home: string;
  away: string;
  homePoints: number;
  awayPoints: number;
}

/** The games of week `week` (1-based) in date order, with both teams' penalty points. */
export function gamesOfWeek(model: MapModel, week: number): WeekGame[] {
  const out = new Map<string, WeekGame>();
  for (const row of model.rows) {
    const c = row.cells[week - 1];
    if (!c) continue;
    const g = out.get(c.key) ?? {
      key: c.key,
      date: c.date,
      dayIndex: c.dayIndex,
      home: c.home,
      away: c.away,
      homePoints: 0,
      awayPoints: 0,
    };
    if (c.venue === "home") g.homePoints = c.points;
    else g.awayPoints = c.points;
    out.set(c.key, g);
  }
  const collator = new Intl.Collator("tr");
  return [...out.values()].sort((a, b) => a.date.localeCompare(b.date) || collator.compare(a.home, b.home));
}
