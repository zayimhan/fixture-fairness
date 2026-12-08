// Plan screen: draw design + draw seed → POST /api/plan → summary, season map with the
// team table, explanation of the selected game or team, the games of its week.
import { useMemo, useState } from "react";
import { usePlan } from "../api/hooks";
import type { Design, PlanIn, PlanOut, SeasonDict } from "../api/types";
import { normaliseSeason } from "../season/edit";
import { useStore } from "../state/store";
import { ui } from "../strings";
import { Busy, ErrorNote } from "../ui/Feedback";
import { MapPanel } from "./MapPanel";
import { buildMap } from "./transform";

export const PLAN_TIME_LIMIT = 60;

/** The plan request of the current season and controls (shared with the calendar screen,
 * so both hit the same cache entry). */
export function planRequest(season: SeasonDict, design: Design, seed: number): PlanIn {
  return { season, design, seed, method: "C1", time_limit: PLAN_TIME_LIMIT };
}

export function PlanScreen() {
  const { loaded, plan: choice, setPlan } = useStore();
  const season = loaded?.season;
  const body = useMemo(
    () => (season ? planRequest(season, choice.design, choice.seed) : undefined),
    [season, choice.design, choice.seed],
  );
  const q = usePlan(body);
  const [design, setDesign] = useState<Design>(choice.design);
  const [seed, setSeed] = useState(String(choice.seed));

  return (
    <main className="screen">
      <div className="screen-head">
        <h1>{ui.plan.title}</h1>
        <form
          className="controls"
          onSubmit={(e) => {
            e.preventDefault();
            const k = Math.max(0, Math.floor(Number(seed) || 0));
            setSeed(String(k));
            setPlan({ design, seed: k });
          }}
        >
          <label>
            <span>{ui.plan.design}</span>
            <select value={design} onChange={(e) => setDesign(e.target.value as Design)}>
              {(["D0", "D1", "D2"] as const).map((d) => (
                <option key={d} value={d}>
                  {ui.plan.designs[d]}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{ui.plan.seed}</span>
            <input
              type="number"
              min={0}
              step={1}
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
              className="seed"
            />
          </label>
          <button type="submit">{ui.plan.run}</button>
        </form>
      </div>
      {q.isError ? (
        <ErrorNote error={q.error} />
      ) : q.data === undefined ? (
        q.isFetching && <Busy text={ui.plan.working} />
      ) : (
        <PlanResult plan={q.data} stale={q.isPlaceholderData && q.isFetching} />
      )}
    </main>
  );
}

function PlanResult({ plan, stale }: { plan: PlanOut; stale: boolean }) {
  const model = useMemo(
    () => buildMap(normaliseSeason(plan.season), plan.games ?? [], plan.report),
    [plan],
  );
  const report = plan.report;
  return (
    <>
      {stale && <Busy text={ui.plan.stale} />}
      {!plan.ok ? (
        <div className="note error" role="alert">
          <p>{ui.plan.failed}</p>
          <p className="hint">{ui.common.reason(plan.message)}</p>
        </div>
      ) : (
        <>
          {report && (
            <p className={stale ? "summary stale" : "summary"}>
              {ui.plan
                .summary(report.max, report.total, report.teams_with_penalty, report.total_breaks)
                .map((p, k) => ("strong" in p ? <strong key={k}>{p.strong}</strong> : <span key={k}>{p.text}</span>))}
            </p>
          )}
          <MapPanel model={model} showWeek stale={stale} />
        </>
      )}
    </>
  );
}
