// Calendar change screen: (1) the UEFA reveal — plan on assumed Thursday dates, reveal the
// real ones after w₀ weeks, reschedule (POST /api/reveal); (2) move one European game of
// the published plan (the Plan screen's draw) to a new date (POST /api/reschedule).
// Both end in the same outcome view: do nothing vs reschedule, the moved games travelling
// in the map, and (for the reveal) the change-budget curve.
import * as Tabs from "@radix-ui/react-tabs";
import { useMemo, useState } from "react";
import { usePlan, useReschedule, useReveal } from "../api/hooks";
import type { GameOut, GameRow, RescheduleIn, RevealIn, SeasonDict } from "../api/types";
import { planRequest } from "../plan/PlanScreen";
import { buildWeeks, weekBefore } from "../plan/transform";
import { defaultRevealDate, europeDates, shiftedEuropeDate, weekdayOf } from "../season/edit";
import { useStore } from "../state/store";
import { ui } from "../strings";
import { Busy, ErrorNote } from "../ui/Feedback";
import { Outcome } from "./Outcome";

export const CALENDAR_TIME_LIMIT = 60;

/** Published games as sent to the server, with their match day (for the map). */
export function gamesOfRows(rows: readonly GameRow[]): GameOut[] {
  return rows.map((g) => ({ ...g, day: weekdayOf(g.date), postponed: false }));
}

const parseBudget = (v: string): number | null => (v.trim() === "" ? null : Math.max(0, Math.floor(Number(v) || 0)));

export function CalendarScreen() {
  const { calendar, setCalendar } = useStore();
  return (
    <main className="screen">
      <div className="screen-head">
        <h1>{ui.calendar.title}</h1>
      </div>
      <Tabs.Root
        value={calendar.mode}
        onValueChange={(v) => setCalendar({ ...calendar, mode: v === "move" ? "move" : "reveal" })}
        activationMode="manual"
      >
        <Tabs.List className="tabs" aria-label={ui.calendar.tabsLabel}>
          <Tabs.Trigger value="reveal" className="tab">
            {ui.calendar.revealTab}
          </Tabs.Trigger>
          <Tabs.Trigger value="move" className="tab">
            {ui.calendar.moveTab}
          </Tabs.Trigger>
        </Tabs.List>
        <Tabs.Content value="reveal" className="tab-panel">
          <Reveal />
        </Tabs.Content>
        <Tabs.Content value="move" className="tab-panel">
          <Move />
        </Tabs.Content>
      </Tabs.Root>
    </main>
  );
}

// ---- the UEFA reveal ----------------------------------------------------------------------

