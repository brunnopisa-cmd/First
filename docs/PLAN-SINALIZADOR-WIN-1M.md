# Plano de implementação — Sinalizador WIN 1m

**Status:** aguardando revisão da especificação e do plano.  
**Execução prevista:** implementação nativa nesta sessão, depois da aprovação.

## Etapa 1 — Validar a base NTSL
1. Consultar o manual oficial atual e identificar apenas funções compatíveis com Profit Pro para EMA/RSI, séries, plots, texto e alertas.
2. Separar funções que exigem Ultra/Automação 2; não utilizá-las.
3. Definir estratégia de indicador visual e estratégia de alarme somente se houver suporte compatível.

## Etapa 2 — Testes antes do código
1. Criar fixtures/séries artificiais e testes de lógica fora da plataforma para condições long/short, confirmação no fechamento, stop, filtro de risco e dados insuficientes.
2. Executar testes e registrar falhas esperadas antes de implementar.
3. Implementar o mínimo de NTSL que satisfaça os testes; os testes locais não substituem compilação no Profit.

## Etapa 3 — Implementação
1. Criar arquivo de fonte NTSL em src/Sinalizador_WIN_1m.ntsl com parâmetros configuráveis.
2. Criar documentação de instalação e operação.
3. Manter qualquer cálculo de risco como estimativa auxiliar; não codificar automação ou roteamento de ordens.

## Etapa 4 — Verificação
1. Executar testes locais automatizados da lógica.
2. Revisar o fonte para confirmar ausência de funções de ordens.
3. Revisar o código contra a documentação NTSL.
4. Compilar no Profit Pro e testar em Replay/Simulação — requer acesso ao computador do usuário.
5. Verificar sincronização no Profit Mobile — não presumir resultado.
6. Corrigir e repetir testes até obter evidência; registrar limitações.

## Etapa 5 — Publicação
1. Publicar fonte e documentação no repositório brunnopisa-cmd/First.
2. Ler de volta os arquivos publicados e confirmar conteúdo/commit.
3. Não declarar compilação ou funcionamento real até haver teste dentro do Profit.
