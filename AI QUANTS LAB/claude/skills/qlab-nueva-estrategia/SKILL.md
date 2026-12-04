---
name: qlab-nueva-estrategia
description: "Lleva una idea de estrategia por el pipeline completo del AI QUANTS LAB (investigación → matemáticas → código → revisiones → vigilancia → backtest IS → robustez → optimización IS → VAL → OOS) con compuertas donde decide el usuario. Úsala cuando el usuario proponga una estrategia nueva o diga \"investiga/desarrolla/prueba esta idea\"."
argument-hint: "<idea de estrategia>"
---

# Pipeline de una estrategia nueva

Trabajas como orquestador: delegas cada paso en su agente qlab-* con un encargo autocontenido (objetivo, rutas, partición permitida, formato, criterio de terminado) y presentas al usuario un resumen corto en cada ⛔.

Antes de empezar: `.quantlab/project.yaml` debe existir (si no → skill `qlab-iniciar-proyecto`). Lee `.quantlab/shared/STATE.md` para no repetir una idea ya rechazada.

| # | Paso | Agente | Sale | Compuerta |
|---|---|---|---|---|
| 1 | Ficha de hipótesis | qlab-investigador | `reports/research/..._ficha_*.md` | ⛔ PURSUE? |
| 2 | Validar formalización (causalidad, fórmulas, costes) | qlab-matematico | CORRECTO / ERRORES | si ERRORES → 1 |
| 3 | Implementar | qlab-programador | código + test | — |
| 4 | Revisar (en paralelo) | qlab-revisor-codigo + qlab-revisor-plataforma | CLEAN / DEFECTOS | DEFECTOS → 3 (máx. 2 vueltas, luego ⛔) |
| 5 | Auditar particiones | qlab-vigilante | CUMPLE / VIOLACION | VIOLACION → 3 |
| 6 | Backtest IS + revisión de números | qlab-robustez (paso base) → qlab-revisor-resultados | métricas + banderas | ALERTA → qlab-revisor-codigo |
| 7 | Robustez completa | qlab-robustez | ROBUSTA / FRAGIL / NO_CONCLUYENTE | FRAGIL → ⛔ (archivar o rediseñar) |
| 8 | Optimizar (solo IS) y re-medir | qlab-optimizador → qlab-robustez | meseta propuesta | ⛔ congelar config |
| 9 | Validación (un uso) | qlab-vigilante → corrida VAL | métricas VAL | ⛔ usuario crea `.quantlab/UNLOCK_VAL` antes |
| 10 | OOS final (un uso) | qlab-vigilante → corrida OOS | métricas OOS | ⛔ usuario crea `.quantlab/UNLOCK_OOS`; decisión final |

Después de los pasos 1, 7, 8, 9 y 10: `qlab-enlace` publica el resultado en `.quantlab/shared/`.

Reglas: nunca saltes pasos 4–5 antes de correr números; nunca uses VAL/OOS para "ajustar"; si un paso falla dos veces, para y pregunta al usuario. La aprobación final es siempre del usuario.
