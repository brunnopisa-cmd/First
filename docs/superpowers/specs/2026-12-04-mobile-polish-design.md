# WIN Trading Desk — refinamento mobile e consistência visual

## Intenção
Tornar a interface atual mais clara, legível e confiável em celulares, preservando a identidade dark/teal e a hierarquia operacional existente. Corrigir inconsistências funcionais descobertas durante a revisão.

## Objetivos
- Melhorar legibilidade, espaçamento e áreas de toque em telas estreitas.
- Corrigir tokens de cor ausentes e marcação HTML inválida.
- Manter navegação móvel coerente com a seção selecionada.
- Garantir que os controles de análise, risco, exportação e diário continuem conectados.
- Ampliar testes automatizados para cobrir os contratos críticos da interface.

## Fora de escopo
- Conexão com Profit Pro, cotações reais, agentes executando ou envio de ordens.
- Alteração da regra de risco diário definida em R$ 15.
- Persistência em nuvem, autenticação ou backend.

## Restrições
- Implementar no repositório existente via GitHub; sem computador local.
- Manter HTML/CSS/JavaScript nativos e dependências atuais.
- Dados e sinais continuam explicitamente demonstrativos.

## Abordagens consideradas
1. Substituir a interface por um framework/component library: rejeitada por aumentar complexidade e risco sem necessidade.
2. Ajustes incrementais no HTML/CSS/JS existentes: escolhida por preservar a arquitetura simples e corrigir problemas com menor risco.
3. Refazer apenas o CSS: insuficiente porque foram encontrados problemas no HTML e nos comportamentos de navegação/risco.

## Direção visual e comportamento
- Layout mobile-first, contraste consistente, tipografia legível, controles com alvo mínimo próximo de 44px e navegação inferior clara.
- Estados de foco visíveis e respeito a reduced-motion.
- Tokens de cor centralizados; nenhuma referência a token inexistente.
- Navegação móvel atualiza o item ativo ao navegar pelas seções.
- Limite de risco de R$ 15 permanece referência manual; não representa bloqueio da conta real.
