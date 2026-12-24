import assert from "node:assert/strict";
import test from "node:test";
import { PLANNING_PALETTES } from "./map-planning-colors.ts";

// Evaluates the palette's ["case", [==, [slice, code, 0, n], prefix], colour, …, fallback].
function restrictionColor(code) {
  const [, ...rest] = PLANNING_PALETTES.restrictions.expression;
  for (let i = 0; i + 1 < rest.length; i += 2) {
    const [, [, , , length], prefix] = rest[i];
    if (code.slice(0, length) === prefix) return rest[i + 1];
  }
  return rest.at(-1);
}
const legend = (kind) => Object.fromEntries(PLANNING_PALETTES[kind].legend);

test("encumbrance codes fall into their classifier family", () => {
  const colours = legend("restrictions");
  assert.equal(
    restrictionColor("7311020400"),
    colours["Applūstošās teritorijas"],
  );
  assert.equal(
    restrictionColor("7311020104"),
    colours["Ūdeņu un krasta aizsargjoslas"],
  );
  assert.equal(restrictionColor("7312050602"), colours["Inženiertīkli"]);
  assert.equal(restrictionColor("7312030303"), colours["Ceļi un dzelzceļš"]);
  assert.equal(restrictionColor("7314010104"), colours["Kultūras mantojums"]);
  assert.equal(
    restrictionColor("7316080100"),
    colours["Sanitārās zonas (kapsētas, atkritumi)"],
  );
  assert.equal(restrictionColor("7316010100"), colours["Citi apgrūtinājumi"]);
});

test("special-condition groups have distinct colours and a fallback", () => {
  const [, , ...pairs] = PLANNING_PALETTES.specialConditions.expression;
  const colours = pairs.filter((_, i) => i % 2 === 1);
  assert.equal(new Set(colours).size, colours.length);
  assert.equal(PLANNING_PALETTES.specialConditions.legend.length, 8);
});
