---
name: qlab-sync
description: "Sincroniza resultados entre la familia Claude y la familia Antigravity del AI QUANTS LAB a través de .quantlab/shared/ (publica lo nuevo de Claude, lee lo nuevo de Antigravity, actualiza STATE.md y marca contradicciones). Úsala cuando el usuario diga \"sincroniza\", \"qué hizo Antigravity\" o \"comparte esto con Antigravity\"."
argument-hint: "[publicar <informe> | sincronizar]"
context: fork
agent: qlab-enlace
---

Operación de enlace: $ARGUMENTS

Si no se indica operación, haz **sincronizar** (leer lo nuevo de Antigravity, actualizar STATE.md, marcar contradicciones). Entrega tu informe de ≤ 20 líneas.
