import assert from "node:assert/strict";
import test from "node:test";
import { contractFigures } from "../lib/procurement.ts";

test("a contract and its amendments count once, at the latest current value", () => {
  const rows = [
    {
      Noslegta_liguma_dok_ID: "1",
      Saistita_liguma_ID: "",
      Liguma_dok_noslegsanas_datums: "01.02.2024",
      Aktuala_liguma_summa: "100",
      Aktuala_liguma_summas_valuta: "EUR",
    },
    {
      Noslegta_liguma_dok_ID: "2",
      Saistita_liguma_ID: "1",
      Liguma_dok_noslegsanas_datums: "01.06.2024",
      Aktuala_liguma_summa: "120",
      Aktuala_liguma_summas_valuta: "EUR",
    },
    {
      Noslegta_liguma_dok_ID: "3",
      Saistita_liguma_ID: "",
      Liguma_dok_noslegsanas_datums: "01.03.2025",
      Aktuala_liguma_summa: "50",
      Aktuala_liguma_summas_valuta: "EUR",
    },
    {
      Noslegta_liguma_dok_ID: "4",
      Saistita_liguma_ID: "",
      Liguma_dok_noslegsanas_datums: "01.03.2025",
      Aktuala_liguma_summa: "999",
      Aktuala_liguma_summas_valuta: "USD",
    },
  ];
  assert.deepEqual(contractFigures(rows), {
    count: 3,
    documents: 4,
    sum: 170,
    priced: 2,
  });
});

test("a document found from both parties is shown once with both", async () => {
  const { mergeDocumentRows, contractParties } =
    await import("../lib/procurement.ts");
  const base = { document_id: "D1", amount: 100, buyer: null, supplier: null };
  const rows = [
    {
      ...base,
      id: "a",
      role: "supplier",
      company: { registration_number: "1", name: "Piegādātājs" },
    },
    {
      ...base,
      id: "b",
      role: "buyer",
      company: { registration_number: "2", name: "Pasūtītājs" },
    },
    {
      ...base,
      id: "c",
      role: "buyer",
      document_id: "D2",
      company: { registration_number: "2", name: "Pasūtītājs" },
    },
  ];
  const merged = mergeDocumentRows(rows);
  assert.equal(merged.length, 2);
  assert.deepEqual(contractParties(merged[0]), {
    buyer: { registration_number: "2", name: "Pasūtītājs" },
    supplier: { registration_number: "1", name: "Piegādātājs" },
  });
});
