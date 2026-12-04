import test from "node:test";
import assert from "node:assert/strict";
import { evaluateSignalRisk } from "../src/risk.js";

test("vetoes a signal when market data is stale", () => {
  const result = evaluateSignalRisk({ stopPoints: 35, maxStopPoints: 50, dataFresh: false, contracts: 1 });
  assert.equal(result.allowed, false);
  assert.equal(result.reason, "DADOS_DESATUALIZADOS");
});

test("vetoes a signal when technical stop exceeds configured cap", () => {
  const result = evaluateSignalRisk({ stopPoints: 61, maxStopPoints: 50, dataFresh: true, contracts: 1 });
  assert.equal(result.allowed, false);
  assert.equal(result.reason, "STOP_ACIMA_LIMITE");
});

test("calculates gross WIN risk using R$0.20 per point per contract", () => {
  const result = evaluateSignalRisk({ stopPoints: 50, maxStopPoints: 50, dataFresh: true, contracts: 1 });
  assert.equal(result.allowed, true);
  assert.equal(result.grossRiskBRL, 10);
});

test("vetoes invalid or nonpositive stop distances", () => {
  const result = evaluateSignalRisk({ stopPoints: 0, maxStopPoints: 50, dataFresh: true, contracts: 1 });
  assert.equal(result.allowed, false);
  assert.equal(result.reason, "STOP_INVALIDO");
});

test("vetoes if estimated risk reaches the R$15 daily reference limit", () => {
  const result = evaluateSignalRisk({ stopPoints: 75, maxStopPoints: 75, dataFresh: true, contracts: 1, dailyRiskLimitBRL: 15 });
  assert.equal(result.allowed, false);
  assert.equal(result.reason, "RISCO_DIARIO_ATINGIDO");
});
