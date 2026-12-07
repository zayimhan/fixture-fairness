// Step 11b screenshots for the design review: docs/design/11b/.
import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

const OUT = fileURLToPath(new URL("../../../docs/design/11b/", import.meta.url));

for (const [w, h] of [
  [1440, 900],
  [1280, 800],
] as const) {
  test(`plan screen ${w}x${h}`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expect(page.getByRole("heading", { name: "Plan", level: 1 })).toBeVisible();
    await expect(page.getByText("Seçili maç")).toBeVisible();
    await page.screenshot({ path: `${OUT}plan-${w}x${h}.png` });
  });
}

test("plan screen with a team selected", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);
  await page.getByRole("button", { name: /^Fenerbahçe, toplam ceza/ }).click();
  await expect(page.getByText("Seçili takım")).toBeVisible();
  const game = page.getByRole("button", { name: /^Fenerbahçe, 12\. hafta/ });
  await game.hover();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await page.screenshot({ path: `${OUT}plan-team-selected-1440x900.png` });
});
