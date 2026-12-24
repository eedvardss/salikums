import test from "node:test";
import assert from "node:assert/strict";
import { ownershipLayout } from "../lib/network-layout.ts";

const company = (id) => ({ id, label: id, type: "company" });
const person = (id) => ({ id, label: "Shared display name", type: "person" });
const edge = (source, target, id = source + target) => ({
  id,
  source,
  target,
  label: "Amatpersona",
});

test("people toggle preserves distinct source identities and company-only default", async () => {
  const data = {
    nodes: [company("root"), person("p1"), person("p2")],
    edges: [edge("p1", "root"), edge("p2", "root")],
  };
  const compact = await ownershipLayout(data, "root", 1200);
  const expanded = await ownershipLayout(data, "root", 1200, null, true);
  assert.equal(compact.coords.size, 1);
  assert.equal(expanded.coords.size, 3);
  assert.equal(expanded.paths.length, 2);
});

test("large layout includes every person and role without the original size cap", async () => {
  const people = Array.from({ length: 2000 }, (_, i) => person("p" + i));
  const data = {
    nodes: [company("root"), ...people],
    edges: people.map((p) => edge(p.id, "root")),
  };
  data.edges.push(edge("p0", "root", "another-role"));
  const layout = await ownershipLayout(data, "root", 1200, null, true);
  assert.equal(layout.coords.size, 2001);
  assert.equal(
    layout.paths.reduce((n, p) => n + p.records.length, 0),
    2001,
  );
  assert.equal(
    new Set([...layout.coords.values()].map((p) => `${p.x}:${p.y}`)).size,
    2001,
  );
  for (const path of layout.paths) {
    assert.ok(layout.coords.has(path.source) && layout.coords.has(path.target));
    assert.ok(
      path.points.every((p) => Number.isFinite(p.x) && Number.isFinite(p.y)),
    );
  }
});
