# LN BTC BOT V3 DEV

Reconstrução sincronizada do projeto original do computador. Esta pasta é separada do protótipo `ln-btc-bot/` que já existia no repositório.

## Estado verificado em 17/12/2026

- Serviço 1m local em `127.0.0.1:8769`: API ONLINE, modo **LIVE DISARMED**, roteamento real desabilitado.
- Monitor PAPER legado em `127.0.0.1:8767`: ONLINE; ordens reais bloqueadas.
- `live_runner.py` separado na porta 8768: não iniciado.
- Configuração local: `live_enabled=false`; confirmação de ordens reais desabilitada.
- Nenhuma ordem real foi enviada pelo trabalho desta etapa.
- Sinal observado no serviço 1m: WAIT — sem setup técnico alinhado naquele instante.
- Q-Learning Shadow: 3.151 atualizações virtuais, 32 estados, 1.013 candles de treino e 3 candidatos virtuais pendentes. Isso não comprova rentabilidade.
- Suíte sincronizada: **79 testes aprovados** no ambiente local; CI do GitHub também está configurado.

## Arquitetura

- `stream_feed.py`: feed público WebSocket BTC/USD, candles 1m/5m, reconexão e histórico REST.
- `market_data.py`: histórico REST v3 e filtro de candles concluídos.
- `scalping_engine.py`: indicadores e avaliação de sinal.
- `scalping_engine_candidate.py`: entrada 1m com contexto de tendência 5m, pullback/reclaim e stop por ATR.
- `q_learning_shadow.py`: aprendizagem e avaliação virtual; não envia ordens nem veta sinais técnicos.
- `scalping_runner.py`: painel 1m e monitor; agora integra o simulador PAPER independente.
- `inverse_scalp_paper.py`: ciclo PAPER inverso em sats; sinal no candle fechado, entrada na abertura do candle seguinte, stop/target/liquidação e saída após no máximo 5 candles.
- `live_execution.py`: adaptador isolado de ordens reais, desarmado por padrão e com sizing inverso.
- `paper_engine.py`: simulador inverso legado de breakout SHORT em 5m.
- `lnm_contract.py`: PnL inverso, margem, liquidação, taxas e funding em satoshis.
- `recovery_engine.py`: reconciliação e bloqueio de reenvio em caso de submissão ambígua.

## Política de risco do PAPER 1m

- Saldo inicial simulado padrão: 5.000 sats (ajustável por ambiente).
- Alavancagem permitida: 10x–50x; padrão PAPER: 10x.
- Risco estimado máximo por operação: 5% do patrimônio.
- Trava de drawdown acumulado: 20%.
- Uso máximo de margem: 70% do saldo livre.
- Uma posição por vez.
- Saída temporal: no máximo 5 candles de 1 minuto.
- Feed não saudável cancela entradas pendentes e bloqueia novas entradas; posições existentes continuam sendo geridas quando chegam candles concluídos.

Esses limites são travas técnicas, não indicação de que a estratégia seja lucrativa ou segura.

## Segurança

- Nunca versionar `live_config.json`, `live_risk_state.json`, `.env`, `lnbot.txt`, chaves, segredos, histórico privado ou arquivos de conta.
- Credenciais do SDK somente por variáveis de ambiente: `LN_MARKETS_API_KEY`, `LN_MARKETS_API_SECRET`, `LN_MARKETS_API_PASSPHRASE`.
- A cópia sincronizada de `live_execution.py` remove a leitura de credenciais de arquivos locais.
- Execução real exige simultaneamente `live_enabled=true` no arquivo local e `LN_BOT_LIVE_CONFIRM=ENABLE_REAL_ORDERS`. Não habilitar sem validação independente e autorização explícita.
- O serviço local escuta em `127.0.0.1`; não exponha diretamente à internet.

## Instalação e testes

Python 3.14 recomendado.

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

Prepare a configuração local desarmada com:

```powershell
Copy-Item live_config.example.json live_config.json
```

O arquivo real `live_config.json` é ignorado pelo Git. O exemplo mantém `live_enabled=false`.

## Próximos gates

1. Executar backtest cronológico do novo PAPER 1m sobre candles reais históricos, incluindo taxas e slippage.
2. Rodar pelo menos 100 operações PAPER e avaliar retorno líquido, drawdown, profit factor e estabilidade LONG/SHORT.
3. Validar walk-forward e comportamento de feed atrasado antes de considerar qualquer piloto real.

O ciclo PAPER 1m está implementado na branch, mas ainda não foi implantado sobre o processo local que já está rodando. O Q-Learning continua shadow-only até validação estatística suficiente.

**Estado operacional:** pesquisa e PAPER; nenhuma autorização de envio de ordens reais está ativa.
