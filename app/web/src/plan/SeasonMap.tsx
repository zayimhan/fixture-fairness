// The season map (docs/DESIGN.md): rows = teams, columns = weeks; inside a week the
// game's match day; European games in the midweek gutters; penalty points as digits on
// the fatigue scale; the team table continues every row on the right. Hand-written SVG.
// After a reschedule the moved games travel from their old match day to the new one
// (the only motion of the interface, off under prefers-reduced-motion) and keep a dashed
// outline at the old day.
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { ui } from "../strings";
import { shortReason } from "./explain";
import { layoutMap } from "./layout";
import type { Cell, EuropeMark, MapModel } from "./transform";
import { fatigueStep, weekBefore } from "./transform";
import { titleCaseTr } from "../season/edit";

interface Props {
  model: MapModel;
  width: number;
  rowH: number;
  selectedGame: string | undefined;
  selectedTeam: string | undefined;
  onGame: (key: string) => void;
  onTeam: (team: string) => void;
  moved?: Map<string, number> | undefined; // game key → old match-day index
}

type Hover =
  | { kind: "game"; cell: Cell; team: string; x: number; y: number; oldDay?: string | undefined }
  | { kind: "europe"; e: EuropeMark; x: number; y: number };

export function SeasonMap({ model, width, rowH, selectedGame, selectedTeam, onGame, onTeam, moved }: Props) {
  const L = useMemo(
    () => layoutMap(width, model.weeks, model.days.length, model.rows.length, rowH),
    [width, model, rowH],
  );
  const [hover, setHover] = useState<Hover | null>(null);
  const [focus, setFocus] = useState({ r: 0, w: 0 });
  const refs = useRef(new Map<string, SVGGElement>());
  const marks = useRef(new Map<string, SVGGElement>());

  // moved games travel from the old match day to the new one, once per new result
  useLayoutEffect(() => {
    if (!moved || moved.size === 0) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const anims: Animation[] = [];
    model.rows.forEach((row, r) =>
      row.cells.forEach((c, w) => {
        const old = c ? moved.get(c.key) : undefined;
        const el = marks.current.get(`${r}:${w}`);
        if (!c || c.dayIndex < 0 || old === undefined || old < 0 || !el || typeof el.animate !== "function") return;
        const dx = (old - c.dayIndex) * L.slotW;
        anims.push(
          el.animate([{ transform: `translateX(${dx}px)` }, { transform: "translateX(0)" }], {
            duration: 900,
            delay: 250 + r * 25,
            easing: "cubic-bezier(0.2, 0, 0, 1)",
            fill: "backwards",
          }),
        );
      }),
    );
    return () => anims.forEach((a) => a.cancel());
    // eslint-disable-next-line react-hooks/exhaustive-deps -- replay only for a new result
  }, [moved]);

  const move = (e: KeyboardEvent, r: number, w: number) => {
    const step: Record<string, [number, number]> = {
      ArrowLeft: [0, -1],
      ArrowRight: [0, 1],
      ArrowUp: [-1, 0],
      ArrowDown: [1, 0],
    };
    const d = step[e.key];
    if (!d) return;
    e.preventDefault();
    let [nr, nw] = [r + d[0], w + d[1]];
    while (nr >= 0 && nr < model.rows.length && nw >= 0 && nw < model.weeks.length) {
      if (model.rows[nr]?.cells[nw]) {
        setFocus({ r: nr, w: nw });
        refs.current.get(`${nr}:${nw}`)?.focus();
        return;
      }
      [nr, nw] = [nr + d[0], nw + d[1]];
    }
  };

  const activate = (e: KeyboardEvent, fn: () => void) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fn();
    }
  };

  const out: ReactNode[] = [];

  // week header, separators, international breaks
  model.weeks.forEach((w) => {
    const x = L.weekX(w.index);
    const mid = x + (L.weekW - L.gutter) / 2;
    out.push(
      <g key={`wk${w.index}`} className="week-head">
        <text x={mid} y={15} className="week-number" textAnchor="middle">
          {w.number}
        </text>
        <text x={mid} y={32} className="axis" textAnchor="middle">
          {ui.date.short(w.firstDay)}
        </text>
        <line x1={x - 0.5} x2={x - 0.5} y1={L.headerH} y2={L.height - 4} className="week-rule" />
      </g>,
    );
    if (w.breakBefore)
      out.push(
        <text key={`br${w.index}`} x={x - L.breakGap / 2 - 1} y={15} className="axis" textAnchor="middle">
          {ui.map.weekBreak}
        </text>,
      );
  });

  // table header
  const cols = [ui.map.columns.eu, ui.map.columns.league, ui.map.columns.total, ui.map.columns.breaks];
  cols.forEach((c, k) =>
    out.push(
      <text key={`col${k}`} x={L.tableX + (k + 1) * L.colW - 4} y={32} className="col-head" textAnchor="end">
        {c}
      </text>,
    ),
  );
  out.push(<line key="head-rule" x1={0} x2={L.width} y1={L.headerH - 0.5} y2={L.headerH - 0.5} className="rule" />);

  model.rows.forEach((row, r) => {
    const y = L.rowY(r);
    const cy = y + rowH / 2;
    const selected = row.team === selectedTeam;
    out.push(
      <g key={`row${r}`}>
        {selected && <rect x={0} y={y} width={L.width} height={rowH} className="row-band" />}
        <line x1={0} x2={L.width} y1={y + rowH - 0.5} y2={y + rowH - 0.5} className="row-rule" />
        <g
          className="team"
          role="button"
          tabIndex={0}
          aria-pressed={selected}
          aria-label={ui.map.teamButton(row.team, row.total)}
          onClick={() => onTeam(row.team)}
          onKeyDown={(e) => activate(e, () => onTeam(row.team))}
        >
          <rect x={0} y={y + 1} width={L.labelW} height={rowH - 2} className="hit" />
          <text x={4} y={cy} dy="0.35em" className={selected ? "team-name selected" : "team-name"}>
            {row.team}
          </text>
        </g>
        {[row.eu, row.league, row.total, row.breaks].map((v, k) => (
          <text
            key={k}
            x={L.tableX + (k + 1) * L.colW - 4}
            y={cy}
            dy="0.35em"
            textAnchor="end"
            className={`num${v === 0 ? " zero" : ""}${k === 2 ? " strong" : ""}`}
          >
            {v}
          </text>
        ))}
      </g>,
    );

    // match-day slots: faint dots where the team could have played
    model.weeks.forEach((w) => {
      for (let d = 0; d < model.days.length; d++)
        out.push(
          <circle
            key={`dot${r}:${w.index}:${d}`}
            cx={L.slotX(w.index, d) + L.slotW / 2}
            cy={cy}
            r={1}
            className="slot-dot"
          />,
        );
    });

    // European games in the gutters (several in one gutter are stacked); an off-week
    // (postponed) league game of the row takes the middle of its gutter first
    const perGutter = new Map<number, number>();
    row.cells.forEach((c) => {
      if (c && c.dayIndex < 0) perGutter.set(weekBefore(model.weeks, c.date), 1);
    });
    row.europe.forEach((e) => {
      const k = perGutter.get(e.after) ?? 0;
      perGutter.set(e.after, k + 1);
      const x = L.gutterX(e.after);
      const ey = cy + (k === 0 ? 0 : k % 2 ? -5 : 5);
      const s = 4.5;
      out.push(
        <path
          key={`eu${r}:${e.date}`}
          d={`M${x} ${ey - s}L${x + s} ${ey}L${x} ${ey + s}L${x - s} ${ey}Z`}
          className={`europe ${e.venue}`}
          onMouseEnter={() => setHover({ kind: "europe", e, x, y: ey })}
          onMouseLeave={() => setHover(null)}
        />,
      );
    });

    // games
    row.cells.forEach((c, w) => {
      if (!c) return;
      // an off-week game is drawn on its real date, narrow, in the gutter it falls in
      const off = c.dayIndex < 0;
      const step = fatigueStep(c.points);
      // hierarchy (DESIGN §1): a penalised game is the strongest mark (full slot, full
      // colour, digit ≥ 11 px), an ordinary game a thin light-grey bar
      const { mw, mh } = markSize(step > 0, L.slotW, rowH);
      const centre = (d: number) => L.slotX(w, d) + L.slotW / 2;
      const sx = off ? L.gutterX(weekBefore(model.weeks, c.date)) : centre(c.dayIndex);
      const x = sx - mw / 2;
      const isSel = c.key === selectedGame;
      const focused = focus.r === r && focus.w === w;
      const old = moved?.get(c.key);
      const isMoved = old !== undefined;
      out.push(
        <g
          key={`g${r}:${w}`}
          ref={(el) => {
            if (el) refs.current.set(`${r}:${w}`, el);
            else refs.current.delete(`${r}:${w}`);
          }}
          className="game"
          role="button"
          tabIndex={focused ? 0 : -1}
          aria-pressed={isSel}
          aria-label={
            ui.map.gameLabel(row.team, c.week, c.opponent, ui.venue[c.venue], ui.date.long(c.date), c.points) +
            (isMoved ? ui.map.movedSuffix : "") +
            (off ? ui.map.offWeekSuffix : "")
          }
          onClick={() => {
            setFocus({ r, w });
            onGame(c.key);
          }}
          onKeyDown={(e) => {
            activate(e, () => onGame(c.key));
            move(e, r, w);
          }}
          onFocus={() => setFocus({ r, w })}
          onMouseEnter={() =>
            setHover({
              kind: "game",
              cell: c,
              team: row.team,
              x: x + mw / 2,
              y,
              oldDay: isMoved && old >= 0 ? model.days[old] : undefined,
            })
          }
          onMouseLeave={() => setHover(null)}
        >
          {isMoved && !off && old >= 0 && old !== c.dayIndex && (
            <rect
              x={centre(old) - mw / 2 + 0.5}
              y={cy - mh / 2 + 0.5}
              width={mw - 1}
              height={mh - 1}
              className="ghost"
            />
          )}
          <rect x={x - 2} y={y + 2} width={mw + 4} height={rowH - 4} className="focus" />
          {isSel && <rect x={x - 2} y={y + 2} width={mw + 4} height={rowH - 4} className="sel" />}
          <g
            ref={(el) => {
              if (el) marks.current.set(`${r}:${w}`, el);
              else marks.current.delete(`${r}:${w}`);
            }}
          >
            <rect
              x={x}
              y={cy - mh / 2}
              width={mw}
              height={mh}
              className={`mark f${step}${isMoved ? " moved" : ""}`}
            />
            {c.points > 0 && (
              <text x={x + mw / 2} y={cy} dy="0.36em" textAnchor="middle" className={`digit f${step}`}>
                {c.points}
              </text>
            )}
          </g>
        </g>,
      );
    });
  });

  return (
    <div className="map-wrap">
      <svg width={L.width} height={L.height} className="map" role="group" aria-label={ui.map.label}>
        {out}
      </svg>
      {hover && <Tooltip hover={hover} width={L.width} stadiumOf={model.stadiumOf} />}
    </div>
  );
}

