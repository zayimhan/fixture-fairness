import { describe, expect, it } from "vitest";
import type { Issue } from "../api/types";
import {
  addDays,
  defaultRevealDate,
  dropAt,
  europeDates,
  issuesAt,
  issuesOfItem,
  issuesWithin,
  normaliseSeason,
  removeTeam,
  renameTeam,
  setAt,
  weekdayOf,
} from "./edit";

const raw = {
  name: "s",
  teams: [
    { name: "A", stadium: "SA" },
    { name: "B", stadium: "SB" },
    { name: "C", stadium: "SC" },
    { name: "D", stadium: "SD" },
  ],
  big_teams: ["A"],
  city_groups: [{ name: "G", teams: ["A", "B"], max_home_per_week: 1 }],
  match_days: [
    { day: "Fri", capacity: 1 },
    { day: "Sat", capacity: 1 },
  ],
  weeks: ["2025-08-08", "2025-08-15", "2025-08-22", "2025-09-12"],
  europe: [
    { team: "A", date: "2025-08-12", venue: "home" },
    { team: "A", date: "2025-09-16", venue: "away", competition: "UCL", opponent: "X" },
    { team: "B", date: "2025-09-18", venue: "home", competition: "UEL" },
  ],
  postponed: [{ home: "A", away: "C", week: 2, date: "2025-08-20" }],
};

describe("normaliseSeason", () => {
  const s = normaliseSeason(raw);
  it("fills missing optional lists and text fields", () => {
    expect(s.league).toBe("");
    expect(s.closed_days).toEqual([]);
    expect(s.week_capacities).toEqual([]);
    expect(s.europe[0]).toEqual({ team: "A", date: "2025-08-12", venue: "home", competition: "", opponent: "" });
    expect(s.postponed[0]?.note).toBe("");
  });
  it("tolerates garbage", () => {
    const g = normaliseSeason({ teams: "no", weeks: null });
    expect(g.teams).toEqual([]);
    expect(g.weeks).toEqual([]);
    expect(g.name).toBe("");
  });
});

describe("renameTeam / removeTeam", () => {
  const s = normaliseSeason(raw);
  it("renames every reference", () => {
    const r = renameTeam(s, 0, "Z");
    expect(r.teams[0]?.name).toBe("Z");
    expect(r.big_teams).toEqual(["Z"]);
    expect(r.city_groups[0]?.teams).toEqual(["Z", "B"]);
    expect(r.europe.filter((e) => e.team === "Z")).toHaveLength(2);
    expect(r.postponed[0]?.home).toBe("Z");
    expect(s.teams[0]?.name).toBe("A"); // immutable
  });
  it("removes every reference", () => {
    const r = removeTeam(s, 0);
    expect(r.teams.map((t) => t.name)).toEqual(["B", "C", "D"]);
    expect(r.big_teams).toEqual([]);
    expect(r.city_groups[0]?.teams).toEqual(["B"]);
    expect(r.europe.map((e) => e.team)).toEqual(["B"]);
    expect(r.postponed).toEqual([]);
  });
  it("ignores an index out of range", () => {
    expect(renameTeam(s, 9, "Z")).toBe(s);
    expect(removeTeam(s, 9)).toBe(s);
  });
  it("replaces and drops list items", () => {
    expect(setAt([1, 2, 3], 1, 9)).toEqual([1, 9, 3]);
    expect(dropAt([1, 2, 3], 0)).toEqual([2, 3]);
  });
});

describe("issues", () => {
  const issue = (path: string): Issue => ({ path, severity: "error", message: path, hint: "" });
  const all = [issue(""), issue("teams"), issue("teams[1].stadium"), issue("teams[10].name"), issue("teamsx")];
  it("matches exact paths, a subtree, and one item", () => {
    expect(issuesAt(all, "teams").map((i) => i.path)).toEqual(["teams"]);
    expect(issuesWithin(all, "teams").map((i) => i.path)).toEqual(["teams", "teams[1].stadium", "teams[10].name"]);
    expect(issuesOfItem(all, "teams", 1).map((i) => i.path)).toEqual(["teams[1].stadium"]);
    expect(issuesOfItem(all, "teams", 10).map((i) => i.path)).toEqual(["teams[10].name"]);
  });
});

describe("dates", () => {
  it("gives weekday codes and adds days", () => {
    expect(weekdayOf("2025-09-18")).toBe("Thu");
    expect(weekdayOf("2025-08-10")).toBe("Sun");
    expect(addDays("2025-12-29", 7)).toBe("2026-01-05");
  });
  it("defaults the reveal to the first Thursday European date after the first break", () => {
    const s = normaliseSeason(raw);
    expect(europeDates(s)).toEqual(["2025-08-12", "2025-09-16", "2025-09-18"]);
    expect(defaultRevealDate(s)).toBe("2025-09-18");
    expect(defaultRevealDate(s, "Tue")).toBe("2025-09-16");
  });
});

describe("shiftedEuropeDate", () => {
  it("moves Tue/Wed games to Thursday and Thursday games two days earlier", async () => {
    const { shiftedEuropeDate } = await import("./edit");
    expect(shiftedEuropeDate("2025-09-30")).toBe("2025-10-02"); // Tue → Thu
    expect(shiftedEuropeDate("2025-10-01")).toBe("2025-10-02"); // Wed → Thu
    expect(shiftedEuropeDate("2025-10-02")).toBe("2025-09-30"); // Thu → Tue
  });
});

describe("titleCaseTr", () => {
  it("uses Turkish casing and capitalises every word", async () => {
    const { titleCaseTr } = await import("./edit");
    expect(titleCaseTr("ALİ SAMİ YEN SPOR KOMPLEKSİ RAMS PARK")).toBe("Ali Sami Yen Spor Kompleksi Rams Park");
    expect(titleCaseTr("BEŞİKTAŞ PARK")).toBe("Beşiktaş Park");
    expect(titleCaseTr("SAMSUN YENİ 19 MAYIS")).toBe("Samsun Yeni 19 Mayıs");
    expect(titleCaseTr("ÇAYKUR DİDİ")).toBe("Çaykur Didi");
    expect(titleCaseTr("ISPARTA")).toBe("Isparta"); // dotless I stays dotless
    expect(titleCaseTr("Stadium 01")).toBe("Stadium 01");
  });
});
