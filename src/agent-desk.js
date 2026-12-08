// Deterministic specialist ensemble for historical WIN candles.
// This is a rules-based research ensemble, not AI agents or live-market data.
const LIMIT_BRL = 15;
const POINT_VALUE_BRL = 0.20;

function ema(values, period) {
  const alpha = 2 / (period + 1);
  return values.map((value, i) => i ? alpha * value + (1 - alpha) * values[i - 1] : value);
}
function rsi(values, period = 14) {
  let gains = 0, losses = 0;
  for (let i = values.length - period; i < values.length; i++) {
    const change = values[i] - values[i - 1];
    if (change > 0) gains += change; else losses -= change;
  }
  if (losses === 0) return gains > 0 ? 100 : 50;
  const rs = (gains / period) / (losses / period);
  return 100 - 100 / (1 + rs);
}
function averageTrueRange(bars, period = 14) {
  const ranges = [];
  for (let i = bars.length - period; i < bars.length; i++) {
    const bar = bars[i], previousClose = bars[i - 1].close;
    ranges.push(Math.max(bar.high - bar.low, Math.abs(bar.high - previousClose), Math.abs(bar.low - previousClose)));
  }
  return ranges.reduce((sum, value) => sum + value, 0) / ranges.length;
}

export function evaluateAgentConsensus(bars, options = {}) {
  if (!Array.isArray(bars) || bars.length < 30) throw new Error("A equipe precisa de pelo menos 30 candles.");
  for (const [index, bar] of bars.entries()) {
    if (![bar.open, bar.high, bar.low, bar.close].every(Number.isFinite) ||
        bar.high < Math.max(bar.open, bar.close, bar.low) ||
        bar.low > Math.min(bar.open, bar.close, bar.high)) {
      throw new Error(`Candle inválido na posição ${index + 1}.`);
    }
  }
  const dailyLossBRL = Number(options.dailyLossBRL ?? 0);
  if (!Number.isFinite(dailyLossBRL) || dailyLossBRL < 0) throw new Error("Perda diária informada inválida.");
  const last = bars.at(-1), previous = bars.at(-2), closes = bars.map(bar => bar.close);
  const fast = ema(closes, 9), slow = ema(closes, 21);
  const momentum = rsi(closes, 14);
  const atr = averageTrueRange(bars, 14);
  const recent = bars.slice(-5);
  const breakoutHigh = Math.max(...bars.slice(-6, -1).map(bar => bar.high));
  const breakoutLow = Math.min(...bars.slice(-6, -1).map(bar => bar.low));
  const trend = fast.at(-1) > slow.at(-1) && fast.at(-1) > fast.at(-2) ? "BUY"
    : fast.at(-1) < slow.at(-1) && fast.at(-1) < fast.at(-2) ? "SELL" : "NEUTRAL";
  const structure = last.close > breakoutHigh && last.close > last.open ? "BUY"
    : last.close < breakoutLow && last.close < last.open ? "SELL" : "NEUTRAL";
  const momentumVote = momentum >= 55 && momentum <= 75 ? "BUY"
    : momentum >= 25 && momentum <= 45 ? "SELL" : "NEUTRAL";
  const atrPercent = atr / last.close * 100;
  const volatilityVote = atrPercent > 0.25 ? "VETO" : "NEUTRAL";
  const stopPrice = trend === "SELL"
    ? Math.max(...recent.map(bar => bar.high)) + 5
    : Math.min(...recent.map(bar => bar.low)) - 5;
  const stopPoints = Math.abs(last.close - stopPrice);
  const projectedRiskBRL = stopPoints * POINT_VALUE_BRL;
  const riskVeto = dailyLossBRL >= LIMIT_BRL || projectedRiskBRL + dailyLossBRL > LIMIT_BRL ||
    stopPoints <= 0 || stopPoints > 50 || volatilityVote === "VETO";
  const agents = [
    { id: "structure", name: "Estrutura / rompimento", vote: structure, detail: structure === "NEUTRAL" ? "Sem rompimento confirmado" : "Rompimento de máxima/mínima recente" },
    { id: "trend", name: "Tendência EMA 9/21", vote: trend, detail: `EMA9 ${fast.at(-1) > slow.at(-1) ? "acima" : "abaixo"} da EMA21` },
    { id: "momentum", name: "Momentum RSI 14", vote: momentumVote, detail: `RSI ${momentum.toFixed(1)}` },
    { id: "volatility", name: "Volatilidade ATR 14", vote: volatilityVote, detail: `ATR ${atr.toFixed(1)} pts · ${atrPercent.toFixed(3)}% do preço` },
    { id: "risk", name: "Risk manager", vote: riskVeto ? "VETO" : "NEUTRAL", detail: riskVeto ? "Limite diário ou stop excedido" : `Risco projetado ${projectedRiskBRL.toFixed(2)} BRL · limite ${LIMIT_BRL} BRL` }
  ];
  const buys = agents.filter(agent => agent.vote === "BUY").length;
  const sells = agents.filter(agent => agent.vote === "SELL").length;
  let decision = "WAIT", reason = "Consenso insuficiente: são necessárias pelo menos 2 confirmações alinhadas.";
  if (riskVeto) {
    decision = "VETO";
    reason = dailyLossBRL >= LIMIT_BRL ? "Limite diário de R$15 atingido." : "Risk manager vetou: risco projetado, stop ou volatilidade fora do limite.";
  } else if (buys >= 2 && buys > sells) {
    decision = "BUY"; reason = `${buys} especialistas confirmam compra; sem veto de risco.`;
  } else if (sells >= 2 && sells > buys) {
    decision = "SELL"; reason = `${sells} especialistas confirmam venda; sem veto de risco.`;
  }
  return {
    decision, reason, agents, dailyRiskLimitBRL: LIMIT_BRL,
    metrics: { close: last.close, rsi: Number(momentum.toFixed(2)), atr: Number(atr.toFixed(2)), stopPoints: Number(stopPoints.toFixed(2)), projectedRiskBRL: Number(projectedRiskBRL.toFixed(2)), buys, sells },
    evaluatedAt: last.time ?? last.ts ?? null
  };
}
