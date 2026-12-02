import test from "node:test";
import assert from "node:assert/strict";
import {
  ownershipLayout,
  companyPeople,
  CARD_WIDTH,
  CARD_HEIGHT,
  EXPANDED_CARD_MAX_HEIGHT,
  expandedCardHeight,
  layoutDirection,
  layoutFitsWidth,
} from "../lib/network-layout.ts";
const company = (id) => ({
  id,
  label: id,
  type: "company",
  registration_number: null,
});
const person = (id) => ({
  id,
  label: "Same Name",
  type: "person",
  person_ref: id,
  registration_number: null,
});
const edge = (source, target, label = "Dalībnieks") => ({
  id: `${source}:${target}:${label}`,
  source,
  target,
  label,
  since: null,
});
const graph = (nodes, edges) => ({
  nodes,
  edges,
  depth: 1,
  max_depth: 4,
  can_expand: false,
  truncated: false,
  notes: [],
});
function noOverlaps(layout) {
  const points = [...layout.coords.values()];
  for (const [i, a] of points.entries()) {
    assert.ok(Number.isFinite(a.x) && Number.isFinite(a.y));
    assert.ok(
      a.x >= 0 &&
        a.y >= 0 &&
        a.x + CARD_WIDTH <= layout.width &&
        a.y + CARD_HEIGHT <= layout.height,
    );
    for (const b of points.slice(i + 1))
      assert.ok(
        Math.abs(a.x - b.x) >= CARD_WIDTH || Math.abs(a.y - b.y) >= CARD_HEIGHT,
      );
  }
}
test("multiple owners and holdings are ranked by explicit direction", async () => {
  const layout = await ownershipLayout(
    graph(["owner1", "owner2", "root", "child", "grandchild"].map(company), [
      edge("owner1", "root"),
      edge("owner2", "root"),
      edge("root", "child"),
      edge("child", "grandchild"),
      edge("owner1", "grandchild"),
    ]),
    "root",
  );
  assert.equal(layout.paths.length, 5);
  for (const p of layout.paths)
    assert.ok(layout.coords.get(p.source).x < layout.coords.get(p.target).x);
  noOverlaps(layout);
});
test("a common officer does not manufacture company ownership", async () => {
  const layout = await ownershipLayout(
    graph(
      [company("a"), company("b"), person("p")],
      [edge("p", "a", "Amatpersona"), edge("p", "b", "Amatpersona")],
    ),
    "a",
  );
  assert.equal(layout.paths.length, 0);
  assert.equal(layout.companies.length, 2);
  assert.equal(layout.sections.length, 1);
  noOverlaps(layout);
});
test("ownership cycles terminate and retain all companies and edges", async () => {
  const layout = await ownershipLayout(
    graph(["a", "b", "c"].map(company), [
      edge("a", "b"),
      edge("b", "a"),
      edge("b", "c"),
    ]),
    "a",
  );
  assert.equal(layout.paths.length, 3);
  assert.equal(layout.coords.size, 3);
  assert.ok(layout.paths.every((p) => p.points.length >= 2));
  noOverlaps(layout);
});
test("people group by identity and preserve multiple roles and same-name records", async () => {
  const data = graph(
    [company("a"), person("p1"), person("p2")],
    [edge("p1", "a"), edge("p1", "a", "Amatpersona"), edge("p2", "a")],
  );
  const people = companyPeople(data, "a");
  assert.equal(people.length, 2);
  assert.equal(people.find((p) => p.node.id === "p1").edges.length, 2);
});
test("large branched network stays collision-free and deterministic", async () => {
  const nodes = Array.from({ length: 120 }, (_, i) => company(String(i)));
  const edges = nodes
    .slice(1)
    .map((n, i) => edge(String(Math.floor(i / 5)), n.id));
  const data = graph(nodes, edges),
    layout = await ownershipLayout(data, "0");
  noOverlaps(layout);
  assert.deepEqual(
    layout,
    await ownershipLayout(
      graph([...nodes].reverse(), [...edges].reverse()),
      "0",
    ),
  );
});

