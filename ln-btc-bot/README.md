# LN BTC BOT V3 DEV — reconstrução controlada

> Estado: **base documental inicial; ainda não é réplica executável do bot original**. Os arquivos-fonte integrais do PC remoto não foram acessados nesta etapa. Quando o computador estiver online, comparar esta base com o projeto original e importar somente após revisão.

Esta pasta é independente do **WIN Trading Desk** existente na raiz do repositório.

## Objetivo

Organizar a reconstrução do bot de pesquisa/simulação para BTC, mantendo a interface e o motor de negociação separados. Prioridade inicial: PAPER/simulação, rastreabilidade, validação de estratégias e controles de risco. Não há autorização para ordens reais.

## O que sabemos do trabalho anterior (registro resumido)

- O bot foi reportado como ONLINE em modo PAPER; houve registro de uma posição simulada SHORT.
- Testes reportados anteriormente: 28 aprovados (precisam ser reproduzidos a partir dos arquivos originais).
- Pesquisa histórica usou candles BTCUSDT Futures públicos da Binance Vision como proxy, de 2020-01 a 2026-11: 727.488 candles de 5 minutos e 7.578 registros de funding reportados.
- A proxy BTCUSDT não é idêntica ao BTCUSD inverse da LN Markets; preço, funding, taxas e liquidação precisam de modelagem e confirmação.
- Estudo exploratório anterior não encontrou robustez suficiente para promover a estratégia short-only; hipótese de filtro diário EMA20/EMA50 apresentou resultados variáveis entre anos. Não deve ser interpretada como estratégia validada.

## Etapas

1. Receber acesso ao PC remoto online e revisar os arquivos originais, dependências, configuração e logs, sem copiar segredos.
2. Comparar a estrutura original com esta pasta e fazer importação fiel em commits revisáveis.
3. Reproduzir os testes existentes e corrigir regressões.
4. Organizar o backtest: custos, funding, preço de marcação, stop, take profit, alavancagem, margem e liquidação.
5. Realizar validação walk-forward e fora da amostra, registrando drawdown, exposição e sensibilidade.
6. Conectar uma interface responsiva apenas à API/backend seguro. GitHub Pages, isoladamente, não mantém um bot Python em execução contínua.

## Como executar

Ainda não há runner ou painel funcional nesta pasta. Não instalar nem executar como bot até importar e revisar o código real.

## Segurança

- PAPER como padrão.
- Não colocar API keys, tokens, senhas, `.env` ou credenciais no Git.
- Não habilitar roteamento de ordens reais nesta reconstrução.
- Resultados de backtest são pesquisa e não garantia de lucro.
