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
}

export interface MapModel {
  days: string[]; // match-day codes in order (Fri, Sat, ...)
  weeks: WeekInfo[];
  rows: TeamRow[]; // sorted: highest P_i first, ties by name (Turkish collation)
  europeOf: (team: string, date: string) => EuropeMark | undefined;
  stadiumOf: (team: string) => string; // as in the season file ("" if unknown)
}

const DAY_MS = 86_400_000;

export function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / DAY_MS);
}

export function gameKey(g: { week: number; home: string; away: string }): string {
  return `${g.week}|${g.home}|${g.away}`;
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
  }));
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

  const collator = new Intl.Collator("tr");
  rows.sort((a, b) => b.total - a.total || collator.compare(a.team, b.team));
  const europeOf = (team: string, date: string) =>
    europe.find((e) => e.team === team && e.date === date);
  const stadiums = new Map(season.teams.map((t) => [t.name, t.stadium ?? ""]));
  const stadiumOf = (team: string) => stadiums.get(team) ?? "";
  return { days, weeks, rows, europeOf, stadiumOf };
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
