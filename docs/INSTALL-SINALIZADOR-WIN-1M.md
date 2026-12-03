# Sinalizador WIN 1m — instalação e uso

Indicador visual experimental para Profit Pro. Não envia ordens.

## Instalação
1. Abra o Editor de Estratégias no Profit.
2. Crie uma estratégia do tipo Indicador.
3. Cole o conteúdo de src/Sinalizador_WIN_1m.ntsl.
4. Compile e aplique ao gráfico do contrato vigente do WIN em 1 minuto.
5. Comece em Replay/Simulação. Não use em conta real antes de validar sinais e stops.

## Regras da versão inicial
- EMA 9/21 e inclinação da EMA curta para direção.
- RSI 14 com faixa direcional (55–75 para compra; 25–45 para venda).
- Rompimento do maior high/menor low dos 5 candles anteriores, confirmado pelo fechamento do candle do sinal.
- Stop técnico atrás do extremo dos últimos 5 candles, com buffer de 5 pontos.
- O sinal só aparece se a distância do stop for positiva e até 50 pontos.
- O candle [1] é o candle do sinal já fechado; a marca aparece no candle seguinte, evitando sinal baseado em candle ainda aberto.

## Parâmetros iniciais

| Parâmetro | Padrão |
|---|---:|
| EMA curta | 9 |
| EMA longa | 21 |
| RSI | 14 |
| Rompimento | 5 candles |
| Stop lookback | 5 candles |
| Buffer | 5 pontos |
| Stop máximo | 50 pontos |
| RSI compra | 55 a 75 |
| RSI venda | 25 a 45 |

## Risco — atenção
No WIN, a referência bruta é R$0,20 por ponto por contrato: 50 pontos = R$10 brutos para 1 contrato. Isso não inclui corretagem, emolumentos, spread, slippage ou gaps. O limite diário de R$15 é uma regra operacional do usuário, NÃO é controlado nem bloqueado por este indicador. O stop mostrado é apenas uma referência técnica, não uma ordem stop enviada à bolsa nem uma garantia de perda máxima.

## Limitações conhecidas
- A primeira versão é apenas rompimento; o modo de reversão fica para uma etapa posterior.
- Não inclui alertas sonoros/push ainda: a documentação confirma Alert() no NTSL, mas a primeira versão evita repetição de alertas causada por reprocessamento do mesmo candle em tempo real. O comportamento precisa ser validado no Profit antes de habilitar alertas.
- O sinal é desenhado no candle seguinte ao candle que confirmou a condição.
- A lógica de sinal tem testes de referência em Python; isso não substitui compilação NTSL e Replay dentro do Profit.
- A sincronização com Profit Mobile ainda não foi comprovada para esta estratégia específica.
