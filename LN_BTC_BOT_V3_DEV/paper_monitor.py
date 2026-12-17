"""Local PAPER simulator and dashboard. No exchange order-routing code."""
import asyncio
import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from stream_feed import LNMStreamFeed
from signal_engine import evaluate_breakout_short
from paper_engine import PaperEngine

HOST = "127.0.0.1"
PORT = 8767
CONFIG_PATH = Path(__file__).resolve().parent / "paper_config_v3.json"
CONFIG_KEYS = (
    "quantity_usd", "leverage", "take_profit_pct", "stop_loss_pct",
    "max_hold_hours", "margin_add_trigger", "margin_add_chunk_fraction",
    "margin_add_cap_fraction",
)


def load_engine():
    engine = PaperEngine(leverage=5)
    if CONFIG_PATH.exists():
        saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        engine.configure({key: saved[key] for key in CONFIG_KEYS if key in saved})
    return engine


def save_engine_config(engine):
    config = engine.config_snapshot()
    saved = {key: config[key] for key in CONFIG_KEYS}
    temp = CONFIG_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(saved, indent=2), encoding="utf-8")
    temp.replace(CONFIG_PATH)

STATE_LOCK = threading.Lock()
ENGINE = None
MARK_PRICE = None
STRATEGY_MODE = "breakout_short"
STRATEGY_MODES = {"breakout_short", "auto_adaptive", "scalping", "day_trade", "trend_following", "range"}

STATE = {
    "app": "LN BTC BOT V3",
    "mode": "PAPER SIMULATION",
    "execution": "BLOCKED — no live orders",
    "connection": "STARTING",
    "strategy_mode": STRATEGY_MODE,
    "strategy_status": "PAPER ONLY — not approved for live execution",
    "signal": {"signal": "WARMUP", "reason": "Waiting for market data"},
}


