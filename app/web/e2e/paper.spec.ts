// Season-map screenshots for the paper's system figure, at 2x scale, cropped to the map.
// Run by `python tools/export_paper_assets.py --screenshots`, which copies the PNGs to the
// paper; PAPER_SCREENS is the output folder (default: results/paper-screens, gitignored).
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const OUT = process.env.PAPER_SCREENS ?? fileURLToPath(new URL("../../../results/paper-screens/", import.meta.url));
const out = (name: string) => `${OUT.replace(/[\\/]?$/, "/")}${name}`;

test.use({ deviceScaleFactor: 2, viewport: { width: 1440, height: 900 } });

async function plan(page: Page, seed: number) {
  await page.goto("/season");
  await page.evaluate(() => localStorage.clear()); // the default example (2025-26)
  await page.goto("/plan");
  await page.evaluate(() => document.fonts.ready);
  await page.getByRole("combobox", { name: "Draw design" }).selectOption("D2");
  await page.getByRole("spinbutton", { name: "Draw seed" }).fill(String(seed));
  await page.getByRole("button", { name: "Run draw" }).click();
  await expect(page.getByText("The most tired team has")).toBeVisible();
}

test("paper: plan map, 2025-26, D2 draw 5", async ({ page }) => {
  await plan(page, 5);
  await page.mouse.move(0, 0); // no hover tint or tooltip
  await page.locator("svg.map").screenshot({ path: out("map-plan-2025-26-d2-5.png") });
});

test("paper: reveal map, 2025-26, D2 draw 5", async ({ page }) => {
  await plan(page, 5);
  await page.getByRole("link", { name: "Calendar change" }).click();
  await page.getByRole("tab", { name: "Reveal of the UEFA days" }).click();
  await page.getByRole("spinbutton", { name: "Draw seed" }).fill("5");
  await page.getByRole("button", { name: "Reveal real UEFA days" }).click();
  await expect(page.getByRole("heading", { name: "Comparison" })).toBeVisible();
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(6);
  await page.waitForTimeout(2500); // moved games finish travelling
  await page.mouse.move(0, 0);
  await page.locator("svg.map").first().screenshot({ path: out("map-reveal-2025-26-d2-5.png") });
});
