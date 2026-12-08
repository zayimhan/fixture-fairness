/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev mode: `npm run dev` serves the client on :5173 and forwards /api to the FastAPI
// server (`python -m app.server --no-browser`, :8000). `npm run build` writes dist/,
// which `python -m app.server` serves at /. API_PORT selects another API server (tests).
const api = `http://127.0.0.1:${process.env.API_PORT ?? "8000"}`;

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": api },
  },
  build: { outDir: "dist", emptyOutDir: true },
  // unit tests of the data transforms (`npm test`); e2e/ belongs to Playwright
  test: { include: ["src/**/*.test.ts"], environment: "node" },
});
