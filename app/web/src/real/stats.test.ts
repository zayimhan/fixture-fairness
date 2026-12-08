import { describe, expect, it } from "vitest";
import { ApiError, issuesOf } from "../api/client";
import { gamesOfRows } from "../calendar/CalendarScreen";
import { drawValues, range, stack } from "./stats";

describe("stats", () => {
  it("range: min, lower median, max", () => {
    expect(range([])).toBeUndefined();
    expect(range([3, 1, 2])).toEqual({ lo: 1, med: 2, hi: 3 });
    expect(range([4, 1, 3, 2])).toEqual({ lo: 1, med: 2, hi: 4 });
  });
  it("drawValues skips failed draws", () => {
    const d = [
      { seed: 0, ok: true, max: 2, total: 6 },
      { seed: 1, ok: false, max: null, total: null },
      { seed: 2, ok: true, max: 3, total: 7 },
    ];
    expect(drawValues(d, "max")).toEqual([2, 3]);
    expect(drawValues(d, "total")).toEqual([6, 7]);
  });
  it("stack: equal values get increasing levels", () => {
    expect(stack([2, 1, 2, 2])).toEqual([
      { value: 1, level: 0 },
      { value: 2, level: 0 },
      { value: 2, level: 1 },
      { value: 2, level: 2 },
    ]);
  });
});

describe("api helpers", () => {
  it("reads the issue list of a 422 body", () => {
    const i = { path: "teams", severity: "error", message: "m", hint: "" };
    expect(issuesOf({ issues: [i] })).toEqual([i]);
    expect(issuesOf({ detail: "x" })).toEqual([]);
    expect(issuesOf(null)).toEqual([]);
    expect(new ApiError(422, "m", [i as never]).issues).toHaveLength(1);
  });
  it("gives published rows their match day", () => {
    expect(gamesOfRows([{ week: 1, date: "2025-08-10", home: "A", away: "B" }])).toEqual([
      { week: 1, date: "2025-08-10", home: "A", away: "B", day: "Sun", postponed: false },
    ]);
  });
});

describe("budget curve", () => {
  it("adds the unlimited reschedule as the last point", async () => {
    const { withResult } = await import("../calendar/Outcome");
    const r = { feasible: true, changes: 3, report: { max: 2, total: 7 } } as never;
    const b = [0, 1, 2].map((k) => ({ k, feasible: true, max: 3, total: k ? 7 : 8 }));
    expect(withResult(b, r).map((p) => [p.k, p.max])).toEqual([
      [0, 3],
      [1, 3],
      [2, 3],
      [3, 2],
    ]);
    expect(withResult([...b, { k: 3, feasible: true, max: 2, total: 7 }], r)).toHaveLength(4);
  });
});
