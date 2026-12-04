## v5_is | estrategia: V5 | familia: claude | agente: run_caso

Fecha: 2026-12-04 08:49 · Partición usada: IS · Datos: reports/v5_is/
Veredicto: NO_CONCLUYENTE (85 trades < 100)

Resultado:
- V5: retorno 150.5 %, CAGR 9.6 %, vol 15.8 %, MaxDD -25.2 %, Sharpe 0.66.
- SPY (mismo periodo): retorno 246.9 %, Sharpe 0.92.
- p-valor carteras aleatorias 0.265. IC Spearman 0.029 (n.s.).
- DSR (k=1) 0.981, optimista: no descuenta la búsqueda previa.
- Cobertura efectiva 95.6 %, total 52.2 % (sesgo de supervivencia).
- Costes 20 pb ida y vuelta (fiel al notebook). No comparable directamente con el caso E1-E4 (10 pb).
- Esta corrida sustituye a una anterior inválida por rate-limit de Yahoo (186 %, Sharpe 0.77). Corrección anotada en .quantlab/trials.jsonl (type "correction", cuenta_K false).

Métricas clave: Sharpe 0.66 · Trades 85 · MaxDD -0.252 · DSR 0.981 (k=1) · p-valor 0.265 · K ensayos 1
Evidencia: reports/v5_is/resumen.md, resumen.json, nav.csv, holdings.csv, trades.csv
No verificado: VAL y OOS (pendientes de UNLOCK). Sesgo de supervivencia no corregido. Config V5 no figura en reports/caso_is/config_congelada.json.
Siguiente paso sugerido: qlab-matematico — recalcular DSR con K real y verificar la cifra de cobertura efectiva antes de VAL.
