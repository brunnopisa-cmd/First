export const WIN_POINT_VALUE_BRL = 0.20;
export const DEFAULT_DAILY_RISK_LIMIT_BRL = 15;

export function evaluateSignalRisk({
  stopPoints,
  maxStopPoints = 50,
  dataFresh = true,
  contracts = 1,
  dailyRiskLimitBRL = DEFAULT_DAILY_RISK_LIMIT_BRL,
  dailyLossBRL = 0
}) {
  if (!dataFresh) return { allowed: false, reason: "DADOS_DESATUALIZADOS", grossRiskBRL: null };
  if (!Number.isFinite(stopPoints) || stopPoints <= 0 || !Number.isInteger(contracts) || contracts < 1) {
    return { allowed: false, reason: "STOP_INVALIDO", grossRiskBRL: null };
  }
  const grossRiskBRL = Number((stopPoints * WIN_POINT_VALUE_BRL * contracts).toFixed(2));
  if (stopPoints > maxStopPoints) return { allowed: false, reason: "STOP_ACIMA_LIMITE", grossRiskBRL };
  if (dailyLossBRL + grossRiskBRL >= dailyRiskLimitBRL) {
    return { allowed: false, reason: "RISCO_DIARIO_ATINGIDO", grossRiskBRL };
  }
  return { allowed: true, reason: "OK", grossRiskBRL };
}
