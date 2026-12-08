// The live demo of docs/DEMO.md, step by step, against the built client served by
// `python -m app.server` (:8000), as in the talk. Checks every number the script quotes
// and measures the flow (app time only, no talking). Run: `npm run demo` (builds first).
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

// DEMO_URL: another running server (default the one of the talk)
test.use({ baseURL: process.env.DEMO_URL ?? "http://127.0.0.1:8000" });

const row = (page: Page, name: string) =>
  page.locator("table.compare").getByRole("row", { name: new RegExp(`^${name}`) });

async function loadExample(page: Page, name: string) {
  await page.getByRole("link", { name: "Season" }).click();
  await page.getByRole("combobox", { name: "Example season" }).selectOption(name);
  await page.getByRole("button", { name: "Load example" }).click();
  await expect(page.getByText("The season is valid.")).toBeVisible();
  await expect(page.locator(".head-season")).toHaveText(name === "2025-26" ? "superlig-2025-26" : name);
}

async function reveal(page: Page, seed: number, from?: string) {
  await page.getByRole("link", { name: "Calendar change" }).click();
  await page.getByRole("tab", { name: "Reveal of the UEFA days" }).click();
  const fromDate = page.getByRole("combobox", { name: "First European date assumed on Thursday" });
  if (from) await fromDate.selectOption(from);
  else await expect(fromDate).toHaveValue("2025-09-18");
  await page.getByRole("spinbutton", { name: "Draw seed" }).fill(String(seed));
  await page.getByRole("button", { name: "Reveal real UEFA days" }).click();
  await expect(page.getByRole("heading", { name: "Comparison" })).toBeVisible();
}

const curve = (page: Page, label: string) => page.locator("table.curve-table tr", { hasText: label }).locator("td");

test("live demo: 2025-26 reveal, then synth-18-hard reveal", async ({ page }) => {
  const t0 = Date.now();
  const lap: Record<string, number> = {};
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/season");
  await page.evaluate(() => localStorage.clear());
  await page.goto("/season");

  // ---- part 1: 2025-26 -------------------------------------------------------------------
  await loadExample(page, "2025-26");
  await page.getByRole("link", { name: "Plan" }).click();
  await page.getByRole("combobox", { name: "Draw design" }).selectOption("D2");
  await page.getByRole("spinbutton", { name: "Draw seed" }).fill("5");
  await page.getByRole("button", { name: "Run draw" }).click();
  await expect(page.locator(".summary")).toHaveText(
    "The most tired team has 2 penalty points; 6 points in total, on 4 teams. H/A breaks: 16 (reported, not penalised).",
  );
  await page.getByRole("button", { name: /^Fenerbahçe, 2 penalty points/ }).click();
  await expect(page.getByText(/6 Nov \(Viktoria Plzeň, away\), 4 required: 1 point\./)).toBeVisible();
  lap.plan = Date.now() - t0;

  await reveal(page, 5);
  await expect(page.getByText("After 5 weeks played, the real days of 6 European games turned out different.")).toBeVisible();
  await expect(row(page, "Most tired team")).toHaveText(/2\s*3\s*2$/);
  await expect(row(page, "Total penalty")).toHaveText(/6\s*8\s*7$/);
  await expect(row(page, "Changed games")).toHaveText(/0\s*3$/);
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(6);
  await expect(curve(page, "most tired team")).toHaveText(["3", "3", "3", "2"]);
  await expect(curve(page, "total")).toHaveText(["8", "7", "7", "7"]);
  lap.part1 = Date.now() - t0;

  // ---- part 2: synth-18-hard ---------------------------------------------------------------
  await loadExample(page, "synth-18-hard");
  await reveal(page, 1);
  await expect(page.getByText("After 5 weeks played, the real days of 16 European games turned out different.")).toBeVisible();
  await expect(row(page, "Most tired team")).toHaveText(/6\s*9\s*5$/);
  await expect(row(page, "Total penalty")).toHaveText(/35\s*44\s*35$/);
  await expect(row(page, "Changed games")).toHaveText(/0\s*7$/);
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(14);
  await expect(curve(page, "most tired team")).toHaveText(["9", "9", "7", "7", "6", "6", "6", "5"]);
  await page.getByRole("radio", { name: "Do nothing" }).click();
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(0);
  await page.getByRole("radio", { name: "Reschedule" }).click();
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(14);
  lap.part2 = Date.now() - t0;

  const s = (ms: number) => `${(ms / 1000).toFixed(1)} s`;
  console.log(`demo flow: plan ${s(lap.plan ?? 0)}, part 1 ${s(lap.part1 ?? 0)}, total ${s(lap.part2 ?? 0)}`);
  test.info().annotations.push({ type: "flow time", description: s(lap.part2 ?? 0) });
  expect(lap.part2).toBeLessThan(60_000); // app time; the talk adds about 2 minutes
});

test("optional part: demo-2026-27 reveal from 15 Sep, draw 2", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/season");
  await page.evaluate(() => localStorage.clear());
  await page.goto("/season");
  await loadExample(page, "demo-2026-27");
  await reveal(page, 2, "2026-09-15");
  await expect(page.getByText("After 5 weeks played, the real days of 6 European games turned out different.")).toBeVisible();
  await expect(row(page, "Most tired team")).toHaveText(/2\s*3\s*2$/);
  await expect(row(page, "Total penalty")).toHaveText(/9\s*10\s*7$/);
  await expect(row(page, "Changed games")).toHaveText(/0\s*2$/);
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(4);
  await expect(curve(page, "most tired team")).toHaveText(["3", "3", "2"]);
  await expect(curve(page, "total")).toHaveText(["10", "10", "7"]);
});
