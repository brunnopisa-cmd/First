# WIN Trading Desk

Aplicativo de pesquisa e simulação do mini-índice WIN. O projeto começa em modo de demonstração e pesquisa: **não envia ordens, não acessa conta de corretora e não promete rentabilidade**.

## Estado atual

- Interface web responsiva com candles sintéticos claramente identificados como demonstração.
- Indicador NTSL visual para Profit Pro, sem comandos de roteamento de ordens.
- Regras de sinal em Python com testes.
- Motor de backtest OHLC em Python: sinal após fechamento, entrada na abertura seguinte, custos/slippage parametrizáveis e desempate conservador (stop antes do alvo).
- Limite diário vigente definido pelo usuário: **R$15**. O simulador é ferramenta de pesquisa, não trava a conta Profit.

## Rodar localmente

Requisitos: Node.js 22+ e Python 3.11+.

```bash
npm test
python -m pip install pytest
python -m pytest -q
```

## Backtest CSV

O CSV deve conter cabeçalho com `timestamp` (ou `datetime`, `date`, `time`) e colunas `open,high,low,close`, em ordem cronológica crescente. Use candles do mesmo contrato e documente rolagens; não misture vencimentos sem ajuste.

O motor está em `src/backtest_engine.py` e expõe `load_bars`, `BacktestConfig` e `run_backtest`. Custos e slippage devem ser preenchidos com os valores aplicáveis à corretora antes de interpretar resultados. Os padrões zero servem apenas para testes de unidade e **não** representam resultado líquido realista.

## Modelo e limitações

- O sinal é conhecido apenas no fechamento do candle; a entrada simulada ocorre na abertura seguinte.
- Se stop e alvo forem tocados no mesmo candle OHLC, o stop é considerado primeiro.
- OHLC de 1 minuto não revela a sequência intrabar; slippage, fila, liquidez, emolumentos e execução real podem diferir.
- Backtest não prova desempenho futuro. Avaliar fora da amostra e walk-forward antes de qualquer uso.
- NTSL precisa ser compilado e validado no Replay do Profit Pro; testes Python não comprovam compilação NTSL.

## Segurança

A versão permanece em simulação e pesquisa. Não adicionar envio automático de ordens, chaves, senhas ou tokens ao repositório. Qualquer futura integração de execução exige decisão explícita, revisão independente e barreiras de risco adicionais.

---

## LN BTC BOT V3 DEV (projeto separado)

A documentação inicial da reconstrução do bot BTC está em [`ln-btc-bot/`](ln-btc-bot/README.md). Ela registra o estado de pesquisa conhecido e a arquitetura/segurança planejadas. **Ainda não é uma réplica executável**: os fontes originais precisam ser revisados e importados do PC remoto quando ele estiver online. O bot BTC permanece separado deste app WIN.
