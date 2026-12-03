const num = (v) => {
  let s=String(v ?? '').trim().replace(/\\s/g,'');
  const comma=s.lastIndexOf(','), dot=s.lastIndexOf('.');
  if(comma>=0&&dot>=0) s=comma>dot?s.replace(/\\./g,'').replace(',','.'):s.replace(/,/g,'');
  else if(comma>=0) s=s.replace(',','.');
  const n=Number(s);
  if (!Number.isFinite(n)) throw new Error(`número inválido: ${v}`);
  return n;
};
function splitCsvLine(line, delimiter) {
  const out=[]; let cell='', quoted=false;
  for(let i=0;i<line.length;i++){
    const c=line[i];
    if(c==='"' && line[i+1]==='"' && quoted){cell+='"';i++;}
    else if(c==='"') quoted=!quoted;
    else if(c===delimiter && !quoted){out.push(cell.trim());cell='';}
    else cell+=c;
  }
  if(quoted) throw new Error('aspas não fechadas no CSV');
  out.push(cell.trim()); return out;
}
function parseTime(raw) {
  const s=String(raw).trim();
  if(/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?$/.test(s)) return new Date(s.replace(' ','T')+'-03:00');
  const m=s.match(/^(\d{2})\/(\d{2})\/(\d{4})[ ,T]+(\d{2}):(\d{2})(?::(\d{2}))?$/);
  if(m) return new Date(`${m[3]}-${m[2]}-${m[1]}T${m[4]}:${m[5]}:${m[6]||'00'}-03:00`);
  const d=new Date(s);
  if(!Number.isFinite(d.getTime())) throw new Error(`data/hora inválida ou ambígua: ${s}`);
  return d;
}
export function validateCandles(rows) {
  if(!Array.isArray(rows)||!rows.length) throw new Error('CSV sem candles');
  let prev=-Infinity; const symbols=new Set();
  rows.forEach((r,i)=>{
    const t=new Date(r.timestamp).getTime();
    if(!Number.isFinite(t)||t<=prev) throw new Error(`timestamps fora de ordem ou duplicados na linha ${i+2}`);
    prev=t;
    if(![r.open,r.high,r.low,r.close].every(Number.isFinite)||r.high<Math.max(r.open,r.close,r.low)||r.low>Math.min(r.open,r.close,r.high)) throw new Error(`OHLC inválido na linha ${i+2}`);
    if(r.volume!=null&&(!Number.isFinite(r.volume)||r.volume<0)) throw new Error(`volume inválido na linha ${i+2}`);
    if(r.symbol) symbols.add(r.symbol.toUpperCase());
  });
  if(symbols.size>1) throw new Error('CSV contém contratos misturados; importe um vencimento por vez');
  return rows;
}
export function parseCandlesCsv(text) {
  const lines=String(text).replace(/^\uFEFF/,'').split(/\r?\n/).filter(x=>x.trim());
  if(lines.length<2) throw new Error('CSV vazio ou sem linhas de candles');
  const delimiter=(lines[0].match(/;/g)||[]).length>(lines[0].match(/,/g)||[]).length?';':',';
  const headers=splitCsvLine(lines[0],delimiter).map(x=>x.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]/g,''));
  const aliases={timestamp:['timestamp','datetime','date','time','datahora','data'],open:['open','abertura'],high:['high','max','maxima'],low:['low','min','minima'],close:['close','fechamento','ultimo','last'],volume:['volume','vol'],symbol:['symbol','ticker','ativo','contrato']};
  const ix={}; for(const [key,opts] of Object.entries(aliases)){ix[key]=headers.findIndex(h=>opts.includes(h));}
  for(const key of ['timestamp','open','high','low','close']) if(ix[key]<0) throw new Error(`coluna obrigatória ausente: ${key}`);
  const rows=lines.slice(1).map((line,i)=>{
    const c=splitCsvLine(line,delimiter); if(c.length!==headers.length) throw new Error(`quantidade de colunas incorreta na linha ${i+2}`);
    return {timestamp:parseTime(c[ix.timestamp]).toISOString(),open:num(c[ix.open]),high:num(c[ix.high]),low:num(c[ix.low]),close:num(c[ix.close]),volume:ix.volume>=0&&c[ix.volume]!==''?num(c[ix.volume]):null,symbol:ix.symbol>=0?c[ix.symbol]:''};
  });
  return validateCandles(rows);
}
export function ema(values, period) {
  const out=Array(values.length).fill(null); if(!values.length||period<1)return out;
  const k=2/(period+1); let v=values[0]; out[0]=v;
  for(let i=1;i<values.length;i++){v=values[i]*k+v*(1-k);out[i]=v;} return out;
}
export function rsi(values, period=14) {
  const out=Array(values.length).fill(null); if(values.length<=period)return out;
  let gain=0,loss=0;
  for(let i=1;i<=period;i++){const d=values[i]-values[i-1];gain+=Math.max(d,0);loss+=Math.max(-d,0);}
  gain/=period;loss/=period;out[period]=loss===0?100:100-100/(1+gain/loss);
  for(let i=period+1;i<values.length;i++){const d=values[i]-values[i-1];gain=(gain*(period-1)+Math.max(d,0))/period;loss=(loss*(period-1)+Math.max(-d,0))/period;out[i]=loss===0?100:100-100/(1+gain/loss);}
  return out;
}
const dayKey=t=>new Date(t).toLocaleDateString('en-CA',{timeZone:'America/Sao_Paulo'});
function signalCandidates(rows) {
  const closes=rows.map(x=>x.close), fast=ema(closes,9), slow=ema(closes,21), mom=rsi(closes,14);
  const out={A:[],B:[],C:[]}; let swingHigh=-Infinity,swingLow=Infinity;
  for(let i=25;i<rows.length-1;i++){
    const p=rows[i],prev=rows[i-1], prior=rows.slice(Math.max(0,i-12),i);
    const hi=Math.max(...prior.map(x=>x.high)),lo=Math.min(...prior.map(x=>x.low));
    const body=Math.abs(p.close-p.open), range=Math.max(1,p.high-p.low);
    const longA=fast[i]>slow[i]&&fast[i-1]<=slow[i-1]&&mom[i]>52;
    const shortA=fast[i]<slow[i]&&fast[i-1]>=slow[i-1]&&mom[i]<48;
    if(longA||shortA) out.A.push({index:i+1,side:longA?'long':'short',reason:'Cruzamento EMA 9/21 + RSI'});
    const sweepDown=p.low<lo&&p.close>lo&&p.close>p.open;
    const sweepUp=p.high>hi&&p.close<hi&&p.close<p.open;
    const displacement=body/range>=0.55;
    if(sweepDown&&displacement) out.B.push({index:i+1,side:'long',reason:'Sweep de mínima + deslocamento'});
    if(sweepUp&&displacement) out.B.push({index:i+1,side:'short',reason:'Sweep de máxima + deslocamento'});
    const trendUp=fast[i]>slow[i]&&p.close>fast[i],trendDown=fast[i]<slow[i]&&p.close<fast[i];
    if(sweepDown&&displacement&&trendUp) out.C.push({index:i+1,side:'long',reason:'SMC + filtro direcional EMA'});
    if(sweepUp&&displacement&&trendDown) out.C.push({index:i+1,side:'short',reason:'SMC + filtro direcional EMA'});
    swingHigh=Math.max(swingHigh,p.high);swingLow=Math.min(swingLow,p.low);
  }
  return out;
}
export function simulate(rows, signals, cfg) {
  const trades=[]; let daily={}; let lastExitIndex=-1; const pointValue=cfg.pointValue??0.2, cap=Math.min(2,Math.max(1,Number(cfg.contracts)||1));
  for(const s of signals){
    const day=dayKey(rows[s.index]?.timestamp||'');
    if((daily[day]||0)<=-(Number(cfg.dailyStop)||50)) continue;
    const bar=rows[s.index]; if(!bar||s.index>=rows.length||s.index<=lastExitIndex)continue;
    const entry=bar.open, stopDistance=Math.abs(entry-(s.stop??(s.side==='long'?entry- Math.max(10,entry*0.00025):entry+Math.max(10,entry*0.00025))));
    const risk=Math.max(1,Number(cfg.riskPerTrade)||0); if(!risk) continue;
    const fee=Number(cfg.feePerSide)||0, slip=Math.max(0,Number(cfg.slippagePoints)||0);
    const contracts=Math.min(cap,Math.max(0,Math.floor(risk/(stopDistance*pointValue+fee*2+slip*2*pointValue))));
    if(!contracts)continue;
    const stop=s.stop??(s.side==='long'?entry-stopDistance:entry+stopDistance);
    const target=s.target??(s.side==='long'?entry+stopDistance*1.5:entry-stopDistance*1.5);
    let exit=rows.at(-1).close, reason='fim dos dados', exitIndex=rows.length-1;
    for(let j=s.index;j<rows.length;j++){
      const b=rows[j], stopHit=s.side==='long'?b.low<=stop:b.high>=stop, targetHit=s.side==='long'?b.high>=target:b.low<=target;
      if(stopHit||targetHit){exit=stopHit?(s.side==='long'?Math.min(stop,b.open):Math.max(stop,b.open)):target;reason=stopHit?'stop (conservador)':'alvo';exitIndex=j;break;}
    }
    const points=(s.side==='long'?exit-entry:entry-exit)-slip*2;
    const gross=points*pointValue*contracts, costs=fee*2*contracts, net=gross-costs;
    daily[day]=(daily[day]||0)+net; lastExitIndex=exitIndex;
    trades.push({...s,entry,exit,exitIndex,contracts,points,gross,costs,net,reason,day,dailyNet:daily[day]});
  }
  return trades;
}
export function buildSignals(rows,cfg) {
  const candidates=signalCandidates(rows), output={};
  for(const key of Object.keys(candidates)) output[key]=simulate(rows,candidates[key].map(s=>({...s,stop:rows[s.index]?.open+(s.side==='long'?-15:15),target:rows[s.index]?.open+(s.side==='long'?22.5:-22.5)})),cfg);
  return output;
}
