// One metric of the D2 draws as a strip plot (one dot per draw, equal values stacked),
// with the real fixture's value as a labelled vertical line. Hidden text for readers.
import { ui } from "../strings";
import { range, stack } from "./stats";

const W = 520;
const DOT = 7;

export function DrawStrip({ label, values, real }: { label: string; values: number[]; real: number | undefined }) {
  const dots = stack(values);
  const levels = Math.max(1, ...dots.map((d) => d.level + 1));
  const H = 30 + levels * DOT;
  const lo = Math.min(0, ...values);
  const hi = Math.max(1, real ?? 0, ...values);
  const x = (v: number) => 40 + ((v - lo) / (hi - lo)) * (W - 80);
  const base = H - 20;
  const r = range(values);
  const ticks = Array.from({ length: hi - lo + 1 }, (_, k) => lo + k).filter(
    (v, _, a) => a.length <= 12 || v % Math.ceil(a.length / 12) === 0,
  );

  return (
    <figure className="strip">
      <figcaption>
        <strong>{label}</strong>
        {r && <span> · {ui.real.drawsRange(r.lo, r.med, r.hi)}</span>}
      </figcaption>
      <svg width={W} height={H} aria-hidden="true" className="chart">
        <line x1={x(lo)} x2={x(hi)} y1={base + 0.5} y2={base + 0.5} className="grid" />
        {ticks.map((v) => (
          <text key={v} x={x(v)} y={base + 14} textAnchor="middle" className="axis">
            {v}
          </text>
        ))}
        {dots.map((d, k) => (
          <circle key={k} cx={x(d.value)} cy={base - 5 - d.level * DOT} r={3} className="dot" />
        ))}
        {real !== undefined && (
          <g>
            <line x1={x(real)} x2={x(real)} y1={8} y2={base} className="real-line" />
            <text x={x(real) + 4} y={12} className="label">
              {ui.real.stripReal} {real}
            </text>
          </g>
        )}
      </svg>
    </figure>
  );
}
