// Plan screen (step 11b: static, real data of 2025-26, D2 draw 5; wired to the API in 11c).
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { PlanOut } from "../api/types";
import { tr } from "../strings";
import { Explanation } from "./Explanation";
import { SeasonMap } from "./SeasonMap";
import { buildMap, cellsOfGame, defaultGame } from "./transform";

export function PlanScreen({ plan }: { plan: PlanOut }) {
  const model = useMemo(() => buildMap(plan), [plan]);
  const [game, setGame] = useState<string | undefined>(undefined);
  const [team, setTeam] = useState<string | undefined>(undefined);
  const width = useWidth();
  const rowH = useRowHeight();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setGame(undefined);
        setTeam(undefined);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const shown = game ? cellsOfGame(model, game)[0] : defaultGame(model);
  const report = plan.report;

  return (
    <main className="screen">
      <div className="screen-head">
        <h1>{tr.plan.title}</h1>
        <form className="controls" onSubmit={(e) => e.preventDefault()}>
          <label>
            <span>{tr.plan.design}</span>
            <select defaultValue={plan.design}>
              <option>D0</option>
              <option>D1</option>
              <option>D2</option>
            </select>
          </label>
          <label>
            <span>{tr.plan.seed}</span>
            <input type="number" min={0} defaultValue={plan.seed} className="seed" />
          </label>
          <button type="submit">{tr.plan.run}</button>
        </form>
      </div>
      {report && (
        <p className="summary">
          {tr.plan
            .summary(report.max, report.total, report.teams_with_penalty, report.total_breaks)
            .map((p, k) => ("strong" in p ? <strong key={k}>{p.strong}</strong> : <span key={k}>{p.text}</span>))}
        </p>
      )}
      <section className="map-section" aria-labelledby="map-title">
        <div className="map-head">
          <h2 id="map-title">{tr.map.title}</h2>
          <Legend days={model.days} />
        </div>
        <div ref={width.ref} className="map-scroll">
          <SeasonMap
            model={model}
            width={width.value}
            rowH={rowH}
            selectedGame={team ? undefined : shown?.key}
            selectedTeam={team}
            onGame={(k) => {
              setTeam(undefined);
              setGame(k);
            }}
            onTeam={(t) => {
              setGame(undefined);
              setTeam((cur) => (cur === t ? undefined : t));
            }}
          />
        </div>
      </section>
      <Explanation model={model} game={shown} team={team} />
    </main>
  );
}

function Legend({ days }: { days: string[] }) {
  return (
    <ul className="legend">
      <li>
        <svg width={44} height={14} aria-hidden="true">
          {days.map((_, d) => (
            <rect key={d} x={d * 11 + 1} y={2} width={9} height={10} className={d === 1 ? "mark f0" : "slot-box"} />
          ))}
        </svg>
        {tr.map.legendGame} ({days.map(tr.date.dayCode).join(" ")})
      </li>
      <li>
        <svg width={12} height={12} aria-hidden="true">
          <path d="M6 1.5L10.5 6L6 10.5L1.5 6Z" className="europe home" />
        </svg>
        {tr.map.legendEuropeHome}
      </li>
      <li>
        <svg width={12} height={12} aria-hidden="true">
          <path d="M6 1.5L10.5 6L6 10.5L1.5 6Z" className="europe away" />
        </svg>
        {tr.map.legendEuropeAway}
      </li>
      <li>
        <svg width={64} height={14} aria-hidden="true">
          {[1, 2, 3, 4].map((p, k) => (
            <g key={p}>
              <rect x={k * 16 + 1} y={1} width={12} height={12} className={`mark f${p}`} />
              <text x={k * 16 + 7} y={7} dy="0.36em" textAnchor="middle" className={`digit f${p}`}>
                {p === 4 ? "4+" : p}
              </text>
            </g>
          ))}
        </svg>
        {tr.map.legendPenalty}
      </li>
    </ul>
  );
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [value, setValue] = useState(1200);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    // read now (the observer's first callback is not guaranteed after a StrictMode
    // remount), then follow resizes of the element and of the window
    const read = () => setValue(Math.floor(el.getBoundingClientRect().width));
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    window.addEventListener("resize", read);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", read);
    };
  }, []);
  return { ref, value };
}

function useRowHeight() {
  const pick = () => (window.innerHeight < 860 ? 24 : 26);
  const [h, setH] = useState(pick);
  useEffect(() => {
    const on = () => setH(pick());
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return h;
}
