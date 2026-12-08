// Real-season screen (EXPERIMENTS E7): the real fixture scored with the same penalty
// function, the same pairings with new match days, and D2/C1 draws (POST /api/real).
import * as ToggleGroup from "@radix-ui/react-toggle-group";
import { useState } from "react";
import { useExamples, useReal } from "../api/hooks";
import type { DrawSummary, RealScheduleOut } from "../api/types";
import { MapPanel } from "../plan/MapPanel";
import { buildMap } from "../plan/transform";
import { useStore } from "../state/store";
import { ui } from "../strings";
import { Busy, ErrorNote } from "../ui/Feedback";
import { DrawStrip } from "./DrawStrip";
import { drawValues } from "./stats";

export const REAL_TIME_LIMIT = 60;

export function RealScreen() {
  const { loaded, real, setReal, loadExample } = useStore();
  const examples = useExamples();
  const [draws, setDraws] = useState(String(real?.draws ?? 10));
  const q = useReal(real);

  if (!loaded) return null;
  const fixture = loaded.realFixture;

  return (
    <main className="screen">
      <div className="screen-head">
        <h1>{ui.real.title}</h1>
        {fixture && (
          <form
            className="controls"
            onSubmit={(e) => {
              e.preventDefault();
              const k = Math.min(200, Math.max(0, Math.floor(Number(draws) || 0)));
              setDraws(String(k));
              setReal({ season: loaded.season, real_fixture: fixture, draws: k, time_limit: REAL_TIME_LIMIT });
            }}
          >
            <label>
              <span>{ui.real.draws}</span>
              <input
                type="number"
                min={0}
                max={200}
                className="seed"
                value={draws}
                onChange={(e) => setDraws(e.target.value)}
              />
            </label>
            <button type="submit">{ui.real.run}</button>
          </form>
        )}
      </div>
      <p className="intro">{ui.real.intro}</p>
      {!fixture ? (
        <div className="note">
          <p>{ui.real.noReal}</p>
          <ul className="plain-list">
            {examples.data
              ?.filter((x) => x.has_real_fixture)
              .map((x) => (
                <li key={x.name}>
                  <button type="button" className="plain" onClick={() => void loadExample(x.name)}>
                    {ui.real.loadExample(x.name)}
                  </button>
                </li>
              ))}
          </ul>
        </div>
      ) : q.isFetching ? (
        <>
          <Busy text={ui.real.working} />
          <p className="hint">{ui.real.slow}</p>
        </>
      ) : q.isError ? (
        <ErrorNote error={q.error} />
      ) : q.data ? (
        <RealResult schedules={q.data.schedules} draws={q.data.draws} />
      ) : (
        <p className="hint">{ui.real.slow}</p>
      )}
    </main>
  );
}

function RealResult({ schedules, draws }: { schedules: RealScheduleOut[]; draws: DrawSummary[] }) {
  const { loaded } = useStore();
  const usable = schedules.filter((s) => s.ok && s.games && s.report);
  const [pick, setPick] = useState(usable[0]?.method ?? "real");
  const shown = usable.find((s) => s.method === pick) ?? usable[0];
  const season = loaded?.season;
  // cheap (one pass over the games); recomputed only when this component renders
  const model = shown && season ? buildMap(season, shown.games ?? [], shown.report) : undefined;
  const realReport = schedules.find((s) => s.method === "real")?.report ?? undefined;
  const failed = draws.filter((d) => !d.ok).length;

  return (
    <>
      <section className="outcome" aria-labelledby="real-table">
        <h2 id="real-table">{ui.real.table}</h2>
        <div>
          <table className="compare wide">
            <thead>
              <tr>
                <th scope="col">{ui.real.colSchedule}</th>
                <th scope="col">{ui.real.colMax}</th>
                <th scope="col">{ui.real.colTotal}</th>
                <th scope="col">{ui.real.colTeams}</th>
                <th scope="col">{ui.real.colBreaks}</th>
              </tr>
            </thead>
            <tbody>
              {schedules.map((s) => (
                <tr key={s.method}>
                  <th scope="row">{ui.real.methods[s.method] ?? s.method}</th>
                  {s.ok && s.report ? (
                    <>
                      <td>{s.report.max}</td>
                      <td>{s.report.total}</td>
                      <td>{s.report.teams_with_penalty}</td>
                      <td>{s.report.total_breaks}</td>
                    </>
                  ) : (
                    <td colSpan={4} className="hint">
                      {ui.common.reason(s.message)}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {draws.length > 0 && (
        <section className="outcome" aria-labelledby="draws-title">
          <h2 id="draws-title">{ui.real.drawsTitle(draws.length)}</h2>
          <div>
            <p className="hint">{ui.real.stripHint}</p>
            <DrawStrip label={ui.real.stripMax} values={drawValues(draws, "max")} real={realReport?.max} />
            <DrawStrip label={ui.real.stripTotal} values={drawValues(draws, "total")} real={realReport?.total} />
            {failed > 0 && <p className="hint">{ui.real.drawsFailed(failed)}</p>}
          </div>
        </section>
      )}

      {model && (
        <>
          <div className="view-switch">
            <span id="real-view">{ui.real.view}</span>
            <ToggleGroup.Root
              type="single"
              value={shown?.method ?? ""}
              onValueChange={(v) => v && setPick(v as RealScheduleOut["method"])}
              aria-labelledby="real-view"
              className="segmented"
            >
              {usable.map((s) => (
                <ToggleGroup.Item key={s.method} value={s.method}>
                  {ui.real.short[s.method] ?? s.method}
                </ToggleGroup.Item>
              ))}
            </ToggleGroup.Root>
          </div>
          <MapPanel model={model} title={ui.real.methods[shown?.method ?? ""] ?? ui.map.title} />
        </>
      )}
    </>
  );
}
