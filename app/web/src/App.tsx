// App shell: query client, shared state, router, header with the four sections.
import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router";
import { makeQueryClient } from "./api/hooks";
import { CalendarScreen } from "./calendar/CalendarScreen";
import { PlanScreen } from "./plan/PlanScreen";
import { RealScreen } from "./real/RealScreen";
import { SeasonScreen } from "./season/SeasonScreen";
import { DEFAULT_EXAMPLE, StoreProvider, useStore } from "./state/store";
import { tr } from "./strings";

export const SECTIONS = [
  { path: "/sezon", label: tr.nav.season },
  { path: "/plan", label: tr.nav.plan },
  { path: "/takvim", label: tr.nav.calendar },
  { path: "/gercek", label: tr.nav.real },
] as const;

export function App() {
  const [client] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={client}>
      <StoreProvider>
        <BrowserRouter>
          <Header />
          <Body />
        </BrowserRouter>
      </StoreProvider>
    </QueryClientProvider>
  );
}

function Header() {
  const { loaded } = useStore();
  return (
    <header className="app-head">
      <span className="brand">{tr.appName}</span>
      <nav aria-label={tr.nav.label}>
        <ul>
          {SECTIONS.map((s) => (
            <li key={s.path}>
              <NavLink to={s.path}>{s.label}</NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <span className="head-season">{loaded?.season.name}</span>
    </header>
  );
}

function Body() {
  const { loaded, loadError, loadExample } = useStore();
  if (!loaded)
    return (
      <main className="screen">
        {loadError ? (
          <div className="note error" role="alert">
            <p>{tr.app.offline}</p>
            <button type="button" className="plain" onClick={() => void loadExample(DEFAULT_EXAMPLE)}>
              {tr.app.retry}
            </button>
          </div>
        ) : (
          <p className="status" role="status">
            {tr.app.loading}
          </p>
        )}
      </main>
    );
  return (
    <Routes>
      <Route path="/sezon" element={<SeasonScreen />} />
      <Route path="/plan" element={<PlanScreen />} />
      <Route path="/takvim" element={<CalendarScreen />} />
      <Route path="/gercek" element={<RealScreen />} />
      <Route path="*" element={<Navigate to="/plan" replace />} />
    </Routes>
  );
}
