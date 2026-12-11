# Arquitetura e controles propostos

Esta documentação é um alvo de organização, não afirma que os módulos já estejam implementados.

## Componentes previstos

- `engine/`: ciclo do bot, estado, entradas/saídas e gestão de posição.
- `strategies/`: estratégia desacoplada do executor; regime e hierarquia de fractais, SMC e setup de recuo/consolidação devem ser tratados como hipóteses a testar, não regras comprovadas.
- `data/`: ingestão e validação de candles, funding e mark price; identificação clara de fonte e símbolo.
- `backtests/`: simulador com execução conservadora e custos completos.
- `risk/`: limite diário, stop por operação, limite de exposição/alavancagem, margem e gatilhos de pausa.
- `api/` e `web/`: backend protegido e interface responsiva móvel.
- `tests/`: testes unitários, integração e cenários de liquidação/erro de dados.

## Regras de segurança mínimas

- Modo PAPER por default e indicador visível de simulação.
- Botão de pausa/stop e opção de reinício com validação de estado.
- Ajustes de leverage limitados por configuração e validados no backend; o controle visual não pode sobrepor limite de risco.
- Stop e take-profit são parâmetros explícitos; injeção automática de margem deve ficar desativada até especificação e testes.
- Limite de perda diária e limite de risco por trade; comportamento definido quando limite é alcançado: bloquear novas entradas e sinalizar.
- Estado persistido com reconciliação; não duplicar posições ao reiniciar.
- Segredos via ambiente/secret manager, nunca commitados.
- Logs auditáveis sem credenciais.
- Qualquer modo live exige aprovação explícita separada; não faz parte do escopo atual.

## Deploy

GitHub guarda código e versionamento. Uma página estática não mantém processo Python contínuo nem protege credenciais de exchange. Bot persistente requer backend/worker hospedado e configuração segura; interface mobile se conecta a ele por HTTPS e autenticação.
