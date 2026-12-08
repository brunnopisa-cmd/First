import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
const css = await readFile(new URL("../styles.css", import.meta.url), "utf8");
const app = await readFile(new URL("../src/app.js", import.meta.url), "utf8");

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

test("critical risk and missing market-data source remain visible and understandable", () => {
  assert.match(html, /R\$\s*15,00/);
  assert.match(html, /FONTE DE DADOS/);\n  assert.match(html, /Sem conexão ao Profit ou feed ao vivo/);
  assert.match(html, /Nenhuma ordem será enviada|Nenhuma ordem é transmitida/);\n  assert.match(html, /HISTÓRICO CSV · NÃO É TEMPO REAL/);
  assert.match(html, /id="daily-loss"/);
  assert.match(html, /id="risk-percent"/);
});

test("mobile navigation has accessible labels and safe-area spacing", () => {
  assert.match(html, /aria-label="Navegação principal"/);
  assert.match(html, /aria-label="Gráfico"/);
  assert.match(css, /env\(safe-area-inset-bottom\)/);
});

test("every HTML id is unique", () => {
  const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map(match => match[1]);
  assert.equal(ids.length, new Set(ids).size, "HTML contains duplicate id attributes");
});

test("all CSS custom properties referenced by the app are defined", () => {
  const defined = new Set([...css.matchAll(/--([a-z0-9-]+)\s*:/g)].map(match => match[1]));
  const referenced = [...(css + app).matchAll(/var\(--([a-z0-9-]+)\)/g)].map(match => match[1]);
  const missing = [...new Set(referenced.filter(name => !defined.has(name)))];
  assert.deepEqual(missing, [], "Undefined CSS variables: " + missing.join(", "));
});

test("mobile navigation exposes active state and touch targets", () => {
  assert.match(app, /aria-current/);
  assert.match(css, /min-height:\s*44px/);
  assert.match(css, /:focus-visible/);
});
