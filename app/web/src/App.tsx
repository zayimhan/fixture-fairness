// App shell: header with the four sections. Step 11b shows the static Plan screen with
// real data (2025-26, D2 draw 5); routing and the API arrive in 11c.
import type { PlanOut } from "./api/types";
import planJson from "./data/plan-2025-26-d2-5.json";
import { PlanScreen } from "./plan/PlanScreen";
import { tr } from "./strings";

const plan = planJson as unknown as PlanOut;

const SECTIONS = [
  { key: "season", label: tr.nav.season },
  { key: "plan", label: tr.nav.plan },
  { key: "calendar", label: tr.nav.calendar },
  { key: "real", label: tr.nav.real },
] as const;

export function App() {
  const season = plan.season as { name?: string };
  return (
    <>
      <header className="app-head">
        <span className="brand">{tr.appName}</span>
        <nav aria-label={tr.nav.label}>
          <ul>
            {SECTIONS.map((s) => (
              <li key={s.key}>
                <a href={`#${s.key}`} aria-current={s.key === "plan" ? "page" : undefined}>
                  {s.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <span className="head-season">{season.name}</span>
      </header>
      <PlanScreen plan={plan} />
    </>
  );
}
