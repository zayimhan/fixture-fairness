import { defineConfig } from "@playwright/test";

// The client is served by Vite; the static Plan screen of 11b needs no API server.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  use: { baseURL: "http://127.0.0.1:5173", colorScheme: "light", locale: "tr-TR" },
  webServer: {
    command: "npx vite --host 127.0.0.1 --port 5173 --strictPort",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
  projects: [
    {
      name: "chromium",
      // greyscale text antialiasing: LCD subpixel fringes make grey digits look red
      use: { browserName: "chromium", launchOptions: { args: ["--disable-lcd-text"] } },
    },
  ],
});
