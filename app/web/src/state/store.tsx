// State shared by the four screens: the season being worked on (with its real fixture,
// if it has one), the plan controls, and the last calendar / real-season requests, so a
// result is still there after switching screens. The season is kept in localStorage, so
// a reload keeps the user's edits. Results themselves live in the TanStack Query cache.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { fetchExample } from "../api/hooks";
import type { Design, GameRow, RealIn, RescheduleIn, RevealIn, SeasonDict } from "../api/types";
import { normaliseSeason } from "../season/edit";

export const DEFAULT_EXAMPLE = "2025-26";
const STORAGE_KEY = "fixture-fairness.season.v1";

export interface Loaded {
  source: string; // example name, or "file:<name>" / "edited"
  season: SeasonDict;
  realFixture: GameRow[] | null;
}

export interface PlanChoice {
  design: Design;
  seed: number;
}

interface Store {
  loaded: Loaded | undefined;
  loadError: boolean;
  setLoaded: (l: Loaded) => void;
  editSeason: (f: (s: SeasonDict) => SeasonDict) => void;
  loadExample: (name: string) => Promise<void>;
  plan: PlanChoice;
  setPlan: (p: PlanChoice) => void;
  calendar: { reveal?: RevealIn; reschedule?: RescheduleIn; mode: "reveal" | "move" };
  setCalendar: (c: Store["calendar"]) => void;
  real: RealIn | undefined;
  setReal: (r: RealIn | undefined) => void;
}

const Ctx = createContext<Store | null>(null);

function readStored(): Loaded | undefined {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return undefined;
    const v = JSON.parse(raw) as { source: string; season: Record<string, unknown>; realFixture: GameRow[] | null };
    return { source: v.source, season: normaliseSeason(v.season), realFixture: v.realFixture ?? null };
  } catch {
    return undefined;
  }
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [loaded, setLoadedState] = useState<Loaded | undefined>(readStored);
  const [loadError, setLoadError] = useState(false);
  const [plan, setPlan] = useState<PlanChoice>({ design: "D2", seed: 5 });
  const [calendar, setCalendar] = useState<Store["calendar"]>({ mode: "reveal" });
  const [real, setReal] = useState<RealIn | undefined>(undefined);

  const setLoaded = useCallback((l: Loaded) => {
    setLoadedState(l);
    setCalendar({ mode: "reveal" });
    setReal(undefined);
  }, []);

  const loadExample = useCallback(
    (name: string) =>
      fetchExample(name).then(
        (ex) => {
          setLoadError(false);
          setLoaded({ source: name, season: normaliseSeason(ex.season), realFixture: ex.real_fixture ?? null });
        },
        () => setLoadError(true),
      ),
    [setLoaded],
  );

  const editSeason = useCallback((f: (s: SeasonDict) => SeasonDict) => {
    setLoadedState((l) => (l ? { ...l, season: f(l.season) } : l));
  }, []);

  // first visit (nothing stored): load the default example
  const [started] = useState(() => loaded === undefined);
  useEffect(() => {
    if (started) void loadExample(DEFAULT_EXAMPLE);
  }, [started, loadExample]);

  useEffect(() => {
    if (loaded) localStorage.setItem(STORAGE_KEY, JSON.stringify(loaded));
  }, [loaded]);

  const value = useMemo<Store>(
    () => ({
      loaded,
      loadError,
      setLoaded,
      editSeason,
      loadExample,
      plan,
      setPlan,
      calendar,
      setCalendar,
      real,
      setReal,
    }),
    [loaded, loadError, setLoaded, editSeason, loadExample, plan, calendar, real],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("useStore outside StoreProvider");
  return s;
}
