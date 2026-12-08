// The games of one week, one column per match day; follows the selected game's week and
// can be stepped with the previous / next buttons.
import { useState } from "react";
import { ui } from "../strings";
import type { MapModel, WeekGame } from "./transform";
import { gamesOfWeek } from "./transform";

export function WeekGames({ model, week }: { model: MapModel; week: number }) {
  // the shown week follows `week` until the user steps away from it
  const [state, setState] = useState({ follow: week, shown: week });
  const shown = state.follow === week ? state.shown : week;
  if (state.follow !== week) setState({ follow: week, shown: week });

  const info = model.weeks[shown - 1];
  if (!info) return null;
  const games = gamesOfWeek(model, shown);
  const byDay = new Map<string, WeekGame[]>();
  for (const g of games) {
    const k = g.dayIndex < 0 ? "" : g.date;
    byDay.set(k, [...(byDay.get(k) ?? []), g]);
  }
  const step = (d: number) => setState({ follow: week, shown: shown + d });

  return (
    <section className="week-games" aria-labelledby="week-title">
      <h2 id="week-title">{ui.week.title}</h2>
      <div>
        <div className="week-nav">
          <button type="button" className="plain" onClick={() => step(-1)} disabled={shown <= 1}>
            {ui.week.prev}
          </button>
          <span className="week-label" aria-live="polite">
            {ui.week.label(shown, ui.date.dayMonth(info.firstDay))}
          </span>
          <button type="button" className="plain" onClick={() => step(1)} disabled={shown >= model.weeks.length}>
            {ui.week.next}
          </button>
        </div>
        <div className="week-days">
          {[...byDay.entries()].map(([date, list]) => (
            <div key={date || "off"} className="week-day">
              <h3>{date ? ui.date.long(date) : ui.week.offWeek}</h3>
              <ul>
                {list.map((g) => (
                  <li key={g.key}>
                    <span>
                      {g.home} – {g.away}
                    </span>
                    {(g.homePoints > 0 || g.awayPoints > 0) && (
                      <span className="week-pen">
                        {[
                          g.homePoints > 0 ? ui.week.penalty(g.home, g.homePoints) : "",
                          g.awayPoints > 0 ? ui.week.penalty(g.away, g.awayPoints) : "",
                        ]
                          .filter(Boolean)
                          .join(", ")}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
