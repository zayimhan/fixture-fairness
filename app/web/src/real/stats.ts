// Small statistics for the real-season comparison. Pure, unit-tested (stats.test.ts).
import type { DrawSummary } from "../api/types";

export interface Range {
  lo: number;
  med: number;
  hi: number;
}

/** Minimum, median (lower middle for an even count) and maximum; undefined for []. */
export function range(values: readonly number[]): Range | undefined {
  if (values.length === 0) return undefined;
  const s = [...values].sort((a, b) => a - b);
  return { lo: s[0] ?? 0, med: s[Math.floor((s.length - 1) / 2)] ?? 0, hi: s[s.length - 1] ?? 0 };
}

/** The solved draws' values of one metric. */
export function drawValues(draws: readonly DrawSummary[], metric: "max" | "total"): number[] {
  return draws.flatMap((d) => (d.ok && d[metric] != null ? [d[metric] as number] : []));
}

/** Dots of a strip plot: equal values are stacked (index 0, 1, 2 … within their value). */
export function stack(values: readonly number[]): { value: number; level: number }[] {
  const seen = new Map<number, number>();
  return [...values]
    .sort((a, b) => a - b)
    .map((value) => {
      const level = seen.get(value) ?? 0;
      seen.set(value, level + 1);
      return { value, level };
    });
}