HTML = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LN BTC BOT V3 — PAPER</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0b1020;color:#e8edf7;font:15px system-ui,Segoe UI,sans-serif}
main{max-width:1080px;margin:0 auto;padding:24px}header{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
h1{font-size:22px;margin:0}small,.muted{color:#93a0b8}.pill{padding:7px 11px;border-radius:20px;background:#25314b;font-size:12px}
.warning{margin:18px 0;padding:12px 14px;border:1px solid #7c5a25;border-radius:10px;background:#2c2416;color:#ffd68a}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-top:14px}
.card{background:#141d31;border:1px solid #25314b;border-radius:13px;padding:17px;min-height:100px}
.label{font-size:12px;color:#93a0b8;margin-bottom:8px}.value{font-size:24px;font-weight:650;letter-spacing:.2px}.sub{font-size:12px;color:#93a0b8;margin-top:6px}
.signal{font-size:28px;font-weight:750}.signal.SHORT{color:#ff8b8b}.signal.WAIT{color:#a8d5b4}.signal.WARMUP{color:#ffd68a}
footer{margin-top:20px;color:#77849b;font-size:12px}
.controls{margin-top:14px;background:#141d31;border:1px solid #25314b;border-radius:13px;padding:17px}
.controls h2{font-size:16px;margin:0 0 12px}.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.controls label{display:block;color:#93a0b8;font-size:12px}.controls input,.controls select{display:block;width:100%;margin-top:5px;padding:10px;border:1px solid #34425e;border-radius:8px;background:#0b1020;color:#fff}.signal.RESEARCH_ONLY{color:#ffd68a}
.actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:12px}.actions button{padding:10px 14px;border:0;border-radius:8px;background:#31466c;color:#fff;font-weight:650}
#actionStatus{display:block;margin-top:10px;color:#ffd68a;font-size:12px}
</style></head><body><main>
<header><div><h1>LN BTC BOT V3</h1><small>Simulação PAPER — estratégia Breakout SHORT</small></div><div class="pill" id="connection">Conectando…</div></header>
<div class="warning"><b>PAPER somente.</b> O motor simula entradas, saídas, margem e PnL. Envio de ordens reais está bloqueado; nenhum comando de trade é enviado à LN Markets.</div>
<section class="controls strategy">
<h2>Seletor de estratégia</h2>
<div class="fields">
<label>Modo operacional<select id="strategyMode" onchange="selectStrategy()">
<option value="auto_adaptive">Auto Adaptativo — pesquisa</option>
<option value="scalping">Scalping — pesquisa</option>
<option value="day_trade">Day Trade — pesquisa</option>
<option value="trend_following">Trend Following — pesquisa</option>
<option value="range">Range / lateralização — pesquisa</option>
<option value="breakout_short">Breakout SHORT — PAPER disponível</option>
</select></label>
<div><div class="label">Estado do modo</div><div class="value" id="strategyStatus">PAPER ONLY</div><div class="sub" id="strategyDescription">Breakout de baixa em candles completos de 5 minutos.</div></div>
</div>
<div class="sub" style="margin-top:12px">Os modos marcados como pesquisa ficam bloqueados para novas entradas. A seleção pausa o motor até você retomar manualmente. Somente Breakout SHORT está implementado no simulador atual.</div>
</section>
<section class="grid">
<div class="card"><div class="label">Mark Price</div><div class="value" id="mark">—</div><div class="sub">Referência de PnL, margem e funding</div></div>
<div class="card"><div class="label">Último preço</div><div class="value" id="last">—</div><div class="sub">Informativo</div></div>
<div class="card"><div class="label">Funding atual</div><div class="value" id="funding">—</div><div class="sub" id="fundingtime">—</div></div>
<div class="card"><div class="label">Sinal 5 minutos</div><div class="signal WARMUP" id="signal">AQUECENDO</div><div class="sub" id="reason">Aguardando candles completos</div></div>
<div class="card"><div class="label">Último candle fechado</div><div class="value" id="barclose">—</div><div class="sub" id="bartime">—</div></div>
<div class="card"><div class="label">EMA 21 / mínima anterior 12 candles</div><div class="value" id="levels">—</div><div class="sub" id="bars">— candles completos</div></div>
<div class="card"><div class="label">Equity PAPER</div><div class="value" id="paperEquity">—</div><div class="sub" id="paperBalance">Saldo disponível: —</div></div>
<div class="card"><div class="label">Posição simulada</div><div class="value" id="paperPosition">FLAT</div><div class="sub" id="paperDetails">Sem posição simulada</div></div>
<div class="card"><div class="label">PnL aberto PAPER</div><div class="value" id="paperPnl">—</div><div class="sub" id="paperEvent">—</div></div>
</section>
<section class="controls">
<h2>Controles da simulação PAPER</h2>
<div class="fields">
<label>Notional por operação (USD)<input id="quantity" type="number" min="10" max="10000" step="10"></label>
<label>Alavancagem (1x–50x)<input id="leverage" type="number" min="1" max="50" step="1"></label>
<label>Take profit (%)<input id="takeProfit" type="number" min="0.1" max="20" step="0.1"></label>
<label>Stop loss (%) — 0 desativa<input id="stopLoss" type="number" min="0" max="50" step="0.1"></label>
<label>Tempo máximo (horas)<input id="maxHold" type="number" min="1" max="720" step="1"></label>
</div>
<div class="actions">
<button onclick="saveConfig()">Salvar ajustes</button>
<button id="pauseButton" onclick="togglePause()">Pausar entradas</button>
<button onclick="restartPaper()">Reiniciar PAPER</button>
</div>
<span id="actionStatus">Ajustes de risco só podem ser alterados quando não houver posição simulada aberta. Reiniciar zera apenas a simulação.</span>
</section>
<footer>Atualização automática a cada 2 segundos · <span id="updated">—</span></footer>
</main><script>
const fmt=n=>n==null?'—':Number(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
let configLoaded=false;
async function postAction(path,data){
 const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const d=await r.json();if(!r.ok)throw new Error(d.error||'Falha');return d;
}
async function selectStrategy(){
 try{
  const mode=document.getElementById('strategyMode').value;
  await postAction('/api/strategy',{mode});
  document.getElementById('actionStatus').textContent='Estratégia alterada. Entradas pausadas por segurança; retome manualmente após revisar o modo.';
  refresh();
 }catch(e){document.getElementById('actionStatus').textContent=e.message;}
}
async function saveConfig(){
 try{
  await postAction('/api/config',{
   quantity_usd:Number(document.getElementById('quantity').value),
   leverage:Number(document.getElementById('leverage').value),
   take_profit_pct:Number(document.getElementById('takeProfit').value),
   stop_loss_pct:Number(document.getElementById('stopLoss').value),
   max_hold_hours:Number(document.getElementById('maxHold').value)
  });
  document.getElementById('actionStatus').textContent='Ajustes aplicados às próximas posições PAPER.';
  configLoaded=false;refresh();
 }catch(e){document.getElementById('actionStatus').textContent=e.message;}
}
async function togglePause(){
 try{
  const s=await (await fetch('/api/state')).json();
  const paused=!(s.paper&&s.paper.config&&s.paper.config.paused);
  await postAction('/api/pause',{paused});
  document.getElementById('actionStatus').textContent=paused?'Novas entradas pausadas.':'Novas entradas retomadas.';
  refresh();
 }catch(e){document.getElementById('actionStatus').textContent=e.message;}
}
async function restartPaper(){
 if(!confirm('Reiniciar a simulação PAPER e zerar saldo, posição e histórico?'))return;
 try{
  await postAction('/api/restart',{confirm:true});
  document.getElementById('actionStatus').textContent='Simulação PAPER reiniciada.';
  configLoaded=false;refresh();
 }catch(e){document.getElementById('actionStatus').textContent=e.message;}
}
async function refresh(){
 try{
  const r=await fetch('/api/state',{cache:'no-store'});const s=await r.json();
  document.getElementById('connection').textContent=s.connection||'—';
  const mode=s.strategy_mode||'breakout_short';
  const modeEl=document.getElementById('strategyMode'); if(modeEl.value!==mode)modeEl.value=mode;
  const descriptions={auto_adaptive:'Pesquisa: exige classificador de regime e validação LONG/SHORT/FLAT antes de operar.',scalping:'Pesquisa: estratégia intraday curta ainda sem validação robusta e execução própria.',day_trade:'Pesquisa: estratégia intraday ainda não validada para uso automático.',trend_following:'Pesquisa: tendência multi-timeframe ainda sem motor validado.',range:'Pesquisa: lateralização ainda sem setup validado.',breakout_short:'PAPER disponível: rompimento abaixo da mínima anterior de 12 candles e EMA21 em 5m.'};
  document.getElementById('strategyStatus').textContent=mode==='breakout_short'?'PAPER DISPONÍVEL':'PESQUISA — BLOQUEADO';
  document.getElementById('strategyDescription').textContent=descriptions[mode]||'Modo não reconhecido.';
  document.getElementById('mark').textContent=fmt(s.mark_price);
  document.getElementById('last').textContent=fmt(s.last_price);
  document.getElementById('funding').textContent=s.funding_rate==null?'—':(s.funding_rate*100).toFixed(4)+'%';
  document.getElementById('fundingtime').textContent=s.funding_time||'—';
  const sig=s.signal||{};const el=document.getElementById('signal');
  el.textContent=sig.signal||'—';el.className='signal '+(sig.signal||'WARMUP');
  document.getElementById('reason').textContent=sig.reason||'—';
  document.getElementById('barclose').textContent=fmt(sig.close);
  document.getElementById('bartime').textContent=sig.bar_time||'—';
  document.getElementById('levels').textContent=sig.ema21==null?'—':fmt(sig.ema21)+' / '+fmt(sig.prior_12_low);
  document.getElementById('bars').textContent=(sig.bars||0)+' candles completos';
  const p=s.paper||{};const pos=p.position||null;const cfg=p.config||{};
  document.getElementById('paperEquity').textContent=fmt(p.equity_usd);
  document.getElementById('paperBalance').textContent='Saldo disponível: '+fmt(p.balance_usd);
  document.getElementById('paperPosition').textContent=pos?'SHORT':'FLAT';
  document.getElementById('paperDetails').textContent=pos?('Entrada '+fmt(pos.entry_price)+' · TP '+fmt(pos.take_profit)+' · Liq* '+fmt(pos.liquidation_estimate)):'Sem posição simulada';
  document.getElementById('paperPnl').textContent=fmt(p.unrealized_pnl_usd);
  document.getElementById('paperEvent').textContent=p.last_event||'—';
  if(!configLoaded){
   document.getElementById('quantity').value=cfg.quantity_usd??100;
   document.getElementById('leverage').value=cfg.leverage??5;
   document.getElementById('takeProfit').value=cfg.take_profit_pct??1.5;
   document.getElementById('stopLoss').value=cfg.stop_loss_pct??0;
   document.getElementById('maxHold').value=cfg.max_hold_hours??168;
   configLoaded=true;
  }
  document.getElementById('pauseButton').textContent=cfg.paused?'Retomar entradas':'Pausar entradas';
  document.getElementById('updated').textContent=s.updated_at||'—';
 }catch(e){document.getElementById('connection').textContent='SEM CONEXÃO';}
}
refresh();setInterval(refresh,2000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/state":
            with STATE_LOCK:
                payload = dict(STATE)
            self._send_json(200, payload)
            return
        if self.path in ("/", "/index.html"):
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        global ENGINE, MARK_PRICE, STRATEGY_MODE
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 10000:
                raise ValueError("Request too large")
            data = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            with STATE_LOCK:
                if ENGINE is None:
                    raise RuntimeError("Paper engine is not ready")
                if self.path == "/api/config":
                    ENGINE.configure(data)
                    save_engine_config(ENGINE)
                elif self.path == "/api/pause":
                    ENGINE.paused = bool(data.get("paused"))
                    ENGINE.last_event = "PAPER entries paused" if ENGINE.paused else "PAPER entries resumed"
                elif self.path == "/api/strategy":
                    mode = str(data.get("mode", ""))
                    if mode not in STRATEGY_MODES:
                        raise ValueError("Unknown strategy mode")
                    STRATEGY_MODE = mode
                    ENGINE.paused = True
                    ENGINE.last_event = "Strategy changed; entries paused until manually resumed"
                    STATE["strategy_mode"] = STRATEGY_MODE
                    STATE["strategy_status"] = "PAPER ONLY — not approved for live execution"
                elif self.path == "/api/restart":
                    if data.get("confirm") is not True:
                        raise ValueError("Explicit confirmation required")
                    ENGINE.restart(MARK_PRICE)
                else:
                    self.send_error(404)
                    return
                paper = ENGINE.snapshot(MARK_PRICE)
                STATE["paper"] = paper
            self._send_json(200, {"ok": True, "paper": paper})
        except RuntimeError as exc:
            self._send_json(409, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})

    def log_message(self, *_):
        return


def update_state(feed, engine):
    global MARK_PRICE
    snap = feed.snapshot()
    if STRATEGY_MODE == "breakout_short":
        signal = evaluate_breakout_short(snap["completed_candles"])
    else:
        signal = {"signal": "RESEARCH_ONLY", "reason": "Modo selecionado ainda não está implementado/validado; entradas bloqueadas.", "bars": len(snap["completed_candles"])}
        engine.paused = True
    engine.process_update(
        snap["completed_candles"], snap["current_candle"], snap["mark_price"],
        funding_rate=snap["funding_rate"], funding_time=snap["funding_time"],
    )
    paper = engine.snapshot(snap["mark_price"])
    with STATE_LOCK:
        MARK_PRICE = snap["mark_price"]
        STATE.update({
            "connection": "ONLINE" if snap["connected"] else "DESCONECTADO",
            "mark_price": snap["mark_price"],
            "last_price": snap["last_price"],
            "funding_rate": snap["funding_rate"],
            "funding_time": snap["funding_time"].isoformat() if snap["funding_time"] else None,
            "signal": signal,
            "strategy_mode": STRATEGY_MODE,
            "strategy_status": "PAPER ONLY — not approved for live execution",
            "paper": paper,
            "current_candle_time": snap["current_candle"].time.isoformat() if snap["current_candle"] else None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "last_error": snap["last_error"],
            "mode": "PAPER SIMULATION",
            "execution": "BLOCKED — no live orders",
        })


async def run_monitor():
    global ENGINE
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"PAPER_MONITOR_URL=http://{HOST}:{PORT}", flush=True)
    feed = LNMStreamFeed()
    engine = load_engine()
    ENGINE = engine
    try:
        await feed.start()
        print("STREAM_CONNECTED — PAPER ONLY", flush=True)
        while True:
            update_state(feed, engine)
            try:
                await feed.next_update(timeout=2)
            except asyncio.TimeoutError:
                pass
    finally:
        await feed.close()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    asyncio.run(run_monitor())