// Unit tests of the data transforms behind the season map, on the real 2025-26 plan
// (D2 draw 5, `python -m app.server.snapshot`): 6 penalty points, max 2, 4 teams.
import { describe, expect, it } from "vitest";
import type { PlanOut } from "../api/types";
import plan from "../data/plan-2025-26-d2-5.json";
import { normaliseSeason } from "../season/edit";
import { explainItem, shortReason } from "./explain";
import { layoutMap, MAP } from "./layout";
import { markSize } from "./SeasonMap";
import {
  breakWeeks,
  buildMap,
  buildWeeks,
  cellsOfGame,
  daysBetween,
  defaultGame,
  fatigueStep,
  gameKey,
  gamesOfWeek,
  movedFrom,
  shortNames,
  weekBefore,
} from "./transform";

const p = plan as unknown as PlanOut;
const season = normaliseSeason(p.season);
const model = buildMap(season, p.games ?? [], p.report);

describe("buildWeeks / weekBefore", () => {
  const weeks = buildWeeks(season);
  it("marks the weeks after an international break", () => {
    expect(weeks.filter((w) => w.breakBefore).map((w) => w.number)).toEqual([5, 9, 13]);
    expect(weeks[0]).toMatchObject({ index: 0, number: 1, firstDay: "2025-08-08", breakBefore: false });
  });
  it("puts a European game after the last week that started before it", () => {
    expect(weekBefore(weeks, "2025-08-06")).toBe(-1);
    expect(weekBefore(weeks, "2025-08-08")).toBe(-1); // same day as week 1: not after it
    expect(weekBefore(weeks, "2025-08-12")).toBe(0);
    expect(weekBefore(weeks, "2025-09-18")).toBe(4); // week 5 starts 12 Sep, week 6 on 19 Sep
  });
  it("counts days between ISO dates", () => {
    expect(daysBetween("2025-08-29", "2025-09-12")).toBe(14);
  });
});

describe("buildMap", () => {
  it("has one row per team, sorted by penalty then Turkish name order", () => {
    expect(model.rows).toHaveLength(18);
    const totals = model.rows.map((r) => r.total);
    expect(totals).toEqual([...totals].sort((a, b) => b - a));
    expect(model.rows.slice(0, 2).map((r) => r.team)).toEqual(["Başakşehir", "Fenerbahçe"]);
    const zero = model.rows.filter((r) => r.total === 0).map((r) => r.team);
    expect(zero).toEqual([...zero].sort(new Intl.Collator("tr").compare));
  });
  it("gives every team one cell per week (18 teams, no byes)", () => {
    for (const r of model.rows) expect(r.cells.every((c) => c !== undefined)).toBe(true);
  });
  it("adds up to the report: the cells' points are P_i, Σ = total", () => {
    for (const r of model.rows) expect(r.cells.reduce((s, c) => s + (c?.points ?? 0), 0)).toBe(r.total);
    expect(model.rows.reduce((s, r) => s + r.total, 0)).toBe(p.report?.total);
    expect(Math.max(...model.rows.map((r) => r.total))).toBe(p.report?.max);
  });
  it("places a game at its match day for both teams", () => {
    const c = model.rows.find((r) => r.team === "Başakşehir")?.cells[0];
    expect(c).toMatchObject({ home: "Başakşehir", away: "Antalyaspor", date: "2025-08-10", venue: "home" });
    expect(model.days[c?.dayIndex ?? -1]).toBe("Sun");
    const both = cellsOfGame(model, c?.key ?? "");
    expect(both.map((x) => x.venue)).toEqual(["home", "away"]);
  });
  it("puts European games in the gutters with competition and opponent", () => {
    const fb = model.rows.find((r) => r.team === "Fenerbahçe");
    expect(fb?.europe[0]).toMatchObject({ date: "2025-08-06", venue: "away", opponent: "Feyenoord", after: -1 });
    expect(model.europeOf("Fenerbahçe", "2025-08-06")?.competition).toBe("UCL");
  });
  it("defaults to the most expensive, earliest game", () => {
    expect(defaultGame(model)).toMatchObject({ week: 1, home: "Başakşehir", away: "Antalyaspor" });
  });
  it("works with an empty schedule (an infeasible plan)", () => {
    const empty = buildMap(season, [], null);
    expect(empty.rows.every((r) => r.total === 0 && r.cells.every((c) => c === undefined))).toBe(true);
    expect(defaultGame(empty)).toBeUndefined();
  });
});

describe("gamesOfWeek / movedFrom / fatigueStep", () => {
  it("lists the 9 games of a week in date order with both teams' points", () => {
    const g = gamesOfWeek(model, 1);
    expect(g).toHaveLength(9);
    expect(g.map((x) => x.date)).toEqual([...g.map((x) => x.date)].sort());
    expect(g.find((x) => x.home === "Başakşehir")).toMatchObject({ homePoints: 1, awayPoints: 0 });
  });
  it("maps a move to the old match-day index", () => {
    const c = model.rows[0]?.cells[0];
    if (!c) throw new Error("no cell");
    const moved = movedFrom(model, [{ week: 1, home: c.home, away: c.away, old_date: "2025-08-09", new_date: c.date }]);
    expect(moved.get(gameKey(c))).toBe(model.days.indexOf("Sat"));
  });
  it("caps the fatigue scale at 4", () => {
    expect([0, 1, 2, 3, 4, 7].map(fatigueStep)).toEqual([0, 1, 2, 3, 4, 4]);
  });
});

