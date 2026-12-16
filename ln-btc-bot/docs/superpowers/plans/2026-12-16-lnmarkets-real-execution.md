# Plano de implementação — bot REAL LN Markets

> Plano técnico de implementação. O modo PAPER é somente teste; o destino final é execução REAL pela API oficial.

**Goal:** Entregar backend persistente para operar BTC/USD inverse perpetual na LN Markets, com ordens reais, controle de risco, reconciliação e dashboard.

**Architecture:** SDK oficial Python LN Markets; REST v3 para comandos e reconciliação; Stream v1 para dados/eventos; motor de estratégia independente; risk manager; executor idempotente; SQLite; UI cliente.

**Spec:** docs/superpowers/specs/2026-12-16-lnmarkets-real-execution-design.md

## Task 1 — SDK gateway e configuração segura
- [ ] Ler os métodos/modelos do SDK oficial e fixar uma versão compatível.
- [ ] Criar configuração por ambiente (signet/mainnet), carregada de env vars/secret store.
- [ ] Criar gateway tipado para ping, markets, account, ticker, candles e running/open trades.
- [ ] Nunca solicitar permissão de saque; falhar com mensagem clara se faltarem permissões read/trade.
- [ ] Escrever testes com cliente mockado para respostas válidas, 401/403, 429, timeout e payload malformado.
- [ ] Executar testes locais e CI.

## Task 2 — Stream e reconciliação
- [ ] Conectar ao Stream v1 e autenticar conforme SDK oficial.
- [ ] Subscrever ticker BTC, candles fechados e eventos privados de trades.
- [ ] Implementar heartbeat, reconexão e resubscrição.
- [ ] Após cada reconexão, consultar REST e reconciliar posições e ordens abertas antes de rearmar estratégias.
- [ ] Testar eventos duplicados, fora de ordem e desconexão prolongada.

## Task 3 — Executor real isolado
- [ ] Implementar abertura em /perp/isolated/trade no mercado inverse_perp/btc_usd.
- [ ] Dimensionar margem em sats a partir de percentual da margem disponível confirmada pela API.
- [ ] Aplicar alavancagem selecionada entre 10x e 50x.
- [ ] Definir stoploss e takeprofit nativos no envio, quando suportados pela API/modelo atual.
- [ ] Gerar clientId único e persistir antes do envio; timeout ambíguo deve consultar a ordem por clientId antes de tentar novamente.
- [ ] Implementar atualização/remoção de stoploss e takeprofit e fechamento de trade.
- [ ] Testar com mocks e validar o fluxo em signet se a plataforma oferecer credenciais/mercado compatíveis.

## Task 4 — Risk manager
- [ ] Limite de posições do bot configurável até 50, respeitando também os limites retornados/aceitos pela plataforma.
- [ ] Limite de margem por operação como % da margem disponível.
- [ ] Limites agregados de margem, exposição, perda diária e drawdown.
- [ ] Rejeitar entrada com saldo/margem insuficiente, spread/cotação obsoleta, stop ausente ou preço próximo à liquidação.
- [ ] Kill switch: bloquear novas entradas e cancelar ordens pendentes; fechar posições exige ação própria e explícita.
- [ ] Testes de fronteira e de corrida para evitar entradas concorrentes acima do limite.

## Task 5 — Estratégias e avaliação
- [ ] Implementar scalp de tendência, range e breakout como modos separados.
- [ ] Regime de mercado seleciona/filtra o modo; não força trades quando o sinal não existe.
- [ ] Comparar com baseline e custos LN Markets (taxas, funding, spread e execução).
- [ ] Q-Learning apenas como recomendador em sombra até demonstrar ganho fora da amostra; nunca altera os limites de risco.
- [ ] Walk-forward com dados de fonte LN Markets e relatório de drawdown/profit factor/expectancy.

## Task 6 — Dashboard e operação contínua
- [ ] Backend persistente (não GitHub Pages isolado) e API interna autenticada.
- [ ] Dashboard mobile com conexão, REAL/PAPER, margem, PnL, posições, markers, logs e modos.
- [ ] Controles start/pause/continue/restart e fechamento individual/geral com confirmação.
- [ ] Monitor de saúde, logs sem segredos, alertas e watchdog.
- [ ] Deploy 24/7 e teste de recuperação após reinício.

## Task 7 — Teste mínimo em conta real
- [ ] Exibir resumo exato de instrumento, lado, margem, alavancagem, stop, perda potencial e custo estimado.
- [ ] Exigir autorização explícita no momento do teste.
- [ ] Abrir a menor ordem permitida pela API/conta, capturar trade ID, fechar imediatamente e consultar histórico para confirmar.
- [ ] Não iniciar operação contínua automaticamente após o teste.

## Critério de conclusão
Só declarar REAL operacional depois de uma ordem confirmada pela API, evento/estado da posição, fechamento confirmado e registro no histórico. PAPER, testes mockados ou deploy do dashboard não contam como integração real.
