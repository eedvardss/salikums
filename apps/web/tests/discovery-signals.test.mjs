import test from "node:test";
import assert from "node:assert/strict";
import { signalValue, signalDescription } from "../lib/discovery-signals.ts";

test("shared discovery links retain true/false boolean meaning", () => {
  for (const value of ["1", "true", "TRUE", "on", "yes"])
    assert.equal(signalValue(value), "1");
  for (const value of [null, "", "0", "false", "off", "no", "anything"])
    assert.equal(signalValue(value), "");
});

test("growth descriptions disclose exact selected periods and UR employee basis", () => {
  assert.match(signalDescription("profitable_3y", 2025), /2023\.–2025/);
  assert.match(
    signalDescription("turnover_growing", 2024),
    /2024\. gadā pret 2023/,
  );
  assert.match(
    signalDescription("employees_growing", 2025),
    /Tie nav jaunākie VID dati/,
  );
  assert.match(
    signalDescription("margin_falling", 2025),
    /abu gadu apgrozījums ir pozitīvs/,
  );
  assert.match(
    signalDescription("profitable_3y", null),
    /izvēlētā un divu iepriekšējo/,
  );
});
