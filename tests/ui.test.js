import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
const css = await readFile(new URL("../styles.css", import.meta.url), "utf8");

test("mobile command center keeps every operational area reachable", () => {
  for (const target of ["overview", "chart-panel", "agents", "risk", "journal"]) {
    assert.match(html, new RegExp('id="' + target + '"'));
    assert.match(html, new RegExp('href="#' + target + '"'));
  }
});

test("mobile-first layout gives the market chart a dedicated primary stage", () => {
  assert.match(html, /class="[^"]*market-stage"/);
  assert.match(html, /class="[^"]*market-summary"/);
  assert.match(html, /id="chart"/);
  assert.match(css, /\.market-stage/);
  assert.match(css, /@media\s*\(max-width:\s*760px\)/);
});

test("critical risk and demo-only status remain visible and understandable", () => {
  assert.match(html, /R\$\s*15,00/);
  assert.match(html, /DADOS SINTÉTICOS|DADOS DE DEMONSTRAÇÃO/);
  assert.match(html, /Nenhuma ordem será enviada|Nenhuma ordem é transmitida/);
  assert.match(html, /id="daily-loss"/);
  assert.match(html, /id="risk-percent"/);
});

test("mobile navigation has accessible labels and safe-area spacing", () => {
  assert.match(html, /aria-label="Navegação principal"/);
  assert.match(html, /aria-label="Gráfico"/);
  assert.match(css, /env\(safe-area-inset-bottom\)/);
});
