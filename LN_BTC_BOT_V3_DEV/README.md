# LN BTC BOT V3 DEV

Reconstrução sincronizada do projeto original do computador. Esta pasta é separada do protótipo `ln-btc-bot/` que já existia no repositório.

## Estado verificado em 17/12/2026

- Serviço 1m local em `127.0.0.1:8769`: API ONLINE, modo **LIVE DISARMED**, roteamento real desabilitado.
- Monitor PAPER legado em `127.0.0.1:8767`: ONLINE; ordens reais bloqueadas.
- `live_runner.py` separado na porta 8768: não iniciado.
- Configuração local: `live_enabled=false`; confirmação de ordens reais desabilitada.
- Nenhuma ordem real foi enviada pelo trabalho desta etapa.
- Sinal observado no serviço 1m: WAIT.
- Suíte sincronizada: **81 testes aprovados** no ambiente local.

## Arquitetura

- `stream_feed.py`: feed público WebSocket BTC/USD, candles 1m/5m, reconexão e histórico REST.
- `market_data.py`: histórico REST v3 e filtro de candles concluídos.
- `scalping_engine.py` e `scalping_engine_candidate.py`: indicadores e sinal 1m com contexto 5m.
- `q_learning_shadow.py`: aprendizagem virtual e gate que exige amostra mínima e Q positivo.
- `scalping_runner.py`: painel 1m; o PAPER usa o mesmo gate Q-Learning e fica separado do executor real.
- `inverse_scalp_paper.py`: ciclo PAPER inverso em sats, entrada na abertura do candle seguinte, stop/target/liquidação, sizing e saída em até 5 candles.
- `backtest_scalp_paper.py`: backtest cronológico, com opção `--q-learning`.
- `backfill_market_history.py`: backfill público read-only da LN Markets.
- `live_execution.py`: adaptador isolado de ordens reais, desarmado por padrão e com sizing inverso.
- `paper_engine.py`: simulador inverso legado de breakout SHORT em 5m.
- `lnm_contract.py`: PnL inverso, margem, liquidação, taxas e funding em satoshis.
- `recovery_engine.py`: reconciliação e bloqueio de reenvio em caso de submissão ambígua.

## Resultado de validação 1m

O backtest de 20.000 candles (02/12 a 15/12/2026) não demonstrou vantagem:

- Sinal técnico com custos conservadores: 10 trades, 2 vitórias, 8 derrotas, -815 sats e profit factor 0,060.
- Q-Learning walk-forward, horizonte de 5 candles: 8 trades, 2 vitórias, 6 derrotas, -836 sats e profit factor 0,203.
- Diagnóstico sem taxas/slippage: 85 trades, -37 sats e profit factor 0,976.

Nenhum cenário atingiu 100 trades. Detalhes: [BACKTEST_1M_2026-12-17.md](docs/BACKTEST_1M_2026-12-17.md).

## Política de risco do PAPER 1m

- Saldo inicial simulado padrão: 5.000 sats.
- Alavancagem permitida: 10x–50x; padrão PAPER: 10x.
- Risco estimado máximo por operação: 5% do patrimônio.
- Trava de drawdown acumulado: 20%; novas entradas param antes de faltar espaço para um trade de risco integral.
- Uso máximo de margem: 70% do saldo livre.
- Uma posição por vez; saída temporal em até 5 candles de 1 minuto.
- Feed não saudável cancela entradas pendentes e bloqueia novas entradas.

Esses limites são travas técnicas, não indicação de que a estratégia seja lucrativa ou segura.

## Segurança

- Nunca versionar `live_config.json`, `live_risk_state.json`, `.env`, `lnbot.txt`, chaves, segredos, histórico privado ou arquivos de conta.
- Credenciais do SDK somente por variáveis de ambiente: `LN_MARKETS_API_KEY`, `LN_MARKETS_API_SECRET`, `LN_MARKETS_API_PASSPHRASE`.
- A cópia sincronizada de `live_execution.py` removeu a leitura de credenciais de arquivos locais.
- Execução real exige simultaneamente `live_enabled=true` no arquivo local e `LN_BOT_LIVE_CONFIRM=ENABLE_REAL_ORDERS`. Não habilitar sem validação independente e autorização explícita.
- O serviço local escuta em `127.0.0.1`; não exponha diretamente à internet.

## Instalação e testes

Python 3.14 recomendado.

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
python backfill_market_history.py
python backtest_scalp_paper.py --csv data/historical_1m_candles.csv --q-learning
```

Prepare a configuração local desarmada com `Copy-Item live_config.example.json live_config.json`. O arquivo real é ignorado pelo Git e o exemplo mantém `live_enabled=false`.

## Decisão operacional

**Não habilitar ordens reais.** O sinal técnico e o gate Q-Learning foram negativos neste período, e a amostra ainda não atingiu 100 operações. O código PAPER está na branch, mas ainda não foi implantado sobre o processo local que já está rodando. O próximo trabalho é investigar custo de execução, melhorar a estratégia e validar em janela fora da amostra.
