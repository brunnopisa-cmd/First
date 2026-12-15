# Q-Learning para operações curtas (PAPER)

## Objetivo
Adicionar uma camada experimental de aprendizado por reforço ao bot BTC. O agente tabular escolhe exposição-alvo SHORT (-1), FLAT (0) ou LONG (+1) a cada candle fechado. A ação é tomada após o fechamento de um candle e recebe recompensa pela variação até o fechamento seguinte, sem usar o futuro na decisão.

## Estado observado
- Tendência relativa EMA 8 / EMA 21, discretizada em baixa/neutra/alta.
- Momentum de três candles, discretizado em baixa/neutra/alta.
- Volatilidade recente, baixa/alta.
- Exposição atual (-1/0/+1).

## Recompensa
Retorno direcional multiplicado pela alavancagem configurada, menos custo por mudança de exposição. O padrão é alavancagem 1x e taxa estimada de 0,06% por lado. São custos simplificados para pesquisa; devem ser substituídos pelos custos reais do contrato LN Markets antes de qualquer conclusão.

## Protocolo de validação
1. Obter candles reais de fonte identificada e guardar timestamp, OHLCV e origem.
2. Separar cronologicamente 70% treino / 30% teste, sem embaralhar.
3. Treinar somente no trecho inicial; avaliar greedy no trecho posterior.
4. Comparar no mesmo teste: buy-and-hold, estratégia baseline e Q-Learning, todos com taxas e slippage equivalentes.
5. Repetir walk-forward em múltiplas janelas e regimes; reportar retorno líquido, drawdown, número de trades, taxa de acerto, profit factor e exposição.
6. Exigir amostra suficiente (idealmente centenas de operações) e estabilidade fora da amostra antes de considerar qualquer promoção.

## Limitações e segurança
- É um agente tabular experimental, não uma estratégia comprovada.
- O código não obtém dados, não roda continuamente, não envia ordens e não integra a API LN Markets.
- Não modela funding, slippage, spread, liquidação ou regras de contratos inverse.
- PAPER apenas. Não usar resultados sintéticos dos testes unitários como evidência de rentabilidade.
