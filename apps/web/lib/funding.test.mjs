import assert from "node:assert/strict";
import test from "node:test";
import {
  roleLabels,
  sourceEntityName,
  unlinkedParticipants,
} from "./funding.ts";

const item = { identifier: "90000000002", name: "Fixture", roles: ["partner"] };

test("unlinked organisations stay unknown before they are imported", () => {
  assert.equal(unlinkedParticipants({}), null);
  assert.equal(
    unlinkedParticipants({
      unlinked_participants: null,
      unlinked_participants_total: null,
    }),
    null,
  );
});

test("an imported empty list is a known empty result", () => {
  assert.deepEqual(
    unlinkedParticipants({
      unlinked_participants: [],
      unlinked_participants_total: 0,
    }),
    { items: [], total: 0, hidden: 0 },
  );
});

test("capped lists report how many organisations remain in the source", () => {
  assert.deepEqual(
    unlinkedParticipants({
      unlinked_participants: [item],
      unlinked_participants_total: 3,
    }),
    { items: [item], total: 3, hidden: 2 },
  );
  // A total smaller than the shown list never yields a negative remainder.
  assert.equal(
    unlinkedParticipants({
      unlinked_participants: [item, item],
      unlinked_participants_total: 1,
    }).hidden,
    0,
  );
});

test("the published name is shown verbatim and a missing one is labelled", () => {
  assert.equal(
    sourceEntityName({ identifier: "1", name: "RĪGAS  SKOLA" }),
    "RĪGAS  SKOLA",
  );
  for (const name of [null, " "]) {
    assert.equal(
      sourceEntityName({ identifier: "1", name }),
      "Nosaukums avotā nav norādīts",
    );
  }
});

test("roles use the funding role labels and keep unknown values", () => {
  assert.equal(roleLabels(["recipient", "partner"]), "Saņēmējs · Partneris");
  assert.equal(roleLabels(["other"]), "other");
});
