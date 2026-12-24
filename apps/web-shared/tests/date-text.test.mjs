import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { date } from "../lib/format.ts";
import { formatDate } from "../lib/map-format.ts";

const apps = path.resolve(import.meta.dirname, "../..");
/** `{date(…)}.` in markup or in a template string, also across a line break. */
const secondFullStop =
  /\b(?:date|formatDate)\((?:[^()]|\([^()]*\))*\)\s*\}(?:\{" "\})?\s*\.(?!\w)/;

test("a formatted date brings its own full stop", () => {
  assert.equal(date("2026-12-24T10:00:00Z"), "24.12.2026.");
  assert.equal(formatDate("2026-12-24"), "24.12.2026.");
});

test("no text adds a second full stop after a date", () => {
  assert.match("Kopija: {date(data.snapshot_at)}. Tālāk", secondFullStop);
  assert.match('{formatDate(iso(value), "")}\n  . Tālāk', secondFullStop);
  const files = globSync(
    "{web,web-darbgalds,web-shared}/{app,components,lib}/**/*.{ts,tsx}",
    { cwd: apps },
  );
  assert.ok(files.length > 300);
  const found = files.flatMap((file) =>
    [
      ...readFileSync(path.join(apps, file), "utf8").matchAll(
        new RegExp(secondFullStop, "g"),
      ),
    ].map(([text]) => `${file}: ${text}`),
  );
  assert.deepEqual(found, []);
});
