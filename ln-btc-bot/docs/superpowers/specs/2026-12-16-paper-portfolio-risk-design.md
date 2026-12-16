# Motor de carteira PAPER — design

## Intenção
Evoluir o LN BTC Bot sem fingir que a simulação atual é uma integração de exchange. A primeira entrega confiável é um motor PAPER que administra várias posições simultâneas, dimensiona cada entrada como percentual do capital livre e aplica limites de risco previsíveis. Isso cria uma base testável antes de conectar dados contínuos ou qualquer roteamento de ordens.

## Objetivos
- Suportar até 50 posições PAPER simultâneas.
- Dimensionar margem de cada nova posição como percentual configurável da margem livre.
- Permitir alavancagem configurável de 1x a 50x no ambiente de pesquisa; a política operacional desejada para eventual uso real continua sendo 10x–50x.
- Calcular PnL, taxas estimadas, SL/TP e PnL não realizado para cada posição.
- Aplicar limite de perda diária e bloquear novas entradas quando atingido.
- Expor estado serializável e declarar explicitamente PAPER / live_orders_enabled=false.

## Fora de escopo
- API, websocket ou ordens LN Markets.
- Uso ou leitura de credenciais.
- Execução 24/7, hospedagem, interface gráfica e publicação.
- Promessa de rentabilidade ou promoção do Q-Learning para controle de capital.
- Modelo fiel de contrato inverse BTCUSD, funding, spread, slippage, liquidação ou execução intrabar.

## Abordagens consideradas
1. Alterar o motor atual diretamente: menos código duplicado, mas arrisca quebrar a API de simulação existente e mistura a primeira carteira multi-posição com o modelo simplificado atual.
2. Criar portfolio_engine.py separado (escolhida): preserva o motor atual e permite testar isoladamente a carteira multi-posição. Depois de validado, poderá substituir o motor antigo por integração explícita.
3. Construir logo um executor LN Markets: rejeitada nesta etapa; faltam modelo de contrato, feed e controles de execução comprovados, e uma falha pode movimentar dinheiro real.

## Desenho escolhido
Novo PortfolioEngine e PortfolioConfig em ln_btc_bot/portfolio_engine.py, com posições identificadas individualmente, margem por percentual da margem livre, limite máximo de 50 posições, cálculo linear de PnL como proxy de pesquisa, taxas estimadas, stop, take-profit, PnL aberto e trava diária. O modelo linear será rotulado como PAPER e não será usado para inferir o PnL real do contrato inverse da LN Markets.

## Restrições e critérios de segurança
- O motor novo nunca envia ordens; live_orders_enabled é sempre false.
- Percentual por operação é aplicado sobre a margem livre no momento da entrada, não sobre saldo fixo em sats.
- Uma posição não pode ser aberta se a carteira estiver travada, sem margem livre ou no limite de posições.
- Stop-loss tem prioridade se um preço observado cruzar simultaneamente stop e take-profit.
- O PnL de stop pode exceder o limite planejado em gaps; não há garantia de preço de execução.
- Testes usam somente dados determinísticos e não são evidência de rentabilidade.
- Credenciais nunca entram no repositório.

## Decisões deixadas ao implementador
- Usar somente biblioteca padrão e unittest, seguindo o projeto atual.
- Manter o motor antigo intacto nesta primeira entrega.
- Usar max_daily_loss_pct sobre o saldo no início do dia, reiniciando o período por dia UTC (timestamp // 86400).
