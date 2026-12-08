// The outcome of a calendar change: published plan vs do nothing vs reschedule (a table,
// not tiles), the map of either schedule (the rescheduled one with its moved games
// travelling), the list of moved games and, for the reveal, the change-budget curve.
import * as ToggleGroup from "@radix-ui/react-toggle-group";
import { useMemo, useState } from "react";
import type { BudgetPoint, GameOut, ReportOut, RescheduleOut } from "../api/types";
import { MapPanel } from "../plan/MapPanel";
import { buildMap, movedFrom } from "../plan/transform";
import { normaliseSeason } from "../season/edit";
import { tr } from "../strings";
import { BudgetChart } from "./BudgetChart";

interface Props {
  result: RescheduleOut;
  planned: ReportOut;
  publishedGames: GameOut[];
  budget?: BudgetPoint[];
  europe?: { team: string; planned: string; real: string }[];
  mode: "reveal" | "move";
}

export function Outcome({ result, planned, publishedGames, budget, europe, mode }: Props) {
  const sub = mode === "reveal" ? tr.calendar.subReveal : tr.calendar.subMove;
  const [view, setView] = useState<"new" | "nothing">("new");
  const season = useMemo(() => normaliseSeason(result.season_new), [result.season_new]);
  const shownView = result.feasible ? view : "nothing";
  const model = useMemo(
    () =>
      shownView === "new"
        ? buildMap(season, result.games ?? [], result.report)
        : buildMap(season, publishedGames, result.nothing),
    [shownView, season, result, publishedGames],
  );
  const moved = useMemo(
    () => (shownView === "new" ? movedFrom(model, result.moves) : undefined),
    [shownView, model, result.moves],
  );

  const cols: { title: string; sub: string; r: ReportOut | null | undefined; changes: number | null }[] = [
    { title: tr.calendar.colPlanned, sub: sub.old, r: planned, changes: null },
    { title: tr.calendar.colNothing, sub: sub.new, r: result.nothing, changes: 0 },
    { title: tr.calendar.colNew, sub: sub.new, r: result.report, changes: result.changes ?? null },
  ];
  const rows: { label: string; value: (c: (typeof cols)[number]) => string }[] = [
    { label: tr.calendar.rowMax, value: (c) => (c.r ? String(c.r.max) : "–") },
    { label: tr.calendar.rowTotal, value: (c) => (c.r ? String(c.r.total) : "–") },
    { label: tr.calendar.rowTeams, value: (c) => (c.r ? String(c.r.teams_with_penalty) : "–") },
    { label: tr.calendar.rowChanges, value: (c) => (c.changes === null ? "–" : String(c.changes)) },
  ];

  return (
    <>
      <section className="outcome" aria-labelledby="compare-title">
        <h2 id="compare-title">{tr.calendar.compare}</h2>
        <div>
          <table className="compare">
            <thead>
              <tr>
                <td />
                {cols.map((c) => (
                  <th key={c.title} scope="col" className={c.title === tr.calendar.colNew ? "key-col" : undefined}>
                    {c.title}
                    <span className="sub">{c.sub}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.label}>
                  <th scope="row">{row.label}</th>
                  {cols.map((c) => (
                    <td key={c.title} className={c.title === tr.calendar.colNew ? "key-col" : undefined}>
                      {row.value(c)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {!result.feasible && (
            <p className="note error" role="alert">
              {tr.calendar.infeasible} {tr.common.reason(result.reason)}
            </p>
          )}
        </div>
      </section>

      {result.feasible && (
        <div className="view-switch">
          <span id="view-label">{tr.calendar.view}</span>
          <ToggleGroup.Root
            type="single"
            value={view}
            onValueChange={(v) => v && setView(v === "nothing" ? "nothing" : "new")}
            aria-labelledby="view-label"
            className="segmented"
          >
            <ToggleGroup.Item value="new">{tr.calendar.viewNew}</ToggleGroup.Item>
            <ToggleGroup.Item value="nothing">{tr.calendar.viewNothing}</ToggleGroup.Item>
          </ToggleGroup.Root>
        </div>
      )}
      <MapPanel model={model} moved={moved} />

      <section className="outcome" aria-labelledby="moves-title">
        <h2 id="moves-title">{tr.calendar.moves}</h2>
        <div>
          {result.moves.length === 0 ? (
            <p>{tr.calendar.noMoves}</p>
          ) : (
            <ul className="plain-list">
              {result.moves.map((m) => (
                <li key={`${m.week}${m.home}${m.away}`}>
                  {tr.calendar.moveLine(m.week, m.home, m.away, tr.date.long(m.old_date), tr.date.long(m.new_date))}
                </li>
              ))}
            </ul>
          )}
          {europe && europe.length > 0 && (
            <details className="europe-moved">
              <summary>
                {tr.calendar.europeMoved} ({europe.length})
              </summary>
              <ul className="plain-list">
                {europe.map((e) => (
                  <li key={`${e.team}${e.real}`}>
                    {tr.calendar.europeLine(e.team, tr.date.long(e.planned), tr.date.long(e.real))}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </section>

      {budget && budget.length > 0 && (
        <section className="outcome" aria-labelledby="curve-title">
          <h2 id="curve-title">{tr.calendar.curve}</h2>
          <div>
            <p className="hint">{tr.calendar.curveHint}</p>
            <BudgetChart points={withResult(budget, result)} nothing={result.nothing.max} />
          </div>
        </section>
      )}
    </>
  );
}

/** The budget curve (k = 0 … changes − 1) completed with the unlimited reschedule, which
 * needs `changes` changed games. */
export function withResult(budget: readonly BudgetPoint[], r: RescheduleOut): BudgetPoint[] {
  const out = [...budget];
  if (r.feasible && r.changes != null && r.report && !out.some((b) => b.k === r.changes))
    out.push({ k: r.changes, feasible: true, max: r.report.max, total: r.report.total });
  return out.sort((a, b) => a.k - b.k);
}
