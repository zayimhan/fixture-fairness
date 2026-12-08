// Season screen: every field of the season file (docs/INPUT_SCHEMA.md), the server's
// issues next to the field they belong to, example seasons, YAML upload and download.
// Edits go straight into the shared season; validation follows 300 ms after typing stops.
import { useEffect, useId, useState } from "react";
import type { ReactNode } from "react";
import { ApiError } from "../api/client";
import { fromYaml, toYaml, useExamples, useValidate } from "../api/hooks";
import type { Issue, SeasonDict } from "../api/types";
import { useStore } from "../state/store";
import { ui } from "../strings";
import { IssueList } from "../ui/Feedback";
import {
  addDays,
  dropAt,
  issuesAt,
  issuesOfItem,
  normaliseSeason,
  removeTeam,
  renameTeam,
  setAt,
  titleCaseTr,
  WEEKDAYS,
  weekdayOf,
} from "./edit";

type Edit = (f: (s: SeasonDict) => SeasonDict) => void;

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function SeasonScreen() {
  const { loaded, editSeason } = useStore();
  const season = loaded?.season;
  const checked = useDebounced(season, 300);
  const v = useValidate(checked ?? (season as SeasonDict));
  if (!loaded || !season) return null;
  const issues = v.data?.issues ?? [];
  const pending = v.isFetching || checked !== season;

  return (
    <main className="screen season-screen">
      <div className="screen-head">
        <h1>{ui.season.title}</h1>
        <SeasonTools season={season} hasErrors={v.data ? !v.data.ok : false} />
      </div>
      <p className="summary" role="status">
        {pending ? ui.season.checking : v.data?.ok && issues.length === 0 ? ui.season.valid : statusText(issues)}
        <span className="source"> · {ui.season.source(loaded.source)}</span>
      </p>
      <IssueList issues={issuesAt(issues, "")} />
      <General season={season} edit={editSeason} issues={issues} />
      <Teams season={season} edit={editSeason} issues={issues} />
      <Groups season={season} edit={editSeason} issues={issues} />
      <MatchDays season={season} edit={editSeason} issues={issues} />
      <Weeks season={season} edit={editSeason} issues={issues} />
      <Europe season={season} edit={editSeason} issues={issues} />
      <Closed season={season} edit={editSeason} issues={issues} />
      <Capacities season={season} edit={editSeason} issues={issues} />
      <Postponed season={season} edit={editSeason} issues={issues} />
    </main>
  );
}

function statusText(issues: readonly Issue[]): string {
  const errors = issues.filter((i) => i.severity === "error").length;
  return ui.season.status(errors, issues.length - errors);
}

// ---- toolbar: examples, YAML upload / download ---------------------------------------------

