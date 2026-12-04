# WIN Trading Desk Mobile Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Melhorar a experiência mobile e corrigir inconsistências de interface sem alterar o escopo demonstrativo do produto.

**Architecture:** Manter HTML/CSS/JavaScript nativos. Adicionar testes de contrato no Node test runner antes de corrigir marcação, tokens visuais e navegação.

**Tech Stack:** HTML, CSS, JavaScript ES modules, Node.js built-in test runner.

**Spec:** `docs/superpowers/specs/2026-12-04-mobile-polish-design.md`

## Global Constraints
- Não conectar Profit Pro nem enviar ordens.
- Preservar limite de risco diário de R$ 15.
- Não adicionar dependências.
- Trabalhar no GitHub, sem computador local.

## Review Focus
- IDs duplicados quebram seletores e navegação — teste de unicidade dos IDs.
- Tokens CSS inexistentes podem ocultar estados — teste de referências de variáveis.
- Navegação mobile pode ficar visualmente dessincronizada — teste de estados/aria-current e comportamento.
- Telas estreitas podem reduzir legibilidade/alvos de toque — teste de regras responsivas e dimensões mínimas.
- Fluxos de análise e risco podem perder seus elementos — testes de presença dos IDs e handlers essenciais.

---

### Task 1: Expandir testes de contrato

**Files:**
- Modify: `tests/ui.test.js`

- [ ] Adicionar teste para IDs únicos.
- [ ] Adicionar teste para tokens CSS referenciados e definidos.
- [ ] Adicionar testes para navegação mobile acessível e alvos de toque.
- [ ] Executar testes e confirmar falhas esperadas antes da implementação.

### Task 2: Corrigir estrutura e estados de interface

**Files:**
- Modify: `index.html`
- Modify: `src/app.js`
- Modify: `styles.css`

- [ ] Remover atributo ID duplicado.
- [ ] Corrigir tokens de cor inconsistentes.
- [ ] Sincronizar item ativo e aria-current da navegação mobile.
- [ ] Melhorar legibilidade e alvos de toque em mobile, com foco visível.
- [ ] Executar testes e verificação de sintaxe.

### Task 3: Revisão e validação

**Files:**
- Review: todos os arquivos alterados.

- [ ] Verificar diff e consistência com a especificação.
- [ ] Executar suíte completa de testes.
- [ ] Aguardar GitHub Actions de deploy concluir com sucesso antes de informar publicação.
