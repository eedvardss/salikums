import assert from "node:assert/strict";
import test from "node:test";
import {
  contractAmount,
  contractEventId,
  contractFacts,
  contractHref,
  documentAmount,
} from "./contracts.ts";

const document = {
  id: "row-1",
  history_reference: "",
  document_id: "12",
  related_document_id: "7",
  lot_number: "2",
  lot_title: "Paraugs",
  signed_on: "2026-01-05",
  published_on: null,
  starts_on: "2026-02-01",
  ends_on: "2026-03-01",
  amount: 1500,
  currency: "EUR",
  initial_amount: 1000,
  initial_currency: null,
};

test("a document links to its history, or to itself without one", () => {
  assert.equal(contractHref(document), "/procurement/contracts/row-1");
  assert.equal(
    contractHref({ ...document, history_reference: "a:b" }),
    "/procurement/contracts/a%3Ab",
  );
});

test("fields keep their published form; an amount without a currency is left out", () => {
  const facts = Object.fromEntries(contractFacts(document));
  assert.equal(facts["Daļa"], "2 · Paraugs");
  assert.equal(facts["Parakstīts"], "05.01.2026.");
  assert.equal(facts["Izpildes periods"], "01.02.2026. – 01.03.2026.");
  assert.equal(facts["Publicēts"], null);
  assert.equal(facts["Sākotnējā summa"], null);
});

test("amounts say when they or their currency are missing", () => {
  assert.equal(contractAmount({ ...document, amount: null }), null);
  assert.equal(documentAmount(null, null), "Nav norādīta");
  assert.match(documentAmount(5, null), /valūta nav norādīta$/);
});

test("a document names the one it changes, but never itself", () => {
  assert.equal(contractEventId(document), "ID 12 · saistīts ar 7");
  assert.equal(
    contractEventId({ ...document, related_document_id: "12" }),
    "ID 12",
  );
});