function SeasonTools({ season, hasErrors }: { season: SeasonDict; hasErrors: boolean }) {
  const { loaded, loadExample, setLoaded } = useStore();
  const examples = useExamples();
  const [example, setExample] = useState(loaded?.source ?? "");
  const [note, setNote] = useState<string>("");
  const fileId = useId();

  const download = async () => {
    setNote("");
    try {
      const { text } = await toYaml(season);
      const url = URL.createObjectURL(new Blob([text], { type: "application/yaml" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${season.name || "season"}.yaml`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setNote(e instanceof ApiError && e.status === 422 ? ui.season.downloadBlocked : ui.common.network);
    }
  };

  const upload = async (file: File) => {
    setNote("");
    try {
      const { season: raw } = await fromYaml(await file.text());
      setLoaded({ source: file.name, season: normaliseSeason(raw), realFixture: null });
    } catch (e) {
      const msg = e instanceof ApiError ? (e.issues[0]?.message ?? "") : "";
      setNote(`${ui.season.uploadFailed}${msg ? `: ${msg}` : "."}`);
    }
  };

  return (
    <div className="tools">
      <form
        className="controls"
        onSubmit={(e) => {
          e.preventDefault();
          if (example) void loadExample(example);
        }}
      >
        <label>
          <span>{ui.season.example}</span>
          <select value={example} onChange={(e) => setExample(e.target.value)}>
            {!examples.data?.some((x) => x.name === example) && <option value="">—</option>}
            {examples.data?.map((x) => (
              <option key={x.name} value={x.name}>
                {x.name} ({ui.season.teamCount(x.teams)})
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="secondary">
          {ui.season.load}
        </button>
      </form>
      <div className="controls">
        <label htmlFor={fileId} className="file-button">
          {ui.season.upload}
        </label>
        <input
          id={fileId}
          type="file"
          accept=".yaml,.yml,.json"
          className="visually-hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void upload(f);
          }}
        />
        <button type="button" className="secondary" onClick={() => void download()} aria-disabled={hasErrors}>
          {ui.season.download}
        </button>
      </div>
      {note && (
        <p className="tools-note" role="alert">
          {note}
        </p>
      )}
    </div>
  );
}

// ---- building blocks ---------------------------------------------------------------------

interface Part {
  season: SeasonDict;
  edit: Edit;
  issues: readonly Issue[];
}

function Section(props: {
  title: string;
  hint?: string;
  issues: readonly Issue[];
  paths: readonly string[]; // issues of these paths themselves (not of their items)
  children: ReactNode;
  add?: { label: string; onAdd: () => void };
}) {
  const id = useId();
  return (
    <section className="season-part" aria-labelledby={id}>
      <div className="part-head">
        <h2 id={id}>{props.title}</h2>
        {props.hint && <p className="hint">{props.hint}</p>}
      </div>
      <div className="part-body">
        <IssueList issues={props.paths.flatMap((p) => issuesAt(props.issues, p))} />
        {props.children}
        {props.add && (
          <button type="button" className="plain add" onClick={props.add.onAdd}>
            {props.add.label}
          </button>
        )}
      </div>
    </section>
  );
}

/** A table row of inputs plus, when the item has issues, a row with them below it. */
function ItemRows({ issues, cols, children }: { issues: readonly Issue[]; cols: number; children: ReactNode }) {
  const id = useId();
  return (
    <>
      <tr className={issues.length ? "has-issues" : undefined} aria-describedby={issues.length ? id : undefined}>
        {children}
      </tr>
      {issues.length > 0 && (
        <tr className="issue-row">
          <td colSpan={cols}>
            <IssueList issues={issues} id={id} />
          </td>
        </tr>
      )}
    </>
  );
}

function Text(p: { label: string; value: string; onChange: (v: string) => void; invalid?: boolean; wide?: boolean }) {
  return (
    <input
      type="text"
      aria-label={p.label}
      aria-invalid={p.invalid || undefined}
      className={p.wide ? "wide" : undefined}
      value={p.value}
      onChange={(e) => p.onChange(e.target.value)}
    />
  );
}

/** A stadium name: shown in title case (Turkish casing), edited as stored. */
function StadiumInput(p: { label: string; value: string; onChange: (v: string) => void; invalid: boolean }) {
  const [editing, setEditing] = useState(false);
  return (
    <input
      type="text"
      aria-label={p.label}
      aria-invalid={p.invalid || undefined}
      className="wide"
      value={editing ? p.value : titleCaseTr(p.value)}
      onFocus={() => setEditing(true)}
      onBlur={() => setEditing(false)}
      onChange={(e) => p.onChange(e.target.value)}
    />
  );
}

function Num(p: { label: string; value: number; onChange: (v: number) => void; min?: number; invalid?: boolean }) {
  return (
    <input
      type="number"
      className="num-input"
      aria-label={p.label}
      aria-invalid={p.invalid || undefined}
      min={p.min ?? 0}
      step={1}
      value={Number.isFinite(p.value) ? p.value : ""}
      onChange={(e) => p.onChange(e.target.value === "" ? 0 : Math.floor(Number(e.target.value)))}
    />
  );
}

function DateIn(p: { label: string; value: string; onChange: (v: string) => void; invalid?: boolean }) {
  return (
    <input
      type="date"
      aria-label={p.label}
      aria-invalid={p.invalid || undefined}
      value={p.value}
      onChange={(e) => p.onChange(e.target.value)}
    />
  );
}

function Pick(p: {
  label: string;
  value: string;
  options: readonly { value: string; label: string }[];
  onChange: (v: string) => void;
  invalid?: boolean;
}) {
  const known = p.options.some((o) => o.value === p.value);
  return (
    <select
      aria-label={p.label}
      aria-invalid={p.invalid || undefined}
      value={p.value}
      onChange={(e) => p.onChange(e.target.value)}
    >
      {!known && <option value={p.value}>{p.value || "—"}</option>}
      {p.options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" className="plain remove" aria-label={`${ui.common.remove}: ${label}`} onClick={onClick}>
      {ui.common.remove}
    </button>
  );
}

const teamOptions = (s: SeasonDict) => s.teams.map((t) => ({ value: t.name, label: t.name }));
const dayOptions = (codes: readonly string[]) => codes.map((d) => ({ value: d, label: ui.date.dayName(d) }));
const fieldBad = (issues: readonly Issue[], path: string) => issues.some((i) => i.path === path);

// ---- sections ---------------------------------------------------------------------------------

function General({ season, edit, issues }: Part) {
  return (
    <Section title={ui.season.general} issues={issues} paths={["name", "league"]}>
      <div className="fields">
        <label>
          <span>{ui.season.name}</span>
          <Text
            label={ui.season.name}
            value={season.name}
            invalid={fieldBad(issues, "name")}
            onChange={(v) => edit((s) => ({ ...s, name: v }))}
          />
        </label>
        <label>
          <span>{ui.season.league}</span>
          <Text
            label={ui.season.league}
            value={season.league}
            wide
            onChange={(v) => edit((s) => ({ ...s, league: v }))}
          />
        </label>
      </div>
    </Section>
  );
}

function Teams({ season, edit, issues }: Part) {
  return (
    <Section
      title={ui.season.teams}
      hint={ui.season.teamCount(season.teams.length)}
      issues={issues}
      paths={["teams", "big_teams"]}
      add={{
        label: ui.season.addTeam,
        onAdd: () =>
          edit((s) => ({
            ...s,
            teams: [...s.teams, { name: ui.season.newTeam(s.teams.length + 1), stadium: "" }],
          })),
      }}
    >
      <table className="edit-table">
        <thead>
          <tr>
            <th scope="col" className="idx">
              #
            </th>
            <th scope="col">{ui.season.teamName}</th>
            <th scope="col">{ui.season.stadium}</th>
            <th scope="col">{ui.season.big}</th>
            <th scope="col">
              <span className="visually-hidden">{ui.common.remove}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {season.teams.map((t, i) => {
            const own = [
              ...issuesOfItem(issues, "teams", i),
              ...season.big_teams.flatMap((b, k) => (b === t.name ? issuesOfItem(issues, "big_teams", k) : [])),
            ];
            return (
              <ItemRows key={i} issues={own} cols={5}>
                <td className="idx">{i + 1}</td>
                <td>
                  <Text
                    label={`${ui.season.teamName} ${i + 1}`}
                    value={t.name}
                    invalid={fieldBad(issues, `teams[${i}].name`)}
                    onChange={(v) => edit((s) => renameTeam(s, i, v))}
                  />
                </td>
                <td>
                  <StadiumInput
                    label={`${ui.season.stadium}: ${t.name}`}
                    value={t.stadium}
                    invalid={fieldBad(issues, `teams[${i}].stadium`)}
                    onChange={(v) => edit((s) => ({ ...s, teams: setAt(s.teams, i, { ...t, stadium: v }) }))}
                  />
                </td>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`${ui.season.big}: ${t.name}`}
                    checked={season.big_teams.includes(t.name)}
                    onChange={(e) =>
                      edit((s) => ({
                        ...s,
                        big_teams: e.target.checked
                          ? [...s.big_teams, t.name]
                          : s.big_teams.filter((b) => b !== t.name),
                      }))
                    }
                  />
                </td>
                <td>
                  <RemoveButton label={t.name} onClick={() => edit((s) => removeTeam(s, i))} />
                </td>
              </ItemRows>
            );
          })}
        </tbody>
      </table>
    </Section>
  );
}

function Groups({ season, edit, issues }: Part) {
  return (
    <Section
      title={ui.season.groups}
      hint={ui.season.groupsHint}
      issues={issues}
      paths={["city_groups"]}
      add={{
        label: ui.season.addGroup,
        onAdd: () =>
          edit((s) => ({
            ...s,
            city_groups: [
              ...s.city_groups,
              { name: ui.season.newGroup(s.city_groups.length + 1), teams: [], max_home_per_week: 1 },
            ],
          })),
      }}
    >
      {season.city_groups.length === 0 && <p className="hint">{ui.season.none}</p>}
      {season.city_groups.map((g, i) => {
        const set = (v: typeof g) => edit((s) => ({ ...s, city_groups: setAt(s.city_groups, i, v) }));
        return (
          <fieldset key={i} className="group">
            <legend className="visually-hidden">{g.name}</legend>
            <div className="fields">
              <label>
                <span>{ui.season.groupName}</span>
                <Text
                  label={ui.season.groupName}
                  value={g.name}
                  invalid={fieldBad(issues, `city_groups[${i}].name`)}
                  onChange={(v) => set({ ...g, name: v })}
                />
              </label>
              <label>
                <span>{ui.season.maxHome}</span>
                <Num
                  label={`${ui.season.maxHome}: ${g.name}`}
                  value={g.max_home_per_week}
                  min={1}
                  invalid={fieldBad(issues, `city_groups[${i}].max_home_per_week`)}
                  onChange={(v) => set({ ...g, max_home_per_week: v })}
                />
              </label>
              <RemoveButton
                label={g.name}
                onClick={() => edit((s) => ({ ...s, city_groups: dropAt(s.city_groups, i) }))}
              />
            </div>
            <ul className="checks">
              {season.teams.map((t) => (
                <li key={t.name}>
                  <label>
                    <input
                      type="checkbox"
                      checked={g.teams.includes(t.name)}
                      onChange={(e) =>
                        set({
                          ...g,
                          teams: e.target.checked ? [...g.teams, t.name] : g.teams.filter((x) => x !== t.name),
                        })
                      }
                    />
                    {t.name}
                  </label>
                </li>
              ))}
            </ul>
            <IssueList issues={issuesOfItem(issues, "city_groups", i)} />
          </fieldset>
        );
      })}
    </Section>
  );
}

function MatchDays({ season, edit, issues }: Part) {
  const unused = WEEKDAYS.filter((d) => !season.match_days.some((m) => m.day === d));
  return (
    <Section
      title={ui.season.days}
      hint={ui.season.daysHint}
      issues={issues}
      paths={["match_days"]}
      {...(unused.length > 0 && {
        add: {
          label: ui.season.addDay,
          onAdd: () =>
            edit((s) => ({ ...s, match_days: [...s.match_days, { day: unused[0] ?? "Mon", capacity: 1 }] })),
        },
      })}
    >
      <table className="edit-table narrow">
        <thead>
          <tr>
            <th scope="col">{ui.season.day}</th>
            <th scope="col">{ui.season.capacity}</th>
            <th scope="col">
              <span className="visually-hidden">{ui.common.remove}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {season.match_days.map((m, i) => (
            <ItemRows key={i} issues={issuesOfItem(issues, "match_days", i)} cols={3}>
              <td>
                <Pick
                  label={`${ui.season.day} ${i + 1}`}
                  value={m.day}
                  options={dayOptions(WEEKDAYS)}
                  invalid={fieldBad(issues, `match_days[${i}].day`)}
                  onChange={(v) => edit((s) => ({ ...s, match_days: setAt(s.match_days, i, { ...m, day: v }) }))}
                />
              </td>
              <td>
                <Num
                  label={`${ui.season.capacity}: ${ui.date.dayName(m.day)}`}
                  value={m.capacity}
                  invalid={fieldBad(issues, `match_days[${i}].capacity`)}
                  onChange={(v) =>
                    edit((s) => ({ ...s, match_days: setAt(s.match_days, i, { ...m, capacity: v }) }))
                  }
                />
              </td>
              <td>
                <RemoveButton
                  label={ui.date.dayName(m.day)}
                  onClick={() => edit((s) => ({ ...s, match_days: dropAt(s.match_days, i) }))}
                />
              </td>
            </ItemRows>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

function Weeks({ season, edit, issues }: Part) {
  const last = season.weeks[season.weeks.length - 1];
  return (
    <Section
      title={ui.season.weeks}
      hint={ui.season.weeksHint(season.teams.length)}
      issues={issues}
      paths={["weeks"]}
      add={{
        label: ui.season.addWeek,
        onAdd: () => edit((s) => ({ ...s, weeks: [...s.weeks, last ? addDays(last, 7) : ""] })),
      }}
    >
      <ol className="week-list">
        {season.weeks.map((w, i) => {
          const own = issuesOfItem(issues, "weeks", i);
          return (
            <li key={i} className={own.length ? "has-issues" : undefined}>
              <span className="idx">{i + 1}</span>
              <DateIn
                label={`${ui.season.weekNo} ${i + 1}, ${ui.season.firstDay}`}
                value={w}
                invalid={own.length > 0}
                onChange={(v) => edit((s) => ({ ...s, weeks: setAt(s.weeks, i, v) }))}
              />
              <span className="weekday">{w ? ui.date.dayName(weekdayOf(w)) : ""}</span>
              <RemoveButton
                label={`${ui.season.weekNo} ${i + 1}`}
                onClick={() => edit((s) => ({ ...s, weeks: dropAt(s.weeks, i) }))}
              />
              <IssueList issues={own} />
            </li>
          );
        })}
      </ol>
    </Section>
  );
}

function Europe({ season, edit, issues }: Part) {
  const teams = teamOptions(season);
  const venues = [
    { value: "home", label: ui.venue.home },
    { value: "away", label: ui.venue.away },
  ];
  return (
    <Section
      title={ui.season.europe}
      issues={issues}
      paths={["europe"]}
      add={{
        label: ui.season.addEurope,
        onAdd: () =>
          edit((s) => ({
            ...s,
            europe: [
              ...s.europe,
              {
                team: s.big_teams[0] ?? s.teams[0]?.name ?? "",
                date: s.europe[s.europe.length - 1]?.date ?? s.weeks[0] ?? "",
                venue: "home",
                competition: "",
                opponent: "",
              },
            ],
          })),
      }}
    >
      <table className="edit-table">
        <thead>
          <tr>
            <th scope="col">{ui.season.team}</th>
            <th scope="col">{ui.season.date}</th>
            <th scope="col">{ui.season.venue}</th>
            <th scope="col">{ui.season.competition}</th>
            <th scope="col">{ui.season.opponent}</th>
            <th scope="col">
              <span className="visually-hidden">{ui.common.remove}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {season.europe.map((e, i) => {
            const set = (v: typeof e) => edit((s) => ({ ...s, europe: setAt(s.europe, i, v) }));
            const what = `${e.team} ${e.date}`;
            return (
              <ItemRows key={i} issues={issuesOfItem(issues, "europe", i)} cols={6}>
                <td>
                  <Pick
                    label={`${ui.season.team}: ${what}`}
                    value={e.team}
                    options={teams}
                    invalid={fieldBad(issues, `europe[${i}].team`)}
                    onChange={(v) => set({ ...e, team: v })}
                  />
                </td>
                <td>
                  <DateIn
                    label={`${ui.season.date}: ${what}`}
                    value={e.date}
                    invalid={fieldBad(issues, `europe[${i}].date`)}
                    onChange={(v) => set({ ...e, date: v })}
                  />
                  <span className="weekday">{e.date ? ui.date.dayCode(weekdayOf(e.date)) : ""}</span>
                </td>
                <td>
                  <Pick
                    label={`${ui.season.venue}: ${what}`}
                    value={e.venue}
                    options={venues}
                    onChange={(v) => set({ ...e, venue: v === "home" ? "home" : "away" })}
                  />
                </td>
                <td>
                  <Text
                    label={`${ui.season.competition}: ${what}`}
                    value={e.competition}
                    onChange={(v) => set({ ...e, competition: v })}
                  />
                </td>
                <td>
                  <Text
                    label={`${ui.season.opponent}: ${what}`}
                    value={e.opponent}
                    onChange={(v) => set({ ...e, opponent: v })}
                  />
                </td>
                <td>
                  <RemoveButton label={what} onClick={() => edit((s) => ({ ...s, europe: dropAt(s.europe, i) }))} />
                </td>
              </ItemRows>
            );
          })}
        </tbody>
      </table>
    </Section>
  );
}

function Closed({ season, edit, issues }: Part) {
  const days = dayOptions(season.match_days.map((m) => m.day));
  return (
    <Section
      title={ui.season.closed}
      hint={ui.season.closedHint}
      issues={issues}
      paths={["closed_days"]}
      add={{
        label: ui.season.addClosed,
        onAdd: () =>
          edit((s) => ({
            ...s,
            closed_days: [...s.closed_days, { week: 1, day: s.match_days[0]?.day ?? "Fri", note: "" }],
          })),
      }}
    >
      {season.closed_days.length === 0 ? (
        <p className="hint">{ui.season.none}</p>
      ) : (
        <table className="edit-table">
          <thead>
            <tr>
              <th scope="col">{ui.season.weekNo}</th>
              <th scope="col">{ui.season.day}</th>
              <th scope="col">{ui.season.note}</th>
              <th scope="col">
                <span className="visually-hidden">{ui.common.remove}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {season.closed_days.map((c, i) => {
              const set = (v: typeof c) => edit((s) => ({ ...s, closed_days: setAt(s.closed_days, i, v) }));
              const what = `${c.week}. ${ui.season.weekNo} ${ui.date.dayName(c.day)}`;
              return (
                <ItemRows key={i} issues={issuesOfItem(issues, "closed_days", i)} cols={4}>
                  <td>
                    <Num
                      label={`${ui.season.weekNo}: ${what}`}
                      value={c.week}
                      min={1}
                      onChange={(v) => set({ ...c, week: v })}
                    />
                  </td>
                  <td>
                    <Pick label={`${ui.season.day}: ${what}`} value={c.day} options={days} onChange={(v) => set({ ...c, day: v })} />
                  </td>
                  <td>
                    <Text label={`${ui.season.note}: ${what}`} value={c.note} wide onChange={(v) => set({ ...c, note: v })} />
                  </td>
                  <td>
                    <RemoveButton
                      label={what}
                      onClick={() => edit((s) => ({ ...s, closed_days: dropAt(s.closed_days, i) }))}
                    />
                  </td>
                </ItemRows>
              );
            })}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function Capacities({ season, edit, issues }: Part) {
  const days = dayOptions(season.match_days.map((m) => m.day));
  return (
    <Section
      title={ui.season.capacities}
      hint={ui.season.capacitiesHint}
      issues={issues}
      paths={["week_capacities"]}
      add={{
        label: ui.season.addCapacity,
        onAdd: () =>
          edit((s) => ({
            ...s,
            week_capacities: [...s.week_capacities, { week: 1, day: s.match_days[0]?.day ?? "Fri", capacity: 1 }],
          })),
      }}
    >
      {season.week_capacities.length === 0 ? (
        <p className="hint">{ui.season.none}</p>
      ) : (
        <table className="edit-table narrow">
          <thead>
            <tr>
              <th scope="col">{ui.season.weekNo}</th>
              <th scope="col">{ui.season.day}</th>
              <th scope="col">{ui.season.capacity}</th>
              <th scope="col">
                <span className="visually-hidden">{ui.common.remove}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {season.week_capacities.map((c, i) => {
              const set = (v: typeof c) => edit((s) => ({ ...s, week_capacities: setAt(s.week_capacities, i, v) }));
              const what = `${c.week}. ${ui.season.weekNo} ${ui.date.dayName(c.day)}`;
              return (
                <ItemRows key={i} issues={issuesOfItem(issues, "week_capacities", i)} cols={4}>
                  <td>
                    <Num label={`${ui.season.weekNo}: ${what}`} value={c.week} min={1} onChange={(v) => set({ ...c, week: v })} />
                  </td>
                  <td>
                    <Pick label={`${ui.season.day}: ${what}`} value={c.day} options={days} onChange={(v) => set({ ...c, day: v })} />
                  </td>
                  <td>
                    <Num label={`${ui.season.capacity}: ${what}`} value={c.capacity} onChange={(v) => set({ ...c, capacity: v })} />
                  </td>
                  <td>
                    <RemoveButton
                      label={what}
                      onClick={() => edit((s) => ({ ...s, week_capacities: dropAt(s.week_capacities, i) }))}
                    />
                  </td>
                </ItemRows>
              );
            })}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function Postponed({ season, edit, issues }: Part) {
  const teams = teamOptions(season);
  return (
    <Section
      title={ui.season.postponed}
      hint={ui.season.postponedHint}
      issues={issues}
      paths={["postponed"]}
      add={{
        label: ui.season.addPostponed,
        onAdd: () =>
          edit((s) => ({
            ...s,
            postponed: [
              ...s.postponed,
              { home: s.teams[0]?.name ?? "", away: s.teams[1]?.name ?? "", week: 1, date: s.weeks[0] ?? "", note: "" },
            ],
          })),
      }}
    >
      {season.postponed.length === 0 ? (
        <p className="hint">{ui.season.none}</p>
      ) : (
        <table className="edit-table">
          <thead>
            <tr>
              <th scope="col">{ui.season.home}</th>
              <th scope="col">{ui.season.away}</th>
              <th scope="col">{ui.season.weekNo}</th>
              <th scope="col">{ui.season.date}</th>
              <th scope="col">{ui.season.note}</th>
              <th scope="col">
                <span className="visually-hidden">{ui.common.remove}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {season.postponed.map((p, i) => {
              const set = (v: typeof p) => edit((s) => ({ ...s, postponed: setAt(s.postponed, i, v) }));
              const what = `${p.home} – ${p.away}`;
              return (
                <ItemRows key={i} issues={issuesOfItem(issues, "postponed", i)} cols={6}>
                  <td>
                    <Pick label={`${ui.season.home}: ${what}`} value={p.home} options={teams} onChange={(v) => set({ ...p, home: v })} />
                  </td>
                  <td>
                    <Pick label={`${ui.season.away}: ${what}`} value={p.away} options={teams} onChange={(v) => set({ ...p, away: v })} />
                  </td>
                  <td>
                    <Num label={`${ui.season.weekNo}: ${what}`} value={p.week} min={1} onChange={(v) => set({ ...p, week: v })} />
                  </td>
                  <td>
                    <DateIn label={`${ui.season.date}: ${what}`} value={p.date} onChange={(v) => set({ ...p, date: v })} />
                  </td>
                  <td>
                    <Text label={`${ui.season.note}: ${what}`} value={p.note} wide onChange={(v) => set({ ...p, note: v })} />
                  </td>
                  <td>
                    <RemoveButton label={what} onClick={() => edit((s) => ({ ...s, postponed: dropAt(s.postponed, i) }))} />
                  </td>
                </ItemRows>
              );
            })}
          </tbody>
        </table>
      )}
    </Section>
  );
}
