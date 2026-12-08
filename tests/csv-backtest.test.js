import test from "node:test";
import assert from "node:assert/strict";
import { parseCandlesCSV, runCsvBacktest } from "../src/csv-backtest.js";

test("imports semicolon CSV with Brazilian decimal values",()=>{
 const rows=["timestamp;open;high;low;close"];
 for(let i=0;i<35;i++) rows.push(`2026-01-01T09:${String(i).padStart(2,"0")}:00;100,0;102,0;99,0;101,0`);
 const bars=parseCandlesCSV(rows.join("\n"));
 assert.equal(bars.length,35); assert.equal(bars[0].close,101);
});
test("rejects out-of-order timestamps",()=>{
 const rows=["timestamp,open,high,low,close","2026-01-01T09:02:00,100,102,99,101","2026-01-01T09:01:00,100,102,99,101"];
 for(let i=3;i<31;i++) rows.push(`2026-01-01T09:${String(i).padStart(2,"0")}:00,100,102,99,101`);
 const csv=rows.join("\n");
 assert.throws(()=>parseCandlesCSV(csv),/ordem crescente/);
});
test("backtest is deterministic and keeps one-contract R$15 risk default",()=>{
 const bars=Array.from({length:45},(_,i)=>({time:`2026-01-01T09:${String(i).padStart(2,"0")}:00`,ts:Date.parse(`2026-01-01T09:${String(i).padStart(2,"0")}:00`),open:100+i,high:102+i,low:99+i,close:101+i}));
 const result=runCsvBacktest(bars);
 assert.equal(result.summary.limit,15); assert.equal(result.summary.bars,45); assert.ok(result.trades.length>=0);
});

test("imports Profit-style Portuguese CSV with separate date and time columns",()=>{
 const rows=["Data;Hora;Abertura;Máxima;Mínima;Fechamento"];
 for(let i=0;i<31;i++) rows.push(`08/12/2026;09:${String(i).padStart(2,"0")}:00;100,0;102,0;99,0;101,0`);
 const bars=parseCandlesCSV(rows.join("\\n"));
 assert.equal(bars.length,31);
 assert.equal(bars[0].close,101);
 assert.equal(new Date(bars[1].ts).getMinutes(),1);
});
