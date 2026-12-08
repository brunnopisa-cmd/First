import { evaluateSignalRisk, DEFAULT_DAILY_RISK_LIMIT_BRL } from "./risk.js";
import { parseCandlesCSV, runCsvBacktest } from "./csv-backtest.js";
import { evaluateAgentConsensus } from "./agent-desk.js";

const $ = (id) => document.getElementById(id);
const state = { candles: [], log: [], lastSignal: null };
const fmtBRL = (value) => value.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const fmtPrice = (value) => value.toLocaleString("pt-BR", { maximumFractionDigits: 0 });
const timeNow = () => new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });

function makeDemoCandles(count = 72) {
  let close = 179500;
  return Array.from({ length: count }, (_, i) => {
    const drift = Math.sin(i / 8) * 22 + (Math.random() - 0.49) * 65;
    const open = close;
    close = Math.max(178800, Math.min(180400, open + drift));
    const high = Math.max(open, close) + Math.random() * 28;
    const low = Math.min(open, close) - Math.random() * 28;
    return { time: i, open, high, low, close, volume: 100 + Math.random() * 800 };
  });
}

function ema(values, period) {
  if (!values.length) return [];
  const alpha = 2 / (period + 1);
  let prev = values[0];
  return values.map((value, index) => {
    prev = index === 0 ? value : alpha * value + (1 - alpha) * prev;
    return prev;
  });
}

function drawChart() {
  const canvas = $("chart");
  if (!canvas || !state.candles.length) return;
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.floor(rect.width * dpr));
  canvas.height = Math.max(1, Math.floor(rect.height * dpr));
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const w = rect.width, h = rect.height, pad = { top: 12, right: 48, bottom: 14, left: 8 };
  const candles = state.candles, closes = candles.map(c => c.close);
  const e9 = ema(closes, 9), e21 = ema(closes, 21);
  const min = Math.min(...candles.map(c => c.low)), max = Math.max(...candles.map(c => c.high));
  const range = max - min || 1, plotH = h - pad.top - pad.bottom, plotW = w - pad.left - pad.right;
  const y = v => pad.top + (max - v) / range * plotH;
  ctx.clearRect(0, 0, w, h);
  ctx.strokeStyle = "#1d2a3a"; ctx.lineWidth = 1;
  for (let j = 0; j <= 4; j++) {
    const yy = pad.top + j * plotH / 4;
    ctx.beginPath(); ctx.moveTo(pad.left, yy); ctx.lineTo(w - pad.right + 4, yy); ctx.stroke();
    ctx.fillStyle = "#6e8096"; ctx.font = "9px monospace"; ctx.fillText(fmtPrice(max - range * j / 4), w - pad.right + 7, yy + 3);
  }
  const slot = plotW / candles.length, bodyW = Math.max(2, slot * .56);
  candles.forEach((c, i) => {
    const x = pad.left + i * slot + slot / 2, up = c.close >= c.open;
    ctx.strokeStyle = up ? "#27d69b" : "#ff647c"; ctx.fillStyle = ctx.strokeStyle;
    ctx.beginPath(); ctx.moveTo(x, y(c.high)); ctx.lineTo(x, y(c.low)); ctx.stroke();
    const top = y(Math.max(c.open, c.close)), bottom = y(Math.min(c.open, c.close));
    ctx.fillRect(x - bodyW / 2, top, bodyW, Math.max(1.5, bottom - top));
  });
  const line = (arr, color) => {
    ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = 1.5;
    arr.forEach((v, i) => { const x = pad.left + i * slot + slot / 2; if (!i) ctx.moveTo(x, y(v)); else ctx.lineTo(x, y(v)); });
    ctx.stroke();
  };
  line(e9, "#6da8ff"); line(e21, "#ad8cff");
}

function addLog(event, status, detail) {
  state.log.unshift({ time: timeNow(), event, status, detail });
  state.log = state.log.slice(0, 50);
  renderLog();
}
function renderLog() {
  const tbody = $("journal-body");
  if (!state.log.length) { tbody.innerHTML = '<tr class="empty-row"><td colspan="4">Nenhuma análise executada nesta sessão.</td></tr>'; return; }
  tbody.innerHTML = state.log.map(item => {
    const tag = item.status === "VETO" ? "veto" : "demo";
    return `<tr><td>${item.time}</td><td>${escapeHtml(item.event)}</td><td><span class="journal-status ${tag}">${escapeHtml(item.status)}</span></td><td>${escapeHtml(item.detail)}</td></tr>`;
  }).join("");
}
function escapeHtml(value) { return String(value).replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char])); }

