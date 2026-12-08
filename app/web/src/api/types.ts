// Names for the generated OpenAPI types (src/api/schema.d.ts, `npm run gen:types`).
import type { components } from "./schema";

type S = components["schemas"];

export type PlanIn = S["PlanIn"];
export type PlanOut = S["PlanOut"];
export type GameOut = S["GameOut"];
export type GameRow = S["GameRow"];
export type ReportOut = S["ReportOut"];
export type TeamOut = S["TeamOut"];
export type PenaltyItem = S["PenaltyItemOut"];
export type Issue = S["IssueOut"];
export type ExampleInfo = S["ExampleInfo"];
export type ExampleOut = S["ExampleOut"];
export type ValidateOut = S["ValidateOut"];
export type RescheduleIn = S["RescheduleIn"];
export type RescheduleOut = S["RescheduleOut"];
export type MoveOut = S["MoveOut"];
export type RevealIn = S["RevealIn"];
export type RevealOut = S["RevealOut"];
export type BudgetPoint = S["BudgetPoint"];
export type RealIn = S["RealIn"];
export type RealOut = S["RealOut"];
export type RealScheduleOut = S["RealScheduleOut"];
export type DrawSummary = S["DrawSummary"];

export type Venue = "home" | "away";
export type Design = "D0" | "D1" | "D2";

/** The raw season dict (docs/INPUT_SCHEMA.md) as the client edits and sends it. The
 * optional lists are always present here (empty = not used); `normaliseSeason` fills them
 * in for a dict from the server or a YAML file. */
// a type alias (not an interface), so it fits the generated `{ [key: string]: unknown }`
export type SeasonDict = {
  name: string;
  league: string;
  teams: { name: string; stadium: string }[];
  big_teams: string[];
  city_groups: { name: string; teams: string[]; max_home_per_week: number }[];
  match_days: { day: string; capacity: number }[];
  weeks: string[];
  europe: { team: string; date: string; venue: Venue; competition: string; opponent: string }[];
  closed_days: { week: number; day: string; note: string }[];
  week_capacities: { week: number; day: string; capacity: number }[];
  postponed: { home: string; away: string; week: number; date: string; note: string }[];
};
