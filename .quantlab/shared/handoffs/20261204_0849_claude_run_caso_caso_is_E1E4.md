## caso_is_E1E4 | estrategia: E1,E2,E3,E4 | familia: claude | agente: run_caso

Fecha: 2026-12-04 08:49 · Partición usada: IS (2010-01-01 → 2019-12-31) · Datos: reports/caso_is/
Veredicto: FRAGIL (agregado; detalle por estrategia abajo)

Resultado:
- Costes 10 pb ida y vuelta. K=36. Cartera equiponderada de 10 tickers.
- E1 FRAGIL: Sharpe -0.25, PF 0.82, DSR 0.000.
- E2 NO_CONCLUYENTE: Sharpe 0.17, 68 trades, DSR 0.022.
- E3 FRAGIL: Sharpe 0.38, DSR 0.077, WFE -0.59.
- E4 FRAGIL: Sharpe 0.13.
- Referencia B&H: Sharpe 1.20.
- Configuración congelada: reports/caso_is/config_congelada.json (parámetros por defecto, sin optimizar).

Métricas clave (IS): Sharpe por estrategia arriba · PF E1 0.82 · Trades E2 68 · DSR por estrategia arriba · K ensayos 36
Evidencia: reports/caso_is/resumen.md, resumen.json, trades_*.csv, equity_*.csv
No verificado: VAL y OOS (pendientes de UNLOCK_VAL / UNLOCK_OOS del usuario).
Siguiente paso sugerido: qlab-matematico — recálculo independiente de DSR y WFE de E1 y E3 antes de cualquier decisión.
