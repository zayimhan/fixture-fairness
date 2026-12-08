// Smoke test of the four screens against the real API (Vite dev server → FastAPI):
// the numbers are those of the library (tests/test_app.py, EXPERIMENTS E7).
import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/season");
  await page.evaluate(() => localStorage.clear()); // start from the default example (2025-26)
});

test("season: valid example, an issue next to its field, reload an example", async ({ page }) => {
  await page.goto("/season");
  await expect(page.getByText("The season is valid.")).toBeVisible();
  const stadium = page.getByRole("textbox", { name: "Stadium: Galatasaray" });
  await expect(stadium).toHaveValue("Ali Sami Yen Spor Kompleksi Rams Park"); // title case, Turkish rules
  await stadium.focus(); // the field shows the stored text while it has focus
  await stadium.fill("");
  await expect(stadium).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("1 error: no plan can be computed until the errors are fixed.")).toBeVisible();
  await page.getByRole("link", { name: "Plan" }).click();
  await expect(page.getByText(/The season has errors/)).toBeVisible();
  await page.getByRole("link", { name: "Go to the Season screen" }).click();
  await page.getByRole("button", { name: "Load example" }).click();
  await expect(page.getByText("The season is valid.")).toBeVisible();
});

test("plan: 2025-26, D2 draw 5", async ({ page }) => {
  await page.goto("/plan");
  await expect(page.locator(".summary")).toHaveText(
    "The most tired team has 2 penalty points; 6 points in total, on 4 teams. Breaks: 16 (reported, not penalised).",
  );
  await page.getByRole("button", { name: /^Fenerbahçe, 2 penalty points/ }).click();
  await expect(page.getByRole("heading", { name: "Selected team" })).toBeVisible();
  await page.getByRole("button", { name: "Next week" }).click();
  await expect(page.getByText(/^Week 2 · /)).toBeVisible();
});

test("calendar: the UEFA reveal of 2025-26 (3 / 8 → 2 / 7 with 3 moves)", async ({ page }) => {
  await page.goto("/calendar");
  await page.getByRole("button", { name: "Reveal real UEFA days" }).click();
  const table = page.locator("table.compare");
  await expect(table).toBeVisible();
  const row = (name: string) => table.getByRole("row", { name: new RegExp(`^${name}`) });
  await expect(row("Most tired team")).toHaveText(/2\s*3\s*2$/);
  await expect(row("Total penalty")).toHaveText(/6\s*8\s*7$/);
  await expect(row("Changed games")).toHaveText(/0\s*3$/);
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(6); // 3 games × 2 teams (not the legend)
});

test("real: the real fixture vs the same pairings", async ({ page }) => {
  await page.goto("/real");
  await page.getByRole("spinbutton", { name: "Number of draws" }).fill("2");
  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByRole("heading", { name: "Fixtures" })).toBeVisible();
  await expect(page.getByRole("row", { name: /^Real TFF fixture/ })).toBeVisible();
  await page.getByRole("radio", { name: "C1", exact: true }).click();
  await expect(page.getByRole("heading", { name: /fair match days \(C1\)/ })).toBeVisible();
});
