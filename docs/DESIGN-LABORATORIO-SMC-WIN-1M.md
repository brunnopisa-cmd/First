# Design — Laboratório comparativo de estratégias WIN 1m

**Status:** proposta para aprovação do usuário; nenhuma implementação nova autorizada por este documento ainda.

## Intenção

Evoluir o sinalizador WIN de um indicador isolado para um laboratório reproduzível que compare três famílias de regras no mini-índice, priorizando uma hipótese híbrida de Smart Money Concepts (SMC), Teoria de Dow e filtros objetivos. O objetivo é identificar se existe vantagem líquida e estável em dados históricos, não presumir que SMC funciona nem prometer rentabilidade.

## Objetivos

- Comparar A (EMA/RSI/rompimento atual), B (SMC) e C (SMC + Dow + filtros de contexto) usando os mesmos candles, custos e premissas.
- Operar a pesquisa no timeframe de 1 minuto, com contexto opcional de 5 e 15 minutos.
- Formalizar conceitos SMC em regras determinísticas, sem interpretação visual subjetiva.
- Medir resultado líquido, expectativa, profit factor, drawdown, taxa de acerto, número de trades e estabilidade por mês/horário/regime.
- Evitar look-ahead bias, repaint, seleção oportunista de parâmetros e vazamento entre treino e validação.
- Preservar o sinalizador NTSL existente como baseline e manter operação exclusivamente manual.

## Fora do escopo

- Envio, alteração ou cancelamento automático de ordens.
- Promessa de lucro, recomendação de investimento ou execução em conta real.
- Compra de feed, DLL, hospedagem ou serviços pagos.
- Alegar que o limite diário está bloqueado pelo indicador.
- Escolher a estratégia vencedora antes dos testes fora da amostra.

## Abordagens consideradas

1. **A — Baseline atual:** EMA 9/21 + RSI + rompimento. Menor custo e já possui lógica de referência e testes; pode sofrer em lateralização e não modela liquidez.
2. **B — SMC puro:** varredura de liquidez + CHoCH/BOS + deslocamento + FVG. Representa a hipótese SMC diretamente, mas é sensível à definição de pivôs, zonas e confirmação.
3. **C — Híbrido (recomendado):** estrutura de Dow em 5/15 minutos, níveis de liquidez, varredura, confirmação por CHoCH/BOS e deslocamento, com entrada em retorno a FVG; filtros de volatilidade/horário e risco. Comparação A/B/C permite saber se cada camada acrescenta valor em vez de atribuir qualquer resultado ao rótulo SMC.

**Escolha proposta:** C como hipótese principal, A e B como controles. Esta escolha é uma hipótese de pesquisa, não uma conclusão de superioridade.

## Regras candidatas para formalizar

- **Contexto:** classificar tendência de 5/15 minutos por sequência de pivôs confirmados (topos/fundos ascendentes ou descendentes); pivôs só ficam disponíveis após confirmação, sem usar candles futuros.
- **Liquidez:** níveis definidos por máxima/mínima do dia anterior, sessão e pivôs confirmados; equal highs/lows exigem tolerância em pontos parametrizável.
- **Sweep:** preço ultrapassa nível por margem mínima e fecha de volta para dentro do nível no candle confirmado. Sweep sozinho não é entrada.
- **CHoCH/BOS:** quebra de pivô confirmado relevante, com definição distinta para mudança de caráter e continuação; usar fechamento, não apenas pavio.
- **Deslocamento:** candle ou sequência com corpo/range mínimo relativo à volatilidade (ex.: ATR), configurável e testável.
- **FVG:** gap de três candles definido mecanicamente; entrada candidata no retorno a uma faixa do FVG, somente depois da formação completa e sem antecipação.
- **Order Block:** inicialmente apenas anotação/feature experimental, não condição obrigatória, até haver definição reprodutível e evidência incremental.
- **Entrada:** simulação no primeiro preço executável após o sinal/retorno confirmado; não preencher retroativamente dentro do candle se a ordem não poderia estar ativa.
- **Stop:** além do extremo do sweep/estrutura com buffer em ticks; descartar trade se stop não couber no orçamento de risco.
- **Saída:** comparar alvos por liquidez e múltiplos de risco (1R, 1.5R, 2R), stop fixo estrutural e regra temporal; evitar otimizar tudo simultaneamente.

