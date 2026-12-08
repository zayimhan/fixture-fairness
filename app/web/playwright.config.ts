import { defineConfig } from "@playwright/test";

// The client is served by Vite (dev mode), which forwards /api to the FastAPI server on
// :8000; both are started here (or reused if already running). Run from app/web with the
// project's Python environment active (`python` must import fixture_opt). API_PORT runs
// the tests against an API server on another port (e.g. while one of your own is on
// :8000).
const apiPort = process.env.API_PORT ?? "8000";

export default defineConfig({
  testDir: "e2e",
  timeout: 180_000,
  expect: { timeout: 120_000 },
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5173", colorScheme: "light", locale: "tr-TR" },
  webServer: [
    {
      command: `python -m app.server --no-browser --port ${apiPort}`,
      cwd: "../..",
      url: `http://127.0.0.1:${apiPort}/api/health`,
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      command: "npx vite --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      env: { API_PORT: apiPort },
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
  projects: [
    {
      name: "chromium",
      // greyscale text antialiasing: LCD subpixel fringes make grey digits look red
      use: { browserName: "chromium", launchOptions: { args: ["--disable-lcd-text"] } },
    },
  ],
});
