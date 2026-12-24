import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { personSourceTitle } from "../lib/person.ts";

const service = readFileSync(
  path.resolve(
    import.meta.dirname,
    "../../../backend/atlas/persons/service.py",
  ),
  "utf8",
);

test("every register a person's page can link to has its own title", () => {
  const extra = /SOURCE_TABLES = \(\*PERSON_TABLES, (.+)\)/.exec(service);
  assert.ok(extra, "SOURCE_TABLES not found in the backend");
  const names = [
    "officers",
    "members",
    "stockholders",
    "beneficial_owners",
    ...[...extra[1].matchAll(/"(\w+)"/g)].map(([, name]) => name),
  ];
  const titles = names.map(personSourceTitle);
  assert.ok(names.length > 4);
  assert.equal(new Set(titles).size, names.length);
  assert.ok(!titles.includes(personSourceTitle("a register added later")));
});

test("a register without a title still gets link text", () => {
  assert.equal(personSourceTitle("something_new"), "Uzņēmumu reģistra dati");
});
