// Under the map: why the selected game or team has its penalty points, in words.
import { ui } from "../strings";
import { explainItem } from "./explain";
import type { Cell, MapModel } from "./transform";
import { cellsOfGame } from "./transform";

interface Props {
  model: MapModel;
  game: Cell | undefined;
  team: string | undefined;
}

export function Explanation({ model, game, team }: Props) {
  if (team) {
    const row = model.rows.find((r) => r.team === team);
    if (!row) return null;
    const items = row.cells.flatMap((c) => c?.items ?? []).sort((a, b) => a.date.localeCompare(b.date));
    return (
      <section className="explain" aria-live="polite">
        <h2>{ui.explain.teamTitle}</h2>
        <p className="explain-head">{ui.explain.teamTotal(row.team, row.total, row.eu, row.league)}</p>
        {items.length === 0 ? (
          <p>{ui.explain.teamNone(row.team)}</p>
        ) : (
          <ol className="explain-list">
            {items.map((i) => (
              <li key={`${i.date}${i.kind}${i.other}`}>
                <span className="explain-when">
                  {ui.explain.gameLine(i.week, ui.date.long(i.date), i.home, i.away)}
                </span>
                <span>{explainItem(model, i)}</span>
              </li>
            ))}
          </ol>
        )}
        <p className="hint">{ui.explain.hint}</p>
      </section>
    );
  }
  if (!game) return null;
  const both = cellsOfGame(model, game.key);
  return (
    <section className="explain" aria-live="polite">
      <h2>{ui.explain.gameTitle}</h2>
      <p className="explain-head">{ui.explain.gameLine(game.week, ui.date.long(game.date), game.home, game.away)}</p>
      <ul className="explain-list">
        {both.map((c) =>
          c.items.length === 0 ? (
            <li key={c.venue}>{ui.explain.noPenalty(c.venue === "home" ? c.home : c.away)}</li>
          ) : (
            c.items.map((i) => <li key={`${c.venue}${i.kind}${i.other}`}>{explainItem(model, i)}</li>)
          ),
        )}
      </ul>
      <p className="hint">{ui.explain.hint}</p>
    </section>
  );
}
