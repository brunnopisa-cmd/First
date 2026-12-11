# Registro de pesquisa — LN BTC BOT V3 DEV

## Dados / limitações

O histórico de pesquisa relatado foi derivado de arquivos públicos Binance Vision para BTCUSDT Futures. A janela relatada foi 2020-01 até 2026-11, com 727.488 candles de 5m e 7.578 registros de funding. Isso é um proxy: a LN Markets opera instrumento BTCUSD inverse, de modo que basis, mark price, funding, custos e regras de liquidação não são equivalentes automaticamente.

## Achados exploratórios reportados

- Breakout short-only: desempenho fraco em regimes amplos; não promover.
- Filtro de regime diário (close diário anterior abaixo de EMA20 e EMA50), TP exploratório de 3%: resultado anual relativo ao buy-and-hold BTC relatado como heterogêneo — 2020 +23,04; 2021 +0,70; 2022 +37,31; 2023 -70,10; 2024 -42,26; 2025 +3,85; 2026 parcial +35,11. Unidades e metodologia detalhada devem ser conferidas no relatório original antes de reutilizar estes números.
- Sensibilidade de 18 conjuntos de parâmetros foi mencionada; nenhuma promoção foi recomendada por risco de overfitting.
- Próxima linha de pesquisa registrada: regime-switching LONG/SHORT/FLAT com walk-forward e foco em drawdown, sem assumir que seja melhor antes de testar.

## Protocolo de validação a aplicar após recuperar os fontes

1. Separar treino, validação e teste cronologicamente; evitar leakage.
2. Walk-forward com janelas predefinidas e parâmetros limitados.
3. Simular taxas, funding, spread, slippage, mark price, margem e liquidação conforme regras do instrumento-alvo.
4. Avaliar retorno líquido, drawdown máximo, Sharpe/Sortino com cautela, profit factor, taxa de acerto, exposição, número de trades e estabilidade por regime/ano.
5. Comparar LONG, SHORT, FLAT e buy-and-hold; testar baseline simples.
6. Reportar resultados negativos também; não escolher estratégia apenas por retorno agregado.
7. Manter execução PAPER até revisão independente e aprovação explícita.

**Aviso:** os números acima são anotações de contexto prévio, não foram recalculados nesta commit.
