// Every UI string, in English (DECISIONS #37). Components import `ui` only; nothing else
// in the client contains user-facing text. Library issue and solver messages are shown
// as they come from the server; team and stadium names are data.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const;
// index = JavaScript getUTCDay(): 0 Sunday … 6 Saturday
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;
// match-day codes of the season file
const DAY_NAME: Record<string, string> = {
  Mon: "Monday",
  Tue: "Tuesday",
  Wed: "Wednesday",
  Thu: "Thursday",
  Fri: "Friday",
  Sat: "Saturday",
  Sun: "Sunday",
};

function parts(iso: string): { day: number; month: number; weekday: number } {
  const d = new Date(`${iso}T00:00:00Z`);
  return { day: d.getUTCDate(), month: d.getUTCMonth(), weekday: d.getUTCDay() };
}

/** "1 point", "2 points". */
const count = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;

export const ui = {
  appName: "Fair fixture",
  app: {
    loading: "Loading the season…",
    offline: "Cannot reach the server. Start it with `python -m app.server` in the repository root, then retry.",
    retry: "Retry",
  },
  common: {
    errorLead: "Error",
    warningLead: "Warning",
    unlimited: "unlimited",
    remove: "Remove",
    seasonInvalid: "The season has errors, so no plan can be computed. Fix them on the Season screen.",
    toSeason: "Go to the Season screen",
    serverError: (status: number) =>
      `The server failed (HTTP ${status}). Check the terminal running the server for the error.`,
    network: "Cannot reach the server. Is `python -m app.server` still running?",
    reason: (msg: string) => `Solver message: ${msg}`,
  },
  nav: {
    season: "Season",
    plan: "Plan",
    calendar: "Calendar change",
    real: "Real fixture",
    label: "Sections",
  },
  plan: {
    title: "Plan",
    design: "Draw design",
    seed: "Draw seed",
    run: "Run draw",
    designs: {
      D0: "D0 · plain lottery",
      D1: "D1 · big-team spacing",
      D2: "D2 · all hard rules",
    } as Record<string, string>,
    working: "Drawing the fixture and computing match days…",
    stale: "Computing the new draw; the map still shows the previous one.",
    failed: "No plan for this draw.",
    summary: (max: number, total: number, teams: number, breaks: number) => [
      { text: "The most tired team has " },
      { strong: count(max, "penalty point") },
      { text: "; " },
      { strong: count(total, "point") },
      { text: " in total, on " },
      { strong: count(teams, "team") },
      { text: ". H/A breaks: " },
      { strong: `${breaks}` },
      { text: " (reported, not penalised)." },
    ],
  },
  map: {
    title: "Season map",
    label: "Season map: rows are teams, columns are weeks",
    intro:
      "Each row is a team's first half: one mark per game, placed on its match day; colour shows rest penalties.",
    legendGame: "league game: filled home, outlined away",
    legendEuropeHome: "European game, home",
    legendEuropeAway: "European game, away",
    legendPenalty: "penalty points",
    legendBreak: "break: two home or two away games in a row",
    intlBreak: ["Intl.", "break"] as const,
    intlBreakTip: "International break, no league games",
    preSeason: ["Pre-", "season"] as const,
    preSeasonTip: "European games before week 1",
    legendMoved: "moved game (dashed: its old day)",
    movedSuffix: ", moved",
    offWeekSuffix: ", played outside its week",
    legendOffWeek: "off-week game (postponed, at its real date)",
    movedFrom: (day: string) => `Was on ${day}`,
    columns: { eu: "Europe", league: "League", total: "Total", breaks: "H/A breaks" },
    teamButton: (team: string, total: number) => `${team}, ${count(total, "penalty point")} in total`,
    gameLabel: (team: string, week: number, opponent: string, venue: string, date: string, points: number) =>
      `${team}, week ${week}, ${opponent} (${venue}), ${date}, ${points ? count(points, "penalty point") : "no penalty"}`,
    /** "Week 3 · Sat 22 Aug · home vs Fenerbahçe" */
    gameTip: (week: number, date: string, venue: string, opponent: string) =>
      `Week ${week} · ${date} · ${venue} vs ${opponent}`,
    /** "UEL away, Thu 6 Aug" */
    europeTip: (competition: string, venue: string, date: string) =>
      `${competition ? `${competition} ` : "European game, "}${venue}, ${date}`,
    europeOpponent: (opponent: string) => `vs ${opponent}`,
    stadium: (name: string) => `at ${name}`,
    focus: {
      label: (team: string) => `${team}, week by week`,
      total: (p: number) => count(p, "penalty point"),
      breaks: (b: number) => count(b, "H/A break"),
      close: "Esc closes",
      bye: "–",
      venue: { home: "H", away: "A" },
      cell: (week: number, opponent: string, venue: string, day: string, points: number, isBreak: boolean) =>
        `Week ${week}: ${opponent}, ${venue}, ${day}${points ? `, ${count(points, "penalty point")}` : ""}${
          isBreak ? ", break" : ""
        }`,
    },
  },
  venue: { home: "home", away: "away" },
  explain: {
    gameTitle: "Selected game",
    teamTitle: "Selected team",
    hint: "Click a game or a team name; Esc clears the selection.",
    gameLine: (week: number, date: string, home: string, away: string) => `Week ${week} · ${date} · ${home} – ${away}`,
    noPenalty: (team: string) => `${team}: no penalty in this game.`,
    noPenaltyShort: "no penalty",
    teamNone: (team: string) => `${team} has no penalty in this plan.`,
    teamTotal: (team: string, total: number, eu: number, league: number) =>
      `${team}: ${count(total, "point")} in total (European rest ${eu}, league rest ${league}).`,
    item: {
      eu_after: (other: string, opp: string, venue: string) => `after the European game on ${other} (${opp}, ${venue})`,
      eu_before: (other: string, opp: string, venue: string) =>
        `before the European game on ${other} (${opp}, ${venue})`,
      league: (other: string) => `after the league game on ${other}`,
    },
    /** "Başakşehir: 3 days of rest after the European game on 7 Aug (Viking, away), 4
     * required: 1 point." */
    sentence: (team: string, rest: number, cause: string, required: number, points: number) =>
      `${team}: ${count(rest, "day")} of rest ${cause}, ${required} required: ${count(points, "point")}.`,
    rest: (rest: number, required: number) => `${count(rest, "day")} of rest, ${required} required`,
    points: (p: number) => count(p, "point"),
  },
  week: {
    title: "Games of the week",
    label: (w: number, first: string) => `Week ${w} · ${first}`,
    prev: "Previous week",
    next: "Next week",
    offWeek: "Outside the week (postponed)",
    penalty: (team: string, p: number) => `${team} ${count(p, "point")}`,
  },
  season: {
    title: "Season",
    example: "Example season",
    load: "Load example",
    upload: "Upload YAML",
    download: "Download YAML",
    downloadBlocked: "A season with errors cannot be downloaded. Fix the errors listed below first.",
    uploadFailed: "Could not read the file",
    source: (s: string) => `Source: ${s}`,
    valid: "The season is valid.",
    checking: "Checking…",
    status: (errors: number, warnings: number) =>
      [errors ? count(errors, "error") : "", warnings ? count(warnings, "warning") : ""].filter(Boolean).join(", ") +
      (errors ? ": no plan can be computed until the errors are fixed." : "; a plan can be computed."),
    general: "General",
    name: "Season name",
    league: "League",
    teams: "Teams",
    teamCount: (k: number) => count(k, "team"),
    teamName: "Team",
    stadium: "Stadium",
    big: "Big team",
    addTeam: "Add team",
    newTeam: (k: number) => `New team ${k}`,
    groups: "City groups",
    groupsHint: "In any week, at most this many teams of the group play at home.",
    groupName: "Group name",
    maxHome: "Home games per week, at most",
    addGroup: "Add group",
    newGroup: (k: number) => `Group ${k}`,
    days: "Match days",
    daysHint: "In calendar order, starting with the first match day of the week.",
    day: "Day",
    capacity: "Capacity",
    addDay: "Add day",
    weeks: "Weeks",
    weeksHint: (k: number) =>
      `The date of each week's first match day; ${k} teams need ${k % 2 ? k : k - 1} weeks.`,
    weekNo: "Week",
    firstDay: "First match day",
    addWeek: "Add week",
    europe: "European games",
    team: "Team",
    date: "Date",
    venue: "Venue",
    competition: "Competition",
    opponent: "Opponent",
    addEurope: "Add European game",
    closed: "Closed days",
    closedHint: "No league game is played on this day of this week.",
    note: "Note",
    addClosed: "Add closed day",
    capacities: "Week capacities",
    capacitiesHint: "Overrides the capacity of one day in one week.",
    addCapacity: "Add capacity",
    postponed: "Postponed games",
    postponedHint: "Games moved to a date between two weeks.",
    home: "Home",
    away: "Away",
    addPostponed: "Add postponed game",
    none: "None.",
  },
  calendar: {
    title: "Calendar change",
    tabsLabel: "Kind of change",
    revealTab: "Reveal of the UEFA days",
    moveTab: "Move one European game",
    revealIntro:
      "The schedule is planned with every European game from a given date assumed on Thursday. After the weeks before that date are played, the real UEFA days are revealed and the match days of the remaining weeks are recomputed.",
    moveIntro:
      "The draw of the Plan screen counts as published. One European game gets a new date; played weeks stay fixed, the remaining weeks are recomputed.",
    fromDate: "First European date assumed on Thursday",
    seed: "Draw seed",
    useReal: "Use the real pairings",
    budget: "Change budget",
    budgetHint: "empty = unlimited",
    reveal: "Reveal real UEFA days",
    game: "European game",
    newDate: "New date",
    played: "Weeks played",
    reschedule: "Recompute match days",
    needPlan: "No published schedule: run a draw that has a plan on the Plan screen first.",
    working: "Planning, revealing the real UEFA days, recomputing match days…",
    workingMove: "Recomputing match days…",
    revealed: (weeks: number, moved: number) =>
      `After ${count(weeks, "week")} played, the real days of ${count(moved, "European game")} turned out different.`,
    compare: "Comparison",
    colPlanned: "Published plan",
    colNothing: "Do nothing",
    colNew: "Reschedule",
    subReveal: { old: "assumed days", new: "real days" },
    subMove: { old: "old calendar", new: "new calendar" },
    rowMax: "Most tired team",
    rowTotal: "Total penalty",
    rowTeams: "Teams with a penalty",
    rowChanges: "Changed games",
    infeasible: "No schedule fits this change budget; raise the budget or leave it empty.",
    view: "Show in the map",
    viewNew: "Reschedule",
    viewNothing: "Do nothing",
    moves: "Moved games",
    noMoves: "No game was moved.",
    moveLine: (week: number, home: string, away: string, from: string, to: string) =>
      `Week ${week} · ${home} – ${away}: ${from} → ${to}`,
    europeMoved: "European games whose real day differs",
    europeLine: (team: string, planned: string, real: string) => `${team}: assumed ${planned}, played ${real}`,
    curve: "Change budget and fairness",
    curveHint: "x: how many games may change their day; y: the most tired team's penalty after recomputing.",
    curveX: "games allowed to change",
    curveY: "most tired team",
    curveTotal: "total",
    curveUnlimited: "unlimited",
    curveNone: "no schedule",
    europeOption: (team: string, date: string, opp: string, venue: string) => `${team} · ${date} · ${opp} (${venue})`,
  },
  real: {
    title: "Real fixture",
    intro:
      "The real TFF fixture is scored with the same penalty function; then the same pairings get new match days, and both are compared with D2 draws.",
    noReal: "This season has no real fixture. Examples with one:",
    loadExample: (name: string) => `Load ${name}`,
    draws: "Number of draws",
    run: "Compare",
    working: "Scoring the real fixture and running the draws…",
    slow: "Every draw is one solve; 10 draws take about a minute.",
    table: "Fixtures",
    colSchedule: "Fixture",
    colMax: "Most tired team",
    colTotal: "Total penalty",
    colTeams: "Teams with a penalty",
    colBreaks: "H/A breaks",
    methods: {
      real: "Real TFF fixture",
      "real/C0-fair": "Same pairings, careful planner (C0-fair)",
      "real/C1": "Same pairings, fair match days (C1)",
      "real/C1-sameslots": "Same pairings, C1 with the real games per day",
      "real/C1-inweek": "Same pairings, C1, postponed games in their own week",
    } as Record<string, string>,
    short: {
      real: "Real",
      "real/C0-fair": "C0-fair",
      "real/C1": "C1",
      "real/C1-sameslots": "C1, real slots",
      "real/C1-inweek": "C1, postponed in week",
    } as Record<string, string>,
    drawsTitle: (k: number) => `D2 draws (${count(k, "draw")}, C1 match days)`,
    drawsRange: (lo: number, med: number, hi: number) => `min ${lo}, median ${med}, max ${hi}`,
    drawsFailed: (k: number) => `${count(k, "draw")} without a plan.`,
    stripMax: "Most tired team",
    stripTotal: "Total penalty",
    stripReal: "real",
    stripHint: "One dot per draw; the line is the real fixture.",
    view: "Show in the map",
  },
  date: {
    dayName: (code: string) => DAY_NAME[code] ?? code,
    /** "Sun 10 Aug" */
    long: (iso: string) => {
      const p = parts(iso);
      return `${WEEKDAYS[p.weekday]} ${p.day} ${MONTHS[p.month]}`;
    },
    /** "10 Aug" */
    dayMonth: (iso: string) => {
      const p = parts(iso);
      return `${p.day} ${MONTHS[p.month]}`;
    },
    /** "10 Aug" (axis) */
    short: (iso: string) => {
      const p = parts(iso);
      return `${p.day} ${MONTHS[p.month]}`;
    },
    /** match-day code as shown: "Fri" */
    dayCode: (code: string) => code,
    /** match-day letter under the week header: "Fri" → "F" */
    dayLetter: (code: string) => code.charAt(0),
  },
} as const;

export type SummaryPart = { text: string } | { strong: string };
