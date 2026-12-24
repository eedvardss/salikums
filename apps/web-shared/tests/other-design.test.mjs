import assert from "node:assert/strict";
import { globSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { otherDesignAddress, pagesOfOneDesign } from "../lib/other-design.ts";

const site = "https://other.example.com/";

test("the same page opens with its filters and position", () => {
  assert.equal(
    otherDesignAddress(site, {
      pathname: "/companies",
      search: "?q=maize",
      hash: "#details",
    }),
    "https://other.example.com/companies?q=maize#details",
  );
  assert.equal(
    otherDesignAddress(site, { pathname: "/" }),
    "https://other.example.com/",
  );
});

test("a page the other design lacks leads to the nearest one", () => {
  const exceptions = [{ page: "/guide/[topic]", nearest: "/sources" }];
  const open = (pathname) =>
    otherDesignAddress(site, { pathname, search: "?part=2" }, exceptions);
  assert.equal(open("/guide/maps"), "https://other.example.com/sources");
  assert.equal(open("/guide"), "https://other.example.com/guide?part=2");
});

test("every page exists in both designs or is listed as an exception", () => {
  const pages = (app) =>
    globSync("**/page.tsx", {
      cwd: path.resolve(import.meta.dirname, "../..", app, "app"),
    }).map((file) => `/${path.dirname(file)}`.replace("/.", "/"));
  const original = new Set(pages("web"));
  const darbgalds = new Set(pages("web-darbgalds"));
  assert.ok(original.size > 20);
  const inOneOnly = [...original.symmetricDifference(darbgalds)].sort();
  assert.deepEqual(inOneOnly, pagesOfOneDesign.map(({ page }) => page).sort());
});
