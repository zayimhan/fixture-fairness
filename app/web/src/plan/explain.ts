// Penalty terms → Turkish sentences ("… sonra 3 gün dinlenme, 4 gerekli: 1 puan").
import type { PenaltyItem } from "../api/types";
import { tr } from "../strings";
import type { MapModel } from "./transform";

export function explainItem(model: MapModel, i: PenaltyItem): string {
  const other = tr.date.dayMonth(i.other);
  let cause: string;
  if (i.kind === "league") {
    cause = tr.explain.item.league(i.team, other);
  } else {
    const e = model.europeOf(i.team, i.other);
    const opp = e?.opponent || e?.competition || "";
    const venue = e ? tr.venue[e.venue] : "";
    cause = tr.explain.item[i.kind](i.team, other, opp, venue);
  }
  return `${cause} ${tr.explain.rest(i.rest, i.required)}: ${tr.explain.points(i.points)}.`;
}

/** Short reason for a tooltip: "3 gün dinlenme, 4 gerekli". */
export function shortReason(items: PenaltyItem[]): string {
  return items.map((i) => tr.explain.rest(i.rest, i.required)).join("; ");
}
