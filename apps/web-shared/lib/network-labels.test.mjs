import assert from "node:assert/strict";
import test from "node:test";
import {
  expandDepthTitle,
  networkSummary,
  nodeTitle,
  personCount,
  roleList,
  uniqueRoleList,
  zoomPercent,
} from "./network-labels.ts";

const edge = (label) => ({
  id: label,
  source: "a",
  target: "b",
  label,
  since: null,
});

test("counts use Latvian singular for 1, 21 and plural for 11", () => {
  assert.equal(personCount(1), "1 persona");
  assert.equal(personCount(11), "11 personas");
  assert.equal(
    networkSummary({ companies: 21, people: 2 }),
    "21 uzņēmums · 2 personas",
  );
});

test("company titles drop the legal-form wrapper, people keep their name", () => {
  const node = (type, label) => ({
    id: label,
    label,
    type,
    registration_number: null,
  });
  assert.equal(nodeTitle(node("company", 'SIA "Koks"')), "Koks");
  assert.equal(nodeTitle(node("person", 'Jānis "Koks"')), 'Jānis "Koks"');
});

test("role lists translate codes; the unique list drops repeats in order", () => {
  const edges = [
    edge("MEMBER_OF_BOARD"),
    edge("Dalībnieks"),
    edge("BOARD_MEMBER"),
  ];
  assert.equal(
    roleList(edges),
    "Valdes loceklis · Dalībnieks · Valdes loceklis",
  );
  assert.equal(uniqueRoleList(edges), "Valdes loceklis · Dalībnieks");
});

test("expand button title explains why expansion is unavailable", () => {
  assert.equal(
    expandDepthTitle({ can_expand: true, truncated: true }),
    "Pievienot nākamo saistību līmeni",
  );
  assert.equal(
    expandDepthTitle({ can_expand: false, truncated: true }),
    "Sasniegts grafika apjoma ierobežojums",
  );
  assert.equal(
    expandDepthTitle({ can_expand: false, truncated: false }),
    "Šajā līmenī nav pieejama tālāka izvēršana",
  );
});

test("zoom percent shows decimals only when far zoomed out", () => {
  assert.equal(zoomPercent(1), "100");
  assert.equal(zoomPercent(0.857), "86");
  assert.equal(zoomPercent(0.05), "5.0");
  assert.equal(zoomPercent(0.0002), "0.02");
});
