# WIN Strategy Lab

Aplicativo web instalável para Android para importar candles históricos do WIN exportados pelo Profit Pro e comparar três modelos experimentais.

## Abrir no celular
Após o deploy do GitHub Pages, acesse:
https://brunnopisa-cmd.github.io/First/

No Chrome Android: menu ⋮ → **Instalar app** ou **Adicionar à tela inicial**.

## Uso
1. Exporte candles de 1 minuto do WIN no Profit Pro para CSV.
2. Importe um único vencimento/contrato por vez.
3. Informe o risco máximo por operação e revise custos, slippage, limite diário e valor por ponto.
4. Execute a comparação A/B/C e inspecione métricas e operações.
5. Exporte as operações simuladas se precisar analisar em planilha.

## Modelos
- A: cruzamento EMA 9/21 com filtro RSI.
- B: hipótese SMC experimental (varredura de liquidez + candle de deslocamento).
- C: hipótese híbrida experimental (B + filtro direcional EMA).

B e C ainda não são implementação completa de toda a taxonomia SMC/Dow (CHoCH/BOS, FVG, Order Blocks e contexto confirmado de 5m/15m não estão integralmente implementados). Não trate os resultados como sinal operacional validado.

## Privacidade e limites
- Processamento local no navegador; o CSV não é enviado ao GitHub Pages.
- Não há conexão em tempo real com Profit, login de corretora ou envio de ordens.
- O simulador usa candles OHLC; não conhece sequência intrabar real. Resultado depende de hipóteses simplificadas de execução.
- Limite diário simulado não trava a conta. R$50/dia, máximo 2 contratos e R$0,20/ponto são valores de referência configuráveis, sujeitos à confirmação. Risco por trade precisa ser informado.
- Resultados passados não garantem desempenho futuro.

## Desenvolvimento
`npm test` — testes do motor com Node.js 22 ou superior.
Aplicativo estático em `web/`; deploy automatizado pelo GitHub Actions.