function Tooltip({ hover, width, stadiumOf }: { hover: Hover; width: number; stadiumOf: (t: string) => string }) {
  const left = Math.min(Math.max(hover.x - 20, 0), width - 360);
  let lines: string[];
  if (hover.kind === "game") {
    const c = hover.cell;
    lines = [
      `${ui.date.long(c.date)} · ${c.home} – ${c.away}` +
        (stadiumOf(c.home) ? ` · ${titleCaseTr(stadiumOf(c.home))}` : ""),
      `${hover.team} (${ui.venue[c.venue]}): ${
        c.points ? `${ui.explain.points(c.points)}, ${shortReason(c.items)}` : ui.explain.noPenaltyShort
      }`,
    ];
    if (hover.oldDay) lines.push(ui.map.movedFrom(ui.date.dayName(hover.oldDay)));
  } else {
    const e = hover.e;
    lines = [`${ui.date.long(e.date)} · ${e.competition}`, `${e.team} – ${e.opponent} (${ui.venue[e.venue]})`];
  }
  return (
    <div className="tooltip" style={{ left, top: hover.y - 50 }} role="tooltip">
      {lines.map((l) => (
        <div key={l}>{l}</div>
      ))}
    </div>
  );
}

/** Width and height of a game mark: penalised games fill their slot (at least 11 px, so
 * the digit fits), ordinary games are a thin bar. */
export function markSize(penalised: boolean, slotW: number, rowH: number): { mw: number; mh: number } {
  return penalised
    ? { mw: Math.max(11, Math.round(slotW) + 1), mh: rowH - 5 }
    : { mw: Math.max(3, Math.round(slotW * 0.4)), mh: rowH - 12 };
}
