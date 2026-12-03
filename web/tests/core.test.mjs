import test from 'node:test';
import assert from 'node:assert/strict';
import { parseCandlesCsv, validateCandles, ema, rsi, buildSignals, simulate } from '../src/core.js';

const csv = 'timestamp,open,high,low,close,volume,symbol\n2026-11-02 09:00:00,130000,130020,129995,130010,120,WINZ26\n2026-11-02 09:01:00,130010,130030,130000,130025,150,WINZ26\n';
test('parses Profit CSV and preserves timestamps and symbol', () => {
  const rows = parseCandlesCsv(csv);
  assert.equal(rows.length, 2);
  assert.equal(rows[0].symbol, 'WINZ26');
  assert.equal(rows[1].close, 130025);
});
test('rejects malformed OHLC and mixed contracts', () => {
  assert.throws(() => parseCandlesCsv('timestamp,open,high,low,close\n2026-11-02 09:00:00,10,8,9,10\n'), /OHLC/);
  assert.throws(() => parseCandlesCsv('timestamp,open,high,low,close,symbol\n2026-11-02 09:00:00,10,12,9,11,WINZ26\n2026-11-02 09:01:00,11,13,10,12,WINJ27\n'), /contratos/i);
});
test('validates increasing unique timestamps', () => {
  const rows = parseCandlesCsv(csv);
  assert.throws(() => validateCandles([rows[1], rows[0]]), /ordem/i);
});
test('EMA and RSI return finite indicator values', () => {
  const values = Array.from({length:40}, (_,i)=>100+i);
  assert.ok(Number.isFinite(ema(values, 9).at(-1)));
  assert.ok(rsi(values, 14).at(-1) > 50);
});
test('generates A, B and C result sets without future data', () => {
  const rows = Array.from({length:120}, (_,i)=>{
    const c=130000 + Math.sin(i/4)*35 + i*0.8;
    return {timestamp:new Date(Date.UTC(2026,10,2,12,i)).toISOString(),open:c-2,high:c+8,low:c-8,close:c,volume:100,symbol:'WINZ26'};
  });
  const results=buildSignals(rows, {riskPerTrade:15,dailyStop:50,pointValue:0.2,contracts:1,feePerSide:0,slippagePoints:0});
  assert.deepEqual(Object.keys(results).sort(), ['A','B','C']);
  for (const trades of Object.values(results)) assert.ok(Array.isArray(trades));
});
test('simulation respects daily loss stop and contract cap', () => {
  const rows = Array.from({length:4}, (_,i)=>({timestamp:new Date(Date.UTC(2026,10,2,12,i)).toISOString(),open:100,high:101,low:90,close:91,volume:1,symbol:'WINZ26'}));
  const result=simulate(rows,[{index:0,side:'long',stop:90,target:120},{index:1,side:'long',stop:90,target:120}],{riskPerTrade:100,dailyStop:3,pointValue:0.2,contracts:9,feePerSide:0,slippagePoints:0});
  assert.ok(result.every(t=>t.contracts<=2));
  assert.equal(result.length, 1, 'must stop opening trades after daily net loss limit');
});

test('simulation does not overlap trades and resolves stop before target', () => {
  const rows = [
    {timestamp:'2026-11-02T12:00:00.000Z',open:100,high:105,low:95,close:102,volume:1,symbol:'WINZ26'},
    {timestamp:'2026-11-02T12:01:00.000Z',open:100,high:125,low:89,close:110,volume:1,symbol:'WINZ26'},
    {timestamp:'2026-11-02T12:02:00.000Z',open:100,high:101,low:99,close:100,volume:1,symbol:'WINZ26'}
  ];
  const result=simulate(rows,[{index:0,side:'long',stop:90,target:120},{index:1,side:'long',stop:90,target:120}],{riskPerTrade:15,dailyStop:50,pointValue:0.2,contracts:1,feePerSide:0,slippagePoints:0});
  assert.equal(result.length,1,'second trade must not open while first is still active');
  assert.equal(result[0].reason,'stop (conservador)');
  assert.equal(result[0].exit,90);
});

test('parses Brazilian semicolon CSV with decimal comma and thousands separator', () => {
  const rows=parseCandlesCsv('Data;Abertura;Máxima;Mínima;Fechamento;Ativo\n02/11/2026 09:00;130.000,00;130.020,00;129.995,00;130.010,00;WINZ26');
  assert.equal(rows[0].open,130000);
  assert.equal(rows[0].close,130010);
});
