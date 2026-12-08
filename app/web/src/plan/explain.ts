// Penalty terms → sentences ("Başakşehir: 3 days of rest after …, 4 required: 1 point.").
import type { PenaltyItem } from "../api/types";
import { ui } from "../strings";
import type { MapModel } from "./transform";

export function explainItem(model: MapModel, i: PenaltyItem): string {
  const other = ui.date.dayMonth(i.other);
  let cause: string;
  if (i.kind === "league") {
    cause = ui.explain.item.league(other);
  } else {
    const e = model.europeOf(i.team, i.other);
    const opp = e?.opponent || e?.competition || "";
    const venue = e ? ui.venue[e.venue] : "";
    cause = ui.explain.item[i.kind](other, opp, venue);
  }
  return ui.explain.sentence(i.team, i.rest, cause, i.required, i.points);
}

/** Short reason for a tooltip: "3 days of rest, 4 required". */
export function shortReason(items: PenaltyItem[]): string {
  return items.map((i) => ui.explain.rest(i.rest, i.required)).join("; ");
}
