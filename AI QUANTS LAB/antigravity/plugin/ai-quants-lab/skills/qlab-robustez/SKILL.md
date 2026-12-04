---
name: qlab-robustez
description: "Ejecuta la batería de robustez del AI QUANTS LAB (walk-forward, Monte Carlo, sensibilidad, PSR/DSR con K ensayos, PBO, subperiodos) sobre una estrategia o un archivo de trades y da veredicto ROBUSTA / FRAGIL / NO_CONCLUYENTE. Úsala cuando el usuario pregunte qué tan confiable es una estrategia."
---
Delega esta tarea en el subagente `qlab-robustez` (invoke_subagent) con un encargo autocontenido que incluya el texto/rutas del usuario, y devuelve su informe resumido.


Mide la robustez de: lo que el usuario pidió o pegó

Usa solo la partición IS (salvo que `.quantlab/UNLOCK_*` de hoy y el encargo digan otra cosa). Sigue tu batería estándar con el toolkit `quantlab`, registra los ensayos y entrega el informe en tu formato de ≤ 40 líneas, indicando qué pruebas no se pudieron ejecutar y por qué.
