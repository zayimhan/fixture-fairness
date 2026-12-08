// Change budget k → the worst team's penalty after rescheduling with at most k changed
// games (and the total under it). Hand-written SVG with a hidden data table for screen
// readers; the do-nothing level is a dashed reference line, labelled directly.
import { tr } from "../strings";
import type { BudgetPoint } from "../api/types";

const W = 520;
const H = 190;
const PAD = { left: 36, right: 120, top: 16, bottom: 46 };

export function BudgetChart({ points, nothing }: { points: BudgetPoint[]; nothing: number }) {
  const ks = points.map((p) => p.k);
  const kMax = Math.max(1, ...ks);
  const yMax = Math.max(1, nothing, ...points.map((p) => p.max ?? 0));
  const x = (k: number) => PAD.left + (k / kMax) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - v / yMax) * (H - PAD.top - PAD.bottom);
  const ok = points.filter((p) => p.feasible && p.max !== null);
  const path = ok
    .map((p, i) => {
      const px = x(p.k);
      const py = y(p.max ?? 0);
      if (i === 0) return `M${px} ${py}`;
      const prev = ok[i - 1];
      return `L${px} ${y(prev?.max ?? 0)}L${px} ${py}`; // steps: a budget level holds until the next k
    })
    .join("");
  const yTicks = Array.from({ length: yMax + 1 }, (_, v) => v);

  return (
    <figure className="budget">
      <svg width={W} height={H} aria-hidden="true" className="chart">
        {yTicks.map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} className="grid" />
            <text x={PAD.left - 8} y={y(v)} dy="0.35em" textAnchor="end" className="axis">
              {v}
            </text>
          </g>
        ))}
        <line x1={PAD.left} x2={W - PAD.right} y1={y(nothing)} y2={y(nothing)} className="ref" />
        <text x={W - PAD.right + 6} y={y(nothing)} dy="0.35em" className="axis">
          {tr.calendar.colNothing}
        </text>
        <path d={path} className="line" />
        {points.map((p) => (
          <g key={p.k}>
            {p.feasible && p.max !== null ? (
              <>
                <circle cx={x(p.k)} cy={y(p.max)} r={4} className="dot" />
                <text x={x(p.k)} y={y(p.max) - 10} textAnchor="middle" className="val">
                  {p.max}
                </text>
              </>
            ) : (
              <text x={x(p.k)} y={y(0) - 8} textAnchor="middle" className="axis">
                –
              </text>
            )}
            <text x={x(p.k)} y={H - PAD.bottom + 18} textAnchor="middle" className="axis">
              {p.k}
            </text>
          </g>
        ))}
        <text x={(PAD.left + W - PAD.right) / 2} y={H - 6} textAnchor="middle" className="axis">
          {tr.calendar.curveX}
        </text>
      </svg>
      <table className="visually-hidden">
        <caption>{tr.calendar.curve}</caption>
        <thead>
          <tr>
            <th scope="col">{tr.calendar.curveX}</th>
            <th scope="col">{tr.calendar.rowMax}</th>
            <th scope="col">{tr.calendar.rowTotal}</th>
          </tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.k}>
              <td>{p.k}</td>
              <td>{p.feasible ? p.max : tr.calendar.curveNone}</td>
              <td>{p.feasible ? p.total : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
