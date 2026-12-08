# Design — Laboratório comparativo de estratégias WIN 1m

**Status:** proposta para aprovação do usuário; nenhuma implementação nova autorizada por este documento ainda.

## Intenção

Evoluir o sinalizador WIN de um indicador isolado para um laboratório reproduzível que compare três famílias de regras no mini-índice, priorizando uma hipótese híbrida de Smart Money Concepts (SMC), Teoria de Dow e filtros objetivos. O objetivo é identificar se existe vantagem líquida e estável em dados históricos, não presumir que SMC funciona nem prometer rentabilidade.

## Objetivos

- Comparar A (EMA/RSI/rompimento atual), B (SMC) e C (SMC + Dow + filtros de contexto) usando os mesmos candles, custos e premissas.
- Pesquisar no timeframe de 1 minuto, com contexto opcional de 5 e 15 minutos.
- Formalizar conceitos SMC em regras determinísticas, sem interpretação visual subjetiva.
- Medir resultado líquido, expectativa, profit factor, drawdown, taxa de acerto, número de trades e estabilidade por mês/horário/regime.
- Evitar look-ahead bias, repaint, seleção oportunista de parâmetros e vazamento entre treino e validação.
- Preservar o sinalizador NTSL existente como baseline e manter operação exclusivamente manual.

## Abordagens consideradas

1. **A — Baseline atual:** EMA 9/21 + RSI + rompimento.
2. **B — SMC puro:** varredura de liquidez + CHoCH/BOS + deslocamento + FVG.
3. **C — Híbrido:** estrutura de Dow em 5/15 minutos, níveis de liquidez, varredura, confirmação por CHoCH/BOS e deslocamento, com entrada em retorno a FVG; filtros de volatilidade/horário e risco.

A/B/C são hipóteses de pesquisa. Nenhuma estratégia é considerada vencedora antes de validação fora da amostra.

## Dados e arquitetura

- Fonte inicial: exportação de candles históricos do WIN pelo Profit Pro em CSV. Não assumir acesso direto à base interna do Profit nem inventar dados.
- Motor de pesquisa em Python, com parser/validador de CSV, normalização de timestamps/contrato/timezone, cálculo de features, simulador de execução e relatórios.
- NTSL fica como camada de sinal visual após validação da regra; não é o motor primário de backtest.
- Se os dados disponíveis forem apenas OHLC de 1 minuto, declarar limitações de ordem intrabar, slippage e sequência stop/alvo; quando stop e alvo forem tocados no mesmo candle, aplicar hipótese conservadora.
- Separar por data em desenvolvimento, validação e teste final fora da amostra; aplicar walk-forward.
- Custos, emolumentos, corretagem e slippage devem ser parâmetros explícitos; publicar resultados brutos e líquidos.

## Decisões vigentes — atualização de 08/12/2026

Esta seção substitui qualquer parâmetro de risco divergente registrado em versões anteriores deste documento:

- Limite de perda diária de referência: **R$15**.
- Simulação inicial: **1 contrato**.
- Referência de cálculo WIN: R$0,20 por ponto por contrato, antes de custos e slippage; confirmar valor/tick vigente antes de qualquer uso.
- O limite diário é regra de pesquisa do usuário, não trava garantida pelo indicador ou pela conta Profit.
- Nenhuma ordem real ou automática será transmitida nesta etapa.
- O backtest deve incluir custos e slippage informados; se não forem fornecidos, os resultados devem ser identificados como brutos/incompletos, nunca como lucro líquido validado.

## Critérios de avaliação e aceitação

- Mesma amostra, custos, horários e modelo de execução para A/B/C.
- Zero look-ahead: pivôs, FVG, sweep e estrutura só são usados depois de confirmados.
- Incluir custos e slippage; resultados líquidos disponíveis.
- Relatório inclui total de operações, taxa de acerto, payoff médio, expectativa líquida por trade, profit factor, drawdown máximo, retorno por mês e por faixa horária.
- Teste fora da amostra e walk-forward; comparar com baseline e entradas de controle.
- Testar sensibilidade a pequenas variações de parâmetros.
- Critério de aprovação exige expectativa líquida positiva, drawdown compatível com o orçamento e consistência fora da amostra.
- NTSL só é atualizado depois de regras aprovadas no backtest e precisa compilar e passar por Replay no Profit Pro; testes Python não comprovam compilação NTSL.

## Limitações e riscos conhecidos

- SMC não é uma taxonomia universal; CHoCH, BOS, sweep, FVG e Order Block variam entre autores. Este documento exige definições operacionais próprias.
- Candles de 1 minuto podem ocultar a ordem dos eventos dentro do candle.
- Contratos futuros mudam de vencimento; dados precisam ser tratados por contrato e rolagem.
- Resultados históricos não garantem resultados futuros e podem degradar por mudança de regime.
- A hipótese híbrida pode reduzir frequência e não necessariamente superar o baseline.
