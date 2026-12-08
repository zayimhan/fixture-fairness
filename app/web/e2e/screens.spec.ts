// Screenshots of the four screens wired to the API (design review): docs/design/11c-fix/.
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const OUT = fileURLToPath(new URL("../../../docs/design/11c-fix/", import.meta.url));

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
