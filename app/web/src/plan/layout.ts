// Geometry of the season map (docs/DESIGN.md §4), computed from the available width.
import type { WeekInfo } from "./transform";

export interface MapLayout {
  width: number;
  height: number;
  headerH: number;
  rowH: number;
  labelW: number;
  leadGutter: number; // European games before the first week
  gutter: number; // midweek gutter at the end of every week column
  breakGap: number; // extra space before a week after an international break
  weekW: number;
  slotW: number;
  tableX: number;
  colW: number;
  weekX: (w: number) => number; // left edge of week column w (0-based)
  slotX: (w: number, d: number) => number; // left edge of match-day slot d of week w
  gutterX: (after: number) => number; // centre of the gutter after week `after` (-1 = lead)
  rowY: (i: number) => number; // top of row i
}

export const MAP = {
  labelW: 132,
  labelGap: 8,
  leadGutter: 12,
  gutter: 10,
  breakGap: 18,
  tableGap: 16,
  colW: 52,
  columns: 4,
  minWeek: 40,
  maxWeek: 80,
  headerH: 40,
} as const;

export function layoutMap(
  width: number,
  weeks: WeekInfo[],
  days: number,
  rows: number,
  rowH: number,
): MapLayout {
  const breaks = weeks.filter((w) => w.breakBefore).length;
  const table = MAP.tableGap + MAP.columns * MAP.colW;
  const fixed = MAP.labelW + MAP.labelGap + MAP.leadGutter + breaks * MAP.breakGap + table;
  const weekW = Math.max(MAP.minWeek, Math.min(MAP.maxWeek, (width - fixed) / weeks.length));
  const slotW = (weekW - MAP.gutter) / days;
  const starts: number[] = [];
  let x = MAP.labelW + MAP.labelGap + MAP.leadGutter;
  for (const w of weeks) {
    if (w.breakBefore) x += MAP.breakGap;
    starts.push(x);
    x += weekW;
  }
  const tableX = x + MAP.tableGap;
  const weekX = (w: number) => starts[w] ?? 0;
  return {
    width: tableX + MAP.columns * MAP.colW,
    height: MAP.headerH + rows * rowH + 4,
    headerH: MAP.headerH,
    rowH,
    labelW: MAP.labelW,
    leadGutter: MAP.leadGutter,
    gutter: MAP.gutter,
    breakGap: MAP.breakGap,
    weekW,
    slotW,
    tableX,
    colW: MAP.colW,
    weekX,
    slotX: (w, d) => weekX(w) + d * slotW,
    gutterX: (after) =>
      after < 0 ? weekX(0) - MAP.leadGutter / 2 - (weeks[0]?.breakBefore ? MAP.breakGap : 0) : weekX(after) + weekW - MAP.gutter / 2,
    rowY: (i) => MAP.headerH + i * rowH,
  };
}
