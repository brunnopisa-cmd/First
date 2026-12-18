# LN BTC BOT V3 DEV — reconstrução controlada

## Grok Bot Advanced (dashboard PAPER)

A interface React de demonstração com seis agentes coordenados está disponível em [`grok-bot-advanced.html`](./grok-bot-advanced.html). Ela inicia com US$ 42,18 fictícios, permite alavancagem configurável até 20x e simula uma posição por vez, com TP/SL e encerramento após cinco ciclos. O preço e o volume são sintéticos; o motor de agentes é uma demonstração simplificada no navegador, não está conectado à LN Markets e não envia ordens. O Q-Learning existente permanece separado e ainda não foi integrado a esse painel.


> Estado: **núcleo PAPER e agente Q-Learning experimental implementados**; ainda não é a réplica do bot original do PC nem está conectado à LN Markets.

Esta pasta é independente do **WIN Trading Desk** existente na raiz do repositório.

## Núcleo executável

- Motor PAPER: `ln_btc_bot/paper_engine.py`.
- Sinal baseline: tendência EMA20/EMA50 e rompimento do intervalo das 3 candles fechadas anteriores.
- Simulação de posição LONG/SHORT com margem e alavancagem ajustáveis, SL/TP, taxas estimadas, PnL e trava diária.
- **Agente experimental Q-Learning:** `ln_btc_bot/q_learning.py`; escolhe exposição SHORT/FLAT/LONG em candles fechados, aprende com retorno líquido simplificado e permite avaliação cronológica fora da amostra.
- Protocolo e limitações do agente: `docs/q-learning.md`.
- Testes: `tests/test_paper_engine.py` e `tests/test_q_learning.py`.

**Q-Learning ainda não foi validado como lucrativo nem conectado ao fluxo contínuo de mercado.** É uma camada de pesquisa separada, não substitui o motor de execução. A estratégia mais completa (hierarquia de fractais/tempos maiores, recuos, consolidação e regimes de mercado) ainda exige implementação e backtest dedicado.

## Executar testes

No terminal, dentro desta pasta:
```bash
python -m unittest discover -s tests -v
```

O workflow GitHub Actions também executa esses testes.

## Limitações atuais

- Não conectado à API, websocket ou conta LN Markets.
- Nenhuma ordem real pode ser enviada por estes módulos.
- PnL simplificado; ainda não modela corretamente contratos inverse BTCUSD, funding, spread, slippage, liquidação ou sequência intrabar.
- O Q-Learning depende de candles históricos fornecidos pelo chamador; não coleta dados nem opera continuamente.
- O agente usa taxa estimada de 0,06% por lado e alavancagem 1x por padrão. Não interpretar resultados sem custos reais e benchmark equivalente.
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
