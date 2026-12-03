# Especificação — Sinalizador WIN 1m (NTSL)

**Status:** proposta técnica para revisão; ainda não é código operacional.  
**Objetivo:** indicador visual e alertas para leitura manual do mini-índice no Profit Pro, sem envio de ordens.

## Restrições
- Usar exclusivamente dados que já chegam ao Profit; não contratar feed, DLL, hospedagem ou serviço pago.
- Gráfico-base de 1 minuto; ativo configurável para o contrato vigente do WIN (não fixar WINZ26).
- Nenhuma função de envio, alteração ou cancelamento de ordens.
- Referência de risco do projeto: até R$15 de perda diária; cenário inicial de 1 contrato.
- O indicador não conhece necessariamente o preço real de execução, custos, slippage ou operações manuais feitas fora dele. Portanto, qualquer contador/limite calculado pelo indicador é auxiliar e NÃO bloqueia nem garante o limite financeiro da conta.
- Não prometer sincronização Mobile até validar no Profit real. A Nelogica documenta sincronização de indicadores/estudos/alarme para Mobile, mas isso não prova que toda estratégia NTSL personalizada seja sincronizada em todas as licenças/versões.

## Entrega da primeira versão
1. Indicador NTSL com sinais visuais de COMPRA e VENDA.
2. Filtros de tendência, força e confirmação de rompimento/reversão.
3. Stop técnico sugerido e distância em pontos; sinal não aparece se o stop exceder o risco parametrizado.
4. Alertas visuais/sonoros apenas se a API NTSL e o tipo de estratégia disponível no Profit Pro suportarem.
5. Parâmetros expostos para ajuste e desligamento de cada filtro.
6. Guia de instalação, parâmetros padrão e limitações.

## Lógica inicial candidata (todos os valores parametrizáveis)
- Tendência: EMA curta acima/abaixo da EMA longa; confirmar inclinação ou posição do fechamento.
- Força: RSI em zona direcional, evitando extremos; limiares parametrizáveis.
- Rompimento: fechamento além da máxima/mínima de uma janela anterior, com margem mínima.
- Reversão: rejeição de nível recente + candle de confirmação; manter como modo alternativo, não misturar com rompimento na mesma condição.
- Entrada: somente após fechamento do candle de 1 minuto para reduzir sinais intrabar que desaparecem.
- Stop: atrás do extremo técnico recente, acrescido de buffer parametrizável.
- Filtro de risco: para WIN, valor financeiro bruto de 1 ponto por contrato é R$0,20; 75 pontos equivalem a R$15 brutos. Como custos e slippage podem aumentar a perda, o padrão proposto é limitar o stop técnico inicial a 50 pontos (R$10 brutos por contrato), deixando margem operacional. Esse cálculo deve ser confirmado antes de uso real e não representa garantia de perda máxima.
- Sem alvo fixo nesta etapa; estudar saída/gestão em fase separada, sem automatizar ordens.

## Segurança e uso
- Modo de desenvolvimento/backtest/replay primeiro; não usar em conta real antes de validação.
- Sinal significa condição técnica detectada, não recomendação nem garantia de resultado.
- Sem operação quando dados estiverem ausentes, candle incompleto, ativo inadequado ou stop técnico acima do limite.
- Evitar duplicar sinais no mesmo candle.
- O usuário decide se opera, tamanho, entrada e saída.

## Critérios de aceitação
- Compila no Editor de Estratégias da versão Profit Pro do usuário, sem depender de funções exclusivas do Ultra/Automação 2.
- Não contém comandos de roteamento/envio de ordens.
- Sinal só ocorre após fechamento do candle e não duplica no mesmo candle.
- Compra e venda são simétricas e mutuamente exclusivas.
- Stop sugerido e risco bruto são exibidos/calculados corretamente em testes com dados controlados.
- Casos sem histórico suficiente, volatilidade extrema e stop acima do limite não geram sinal.
- O comportamento no Profit Mobile é testado separadamente; se a sincronização falhar, a entrega desktop permanece válida e a limitação é reportada.

## Fora do escopo
- Aplicativo independente, servidor de cotações, ProfitDLL, execução automática, gestão automática de conta, promessa de rentabilidade ou sinais garantidos.