describe("explain", () => {
  it("says why a game costs points", () => {
    const item = p.report?.items.find((i) => i.team === "Başakşehir" && i.week === 1);
    if (!item) throw new Error("no item");
    expect(explainItem(model, item)).toBe(
      "Başakşehir: 3 days of rest after the European game on 7 Aug (Viking, away), 4 required: 1 point.",
    );
    expect(shortReason([item])).toBe("3 days of rest, 4 required");
  });
  it("knows the stadiums", () => {
    expect(model.stadiumOf("Başakşehir")).toBe("BAŞAKŞEHİR FATİH TERİM");
    expect(model.stadiumOf("Nobody")).toBe("");
  });
});

describe("breaks, short names, pre-season", () => {
  it("finds every break the library counts", () => {
    for (const row of model.rows) expect(row.breakWeeks.length).toBe(row.breaks);
    expect(model.rows.reduce((s, r) => s + r.breakWeeks.length, 0)).toBe(16);
  });
  it("pairs a break's two games: same venue in consecutive weeks", () => {
    for (const row of model.rows)
      for (const w of row.breakWeeks) expect(row.cells[w]?.venue).toBe(row.cells[w + 1]?.venue);
    expect(breakWeeks([undefined, undefined])).toEqual([]);
  });
  it("gives every team a unique short name", () => {
    const real = shortNames(season.teams.map((t) => t.name));
    expect(real.get("Fenerbahçe")).toBe("FEN");
    expect(real.get("Başakşehir")).toBe("BAŞ");
    expect(new Set(real.values()).size).toBe(season.teams.length);
    const synth = shortNames(Array.from({ length: 18 }, (_, i) => `Team ${String(i + 1).padStart(2, "0")}`));
    expect(synth.get("Team 03")).toBe("T03");
    expect(new Set(synth.values()).size).toBe(18);
    expect(model.shortOf("Galatasaray")).toBe("GAL");
  });
  it("places each pre-season European game of a team on its own spot", () => {
    for (const row of model.rows) {
      const pre = row.europe.filter((e) => e.after < 0);
      expect(pre.map((e) => e.pre).sort()).toEqual(pre.map((_, k) => k));
      expect(row.europe.filter((e) => e.after >= 0).every((e) => e.pre === -1)).toBe(true);
    }
    expect(model.preSeason).toBe(Math.max(...model.rows.map((r) => r.europe.filter((e) => e.after < 0).length)));
  });
});

describe("markSize", () => {
  it("makes penalised games the strongest marks", () => {
    const pen = markSize(true, 10, 24);
    const ord = markSize(false, 10, 24);
    expect(pen.mw).toBeGreaterThanOrEqual(11); // room for an 11–12 px digit
    expect(pen.mw * pen.mh).toBeGreaterThan(3 * ord.mw * ord.mh);
    expect(ord.mw).toBeLessThan(pen.mw / 2);
  });
});

describe("layoutMap", () => {
  const weeks = buildWeeks(season);
  it("fills the width between the label column and the table", () => {
    const L = layoutMap(1376, weeks, 4, 18, 26);
    expect(L.width).toBeCloseTo(1376, 0);
    expect(L.colX(3)).toBe(L.width);
    expect(L.slotX(0, 0)).toBe(MAP.labelW + MAP.labelGap + MAP.leadGutter);
    expect(L.weekX(4) - L.weekX(3)).toBeCloseTo(L.weekW + MAP.breakGap);
  });
  it("adds a pre-season column with one place per game", () => {
    const L = layoutMap(1376, weeks, 4, 18, 26, 3);
    expect(L.preW).toBe(Math.max(MAP.preMin, 3 * MAP.preStep + 2 * MAP.prePad));
    expect(L.slotX(0, 0)).toBe(L.preX + L.preW);
    expect(L.preMarkX(1) - L.preMarkX(0)).toBe(MAP.preStep);
    expect((L.preMarkX(0) + L.preMarkX(2)) / 2).toBeCloseTo(L.preX + L.preW / 2);
  });
  it("expands the selected row: the rows below move down by the strip", () => {
    const flat = layoutMap(1376, weeks, 4, 18, 26);
    const open = layoutMap(1376, weeks, 4, 18, 26, 0, 2);
    expect(open.rowY(2)).toBe(flat.rowY(2));
    expect(open.rowY(3)).toBe(flat.rowY(3) + MAP.stripH);
    expect(open.stripY).toBe(flat.rowY(3));
    expect(open.height).toBe(flat.height + MAP.stripH);
    expect(flat.stripY).toBe(-1);
  });
  it("keeps week columns between the minimum and maximum width", () => {
    expect(layoutMap(400, weeks, 4, 18, 26).weekW).toBe(MAP.minWeek);
    expect(layoutMap(5000, weeks, 4, 18, 26).weekW).toBe(MAP.maxWeek);
  });
});