function Reveal() {
  const { loaded, plan, calendar, setCalendar } = useStore();
  const season = loaded?.season as SeasonDict;
  const dates = europeDates(season);
  const [from, setFrom] = useState(calendar.reveal?.from_date ?? defaultRevealDate(season) ?? "");
  const [seed, setSeed] = useState(String(calendar.reveal?.seed ?? plan.seed));
  const [budget, setBudget] = useState(calendar.reveal?.max_changes?.toString() ?? "");
  const [useReal, setUseReal] = useState(Boolean(calendar.reveal?.real_fixture));
  const q = useReveal(calendar.reveal);

  return (
    <>
      <p className="intro">{ui.calendar.revealIntro}</p>
      <form
        className="controls"
        onSubmit={(e) => {
          e.preventDefault();
          const body: RevealIn = {
            season,
            from_date: from,
            day: "Thu",
            seed: Math.max(0, Math.floor(Number(seed) || 0)),
            real_fixture: useReal && loaded?.realFixture ? loaded.realFixture : null,
            max_changes: parseBudget(budget),
            budget_curve: true,
            time_limit: CALENDAR_TIME_LIMIT,
          };
          setCalendar({ ...calendar, reveal: body });
        }}
      >
        <label>
          <span>{ui.calendar.fromDate}</span>
          <select value={from} onChange={(e) => setFrom(e.target.value)}>
            {dates.map((d) => (
              <option key={d} value={d}>
                {ui.date.long(d)}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>{ui.calendar.seed}</span>
          <input
            type="number"
            min={0}
            className="seed"
            value={seed}
            disabled={useReal}
            onChange={(e) => setSeed(e.target.value)}
          />
        </label>
        <label>
          <span>{ui.calendar.budget}</span>
          <input
            type="number"
            min={0}
            className="budget-input"
            placeholder={ui.common.unlimited}
            value={budget}
            aria-describedby="budget-hint"
            onChange={(e) => setBudget(e.target.value)}
          />
        </label>
        {loaded?.realFixture && (
          <label className="check">
            <input type="checkbox" checked={useReal} onChange={(e) => setUseReal(e.target.checked)} />
            <span>{ui.calendar.useReal}</span>
          </label>
        )}
        <button type="submit" disabled={!from}>
          {ui.calendar.reveal}
        </button>
        <span id="budget-hint" className="visually-hidden">
          {ui.calendar.budgetHint}
        </span>
      </form>
      {q.isFetching ? (
        <Busy text={ui.calendar.working} />
      ) : q.isError ? (
        <ErrorNote error={q.error} />
      ) : (
        q.data &&
        (!q.data.ok || !q.data.result || !q.data.published_games || !q.data.planned ? (
          <div className="note error" role="alert">
            <p>{ui.common.reason(q.data.message)}</p>
          </div>
        ) : (
          <>
            <p className="summary">{ui.calendar.revealed(q.data.played_weeks, q.data.moved_europe.length)}</p>
            <Outcome
              result={q.data.result}
              planned={q.data.planned}
              publishedGames={q.data.published_games}
              budget={q.data.budget}
              europe={q.data.moved_europe}
              mode="reveal"
            />
          </>
        ))
      )}
    </>
  );
}

// ---- move one European game -----------------------------------------------------------------

function Move() {
  const { loaded, plan, calendar, setCalendar } = useStore();
  const season = loaded?.season as SeasonDict;
  const planBody = useMemo(() => planRequest(season, plan.design, plan.seed), [season, plan.design, plan.seed]);
  const published = usePlan(planBody);
  const weeks = useMemo(() => buildWeeks(season), [season]);
  const games = season.europe;
  const first = calendar.reschedule?.move_europe;
  const [pick, setPick] = useState(() => {
    const k = first ? games.findIndex((e) => e.team === first.team && e.date === first.old_date) : -1;
    return k >= 0 ? k : Math.floor(games.length / 2);
  });
  const chosen = games[pick];
  const [newDate, setNewDate] = useState(first?.new_date ?? (chosen ? shiftedEuropeDate(chosen.date) : ""));
  const [played, setPlayed] = useState(
    calendar.reschedule?.played_weeks?.toString() ?? String(chosen ? weekBefore(weeks, chosen.date) + 1 : 0),
  );
  const [budget, setBudget] = useState(calendar.reschedule?.max_changes?.toString() ?? "");
  const q = useReschedule(calendar.reschedule);

  const choose = (k: number) => {
    setPick(k);
    const e = games[k];
    if (e) {
      setNewDate(shiftedEuropeDate(e.date));
      setPlayed(String(Math.max(0, weekBefore(weeks, e.date) + 1)));
    }
  };

  const ready = published.data?.ok && published.data.games && !published.isPlaceholderData;

  return (
    <>
      <p className="intro">
        {ui.calendar.moveIntro} ({ui.plan.designs[plan.design]}, {ui.plan.seed.toLowerCase()} {plan.seed})
      </p>
      {published.isFetching && <Busy text={ui.plan.working} />}
      {published.isError && <ErrorNote error={published.error} />}
      {published.data && !published.data.ok && !published.isFetching && (
        <p className="note error">{ui.calendar.needPlan}</p>
      )}
      <form
        className="controls"
        onSubmit={(e) => {
          e.preventDefault();
          if (!ready || !chosen || !published.data?.games) return;
          const body: RescheduleIn = {
            season: published.data.season,
            games: published.data.games.map((g) => ({ week: g.week, date: g.date, home: g.home, away: g.away })),
            played_weeks: Math.max(0, Math.floor(Number(played) || 0)),
            max_changes: parseBudget(budget),
            move_europe: { team: chosen.team, old_date: chosen.date, new_date: newDate },
            season_new: null,
            time_limit: CALENDAR_TIME_LIMIT,
          };
          setCalendar({ ...calendar, reschedule: body });
        }}
      >
        <label>
          <span>{ui.calendar.game}</span>
          <select value={pick} onChange={(e) => choose(Number(e.target.value))} className="wide-select">
            {games.map((g, k) => (
              <option key={k} value={k}>
                {ui.calendar.europeOption(
                  g.team,
                  ui.date.short(g.date),
                  g.opponent || g.competition,
                  ui.venue[g.venue],
                )}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>{ui.calendar.newDate}</span>
          <input type="date" value={newDate} onChange={(e) => setNewDate(e.target.value)} />
        </label>
        <label>
          <span>{ui.calendar.played}</span>
          <input
            type="number"
            min={0}
            max={weeks.length}
            className="seed"
            value={played}
            onChange={(e) => setPlayed(e.target.value)}
          />
        </label>
        <label>
          <span>{ui.calendar.budget}</span>
          <input
            type="number"
            min={0}
            className="budget-input"
            placeholder={ui.common.unlimited}
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
          />
        </label>
        <button type="submit" disabled={!ready || !newDate}>
          {ui.calendar.reschedule}
        </button>
      </form>
      {q.isFetching ? (
        <Busy text={ui.calendar.workingMove} />
      ) : q.isError ? (
        <ErrorNote error={q.error} />
      ) : (
        q.data &&
        calendar.reschedule && (
          <Outcome
            result={q.data}
            planned={q.data.published}
            publishedGames={gamesOfRows(calendar.reschedule.games)}
            mode="move"
          />
        )
      )}
    </>
  );
}
