// The season map (docs/DESIGN.md): rows = teams, columns = weeks; inside a week the
// game's match day (day letters under the week header); filled mark = home game,
// outlined = away; European games in the midweek gutters, earlier ones in a pre-season
// column; penalty points as digits on the fatigue scale; breaks (two home or two away
// games in a row) as a violet line between the two games; international breaks as
// hatched columns; the team table continues every row on the right. Clicking a team
// expands its row into a week-by-week strip (opponent, H/A, day, penalties, breaks).
// Hand-written SVG. After a reschedule the moved games travel from their old match day
// to the new one (the only motion of the interface, off under prefers-reduced-motion)
// and keep a dashed outline at the old day.
import { useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";
import { ui } from "../strings";
import { titleCaseTr, weekdayOf } from "../season/edit";
import { shortReason } from "./explain";
import { layoutMap, MAP } from "./layout";
import type { MapLayout } from "./layout";
import type { Cell, EuropeMark, MapModel, TeamRow } from "./transform";
import { fatigueStep, weekBefore } from "./transform";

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
  | { kind: "europe"; e: EuropeMark; x: number; y: number }
  | { kind: "text"; text: string; x: number; y: number };

export function SeasonMap({ model, width, rowH, selectedGame, selectedTeam, onGame, onTeam, moved }: Props) {
  const expanded = model.rows.findIndex((r) => r.team === selectedTeam);
  const L = useMemo(
    () => layoutMap(width, model.weeks, model.days.length, model.rows.length, rowH, model.preSeason, expanded),
    [width, model, rowH, expanded],
  );
  const hatch = `hatch${useId().replace(/:/g, "")}`;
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

  const tip = (text: string, x: number, y: number) => ({
    onMouseEnter: () => setHover({ kind: "text", text, x, y }),
    onMouseLeave: () => setHover(null),
  });

  // centre x of a game of row `row` in week w (off-week games: the gutter of their date)
  const markX = (c: Cell, w: number) =>
    c.dayIndex < 0 ? L.gutterX(weekBefore(model.weeks, c.date)) : L.slotX(w, c.dayIndex) + L.slotW / 2;

  const out: ReactNode[] = [];
  const bottom = L.height - 4;

  // pre-season column (European games before week 1)
  if (model.preSeason > 0) {
    const mid = L.preX + L.preW / 2;
    out.push(
      <g key="pre-head" className="pre-head" {...tip(ui.map.preSeasonTip, mid, L.headerH + 50)}>
        <rect x={L.preX} y={0} width={L.preW} height={L.headerH} className="hit" />
        <text x={mid} y={15} className="axis small" textAnchor="middle">
          {ui.map.preSeason[0]}
        </text>
        <text x={mid} y={30} className="axis small" textAnchor="middle">
          {ui.map.preSeason[1]}
        </text>
      </g>,
    );
  }

  // week header (number, first date, match-day letters), separators, international breaks
  model.weeks.forEach((w) => {
    const x = L.weekX(w.index);
    const mid = x + (L.weekW - L.gutter) / 2;
    out.push(
      <g key={`wk${w.index}`} className="week-head">
        <text x={mid} y={15} className="week-number" textAnchor="middle">
          {w.number}
        </text>
        <text x={mid} y={31} className="axis" textAnchor="middle">
          {ui.date.short(w.firstDay)}
        </text>
        {model.days.map((d, k) => (
          <text key={k} x={L.slotX(w.index, k) + L.slotW / 2} y={46} className="day-letter" textAnchor="middle">
            {ui.date.dayLetter(d)}
          </text>
        ))}
        <line x1={x - 0.5} x2={x - 0.5} y1={L.headerH} y2={bottom} className="week-rule" />
      </g>,
    );
    if (w.breakBefore) {
      const bx = x - L.breakGap + 3;
      const bw = L.breakGap - 6;
      const bmid = bx + bw / 2;
      out.push(
        <g key={`br${w.index}`} className="intl" role="img" aria-label={ui.map.intlBreakTip} {...tip(ui.map.intlBreakTip, bmid, L.headerH + 50)}>
          <rect x={bx} y={0} width={bw} height={L.headerH} className="hit" />
          <text x={bmid} y={15} className="axis small" textAnchor="middle">
            {ui.map.intlBreak[0]}
          </text>
          <text x={bmid} y={30} className="axis small" textAnchor="middle">
            {ui.map.intlBreak[1]}
          </text>
          <rect x={bx} y={L.headerH} width={bw} height={bottom - L.headerH} fill={`url(#${hatch})`} />
        </g>,
      );
    }
  });

  // table header
  const cols = [ui.map.columns.eu, ui.map.columns.league, ui.map.columns.total, ui.map.columns.breaks];
  cols.forEach((c, k) =>
    out.push(
      <text key={`col${k}`} x={L.colX(k) - 4} y={31} className="col-head" textAnchor="end">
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
          aria-expanded={selected}
          aria-label={ui.map.teamButton(row.team, row.total)}
          onClick={() => onTeam(row.team)}
          onKeyDown={(e) => activate(e, () => onTeam(row.team))}
        >
          <rect x={0} y={y + 1} width={L.labelW} height={rowH - 2} className="hit" />
          <text x={4} y={cy} dy="0.35em" className={selected ? "team-name selected" : "team-name"}>
            {row.team}
          </text>
          <text x={L.labelW - 4} y={cy} dy="0.35em" textAnchor="end" className="team-caret" aria-hidden="true">
            {selected ? "▾" : "▸"}
          </text>
        </g>
        {[row.eu, row.league, row.total, row.breaks].map((v, k) => (
          <text
            key={k}
            x={L.colX(k) - 4}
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

    // breaks: a line between the two games (under the marks, so it shows between them)
    row.breakWeeks.forEach((w) => {
      const a = row.cells[w];
      const b = row.cells[w + 1];
      if (!a || !b) return;
      out.push(
        <line key={`bk${r}:${w}`} x1={markX(a, w)} x2={markX(b, w + 1)} y1={cy} y2={cy} className="break-line" />,
      );
    });

    // European games: pre-season ones side by side in their column; later ones in the
    // gutter of their week (several in one gutter are stacked; an off-week league game
    // of the row takes the middle of its gutter first)
    const perGutter = new Map<number, number>();
    row.cells.forEach((c) => {
      if (c && c.dayIndex < 0) perGutter.set(weekBefore(model.weeks, c.date), 1);
    });
    row.europe.forEach((e) => {
      let x: number;
      let ey = cy;
      if (e.after < 0 && model.preSeason > 0) x = L.preMarkX(e.pre);
      else {
        const k = perGutter.get(e.after) ?? 0;
        perGutter.set(e.after, k + 1);
        x = L.gutterX(e.after);
        ey = cy + (k === 0 ? 0 : k % 2 ? -5 : 5);
      }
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
      // hierarchy (DESIGN §1): a penalised game is the strongest mark (full slot, colour,
      // digit ≥ 11 px), an ordinary game a thin bar; filled = home, outlined = away
      const { mw, mh } = markSize(step > 0, L.slotW, rowH);
      const sx = markX(c, w);
      const x = sx - mw / 2;
      const isSel = c.key === selectedGame;
      const focused = focus.r === r && focus.w === w;
      const old = moved?.get(c.key);
      const isMoved = old !== undefined;
      const centre = (d: number) => L.slotX(w, d) + L.slotW / 2;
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
              x: sx,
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
              className={`mark f${step} ${c.venue}${isMoved ? " moved" : ""}`}
            />
            {c.points > 0 && (
              <text x={sx} y={cy} dy="0.36em" textAnchor="middle" className={`digit f${step} ${c.venue}`}>
                {c.points}
              </text>
            )}
          </g>
        </g>,
      );
    });

    if (r === expanded) out.push(<TeamStrip key="strip" model={model} row={row} L={L} />);
  });

  return (
    <div className="map-wrap">
      <svg width={L.width} height={L.height} className="map" role="group" aria-label={ui.map.label}>
        <defs>
          <pattern id={hatch} width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1={0} x2={0} y1={0} y2={6} className="hatch" />
          </pattern>
        </defs>
        {out}
      </svg>
      {hover && <Tooltip hover={hover} width={L.width} stadiumOf={model.stadiumOf} />}
    </div>
  );
}

/** The expanded row of the selected team: per week the opponent's short name, H/A and
 * the day, the penalty points and the breaks (a violet line between the two weeks). */
function TeamStrip({ model, row, L }: { model: MapModel; row: TeamRow; L: MapLayout }) {
  const top = L.stripY;
  const cx = (w: number) => L.weekX(w) + (L.weekW - L.gutter) / 2;
  const breaks = new Set(row.breakWeeks.flatMap((w) => [w, w + 1]));
  const dayOf = (c: Cell) => (c.dayIndex >= 0 ? (model.days[c.dayIndex] ?? "") : weekdayOf(c.date));
  return (
    <g className="strip" aria-label={ui.map.focus.label(row.team)} role="group">
      <rect x={0} y={top} width={L.width} height={MAP.stripH} className="strip-band" />
      <text x={4} y={top + 15} className="strip-head">
        {ui.map.focus.total(row.total)}
      </text>
      <text x={4} y={top + 31} className="strip-head">
        {ui.map.focus.breaks(row.breaks)}
      </text>
      <text x={4} y={top + 46} className="axis small">
        {ui.map.focus.close}
      </text>
      {row.breakWeeks.map((w) => (
        <line key={`sb${w}`} x1={cx(w)} x2={cx(w + 1)} y1={top + 50} y2={top + 50} className="break-line" />
      ))}
      {row.cells.map((c, w) => {
        const x = cx(w);
        if (!c)
          return (
            <text key={w} x={x} y={top + 15} textAnchor="middle" className="axis">
              {ui.map.focus.bye}
            </text>
          );
        const step = fatigueStep(c.points);
        const venue = ui.map.focus.venue[c.venue];
        const day = dayOf(c);
        return (
          <g
            key={w}
            role="img"
            aria-label={ui.map.focus.cell(c.week, c.opponent, ui.venue[c.venue], day, c.points, breaks.has(w))}
          >
            <text x={x} y={top + 15} textAnchor="middle" className="strip-opp">
              {model.shortOf(c.opponent)}
            </text>
            <text x={x} y={top + 30} textAnchor="middle" className="strip-day">
              {`${venue} ${day}`}
            </text>
            {c.points > 0 && (
              <>
                <rect x={x - 7} y={top + 35} width={14} height={13} className={`mark f${step} home`} />
                <text x={x} y={top + 41.5} dy="0.36em" textAnchor="middle" className={`digit f${step} home`}>
                  {c.points}
                </text>
              </>
            )}
          </g>
        );
      })}
    </g>
  );
}

function Tooltip({ hover, width, stadiumOf }: { hover: Hover; width: number; stadiumOf: (t: string) => string }) {
  const left = Math.min(Math.max(hover.x - 20, 0), width - 360);
  let lines: string[];
  if (hover.kind === "game") {
    const c = hover.cell;
    const status = c.points ? `${ui.explain.points(c.points)}, ${shortReason(c.items)}` : ui.explain.noPenaltyShort;
    lines = [`${ui.map.gameTip(c.week, ui.date.long(c.date), ui.venue[c.venue], c.opponent)} · ${hover.team}: ${status}`];
    if (stadiumOf(c.home)) lines.push(ui.map.stadium(titleCaseTr(stadiumOf(c.home))));
    if (hover.oldDay) lines.push(ui.map.movedFrom(ui.date.dayName(hover.oldDay)));
  } else if (hover.kind === "europe") {
    const e = hover.e;
    lines = [ui.map.europeTip(e.competition, ui.venue[e.venue], ui.date.long(e.date))];
    if (e.opponent) lines.push(ui.map.europeOpponent(e.opponent));
  } else lines = [hover.text];
  return (
    <div className="tooltip" style={{ left, top: Math.max(hover.y - 50, 0) }} role="tooltip">
      {lines.map((l) => (
        <div key={l}>{l}</div>
      ))}
    </div>
  );
}

/** Width and height of a game mark: penalised games fill their slot (at least 11 px, so
 * the digit fits), ordinary games are a thin bar (at least 5 px, so an outlined away
 * bar still reads as hollow). */
export function markSize(penalised: boolean, slotW: number, rowH: number): { mw: number; mh: number } {
  return penalised
    ? { mw: Math.max(11, Math.round(slotW) + 1), mh: rowH - 5 }
    : { mw: Math.max(5, Math.round(slotW * 0.45)), mh: rowH - 12 };
}
