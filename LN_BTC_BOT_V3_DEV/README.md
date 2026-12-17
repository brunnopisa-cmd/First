# LN BTC BOT V3 DEV

Reconstrução sincronizada do projeto original do computador. O código desta pasta é separado do protótipo `ln-btc-bot/` que já existia no repositório.

## Estado verificado em 17/12/2026

- Serviço 1m em `127.0.0.1:8769`: API ONLINE, modo **LIVE DISARMED**, roteamento de ordens reais desabilitado.
- Monitor PAPER legado em `127.0.0.1:8767`: ONLINE, execução bloqueada para ordens reais.
- Serviço `live_runner.py` na porta 8768: não iniciado.
- `live_config.json`: `live_enabled=false`; a variável `LN_BOT_LIVE_CONFIRM` não está habilitada.
- Nenhuma ordem real foi enviada pelo trabalho desta etapa.
- Sinal observado no serviço 1m: WAIT — nenhum setup técnico alinhado naquele instante.
- Q-Learning Shadow: 3.151 atualizações virtuais, 32 estados, 1.013 candles de treino e 3 candidatos virtuais pendentes. Isso não comprova rentabilidade.
- Suíte local: **73 testes aprovados**.

## Arquitetura atual

- `stream_feed.py`: feed público WebSocket para BTC/USD e candles 1m/5m, reconexão e histórico REST.
- `market_data.py`: histórico REST v3 e filtro de candles concluídos.
- `scalping_engine_candidate.py`: entrada 1m com filtro de tendência 5m, pullback/reclaim e stop por ATR.
- `q_learning_shadow.py`: aprendizagem e avaliação virtual; não autoriza nem envia ordens.
- `scalping_runner.py`: painel 1m e monitor de sinais; o executor permanece desarmado por padrão.
- `live_execution.py`: adaptador isolado de ordens, com gates independentes e sizing inverso.
- `paper_engine.py`: simulador inverso legado de breakout SHORT em 5m.
- `lnm_contract.py`: PnL inverso em satoshis, margem, liquidação, taxas e funding.
- `recovery_engine.py`: reconciliação e bloqueio de reenvio em caso de submissão ambígua.

## Política de risco codificada

- Alavancagem permitida: 10x–50x.
- Risco estimado máximo por operação: 5% do patrimônio.
- Trava de drawdown acumulado: 20%.
- Uso máximo de margem: 70% do saldo livre.
- Uma posição por vez no executor real.
- Feed atrasado, sinal vencido, posição/ordem existente ou reconciliação pendente bloqueiam novas entradas.

Esses limites são travas técnicas, não indicação de que a estratégia seja lucrativa ou segura.

## Segurança

- Nunca versionar `live_config.json`, `live_risk_state.json`, `.env`, `lnbot.txt`, chaves, segredos, histórico privado ou arquivos de conta.
- Credenciais do SDK devem ser fornecidas somente por variáveis de ambiente: `LN_MARKETS_API_KEY`, `LN_MARKETS_API_SECRET`, `LN_MARKETS_API_PASSPHRASE`.
- O código sincronizado removeu a leitura de credenciais de arquivos locais.
- A execução real exige simultaneamente `live_enabled=true` no arquivo local e `LN_BOT_LIVE_CONFIRM=ENABLE_REAL_ORDERS`. Não habilitar sem validação independente e autorização explícita.
- O serviço local escuta em `127.0.0.1`; não exponha diretamente à internet.

## Instalação e testes

Python 3.14 recomendado.

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

Para preparar a configuração local desarmada:

```powershell
Copy-Item live_config.example.json live_config.json
```

O arquivo real `live_config.json` é ignorado pelo Git. O exemplo mantém `live_enabled=false`.

## Lacuna principal antes de qualquer piloto

O serviço 1m atual gera sinais e mantém o Q-Learning em shadow, mas ainda precisa de um ciclo PAPER 1m completo, com PnL inverso em sats, entradas na abertura do candle seguinte, stop/target/liquidação, custo, funding, saída máxima de 5 minutos e relatório de pelo menos 100 operações. O simulador 5m existente não substitui essa validação.

**Estado operacional:** monitoramento e pesquisa; nenhuma autorização de envio de ordens reais está ativa.
