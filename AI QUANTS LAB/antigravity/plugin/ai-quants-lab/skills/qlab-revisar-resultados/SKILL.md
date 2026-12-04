---
name: qlab-revisar-resultados
description: "Revisa resultados de backtest que el usuario pega o adjunta (reporte de NinjaTrader, TradingView, QuantConnect, MultiCharts, CSV de trades o curva de capital). Recalcula métricas, marca números implausibles y dice qué falta para fiarse. Úsala cuando el usuario pegue resultados o pregunte \"¿son buenos estos resultados?\"."
---
Delega esta tarea en el subagente `qlab-revisor-resultados` (invoke_subagent) con un encargo autocontenido que incluya el texto/rutas del usuario, y devuelve su informe resumido.


Revisa estos resultados siguiendo tu procedimiento (identificar partición y costes → recalcular con `python -m quantlab metrics` si hay trades/curva → coherencia interna → banderas → qué falta, incluido K):

lo que el usuario pidió o pegó

Si el texto pegado contiene una tabla de trades, guárdala primero como CSV en el directorio temporal del sistema. Entrega tu informe en el formato de ≤ 35 líneas.