test("two-company chain fits a narrow viewport and keeps ownership direction", async () => {
  const layout = await ownershipLayout(
    graph([company("owner"), company("root")], [edge("owner", "root")]),
    "root",
    354,
  );
  assert.ok(layout.width <= 354);
  assert.ok(layout.coords.get("owner").y < layout.coords.get("root").y);
  noOverlaps(layout);
});

function routesAvoidCards(layout, expanded = null, expandedHeight = 340) {
  for (const path of layout.paths) {
    for (const [i, a] of path.points.entries()) {
      const b = path.points[i + 1];
      if (!b) continue;
      assert.ok(a.x === b.x || a.y === b.y, "connector is orthogonal");
      for (const [id, card] of layout.coords) {
        if (id === path.source || id === path.target) continue;
        const height = id === expanded ? expandedHeight : CARD_HEIGHT;
        const crosses =
          a.x === b.x
            ? a.x > card.x &&
              a.x < card.x + CARD_WIDTH &&
              Math.max(a.y, b.y) > card.y &&
              Math.min(a.y, b.y) < card.y + height
            : a.y > card.y &&
              a.y < card.y + height &&
              Math.max(a.x, b.x) > card.x &&
              Math.min(a.x, b.x) < card.x + CARD_WIDTH;
        assert.equal(
          crosses,
          false,
          `${path.key} crosses unrelated card ${id}`,
        );
      }
    }
  }
}
test("long links route around intermediate cards, including expanded details", async () => {
  const data = graph(["a", "b", "c", "d", "e"].map(company), [
    edge("a", "b"),
    edge("b", "c"),
    edge("c", "d"),
    edge("a", "d"),
    edge("b", "e"),
  ]);
  for (const expanded of [null, "b"]) {
    const layout = await ownershipLayout(data, "b", 1200, expanded);
    routesAvoidCards(
      layout,
      expanded,
      expanded ? expandedCardHeight(data, expanded) : CARD_HEIGHT,
    );
    for (const [id, a] of layout.coords)
      for (const [other, b] of layout.coords) {
        if (id === other) continue;
        assert.ok(
          a.x + CARD_WIDTH <= b.x ||
            b.x + CARD_WIDTH <= a.x ||
            a.y +
              (id === expanded ? expandedCardHeight(data, id) : CARD_HEIGHT) <=
              b.y ||
            b.y +
              (other === expanded
                ? expandedCardHeight(data, other)
                : CARD_HEIGHT) <=
              a.y,
        );
      }
  }
});

test("a two-card layout records its direction and needs redoing across the narrow width", async () => {
  const pair = graph(
    [company("owner"), company("root")],
    [edge("owner", "root")],
  );
  const narrow = await ownershipLayout(pair, "root", 354);
  const wide = await ownershipLayout(pair, "root", 1200);
  assert.equal(narrow.direction, "DOWN");
  assert.equal(wide.direction, "RIGHT");
  assert.equal(layoutFitsWidth(narrow, 500), true);
  assert.equal(layoutFitsWidth(narrow, 900), false);
  assert.equal(layoutFitsWidth(wide, 900), true);
  assert.equal(layoutFitsWidth(wide, 500), false);
});

test("only two-card graphs depend on the canvas width", () => {
  assert.equal(layoutDirection(300, 2), "DOWN");
  assert.equal(layoutDirection(600, 2), "RIGHT");
  assert.equal(layoutDirection(300, 3), "RIGHT");
  assert.equal(layoutDirection(Infinity, 2), "RIGHT");
});

test("an edge to a node the response lacks is left out of the layout", async () => {
  const layout = await ownershipLayout(
    graph(
      [company("root"), company("owner"), person("p")],
      [edge("owner", "root"), edge("p", "ghost", "MEMBER_OF_BOARD")],
    ),
    "root",
    1200,
    null,
    true,
  );
  assert.deepEqual(
    layout.paths.map((path) => path.key),
    ["owner|root"],
  );
});

test("expanded cards are capped at the shared maximum height", () => {
  const people = Array.from({ length: 30 }, (_, i) => person(`p${i}`));
  const data = graph(
    [company("root"), ...people],
    people.map((p) => edge(p.id, "root", "MEMBER_OF_BOARD")),
  );
  assert.equal(expandedCardHeight(data, "root"), EXPANDED_CARD_MAX_HEIGHT);
});
