import assert from "node:assert/strict";
import test from "node:test";
import {
  DEFAULT_EXPORT_LIMIT,
  attachmentName,
  companies,
  exportBlock,
  exportError,
  exportPath,
  exportProgress,
  lineFeeds,
} from "./discovery-export.ts";

test("export keeps the applied filters and sort but drops list paging", () => {
  assert.equal(exportPath(""), "/api/v1/discovery.csv");
  assert.equal(
    exportPath("industry=62&location=R%C4%ABga&sort=wage&offset=250&limit=25"),
    "/api/v1/discovery.csv?industry=62&location=R%C4%ABga&sort=wage",
  );
});

test("export is explained when unknown, empty or above the cap", () => {
  assert.match(exportBlock(null), /ielādējas/);
  assert.match(exportBlock(0), /nav uzņēmumu/);
  assert.equal(exportBlock(1), "");
  assert.equal(exportBlock(DEFAULT_EXPORT_LIMIT), "");
  const refused = exportBlock(221015, 50000);
  assert.match(refused, /50\s000/);
  assert.match(refused, /221\s015 uzņēmumi/);
  assert.equal(exportBlock(60000, 100000), "");
});

test("counts use Latvian singular and plural forms", () => {
  assert.equal(companies(1), "1 uzņēmums");
  assert.equal(companies(21), "21 uzņēmums");
  assert.equal(companies(11), "11 uzņēmumi");
  assert.match(companies(43911), /^43\s911 uzņēmumi$/);
});

test("progress uses the genitive after 'no'", () => {
  assert.match(exportProgress(11852, 43911), /^11\s852 no 43\s911 uzņēmumiem$/);
  assert.equal(exportProgress(0, 1), "0 no 1 uzņēmuma");
});

test("only a safe CSV attachment name is used", () => {
  assert.equal(
    attachmentName(
      'attachment; filename="uznemumu-atlase-2025-dati-2026-09-20.csv"',
    ),
    "uznemumu-atlase-2025-dati-2026-09-20.csv",
  );
  assert.equal(attachmentName(null), "uznemumu-atlase.csv");
  assert.equal(
    attachmentName('attachment; filename="../evil.exe"'),
    "uznemumu-atlase.csv",
  );
});

test("line feeds are counted per received chunk", () => {
  const bytes = new TextEncoder().encode('a,b\r\n1,"Rīga"\r\n2,x\r\n');
  assert.equal(lineFeeds(bytes), 3);
  assert.equal(lineFeeds(new Uint8Array()), 0);
});

test("API refusal details are shown verbatim, otherwise a generic message", () => {
  assert.equal(
    exportError(422, { detail: "Atlasē ir 60 000 uzņēmumi." }),
    "Atlasē ir 60 000 uzņēmumi.",
  );
  assert.match(exportError(422, { detail: [{ loc: ["query"] }] }), /filtrus/);
  assert.match(exportError(500, null), /Mēģini vēlreiz/);
});
