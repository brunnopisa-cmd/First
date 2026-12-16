# LN Markets — arquitetura de execução real

## Objetivo final
Entregar um bot utilizável que opere posições reais no mercado BTC/USD da LN Markets, e não um painel PAPER. O motor PAPER é apenas um harness de teste para validar regras e gestão de risco. A execução real será implementada por um adaptador isolado usando o SDK oficial da LN Markets.

## Integração oficial
- REST v3: https://api.lnmarkets.com/v3/
- Stream v1: wss://stream.lnmarkets.com/v1
- SDK oficial Python: https://github.com/ln-markets/sdk-python
- Mercado BTC: instrument=inverse_perp, pair=btc_usd.
- Usar a API /perp; não iniciar integração nova com endpoints /futures depreciados.
- Operações isoladas para limitar o risco por posição.
- Permissões mínimas da chave: leitura de conta/posições e futures:isolated:write. Não solicitar permissão de saque.

## Componentes
1. **LN Markets Gateway** — cliente oficial autenticado; leitura de conta, margem disponível, mercados, candles, ticker, posições abertas e histórico; abertura, atualização de SL/TP e fechamento.
2. **Market Stream** — WebSocket oficial para ticker/candles e eventos privados de trades; reconexão, heartbeat, resubscrição e sincronização REST após reconexão.
3. **Strategy Engine** — modos selecionáveis (scalp de tendência, range e breakout); só toma decisão com candles fechados e contexto de regime.
4. **Risk Manager** — percentagem da margem disponível por entrada, alavancagem 10x–50x configurável, teto de 50 posições do bot (sujeito aos limites reais da plataforma), limite de perda diária, exposição total, bloqueio em dados obsoletos, proteção contra liquidação e stop obrigatório.
5. **Execution Manager** — ordem a mercado/limite, clientId único por ordem, retry idempotente, confirmação por evento e reconciliação por REST; nunca repetir uma ordem incerta com um clientId novo.
6. **Persistence / Audit** — SQLite para configurações, estado, clientIds, trades e eventos; nunca persistir API secret em banco ou logs.
7. **Dashboard** — estado REAL/PAPER explícito, conexão, margem, posições, PnL, alavancagem, marcadores de entrada/saída e controles de start/pause/close-all.

## Segurança operacional
- Não existe botão genérico que altere silenciosamente PAPER para REAL.
- REAL exige configuração explícita do ambiente e chave com permissão de trade; chave de saque não é necessária.
- Um kill switch bloqueia novas entradas imediatamente e tenta cancelar ordens pendentes; fechar posições abertas é ação separada e visível.
- Toda ordem recebe clientId único; timeout de abertura exige consulta pelo mesmo clientId antes de qualquer retry.
- Após reinício/reconexão, sincronizar conta, ordens abertas e posições em andamento antes de liberar novas entradas.
- Limites locais de risco prevalecem sobre qualquer sinal ou ação do Q-Learning.
- Sem cotação recente, divergência de estado, relógio fora de sincronia ou falha de autenticação: bloquear novas entradas.
- API secret/passphrase só em variáveis de ambiente ou secret store local do host; nunca em GitHub, frontend, logs ou chat.

## Fases de entrega
1. Gateway oficial + testes unitários mockados; validação de assinatura/SDK, account read e market data.
2. Stream real-time + reconexão + reconciliação REST.
3. Execução isolada /perp com clientId, SL/TP e fechamento; testes em signet quando compatível com credenciais.
4. Teste de fumaça em mainnet: apenas após confirmação explícita no momento do teste, abrir a menor posição permitida pelo mercado/conta e fechar imediatamente; validar trade ID e histórico na plataforma.
5. Estratégias, backtests com custos reais, limites de risco, dashboard e deploy de backend 24/7.
6. Operação assistida com limite de capital e alavancagem definidos; expansão somente após evidência.

## Critérios de aceitação do produto
- Uma ordem REAL só é considerada enviada quando API retorna trade ID e o estado é confirmado via Stream/REST.
- Posições exibem preço de entrada, quantidade, margem, alavancagem, liquidação, SL/TP e PnL reportado pela LN Markets.
- O fechamento é confirmado por estado closed e registro de PnL; resposta HTTP isolada não basta.
- Nenhum retry pode criar ordem duplicada.
- A interface identifica indisponibilidade e nunca exibe estado PAPER como REAL.
- Bot pode reiniciar e reconciliar posições sem duplicar ordens.
- Testes automáticos cobrem erros de rede, 401/403, 429, timeout ambíguo, eventos duplicados, reconnect, limite de perda e kill switch.

## Fora do escopo
- Garantia de lucro ou meta diária garantida.
- Saques automáticos.
- Q-Learning com autoridade para ignorar risco.
- Executar no navegador/GitHub Pages sem backend persistente. A UI é cliente; o executor precisa de processo backend sempre ativo.
