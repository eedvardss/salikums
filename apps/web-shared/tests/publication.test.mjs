import { test } from "node:test";
import assert from "node:assert/strict";
import { personsPublished } from "../lib/publication.ts";

test("everything is published in local development", () => {
  assert.equal(personsPublished({}), true);
  assert.equal(personsPublished({ ATLAS_PUBLIC_MODE: " FALSE " }), true);
  assert.equal(personsPublished({ ATLAS_PUBLIC_MODE: "off" }), true);
});

test("a public deployment is company-only until persons are approved", () => {
  const publicMode = { ATLAS_PUBLIC_MODE: "true" };
  assert.equal(personsPublished(publicMode), false);
  for (const value of ["", "false", "1", "yes"])
    assert.equal(
      personsPublished({
        ...publicMode,
        ATLAS_PERSON_PUBLICATION_APPROVED: value,
      }),
      false,
    );
  assert.equal(
    personsPublished({
      ...publicMode,
      ATLAS_PERSON_PUBLICATION_APPROVED: " TRUE ",
    }),
    true,
  );
});

test("a malformed mode never publishes persons", () => {
  assert.equal(
    personsPublished({
      ATLAS_PUBLIC_MODE: "production",
      ATLAS_PERSON_PUBLICATION_APPROVED: "true",
    }),
    false,
  );
});
