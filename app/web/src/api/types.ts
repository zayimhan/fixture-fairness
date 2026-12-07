// Names for the generated OpenAPI types (src/api/schema.d.ts, `npm run gen:types`).
import type { components } from "./schema";

type S = components["schemas"];

export type PlanOut = S["PlanOut"];
export type GameOut = S["GameOut"];
export type ReportOut = S["ReportOut"];
export type TeamOut = S["TeamOut"];
export type PenaltyItem = S["PenaltyItemOut"];

/** The raw season dict as the server returns it (Season.to_dict, docs/INPUT_SCHEMA.md). */
export interface SeasonDict {
  name: string;
  league: string;
  teams: { name: string; stadium: string }[];
  match_days: { day: string; capacity: number }[];
  weeks: string[];
  europe: { team: string; date: string; venue: "home" | "away"; competition: string; opponent: string }[];
}
