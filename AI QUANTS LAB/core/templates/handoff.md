# Tarjeta de resultado (handoff) — AI QUANTS LAB

Archivo: `.quantlab/shared/handoffs/<YYYYMMDD_HHMM>_<familia>_<agente>_<tarea>.md`.
La escribe CUALQUIER agente qlab-* (de Claude o de Antigravity) al terminar un trabajo con resultado.
Después se añade una línea al ledger compartido con:
`python -c "from quantlab import ledger; ledger.share('<familia>','<agente>','<tarea>','<VEREDICTO>','<resumen 1 linea>', ['<ruta>'], {<metricas>}, '<estrategia>')"`

```
## <tarea> | estrategia: <nombre> | familia: <claude|antigravity> | agente: <qlab-...>
Fecha: <YYYY-MM-DD HH:MM> · Partición usada: <IS | VAL | OOS> · Datos: <rutas>
Veredicto: <OK | REVISAR | ALERTA_PLAUSIBILIDAD | FRAGIL | ROBUSTA | NO_CONCLUYENTE | CLEAN | VIOLACION>

Resultado (máx. 10 líneas):
- ...

Métricas clave: Sharpe <x> · PF <x> · Trades <n> · MaxDD <x> · DSR <x> · PBO <x> · K ensayos <n>
Evidencia: <rutas:líneas, comandos exactos para reproducir>
No verificado: <lo que no se pudo comprobar>
Siguiente paso sugerido: <agente> — <por qué>
```

Reglas: sin adjetivos ("excelente", "prometedor"); números con su partición; nada de "aprobado"
(la aprobación final es siempre del usuario).
