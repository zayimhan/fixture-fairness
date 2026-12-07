// PlanOut (API) → the season map's rows. Pure functions, unit-tested in 11c.
import type { GameOut, PenaltyItem, PlanOut, SeasonDict } from "../api/types";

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
}

const DAY_MS = 86_400_000;

export function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / DAY_MS);
}

export function gameKey(g: { week: number; home: string; away: string }): string {
  return `${g.week}|${g.home}|${g.away}`;
}

export function buildWeeks(season: SeasonDict): WeekInfo[] {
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

export function buildMap(plan: PlanOut): MapModel {
  const season = plan.season as unknown as SeasonDict;
  const days = season.match_days.map((m) => m.day);
  const weeks = buildWeeks(season);
  const report = plan.report;
  const games: GameOut[] = plan.games ?? [];
  const items = report?.items ?? [];

  const europe: EuropeMark[] = season.europe.map((e) => ({ ...e, after: weekBefore(weeks, e.date) }));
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
  return { days, weeks, rows, europeOf };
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
