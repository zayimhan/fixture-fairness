// Geometry of the season map (docs/DESIGN.md §4), computed from the available width.
import type { WeekInfo } from "./transform";

export interface MapLayout {
  width: number;
  height: number;
  headerH: number;
  rowH: number;
  labelW: number;
  preX: number; // left edge of the pre-season column (European games before week 1)
  preW: number; // its width (a narrow lead gutter if there are none)
  preStep: number; // distance between two pre-season markers
  gutter: number; // midweek gutter at the end of every week column
  breakGap: number; // width of an international-break column before a week
  weekW: number;
  slotW: number;
  tableX: number;
  colX: (k: number) => number; // right edge of table column k
  weekX: (w: number) => number; // left edge of week column w (0-based)
  slotX: (w: number, d: number) => number; // left edge of match-day slot d of week w
  gutterX: (after: number) => number; // centre of the gutter after week `after` (-1 = lead)
  preMarkX: (k: number) => number; // centre of the k-th pre-season marker of a row
  rowY: (i: number) => number; // top of row i (rows after the expanded one move down)
  stripY: number; // top of the expanded row's strip (-1: none)
}

export const MAP = {
  labelW: 132,
  labelGap: 8,
  leadGutter: 12,
  preStep: 10,
  prePad: 8,
  preMin: 36, // room for the "Pre- / season" header
  gutter: 10,
  breakGap: 28,
  tableGap: 16,
  colW: [52, 52, 52, 72] as readonly number[],
  minWeek: 40,
  maxWeek: 96,
  headerH: 54,
  stripH: 54,
} as const;

export function layoutMap(
  width: number,
  weeks: WeekInfo[],
  days: number,
  rows: number,
  rowH: number,
  preSeason = 0,
  expanded = -1,
): MapLayout {
  const breaks = weeks.filter((w) => w.breakBefore).length;
  const tableW = MAP.colW.reduce((s, c) => s + c, 0);
  const table = MAP.tableGap + tableW;
  const preW = preSeason > 0 ? Math.max(MAP.preMin, preSeason * MAP.preStep + 2 * MAP.prePad) : MAP.leadGutter;
  const preX = MAP.labelW + MAP.labelGap;
  const fixed = preX + preW + breaks * MAP.breakGap + table;
  const weekW = Math.max(MAP.minWeek, Math.min(MAP.maxWeek, (width - fixed) / weeks.length));
  const slotW = (weekW - MAP.gutter) / days;
  const starts: number[] = [];
  let x = preX + preW;
  for (const w of weeks) {
    if (w.breakBefore) x += MAP.breakGap;
    starts.push(x);
    x += weekW;
  }
  const tableX = x + MAP.tableGap;
  const weekX = (w: number) => starts[w] ?? 0;
  const stripH = expanded >= 0 ? MAP.stripH : 0;
  const rowY = (i: number) => MAP.headerH + i * rowH + (expanded >= 0 && i > expanded ? stripH : 0);
  const preOffset = preX + (preW - Math.max(0, preSeason - 1) * MAP.preStep) / 2;
  return {
    width: tableX + tableW,
    height: MAP.headerH + rows * rowH + stripH + 4,
    headerH: MAP.headerH,
    rowH,
    labelW: MAP.labelW,
    preX,
    preW,
    preStep: MAP.preStep,
    gutter: MAP.gutter,
    breakGap: MAP.breakGap,
    weekW,
    slotW,
    tableX,
    colX: (k) => tableX + MAP.colW.slice(0, k + 1).reduce((s, c) => s + c, 0),
    weekX,
    slotX: (w, d) => weekX(w) + d * slotW,
    gutterX: (after) => (after < 0 ? preX + preW / 2 : weekX(after) + weekW - MAP.gutter / 2),
    preMarkX: (k) => preOffset + k * MAP.preStep,
    rowY,
    stripY: expanded >= 0 ? rowY(expanded) + rowH : -1,
  };
}
