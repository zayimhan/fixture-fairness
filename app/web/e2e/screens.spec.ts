// Screenshots of the four screens wired to the API (design review): docs/design/11-map/
// (2025-26 as before, plus the demo season demo-2026-27, draw 2, at 1440 and 1920 px).
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const OUT = fileURLToPath(new URL("../../../docs/design/11-map/", import.meta.url));

async function open(page: Page, path: string, w = 1440, h = 900) {
  await page.setViewportSize({ width: w, height: h });
  await page.goto(path);
  await page.evaluate(() => document.fonts.ready);
}

test.beforeEach(async ({ page }) => {
  await page.goto("/season");
  await page.evaluate(() => localStorage.clear()); // the default example (2025-26)
});

for (const [w, h] of [
  [1440, 900],
  [1280, 800],
] as const) {
  test(`plan ${w}x${h}`, async ({ page }) => {
    await open(page, "/plan", w, h);
    await expect(page.getByText("The most tired team has")).toBeVisible();
    await page.screenshot({ path: `${OUT}plan-${w}x${h}.png` });
  });
}

test("plan, full page and a team selected", async ({ page }) => {
  await open(page, "/plan");
  await expect(page.getByText("The most tired team has")).toBeVisible();
  await page.screenshot({ path: `${OUT}plan-full.png`, fullPage: true });
  await page.getByRole("button", { name: /^Fenerbahçe, 2 penalty points/ }).click();
  await page.getByRole("button", { name: /^Fenerbahçe, week 12/ }).hover();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await page.screenshot({ path: `${OUT}plan-team-selected-1440x900.png` });
});

test("season", async ({ page }) => {
  await open(page, "/season");
  await expect(page.getByText("The season is valid.")).toBeVisible();
  await page.screenshot({ path: `${OUT}season-1440x900.png` });
  const stadium = page.getByRole("textbox", { name: "Stadium: Galatasaray" });
  await stadium.focus(); // the field shows the stored text while it has focus
  await stadium.fill("");
  await expect(page.getByText(/^Error:/).first()).toBeVisible();
  await page.getByRole("textbox", { name: "Team 1", exact: true }).focus(); // stadium shown in title case again
  await page.screenshot({ path: `${OUT}season-issue-1440x900.png` });
});

test("calendar: reveal", async ({ page }) => {
  await open(page, "/calendar");
  await page.getByRole("button", { name: "Reveal real UEFA days" }).click();
  await expect(page.getByRole("heading", { name: "Comparison" })).toBeVisible();
  await page.waitForTimeout(2500); // moved games finish travelling
  await page.screenshot({ path: `${OUT}calendar-reveal-1440x900.png` });
  await page.screenshot({ path: `${OUT}calendar-reveal-full.png`, fullPage: true });
  await page.getByRole("heading", { name: "Change budget and fairness" }).scrollIntoViewIfNeeded();
  await page.locator("figure.budget").screenshot({ path: `${OUT}budget-chart.png` });
});

test("calendar: move one game", async ({ page }) => {
  await open(page, "/calendar");
  await page.getByRole("tab", { name: "Move one European game" }).click();
  await expect(page.getByRole("button", { name: "Recompute match days" })).toBeEnabled();
  await page.getByRole("button", { name: "Recompute match days" }).click();
  await expect(page.getByRole("heading", { name: "Comparison" })).toBeVisible();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${OUT}calendar-move-full.png`, fullPage: true });
});

test("real", async ({ page }) => {
  await open(page, "/real");
  await page.getByRole("spinbutton", { name: "Number of draws" }).fill("5");
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByRole("heading", { name: "Fixtures" })).toBeVisible();
  await page.screenshot({ path: `${OUT}real-1440x900.png` });
  await page.screenshot({ path: `${OUT}real-full.png`, fullPage: true });
});

async function demoPlan(page: Page, w: number, h: number) {
  await open(page, "/season", w, h);
  await page.getByRole("combobox", { name: "Example season" }).selectOption("demo-2026-27");
  await page.getByRole("button", { name: "Load example" }).click();
  await expect(page.getByText("The season is valid.")).toBeVisible();
  await page.getByRole("link", { name: "Plan" }).click();
  await page.getByRole("spinbutton", { name: "Draw seed" }).fill("2");
  await page.getByRole("button", { name: "Run draw" }).click();
  await expect(page.getByText("The most tired team has")).toBeVisible();
}

for (const [w, h] of [
  [1440, 900],
  [1920, 1080],
] as const) {
  test(`demo season, draw 2, ${w}x${h}`, async ({ page }) => {
    await demoPlan(page, w, h);
    await page.locator("section.map-section").scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${OUT}demo-plan-${w}x${h}.png` });
    await page.screenshot({ path: `${OUT}demo-plan-${w}-full.png`, fullPage: true });
    // team focus: the expanded row, and a tooltip on one of its games
    await page.getByRole("button", { name: /^Başakşehir, \d+ penalty points? in total/ }).click();
    await page.getByRole("button", { name: /^Başakşehir, week 6, / }).hover();
    await expect(page.getByRole("tooltip")).toBeVisible();
    await page.locator("section.map-section").screenshot({ path: `${OUT}demo-team-focus-${w}.png` });
  });
}

test("demo season: European tooltip, international break", async ({ page }) => {
  await demoPlan(page, 1440, 900);
  const map = page.locator("svg.map");
  await map.locator("path.europe").first().hover();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await page.locator("section.map-section").screenshot({ path: `${OUT}demo-tooltip-europe.png` });
  await map.getByRole("img", { name: "International break, no league games" }).first().hover({ position: { x: 8, y: 20 } });
  await expect(page.getByRole("tooltip")).toHaveText("International break, no league games");
  await page.locator("section.map-section").screenshot({ path: `${OUT}demo-tooltip-intl-break.png` });
});
