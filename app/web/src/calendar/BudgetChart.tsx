// Change budget k → the most tired team's penalty max_i P_i after recomputing with at
// most k changed games: a step chart in Ink, the do-nothing value as a dashed reference
// across the whole plot (label at its right end), the unlimited reschedule ringed and
// labelled. Σ_i P_i is the quieter second series, in the small table under the chart
// (which is also the chart's text alternative).
import type { BudgetPoint } from "../api/types";
import { ui } from "../strings";

const PAD = { left: 28, right: 132, top: 22, bottom: 40 };
const STEP_W = 64; // px per budget step
const UNIT_H = 22; // px per penalty point

export interface ChartGeometry {
  width: number;
  height: number;
  x: (k: number) => number;
  y: (v: number) => number;
  yMax: number;
}

/** Plot size follows the data: no empty area below a small range. */
export function chartGeometry(points: readonly BudgetPoint[], nothing: number): ChartGeometry {
  const kMax = Math.max(1, ...points.map((p) => p.k));
  const yMax = Math.max(1, nothing, ...points.map((p) => p.max ?? 0));
  const plotW = Math.max(240, kMax * STEP_W);
  const plotH = Math.min(150, Math.max(66, yMax * UNIT_H));
  return {
    width: PAD.left + plotW + PAD.right,
    height: PAD.top + plotH + PAD.bottom,
    x: (k) => PAD.left + (k / kMax) * plotW,
    y: (v) => PAD.top + (1 - v / yMax) * plotH,
    yMax,
  };
}

/** Step path: a budget's value holds until the next budget. */
export function stepPath(points: readonly BudgetPoint[], g: ChartGeometry): string {
  const ok = points.filter((p) => p.feasible && p.max !== null);
  return ok
    .map((p, i) => {
      const px = g.x(p.k);
      const py = g.y(p.max ?? 0);
      const prev = ok[i - 1];
      return i === 0 || !prev ? `M${px} ${py}` : `L${px} ${g.y(prev.max ?? 0)}L${px} ${py}`;
    })
    .join("");
}

export function BudgetChart({
  points,
  nothing,
  unlimitedK,
}: {
  points: BudgetPoint[];
  nothing: number;
  unlimitedK: number | null;
}) {
  const g = chartGeometry(points, nothing);
  const left = g.x(0);
  const right = g.x(Math.max(1, ...points.map((p) => p.k)));
  const ticks = Array.from({ length: g.yMax + 1 }, (_, v) => v);
  const base = g.y(0);

  return (
    <figure className="budget">
      <svg width={g.width} height={g.height} aria-hidden="true" className="chart">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={left} x2={right} y1={g.y(v)} y2={g.y(v)} className="grid" />
            <text x={left - 8} y={g.y(v)} dy="0.35em" textAnchor="end" className="axis">
              {v}
            </text>
          </g>
        ))}
        <path d={stepPath(points, g)} className="line" />
        {/* drawn over the step line, so it stays visible where both are equal */}
        <line x1={left} x2={right} y1={g.y(nothing)} y2={g.y(nothing)} className="ref" />
        <text x={right + 14} y={g.y(nothing)} dy="0.35em" className="ref-label">
          {ui.calendar.colNothing} ({nothing})
        </text>
        {points.map((p, i) => {
          const px = g.x(p.k);
          const unlimited = p.k === unlimitedK;
          // a value after a drop goes below its dot, clear of the vertical step
          const prev = points[i - 1];
          const below = prev?.max != null && p.max != null && p.max < prev.max;
          const r = unlimited ? 13 : 10;
          return (
            <g key={p.k}>
              {p.feasible && p.max !== null ? (
                <>
                  {unlimited && <circle cx={px} cy={g.y(p.max)} r={8} className="ring" />}
                  <circle cx={px} cy={g.y(p.max)} r={4} className="dot" />
                  <text
                    x={below ? px + r : px}
                    y={below ? g.y(p.max) + r + 4 : g.y(p.max) - r}
                    textAnchor={below ? "start" : "middle"}
                    className="val"
                  >
                    {p.max}
                  </text>
                </>
              ) : (
                <text x={px} y={base - 6} textAnchor="middle" className="axis">
                  –
                </text>
              )}
              <text x={px} y={base + 16} textAnchor="middle" className="axis">
                {p.k}
              </text>
              {unlimited && (
                <text x={px} y={base + 30} textAnchor="middle" className="axis strong">
                  {ui.calendar.curveUnlimited}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <table className="curve-table">
        <caption className="visually-hidden">{ui.calendar.curve}</caption>
        <tbody>
          <tr>
            <th scope="row">{ui.calendar.curveX}</th>
            {points.map((p) => (
              <td key={p.k}>{p.k === unlimitedK ? `${p.k} (${ui.calendar.curveUnlimited})` : p.k}</td>
            ))}
          </tr>
          <tr>
            <th scope="row">{ui.calendar.curveY}</th>
            {points.map((p) => (
              <td key={p.k}>{p.feasible ? p.max : ui.calendar.curveNone}</td>
            ))}
          </tr>
          <tr className="quiet">
            <th scope="row">{ui.calendar.curveTotal}</th>
            {points.map((p) => (
              <td key={p.k}>{p.feasible ? p.total : "–"}</td>
            ))}
          </tr>
        </tbody>
      </table>
    </figure>
  );
}
