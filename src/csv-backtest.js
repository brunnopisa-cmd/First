// Browser-side CSV backtest. No network, broker, or order-routing access.
export const DEFAULTS = Object.freeze({ dailyLossLimit: 15, contracts: 1, pointValue: 0.20, feePerSide: 0, slippagePoints: 0, rewardRisk: 1.5, maxStopPoints: 50, stopBuffer: 5, breakoutLookback: 5, stopLookback: 5 });

function splitLine(line, delimiter) {
  const cells=[]; let value="", quoted=false;
  for(let i=0;i<line.length;i++){const ch=line[i];if(ch==='"'){if(quoted&&line[i+1]==='"'){value+='"';i++;}else quoted=!quoted;}else if(ch===delimiter&&!quoted){cells.push(value.trim());value="";}else value+=ch;}
  cells.push(value.trim()); return cells;
}
function numberValue(value) {
  let s=String(value??"").trim().replace(/\s/g,"");
  if(s.includes(",")&&s.includes(".")) s=s.lastIndexOf(",")>s.lastIndexOf(".")?s.replace(/\./g,"").replace(",","."):s.replace(/,/g,"");
  else if(s.includes(",")) s=s.replace(",",".");
  const n=Number(s); return Number.isFinite(n)?n:NaN;
}
function parseTime(value) {
  const s=String(value??"").trim();
  const br=s.match(/^(\d{2})\/(\d{2})\/(\d{4})(?:\s+(\d{2}:\d{2}(?::\d{2})?))?$/);
  if(br) return new Date(`${br[3]}-${br[2]}-${br[1]}T${br[4]||"00:00:00"}`).getTime();
  const t=Date.parse(s); return Number.isFinite(t)?t:NaN;
}
export function parseCandlesCSV(csv) {
  const lines=String(csv).replace(/^\uFEFF/,"").split(/\r?\n/).filter(line=>line.trim());
  if(lines.length<31) throw new Error("O arquivo precisa ter cabeçalho e pelo menos 30 candles.");
  const first=lines[0], delimiter=(first.match(/;/g)||[]).length>(first.match(/,/g)||[]).length?";":",";
  const headers=splitLine(first,delimiter).map(x=>x.toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").replace(/^﻿/,"").trim());
  const find=(names)=>headers.findIndex(h=>names.includes(h));
  const ti=find(["timestamp","datetime","date","data","data/hora"]);\n  const timeIdx=find(["hora","horario","time"]);
  const oi=find(["open","abertura"]), hi=find(["high","maxima"]), li=find(["low","minima"]), ci=find(["close","fechamento"]);
  if([ti,oi,hi,li,ci].some(i=>i<0)) throw new Error("Cabeçalho não reconhecido. Use timestamp, open, high, low, close.");
  const bars=lines.slice(1).map((line,index)=>{
    const c=splitLine(line,delimiter), time=timeIdx>=0&&timeIdx!==ti?`${c[ti]} ${c[timeIdx]}`:c[ti], ts=parseTime(time);
    const bar={time,ts,open:numberValue(c[oi]),high:numberValue(c[hi]),low:numberValue(c[li]),close:numberValue(c[ci])};
    if(!Number.isFinite(ts)||![bar.open,bar.high,bar.low,bar.close].every(Number.isFinite)) throw new Error(`Linha ${index+2}: data ou OHLC inválido.`);
    if(Math.min(bar.open,bar.high,bar.low,bar.close)<=0||bar.high<Math.max(bar.open,bar.close,bar.low)||bar.low>Math.min(bar.open,bar.close,bar.high)) throw new Error(`Linha ${index+2}: OHLC inconsistente.`);
    return bar;
  });
  for(let i=1;i<bars.length;i++) if(bars[i].ts<=bars[i-1].ts) throw new Error(`Linha ${i+2}: datas precisam estar em ordem crescente e sem duplicatas.`);
  return bars;
}
function ema(values,period){const a=2/(period+1),out=[];values.forEach(v=>out.push(out.length?a*v+(1-a)*out.at(-1):v));return out;}
function rsi(values,period=14){const out=Array(values.length).fill(50);for(let i=period;i<values.length;i++){let g=0,l=0;for(let j=i-period+1;j<=i;j++){const d=values[j]-values[j-1];if(d>0)g+=d;else l-=d;}g/=period;l/=period;out[i]=l===0?(g>0?100:50):100-100/(1+g/l);}return out;}
export function runCsvBacktest(bars, options={}) {
  const cfg={...DEFAULTS,...options};
  if(!Array.isArray(bars)||bars.length<30) throw new Error("Histórico insuficiente: mínimo de 30 candles.");
  if(cfg.dailyLossLimit<=0||cfg.contracts!==1||cfg.pointValue<=0||cfg.rewardRisk<=0||cfg.feePerSide<0||cfg.slippagePoints<0) throw new Error("Parâmetros inválidos. Esta versão usa 1 contrato WIN.");
  const closes=bars.map(b=>b.close), fast=ema(closes,9), slow=ema(closes,21), strength=rsi(closes);
  const daily={},trades=[]; let i=30;
  while(i<bars.length-1){
    const b=bars[i], day=new Date(b.ts).toISOString().slice(0,10), realized=daily[day]||0;
    if(realized<=-cfg.dailyLossLimit){i++;continue;}
    const prior=bars.slice(i-cfg.breakoutLookback,i), stopWindow=bars.slice(i-cfg.stopLookback+1,i+1);
    const buy=fast[i]>slow[i]&&fast[i]>fast[i-1]&&b.close>Math.max(...prior.map(x=>x.high))&&b.close>b.open&&strength[i]>=55&&strength[i]<=75;
    const sell=fast[i]<slow[i]&&fast[i]<fast[i-1]&&b.close<Math.min(...prior.map(x=>x.low))&&b.close<b.open&&strength[i]>=25&&strength[i]<=45;
    if(!buy&&!sell){i++;continue;}
    const dir=buy?1:-1, direction=buy?"BUY":"SELL";
    const stop=buy?Math.min(...stopWindow.map(x=>x.low))-cfg.stopBuffer:Math.max(...stopWindow.map(x=>x.high))+cfg.stopBuffer;
    const stopPoints=buy?b.close-stop:stop-b.close;
    if(!(stopPoints>0&&stopPoints<=cfg.maxStopPoints)){i++;continue;}
    const next=bars[i+1], entry=next.open+dir*cfg.slippagePoints;
    if((dir===1&&entry<=stop)||(dir===-1&&entry>=stop)){i++;continue;}
    const risk=(stopPoints+2*cfg.slippagePoints)*cfg.pointValue*cfg.contracts+2*cfg.feePerSide*cfg.contracts;
    if(realized-risk < -cfg.dailyLossLimit){i++;continue;}
    const target=entry+dir*stopPoints*cfg.rewardRisk;
    let exit=bars.at(-1).close-dir*cfg.slippagePoints, exitTime=bars.at(-1).time, reason="FIM_DOS_DADOS", exitIndex=bars.length-1;
    for(let j=i+1;j<bars.length;j++){
      const c=bars[j], stopHit=dir===1?c.low<=stop:c.high>=stop, targetHit=dir===1?c.high>=target:c.low<=target;
      if(stopHit){exit=stop-dir*cfg.slippagePoints;exitTime=c.time;reason="STOP";exitIndex=j;break;}
      if(targetHit){exit=target-dir*cfg.slippagePoints;exitTime=c.time;reason="ALVO";exitIndex=j;break;}
    }
    const pnl=Number((((exit-entry)*dir*cfg.pointValue*cfg.contracts)-2*cfg.feePerSide*cfg.contracts).toFixed(2));
    trades.push({entryTime:next.time,signalTime:b.time,exitTime,direction,entry,stop,target,exit,stopPoints:Number(stopPoints.toFixed(2)),pnl,reason});
    daily[day]=Number((realized+pnl).toFixed(2)); i=Math.max(i+1,exitIndex+1);
  }
  const wins=trades.filter(t=>t.pnl>0),losses=trades.filter(t=>t.pnl<0),grossWin=wins.reduce((s,t)=>s+t.pnl,0),grossLoss=-losses.reduce((s,t)=>s+t.pnl,0);
  return {trades,summary:{bars:bars.length,trades:trades.length,wins:wins.length,losses:losses.length,winRate:trades.length?100*wins.length/trades.length:0,net:trades.reduce((s,t)=>s+t.pnl,0),profitFactor:grossLoss?grossWin/grossLoss:null,daily,limit:cfg.dailyLossLimit,fees:cfg.feePerSide,slippage:cfg.slippagePoints,model:"Sinal no fechamento; entrada na próxima abertura; stop primeiro em empate OHLC."}};
}
