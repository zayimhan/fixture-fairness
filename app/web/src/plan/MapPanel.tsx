// The season map with its legend, the explanation of the selected game or team and
// (optionally) the games of the selected week. Used by the Plan, calendar and real-season
// screens; selection is local, Escape clears it.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { tr } from "../strings";
import { Explanation } from "./Explanation";
import { SeasonMap } from "./SeasonMap";
import type { MapModel } from "./transform";
import { cellsOfGame, defaultGame } from "./transform";
import { WeekGames } from "./WeekGames";

interface Props {
  model: MapModel;
  moved?: Map<string, number> | undefined;
  title?: string;
  showWeek?: boolean;
  stale?: boolean;
}

export function MapPanel({ model, moved, title = tr.map.title, showWeek = false, stale = false }: Props) {
  const [game, setGame] = useState<string | undefined>(undefined);
  const [team, setTeam] = useState<string | undefined>(undefined);
  const [widthRef, width] = useWidth();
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

  const picked = game ? cellsOfGame(model, game)[0] : undefined;
  const firstMoved = moved && moved.size > 0 ? [...moved.keys()].find((k) => cellsOfGame(model, k).length > 0) : undefined;
  const shown = picked ?? (firstMoved ? cellsOfGame(model, firstMoved)[0] : undefined) ?? defaultGame(model);

  return (
    <>
      <section className={stale ? "map-section stale" : "map-section"} aria-labelledby="map-title" aria-busy={stale}>
        <div className="map-head">
          <h2 id="map-title">{title}</h2>
          <Legend
            days={model.days}
            moved={moved !== undefined && moved.size > 0}
            offWeek={model.rows.some((r) => r.cells.some((c) => c !== undefined && c.dayIndex < 0))}
          />
        </div>
        <div ref={widthRef} className="map-scroll">
          <SeasonMap
            model={model}
            width={width}
            rowH={rowH}
            selectedGame={team ? undefined : shown?.key}
            selectedTeam={team}
            moved={moved}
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
      {showWeek && <WeekGames model={model} week={shown?.week ?? 1} />}
    </>
  );
}

function Legend({ days, moved, offWeek }: { days: string[]; moved: boolean; offWeek: boolean }) {
  return (
    <ul className="legend">
      <li>
        <svg width={days.length * 11} height={14} aria-hidden="true">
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
      {offWeek && (
        <li>
          <svg width={12} height={14} aria-hidden="true">
            <line x1={1} x2={11} y1={0.5} y2={0.5} className="week-rule" />
            <rect x={2} y={2} width={8} height={10} className="mark f0" />
          </svg>
          {tr.map.legendOffWeek}
        </li>
      )}
      {moved && (
        <li>
          <svg width={26} height={14} aria-hidden="true">
            <rect x={1.5} y={2.5} width={8} height={9} className="ghost" />
            <rect x={15} y={2} width={9} height={10} className="mark f0 moved" />
          </svg>
          {tr.map.legendMoved}
        </li>
      )}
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
  return [ref, value] as const;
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
