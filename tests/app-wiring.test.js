import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

test("primary analysis action uses imported historical bars, not synthetic demo candles", () => {
  const app = readFileSync(new URL("../src/app.js", import.meta.url), "utf8");
  assert.match(app, /addEventListener\("click", analyzeImportedHistory\)/);
  assert.doesNotMatch(app, /addEventListener\("click", analyzeDemo\)/);
});

test("app does not generate fake candles as a substitute for missing market data", () => {
  const app = readFileSync(new URL("../src/app.js", import.meta.url), "utf8");
  assert.doesNotMatch(app, /function makeDemoCandles/);
});
