# LN BTC BOT V3 DEV — reconstrução controlada

> Estado: **núcleo inicial PAPER implementado**; não é ainda a réplica do bot original do PC nem está conectado à LN Markets.

Esta pasta é independente do **WIN Trading Desk** existente na raiz do repositório.

## Núcleo executável inicial

- Módulo Python: `ln_btc_bot/paper_engine.py`
- Sinal candidato: filtro de tendência EMA20/EMA50 e rompimento do intervalo das 3 candles fechadas anteriores.
- Simulação de posição LONG/SHORT com margem e alavancagem ajustáveis.
- Stop-loss e take-profit; estimação simples de taxas; PnL realizado e trava por perda diária.
- Snapshot de estado para integração futura com painel.
- Testes unitários adicionados em `tests/test_paper_engine.py`.

**O sinal é apenas uma hipótese de pesquisa. Não está validado como lucrativo.** A estratégia mais completa (hierarquia de fractais/tempos maiores, recuos e consolidação, regimes de mercado) precisa de implementação e backtest dedicado.

## Executar testes

No terminal, dentro desta pasta:
```bash
python -m unittest discover -s tests -v
```

O workflow GitHub Actions também executa esses testes.

## Limitações atuais

- Não conectado à API, websocket ou conta LN Markets.
- Nenhuma ordem real pode ser enviada por este módulo.
- Simulação usa PnL linear sobre preço; não modela corretamente contratos inverse BTCUSD, funding, liquidação, slippage, sequência intrabar ou regras de execução LN Markets.
- O bot original do PC remoto ainda precisa ser acessado para revisão e importação fiel.
- O front-end GitHub Pages não executa backend Python continuamente.

## Registro histórico do trabalho anterior

- Foi reportado anteriormente modo PAPER ONLINE e uma posição simulada SHORT; esse status não foi revalidado nesta reconstrução.
- Foram reportados 28 testes aprovados no projeto local; não reproduzidos nesta base.
- Pesquisa anterior usou candles BTCUSDT Futures Binance Vision como proxy, 2020-01 a 2026-11: 727.488 candles de 5m e 7.578 registros funding reportados. A proxy não é equivalente ao LN Markets BTCUSD inverse.
- A hipótese short-only exploratória apresentou desempenho variável por ano e não foi promovida.

## Segurança

- PAPER por padrão; ordens reais desabilitadas.
- Não versionar API keys, tokens, senhas, `.env` ou credenciais.
- Backtests são pesquisa, não garantia de retorno.
