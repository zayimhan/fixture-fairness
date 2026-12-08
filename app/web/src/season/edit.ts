// Season dict helpers for the editor: normalising a dict from the server or a YAML file,
// keeping team references consistent on rename/remove, matching issues to fields, and
// small date helpers. Pure functions, unit-tested (edit.test.ts).
import type { Issue, SeasonDict, Venue } from "../api/types";

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;
const JS_DAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;

type Raw = Record<string, unknown>;

const list = (v: unknown): Raw[] => (Array.isArray(v) ? (v as Raw[]) : []);
const str = (v: unknown): string => (typeof v === "string" ? v : v == null ? "" : String(v));
const num = (v: unknown): number => (typeof v === "number" ? v : Number(v ?? 0));

/** A season dict with every list present and every optional text field a string. */
export function normaliseSeason(raw: Raw): SeasonDict {
  return {
    name: str(raw.name),
    league: str(raw.league),
    teams: list(raw.teams).map((t) => ({ name: str(t.name), stadium: str(t.stadium) })),
    big_teams: (Array.isArray(raw.big_teams) ? raw.big_teams : []).map(str),
    city_groups: list(raw.city_groups).map((g) => ({
      name: str(g.name),
      teams: (Array.isArray(g.teams) ? g.teams : []).map(str),
      max_home_per_week: num(g.max_home_per_week),
    })),
    match_days: list(raw.match_days).map((m) => ({ day: str(m.day), capacity: num(m.capacity) })),
    weeks: (Array.isArray(raw.weeks) ? raw.weeks : []).map(str),
    europe: list(raw.europe).map((e) => ({
      team: str(e.team),
      date: str(e.date),
      venue: (e.venue === "home" ? "home" : "away") as Venue,
      competition: str(e.competition),
      opponent: str(e.opponent),
    })),
    closed_days: list(raw.closed_days).map((c) => ({ week: num(c.week), day: str(c.day), note: str(c.note) })),
    week_capacities: list(raw.week_capacities).map((c) => ({
      week: num(c.week),
      day: str(c.day),
      capacity: num(c.capacity),
    })),
    postponed: list(raw.postponed).map((p) => ({
      home: str(p.home),
      away: str(p.away),
      week: num(p.week),
      date: str(p.date),
      note: str(p.note),
    })),
  };
}

/** Rename a team everywhere it is referenced (big teams, groups, Europe, postponed). */
export function renameTeam(s: SeasonDict, index: number, name: string): SeasonDict {
  const old = s.teams[index]?.name;
  if (old === undefined) return s;
  const r = (t: string) => (t === old ? name : t);
  return {
    ...s,
    teams: s.teams.map((t, i) => (i === index ? { ...t, name } : t)),
    big_teams: s.big_teams.map(r),
    city_groups: s.city_groups.map((g) => ({ ...g, teams: g.teams.map(r) })),
    europe: s.europe.map((e) => ({ ...e, team: r(e.team) })),
    postponed: s.postponed.map((p) => ({ ...p, home: r(p.home), away: r(p.away) })),
  };
}

/** Remove a team and every reference to it. */
export function removeTeam(s: SeasonDict, index: number): SeasonDict {
  const old = s.teams[index]?.name;
  if (old === undefined) return s;
  return {
    ...s,
    teams: s.teams.filter((_, i) => i !== index),
    big_teams: s.big_teams.filter((t) => t !== old),
    city_groups: s.city_groups.map((g) => ({ ...g, teams: g.teams.filter((t) => t !== old) })),
    europe: s.europe.filter((e) => e.team !== old),
    postponed: s.postponed.filter((p) => p.home !== old && p.away !== old),
  };
}

/** Replace item `i` of a list (immutable). */
export function setAt<T>(xs: readonly T[], i: number, v: T): T[] {
  return xs.map((x, k) => (k === i ? v : x));
}

/** Remove item `i` of a list (immutable). */
export function dropAt<T>(xs: readonly T[], i: number): T[] {
  return xs.filter((_, k) => k !== i);
}

/** Issues whose path is exactly `path`. */
export function issuesAt(issues: readonly Issue[], path: string): Issue[] {
  return issues.filter((i) => i.path === path);
}

/** Issues of `prefix` and of everything below it (`teams` → `teams`, `teams[2].name`). */
export function issuesWithin(issues: readonly Issue[], prefix: string): Issue[] {
  return issues.filter((i) => i.path === prefix || i.path.startsWith(`${prefix}[`) || i.path.startsWith(`${prefix}.`));
}

/** Issues of item `index` of list `key` (any field of it). */
export function issuesOfItem(issues: readonly Issue[], key: string, index: number): Issue[] {
  return issuesWithin(issues, `${key}[${index}]`);
}

/** Issues of list `key` not tied to one of its items, plus the whole-file issues. */
export function looseIssues(issues: readonly Issue[], key: string): Issue[] {
  return issues.filter((i) => i.path === key);
}

/** Weekday code (Mon … Sun) of an ISO date. */
export function weekdayOf(iso: string): string {
  return JS_DAY[new Date(`${iso}T00:00:00Z`).getUTCDay()] ?? "";
}

/** ISO date `days` after `iso`. */
export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Default first date of the UEFA reveal: the first European date on weekday `day` after
 * the first international break (the league phase starts after it, DECISIONS #36); without
 * a break, the first European date on `day` after the third week; undefined if none. */
export function defaultRevealDate(s: SeasonDict, day = "Thu"): string | undefined {
  let start = s.weeks[3];
  for (let i = 1; i < s.weeks.length; i++) {
    const a = s.weeks[i - 1];
    const b = s.weeks[i];
    if (a && b && (Date.parse(b) - Date.parse(a)) / 86_400_000 > 7) {
      start = b;
      break;
    }
  }
  const dates = [...new Set(s.europe.map((e) => e.date))].sort();
  return dates.find((d) => (start === undefined || d >= start) && weekdayOf(d) === day) ?? dates[0];
}

/** A plausible new date for a moved European game: a Tuesday or Wednesday game moves
 * to Thursday, a Thursday (or later) game two days earlier. */
export function shiftedEuropeDate(iso: string): string {
  const d = weekdayOf(iso);
  return addDays(iso, d === "Tue" ? 2 : d === "Wed" ? 1 : -2);
}

/** Sorted unique European dates. */
export function europeDates(s: SeasonDict): string[] {
  return [...new Set(s.europe.map((e) => e.date))].sort();
}

/** A stadium name for display: Turkish lower case, then every word capitalised
 * ("ALİ SAMİ YEN SPOR KOMPLEKSİ" → "Ali Sami Yen Spor Kompleksi"). The data is not
 * changed. */
export function titleCaseTr(name: string): string {
  return name
    .toLocaleLowerCase("tr")
    .replace(/(^|[\s\-/(.])(\p{L})/gu, (_, sep: string, ch: string) => sep + ch.toLocaleUpperCase("tr"));
}
