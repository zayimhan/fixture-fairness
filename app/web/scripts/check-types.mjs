// Fails if src/api/schema.d.ts is not what openapi-typescript generates from
// openapi.json (which `python -m app.server.openapi --check` keeps in sync with the
// server). Run `npm run gen:types` to update it.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "ff-types-"));
const fresh = join(dir, "schema.d.ts");
try {
  execFileSync(
    process.execPath,
    ["node_modules/openapi-typescript/bin/cli.js", "openapi.json", "--output", fresh],
    { stdio: "pipe" },
  );
  const normalise = (s) => s.replace(/\r\n/g, "\n");
  const current = normalise(readFileSync("src/api/schema.d.ts", "utf8"));
  if (normalise(readFileSync(fresh, "utf8")) !== current) {
    console.error("src/api/schema.d.ts is stale: run `npm run gen:types`");
    process.exit(1);
  }
  console.log("API types are up to date");
} finally {
  rmSync(dir, { recursive: true, force: true });
}
