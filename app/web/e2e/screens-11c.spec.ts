// Step 11c screenshots of the four screens wired to the API: docs/design/11c/.
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";
import { fileURLToPath } from "node:url";

const OUT = fileURLToPath(new URL("../../../docs/design/11c/", import.meta.url));

async function open(page: Page, path: string) {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(path);
  await page.evaluate(() => document.fonts.ready);
}

test("plan", async ({ page }) => {
  await open(page, "/plan");
  await expect(page.getByText("En yorgun takımın cezası")).toBeVisible();
  await page.screenshot({ path: `${OUT}plan-1440x900.png` });
  await page.screenshot({ path: `${OUT}plan-full.png`, fullPage: true });
});

test("season", async ({ page }) => {
  await open(page, "/sezon");
  await expect(page.getByText("Sezon geçerli.")).toBeVisible();
  await page.screenshot({ path: `${OUT}season-1440x900.png` });
  // an issue next to its field
  await page.getByRole("textbox", { name: "Stadyum: Galatasaray" }).fill("");
  await expect(page.getByText(/^Hata:/).first()).toBeVisible();
  await page.getByRole("textbox", { name: "Stadyum: Galatasaray" }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${OUT}season-issue-1440x900.png` });
  await page.getByRole("button", { name: "Örneği yükle" }).click();
  await expect(page.getByText("Sezon geçerli.")).toBeVisible();
});

test("calendar: reveal", async ({ page }) => {
  await open(page, "/takvim");
  await page.getByRole("button", { name: "Gerçek günleri aç" }).click();
  await expect(page.getByRole("heading", { name: "Karşılaştırma" })).toBeVisible();
  await page.waitForTimeout(2500); // moved games finish travelling
  await page.screenshot({ path: `${OUT}calendar-reveal-1440x900.png` });
  await page.screenshot({ path: `${OUT}calendar-reveal-full.png`, fullPage: true });
});

test("calendar: move one game", async ({ page }) => {
  await open(page, "/takvim");
  await page.getByRole("tab", { name: "Bir Avrupa maçını taşı" }).click();
  await expect(page.getByRole("button", { name: "Yeniden planla" })).toBeEnabled();
  await page.getByRole("button", { name: "Yeniden planla" }).click();
  await expect(page.getByRole("heading", { name: "Karşılaştırma" })).toBeVisible();
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${OUT}calendar-move-full.png`, fullPage: true });
});

test("real", async ({ page }) => {
  await open(page, "/gercek");
  await page.getByRole("spinbutton", { name: "Kura sayısı" }).fill("5");
  await page.getByRole("button", { name: "Karşılaştır" }).click();
  await expect(page.getByRole("heading", { name: "Fikstürler" })).toBeVisible();
  await page.screenshot({ path: `${OUT}real-1440x900.png` });
  await page.screenshot({ path: `${OUT}real-full.png`, fullPage: true });
});
