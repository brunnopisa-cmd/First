# Integração LN Markets — pesquisa oficial

Pesquisa consultada em 11/12/2026. Esta nota é referência para a futura implementação, não significa que integração esteja pronta.

## Repositórios oficiais relevantes

- Bot educacional da organização LN Markets: https://github.com/ln-markets/trading-bot
- SDK Python atual: https://github.com/ln-markets/sdk-python
- Documentação REST: https://docs.lnmarkets.com/en/api/

## Bot oficial de referência (`ln-markets/trading-bot`)

O README descreve um bot simples orientado pelo resumo de análise técnica do TradingView (27 sinais, osciladores e médias móveis). Ele permite configurar estratégia, quantidade, alavancagem, intervalo, timeout e TP/SL, e limita-se a no máximo uma posição em execução no exemplo descrito. O README é explicitamente educacional e recomenda cuidado/testnet.

**Não copiar cegamente:** esse projeto foi descrito no README como dependente de versão antiga do pacote `ln-markets` (API v2); a documentação do SDK oficial mais recente mudou para REST v3 e Stream v1. O seu bot pretende ter lógica de estratégia própria e pesquisa/backtests; este exemplo é uma referência de integração e não uma validação de edge.

## SDK Python atual (repo oficial `ln-markets/sdk-python`)

README consultado documenta:

- Cliente REST v3 `LNMClient` e stream WebSocket v1.
- Mercado perp BTC: `instrument="inverse_perp"`, `pair="btc_usd"`.
- Métodos de market data do `client.perp`: ticker, candles, settlements de funding.
- Métodos privados isolados: novas posições, leitura de posições, fechar/cancelar, add margin, editar/remover stoploss e takeprofit, obter funding fees.
- Para endpoints públicos, rate limit informado: 1 request/s; WebSocket RPC limit informado: 10 mensagens/s por socket. O código deverá implementar pacing, reconexão, backoff e tratamento de erros.
- SDK recomenda chaves e credenciais privadas na configuração do cliente. Não registrar nem subir essas credenciais em repositório.

## Decisões para nossa integração

1. Fazer primeiro adapter de dados públicos e PAPER; manter execução de trades desligada.
2. Preferir SDK oficial v3, com pinning de versão após validar ambiente e compatibilidade.
3. Confirmar no instrumento alvo as unidades de margem/quantidade, regras de TP/SL, stop, mark/index price, taxas e funding.
4. Nunca usar funções de deposit/withdraw no bot; fora de escopo.
5. Credenciais, quando e se necessárias, entram só via secrets/env no backend protegido; não na UI, GitHub Pages, logs ou commits.
6. Não tratar o bot oficial baseado em TradingView como estratégia superior; benchmark apenas.

## Fontes

- LN Markets trading bot README: https://github.com/ln-markets/trading-bot (acessado 11/12/2026).
- LN Markets SDK Python README: https://github.com/ln-markets/sdk-python (acessado 11/12/2026).
- LN Markets REST API: https://docs.lnmarkets.com/en/api/ (acessado 11/12/2026).