function analyzeImportedHistory() {
  if (!importedBars || importedBars.length < 30) {
    $("backtest-status").textContent = "Importe primeiro um CSV histórico com pelo menos 30 candles para ativar a equipe.";
    document.querySelector("#backtest").scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  try {
    const result = evaluateAgentConsensus(importedBars, { dailyLossBRL: Number($("daily-loss").value) || 0 });
    const labels = { BUY: "COMPRA", SELL: "VENDA", WAIT: "AGUARDAR", VETO: "VETO DE RISCO" };
    $("signal-state").textContent = labels[result.decision];
    $("signal-state").style.color = result.decision === "BUY" ? "var(--mint)" : result.decision === "SELL" ? "var(--red)" : "var(--amber)";
    $("trend").textContent = result.agents.find(agent => agent.id === "trend").vote;
    $("rsi").textContent = result.metrics.rsi.toFixed(1);
    $("stop").textContent = `${result.metrics.stopPoints} pts`;
    $("gross-risk").textContent = fmtBRL(result.metrics.projectedRiskBRL);
    $("signal-result").innerHTML = `<div class="decision-symbol">${result.decision === "BUY" ? "↗" : result.decision === "SELL" ? "↘" : "⛨"}</div><div class="decision-state">${labels[result.decision]}</div><p>${escapeHtml(result.reason)}</p>`;
    const voteLabels = { BUY: "COMPRA", SELL: "VENDA", NEUTRAL: "NEUTRO", VETO: "VETO" };
    for (const agent of result.agents) {
      const card = document.querySelector(`[data-agent-id="${agent.id}"] .specialist-state`);
      if (card) {
        card.textContent = voteLabels[agent.vote];
        card.classList.toggle("specialist-safe", agent.vote === "VETO");
      }
    }
    $("agent-report").innerHTML = `<div class="agent-report-head"><strong>Consenso: ${labels[result.decision]}</strong><span>${result.metrics.buys} compra · ${result.metrics.sells} venda</span></div><p>${escapeHtml(result.reason)}</p><ul>${result.agents.map(agent => `<li><b>${escapeHtml(agent.name)} — ${voteLabels[agent.vote]}</b><span>${escapeHtml(agent.detail)}</span></li>`).join("")}</ul><small>Base: ${importedBars.length} candles importados · último fechamento ${fmtPrice(result.metrics.close)} · limite diário R$15</small>`;
    state.lastSignal = result;
    addLog("Consenso da equipe", result.decision === "VETO" ? "VETO" : result.decision, result.reason);
  } catch (error) {
    $("agent-report").textContent = error.message;
    addLog("Falha na análise da equipe", "VETO", error.message);
  }
}
function calculateRSI(values, period) {
  if (values.length <= period) return 50;
  let gain = 0, loss = 0;
  for (let i = values.length - period; i < values.length; i++) {
    const delta = values[i] - values[i - 1];
    if (delta > 0) gain += delta; else loss -= delta;
  }
  if (loss === 0) return 100;
  const rs = (gain / period) / (loss / period);
  return 100 - 100 / (1 + rs);
}
function updateRiskMeter() {
  const loss = Math.max(0, Number($("daily-loss").value) || 0);
  const pct = Math.min(100, loss / DEFAULT_DAILY_RISK_LIMIT_BRL * 100);
  $("risk-percent").textContent = `${pct.toFixed(0)}%`;
  $("risk-bar").style.width = `${pct}%`;
  $("risk-bar").style.background = pct >= 80 ? "var(--red)" : "linear-gradient(90deg,#2bd49d,#e8bd69)";
  if (loss >= DEFAULT_DAILY_RISK_LIMIT_BRL) addLog("Limite de risco informado", "VETO", "Referência de perda diária atingida; app permanece sem transmissão de ordens.");
}
function exportCSV() {
  const rows = [["Horário","Evento","Status","Detalhe"], ...state.log.map(x => [x.time,x.event,x.status,x.detail])];
  const csv = rows.map(row => row.map(cell => `"${String(cell).replaceAll('"','""')}"`).join(";")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a"); a.href = url; a.download = "win-desk-diario.csv"; a.click(); URL.revokeObjectURL(url);
}

function setActiveMobileNav(link) {
  document.querySelectorAll(".mobile-nav-item").forEach(item => {
    const active = item === link;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
}
function initMobileNavigation() {
  const links = [...document.querySelectorAll(".mobile-nav-item")];
  links.forEach(link => link.addEventListener("click", () => setActiveMobileNav(link)));
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(entries => {
      const visible = entries.filter(entry => entry.isIntersecting)
        .sort((left, right) => right.intersectionRatio - left.intersectionRatio)[0];
      if (!visible) return;
      const link = links.find(item => item.getAttribute("href") === "#" + visible.target.id);
      if (link) setActiveMobileNav(link);
    }, { rootMargin: "-18% 0px -62% 0px", threshold: [0, 0.15, 0.35] });
    links.forEach(link => {
      const target = document.querySelector(link.getAttribute("href"));
      if (target) observer.observe(target);
    });
  }
}


let importedBars = null, lastBacktest = null;
function setupBacktest(){
  const fileInput=$("csv-file"), run=$("run-backtest");
  fileInput.addEventListener("change",async()=>{
    const file=fileInput.files?.[0]; importedBars=null; lastBacktest=null; run.disabled=true;
    $("csv-filename").textContent=file?file.name:"Nenhum arquivo selecionado";
    $("backtest-results").hidden=true;
    if(!file)return;
    try{const text=await file.text(); importedBars=parseCandlesCSV(text); run.disabled=false; state.candles=importedBars.slice(-72); drawChart(); $("last-price").textContent=fmtPrice(importedBars.at(-1).close); $("chart-info").textContent=`${importedBars.length} candles · histórico importado`; $("backtest-status").textContent=`${importedBars.length} candles carregados. Equipe e backtest liberados.`; $("agent-report").innerHTML="<strong>Histórico carregado</strong><p>Execute Analisar histórico carregado para obter o consenso dos especialistas.</p>"; addLog("CSV histórico importado","OK",`${importedBars.length} candles · ${file.name}`);}
    catch(error){$("backtest-status").textContent=error.message; addLog("Falha na importação","VETO",error.message);}
  });
  run.addEventListener("click",()=>{
    if(!importedBars)return;
    try{
      lastBacktest=runCsvBacktest(importedBars,{feePerSide:Number($("bt-fee").value),slippagePoints:Number($("bt-slip").value),maxStopPoints:Number($("bt-stop").value)});
      const s=lastBacktest.summary;
      $("bt-trades").textContent=s.trades;
      $("bt-winrate").textContent=`${s.winRate.toFixed(1)}%`;
      $("bt-net").textContent=fmtBRL(s.net);
      $("bt-net").style.color=s.net>=0?"var(--mint)":"var(--red)";
      $("bt-pf").textContent=s.profitFactor===null?"—":s.profitFactor.toFixed(2);
      $("bt-trade-rows").innerHTML=lastBacktest.trades.map(t=>`<tr><td>${escapeHtml(t.entryTime)}</td><td>${t.direction}</td><td>${fmtPrice(t.entry)}</td><td>${escapeHtml(t.exitTime)}</td><td class="${t.pnl>=0?"bt-positive":"bt-negative"}">${fmtBRL(t.pnl)}</td><td>${t.reason}</td></tr>`).join("")||'<tr><td colspan="6">Nenhuma operação gerada pelas regras nesta amostra.</td></tr>';
      $("backtest-results").hidden=false;
      $("backtest-status").textContent=`Concluído · ${s.bars} candles · ${s.trades} operações · custos por lado ${fmtBRL(s.fees)} · slippage ${s.slippage} pts. ${s.model}`;
      addLog("Backtest histórico","OK",`${s.trades} operações; líquido ${fmtBRL(s.net)}`);
    }catch(error){$("backtest-status").textContent=error.message;addLog("Falha no backtest","VETO",error.message);}
  });
  $("export-backtest").addEventListener("click",()=>{
    if(!lastBacktest)return;
    const rows=[["Sinal","Entrada","Lado","Preço entrada","Stop","Alvo","Saída","Preço saída","P&L BRL","Motivo"],...lastBacktest.trades.map(t=>[t.signalTime,t.entryTime,t.direction,t.entry,t.stop,t.target,t.exitTime,t.exit,t.pnl,t.reason])];
    const csv=rows.map(r=>r.map(v=>`"${String(v).replaceAll('"','""')}"`).join(";")).join("\r\n");
    const url=URL.createObjectURL(new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="win-backtest-operacoes.csv";a.click();URL.revokeObjectURL(url);
  });
}

function init() {
  state.candles = [];
  initMobileNavigation();
  setupBacktest();
  $("last-price").textContent = fmtPrice(state.candles.at(-1).close);
  drawChart(); window.addEventListener("resize", drawChart);
  $("analyze").addEventListener("click", analyzeImportedHistory);
  $("daily-loss").addEventListener("input", updateRiskMeter);
  $("stop-cap").addEventListener("change", () => addLog("Parâmetro alterado", "DEMO", `Stop técnico máximo: ${$("stop-cap").value} pts`));
  $("export-log").addEventListener("click", exportCSV);
  $("clear-log").addEventListener("click", () => { state.log = []; renderLog(); });
  $("dismiss-notice").addEventListener("click", () => document.querySelector(".notice").remove());
  document.querySelectorAll(".timeframe").forEach(button => button.addEventListener("click", () => {
    document.querySelectorAll(".timeframe").forEach(b => b.classList.remove("active")); button.classList.add("active");
    addLog("Timeframe selecionado", "DEMO", `${button.textContent} · ainda usando série sintética`);
  }));
}
init();