## Dados e arquitetura

- Fonte inicial: exportação de candles históricos do WIN pelo Profit Pro em CSV, se disponível. Não assumir acesso direto à base interna do Profit nem inventar dados.
- Motor de pesquisa em Python, com parser/validador de CSV, normalização de timestamps/contrato/timezone, cálculo de features, simulador de execução e relatórios.
- NTSL fica como camada de sinal visual após validação da regra; não é o motor primário de backtest.
- Se os dados disponíveis forem apenas OHLC de 1 minuto, declarar limitações de ordem intrabar, slippage e sequência stop/alvo; quando stop e alvo forem tocados no mesmo candle, aplicar hipótese conservadora ou marcar o trade como ambíguo.
- Separar por data em desenvolvimento, validação e teste final fora da amostra; aplicar walk-forward. Não misturar candles adjacentes aleatoriamente entre conjuntos.
- Custos, emolumentos, corretagem e slippage devem ser parâmetros explícitos; publicar resultados brutos e líquidos.

## Gestão de risco aprovada até aqui

- Limite de perda diária de referência: **R$50**.
- Tamanho: **até 2 contratos**, começando com 1; 2 somente quando a distância do stop e o risco total planejado permitirem.
- Referência de cálculo WIN: R$0,20 por ponto por contrato, antes de custos e slippage; confirmar tick/valor vigentes antes de uso.
- O limite diário é uma regra operacional do usuário, não uma trava garantida pelo indicador. O simulador pode modelar o limite; o indicador não conhece necessariamente execuções manuais, custos reais, slippage ou operações fora dele.
- O risco por trade, margem de custos e regra de parada após perdas precisam ser definidos no plano de implementação como parâmetros configuráveis, sem presumir que R$50 podem ser arriscados em uma única operação.

## Critérios de avaliação e aceitação

- Mesma amostra, custos, horários e modelo de execução para A/B/C.
- Zero look-ahead: pivôs, FVG, sweep e estrutura só são usados depois de confirmados.
- Incluir custos e slippage; resultados líquidos disponíveis.
- Relatório inclui total de operações, taxa de acerto, payoff médio, expectativa líquida por trade, profit factor, drawdown máximo, retorno por mês e por faixa horária.
- Teste fora da amostra e walk-forward; comparar com baseline e entradas de controle adequadas.
- Testar sensibilidade a pequenas variações de parâmetros; estratégia que só funciona num ponto estreito não será considerada robusta.
- Critério de aprovação não é uma taxa de acerto isolada: exige expectativa líquida positiva, drawdown compatível com o orçamento e consistência fora da amostra.
- NTSL só é atualizado depois de regras aprovadas no backtest e precisa compilar e passar por Replay no Profit Pro; testes Python não comprovam compilação NTSL.

## Limitações e riscos conhecidos

- SMC não é uma taxonomia universal; termos como CHoCH, BOS, sweep, FVG e Order Block variam entre autores. Este documento exige definições operacionais próprias.
- Candles de 1 minuto podem ocultar a ordem dos eventos dentro do candle.
- Contratos futuros mudam de vencimento; dados precisam ser tratados por contrato e rolagem, evitando continuidade artificial.
- Resultados históricos não garantem resultados futuros e podem ser degradados por mudança de regime.
- A hipótese híbrida pode reduzir frequência e não necessariamente superar o baseline.

## Decisões ainda abertas

- O usuário precisa fornecer/exportar um CSV histórico do WIN; duração e qualidade da amostra serão avaliadas depois de inspecionar o arquivo.
- Proposta técnica a confirmar no plano: risco máximo por operação de R$15 a R$20 dentro do limite diário de R$50, deixando margem para custos e múltiplas tentativas. Não está aprovado como regra.
- Janela de operação e exclusões de horários de abertura/fechamento devem ser avaliadas por dados; não fixar sem evidência.
