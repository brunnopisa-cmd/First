import test from "node:test";
import assert from "node:assert/strict";
import { evaluateAgentConsensus } from "../src/agent-desk.js";

function risingBars(count = 80) {
  return Array.from({ length: count }, (_, i) => {
    const close = 1000 + i * 3;
    return { time: new Date(Date.UTC(2026, 0, 1, 9, i)).toISOString(), ts: Date.UTC(2026, 0, 1, 9, i), open: close - 1, high: close + 2, low: close - 2, close };
  });
}

test("agent desk returns independent specialist votes and a consensus result", () => {
  const result = evaluateAgentConsensus(risingBars());
  assert.equal(result.agents.length, 5);
  assert.ok(result.agents.every(agent => ["BUY", "SELL", "NEUTRAL", "VETO"].includes(agent.vote)));
  assert.equal(result.dailyRiskLimitBRL, 15);
  assert.ok(["BUY", "SELL", "WAIT", "VETO"].includes(result.decision));
});

test("agent desk refuses insufficient history", () => {
  assert.throws(() => evaluateAgentConsensus(risingBars(20)), /30 candles/);
});

test("agent desk vetoes when reported daily loss reaches R$15", () => {
  const result = evaluateAgentConsensus(risingBars(), { dailyLossBRL: 15 });
  assert.equal(result.decision, "VETO");
  assert.match(result.reason, /limite diário/i);
});
