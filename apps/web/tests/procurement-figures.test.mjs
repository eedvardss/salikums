import assert from "node:assert/strict";
import test from "node:test";
import { contractFigures } from "../lib/procurement.ts";

test("a contract and its amendments count once, at the latest current value", () => {
  const rows = [
    { Noslegta_liguma_dok_ID: "1", Saistita_liguma_ID: "", Liguma_dok_noslegsanas_datums: "01.02.2024", Aktuala_liguma_summa: "100", Aktuala_liguma_summas_valuta: "EUR" },
    { Noslegta_liguma_dok_ID: "2", Saistita_liguma_ID: "1", Liguma_dok_noslegsanas_datums: "01.06.2024", Aktuala_liguma_summa: "120", Aktuala_liguma_summas_valuta: "EUR" },
    { Noslegta_liguma_dok_ID: "3", Saistita_liguma_ID: "", Liguma_dok_noslegsanas_datums: "01.03.2025", Aktuala_liguma_summa: "50", Aktuala_liguma_summas_valuta: "EUR" },
    { Noslegta_liguma_dok_ID: "4", Saistita_liguma_ID: "", Liguma_dok_noslegsanas_datums: "01.03.2025", Aktuala_liguma_summa: "999", Aktuala_liguma_summas_valuta: "USD" },
  ];
  assert.deepEqual(contractFigures(rows), { count: 3, documents: 4, sum: 170, priced: 2 });
});
