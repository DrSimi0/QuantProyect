---
name: qlab-robustez
description: "Ejecuta la batería de robustez del AI QUANTS LAB (walk-forward, Monte Carlo, sensibilidad, PSR/DSR con K ensayos, PBO, subperiodos) sobre una estrategia o un archivo de trades y da veredicto ROBUSTA / FRAGIL / NO_CONCLUYENTE. Úsala cuando el usuario pregunte qué tan confiable es una estrategia."
argument-hint: "<estrategia o ruta de trades.csv>"
context: fork
agent: qlab-robustez
---

Mide la robustez de: $ARGUMENTS

Usa solo la partición IS (salvo que `.quantlab/UNLOCK_*` de hoy y el encargo digan otra cosa). Sigue tu batería estándar con el toolkit `quantlab`, registra los ensayos y entrega el informe en tu formato de ≤ 40 líneas, indicando qué pruebas no se pudieron ejecutar y por qué.
