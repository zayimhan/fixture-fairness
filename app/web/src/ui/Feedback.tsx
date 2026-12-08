// Status lines, error notes and issue lists shared by the screens. Severity is written
// out ("Hata", "Uyarı"), never shown by colour alone. No spinners: the only motion of
// the interface is the moved games in the map (DECISIONS #37).
import { Link } from "react-router";
import { ApiError } from "../api/client";
import type { Issue } from "../api/types";
import { tr } from "../strings";

export function Busy({ text }: { text: string }) {
  return (
    <p className="status" role="status">
      {text}
    </p>
  );
}

export function IssueList({ issues, id }: { issues: readonly Issue[]; id?: string }) {
  if (issues.length === 0) return null;
  return (
    <ul className="issues" id={id}>
      {issues.map((i, k) => (
        <li key={k} className={i.severity}>
          <strong>{i.severity === "error" ? tr.common.errorLead : tr.common.warningLead}:</strong> {i.message}
          {i.path && <span className="issue-path"> ({i.path})</span>}
          {i.hint && <span className="issue-hint"> {i.hint}</span>}
        </li>
      ))}
    </ul>
  );
}

/** A failed request: the season's issues (422) with a link to the editor, or the status. */
export function ErrorNote({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.status === 422) {
    return (
      <div className="note error" role="alert">
        <p>
          {tr.common.seasonInvalid} <Link to="/sezon">{tr.common.toSeason}</Link>
        </p>
        <IssueList issues={error.issues.filter((i) => i.severity === "error")} />
      </div>
    );
  }
  const status = error instanceof ApiError ? error.status : 0;
  return (
    <p className="note error" role="alert">
      {status === 0 ? tr.common.network : tr.common.serverError(status)}
    </p>
  );
}
