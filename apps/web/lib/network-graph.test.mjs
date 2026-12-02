import assert from "node:assert/strict";
import test from "node:test";
import {
  connectionsByPair,
  depthSteps,
  entityHref,
  involvesPerson,
  nodeIndex,
  nodeTypeCounts,
  pathsTouching,
  personCountsByCompany,
  sharedPeopleByCompany,
} from "./network-graph.ts";

const company = (id, registration_number = null) => ({
  id,
  label: id,
  type: "company",
  registration_number,
});
const person = (id, person_ref = null) => ({
  id,
  label: "Same Name",
  type: "person",
  registration_number: null,
  person_ref,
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

// a and b share person p; c shares q with b; p holds two roles at a.
const network = graph(
  [company("a"), company("b"), company("c"), person("p"), person("q")],
  [
    edge("p", "a", "MEMBER_OF_BOARD"),
    edge("p", "a", "Dalībnieks"),
    edge("b", "p", "MEMBER_OF_BOARD"),
    edge("q", "b", "MEMBER_OF_BOARD"),
    edge("q", "c", "MEMBER_OF_BOARD"),
    edge("a", "b"),
  ],
);

test("node counts split companies from people", () => {
  assert.deepEqual(nodeTypeCounts(network), { companies: 3, people: 2 });
});

test("person counts are distinct people per company, in either edge direction", () => {
  const counts = personCountsByCompany(network);
  assert.deepEqual([...counts.get("a")], ["p"]);
  assert.deepEqual([...counts.get("b")].sort(), ["p", "q"]);
  assert.deepEqual([...counts.get("c")], ["q"]);
  assert.equal(counts.has("p"), false);
});

test("connections group edges by unordered endpoint pair", () => {
  const pairs = connectionsByPair(
    [
      edge("p", "a", "MEMBER_OF_BOARD"),
      edge("a", "p", "Dalībnieks"),
      edge("a", "b"),
    ],
    nodeIndex(network),
  );
  assert.deepEqual([...pairs.keys()], ["a|p", "a|b"]);
  assert.equal(pairs.get("a|p").edges.length, 2);
  assert.equal(pairs.get("a|p").source.id, "p");
  assert.equal(pairs.get("a|p").target.id, "a");
});

test("connections skip edges to a node the response lacks", () => {
  const pairs = connectionsByPair(
    [edge("a", "missing"), edge("missing", "b"), edge("a", "b")],
    nodeIndex(network),
  );
  assert.deepEqual([...pairs.keys()], ["a|b"]);
});

test("shared people exclude the selected company and non-company peers", () => {
  const nodes = nodeIndex(network);
  const shared = sharedPeopleByCompany(network, nodes, "a", ["p"]);
  assert.deepEqual([...shared.keys()], ["b"]);
  assert.deepEqual([...shared.get("b")], ["p"]);
  assert.equal(sharedPeopleByCompany(network, nodes, null, []).size, 0);
});

test("shared people skip people and companies the response lacks", () => {
  const partial = graph(
    [company("a"), company("b"), person("p")],
    [edge("ghost", "b"), edge("p", "missing"), edge("p", "b")],
  );
  const shared = sharedPeopleByCompany(partial, nodeIndex(partial), "a", [
    "p",
    "ghost",
  ]);
  assert.deepEqual([...shared.keys()], ["b"]);
  assert.deepEqual([...shared.get("b")], ["p"]);
});

test("both depth buttons step from the loaded level and wait while loading", () => {
  const level = (depth, can_expand) => ({ depth, can_expand });
  assert.deepEqual(depthSteps(level(2, true), false), { lower: 1, higher: 3 });
  assert.deepEqual(depthSteps(level(1, false), false), {
    lower: null,
    higher: null,
  });
  assert.deepEqual(depthSteps(level(3, true), true), {
    lower: null,
    higher: null,
  });
});

test("paths touching a card match either end", () => {
  const paths = [
    { key: "a|b", source: "a", target: "b" },
    { key: "b|c", source: "b", target: "c" },
  ];
  assert.deepEqual(
    pathsTouching(paths, "b").map((p) => p.key),
    ["a|b", "b|c"],
  );
  assert.deepEqual(pathsTouching(paths, null), []);
});

test("person involvement and profile links follow source identifiers", () => {
  const nodes = nodeIndex(network);
  assert.equal(involvesPerson([edge("a", "b")], nodes), false);
  assert.equal(involvesPerson([edge("a", "b"), edge("p", "a")], nodes), true);
  assert.equal(entityHref(company("x", "40003")), "/company/40003");
  assert.equal(entityHref(person("y", "a/b c")), "/person/a%2Fb%20c");
  assert.equal(entityHref(person("y")), null);
});
