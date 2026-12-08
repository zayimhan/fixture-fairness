// Smoke test of the four screens against the real API (Vite dev server → FastAPI):
// the numbers are those of the library (tests/test_app.py, EXPERIMENTS E7).
import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/sezon");
  await page.evaluate(() => localStorage.clear()); // start from the default example (2025-26)
});

test("season: valid example, an issue next to its field, reload an example", async ({ page }) => {
  await page.goto("/sezon");
  await expect(page.getByText("Sezon geçerli.")).toBeVisible();
  const stadium = page.getByRole("textbox", { name: "Stadyum: Galatasaray" });
  await stadium.fill("");
  await expect(stadium).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("1 hata: plan çalışmaz.")).toBeVisible();
  await page.getByRole("link", { name: "Plan" }).click();
  await expect(page.getByText(/Sezon dosyasında hata var/)).toBeVisible();
  await page.getByRole("link", { name: "Sezon ekranına git" }).click();
  await page.getByRole("button", { name: "Örneği yükle" }).click();
  await expect(page.getByText("Sezon geçerli.")).toBeVisible();
});

test("plan: 2025-26, D2 draw 5", async ({ page }) => {
  await page.goto("/plan");
  await expect(page.locator(".summary")).toHaveText(
    "En yorgun takımın cezası 2 puan; toplam 6 puan, 4 takım ceza aldı. Seri sayısı 16 (cezaya dahil değil).",
  );
  await page.getByRole("button", { name: /^Fenerbahçe, toplam ceza 2 puan/ }).click();
  await expect(page.getByRole("heading", { name: "Seçili takım" })).toBeVisible();
  await page.getByRole("button", { name: "Sonraki hafta" }).click();
  await expect(page.getByText(/^2\. hafta/)).toBeVisible();
});

test("calendar: the UEFA reveal of 2025-26 (3 / 8 → 2 / 7 with 3 moves)", async ({ page }) => {
  await page.goto("/takvim");
  await page.getByRole("button", { name: "Gerçek günleri aç" }).click();
  const table = page.locator("table.compare");
  await expect(table).toBeVisible();
  const row = (name: string) => table.getByRole("row", { name: new RegExp(`^${name}`) });
  await expect(row("En yorgun takımın cezası")).toHaveText(/2\s*3\s*2$/);
  await expect(row("Toplam ceza")).toHaveText(/6\s*8\s*7$/);
  await expect(row("Değişen maç")).toHaveText(/0\s*3$/);
  await expect(page.locator("svg.map .mark.moved")).toHaveCount(6); // 3 games × 2 teams (not the legend)
});

test("real: the real fixture vs the same pairings", async ({ page }) => {
  await page.goto("/gercek");
  await page.getByRole("spinbutton", { name: "Kura sayısı" }).fill("2");
  await page.getByRole("button", { name: "Karşılaştır" }).click();
  await expect(page.getByRole("heading", { name: "Fikstürler" })).toBeVisible();
  await expect(page.getByRole("row", { name: /^Gerçek TFF fikstürü/ })).toBeVisible();
  await page.getByRole("radio", { name: "C1", exact: true }).click();
  await expect(page.getByRole("heading", { name: /adil maç günleri \(C1\)/ })).toBeVisible();
});
