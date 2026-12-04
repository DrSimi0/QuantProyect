---
name: qlab-sync
description: "Sincroniza resultados entre la familia Claude y la familia Antigravity del AI QUANTS LAB a través de .quantlab/shared/ (publica lo nuevo de Claude, lee lo nuevo de Antigravity, actualiza STATE.md y marca contradicciones). Úsala cuando el usuario diga \"sincroniza\", \"qué hizo Antigravity\" o \"comparte esto con Antigravity\"."
---
Delega esta tarea en el subagente `qlab-enlace` (invoke_subagent) con un encargo autocontenido que incluya el texto/rutas del usuario, y devuelve su informe resumido.


Operación de enlace: lo que el usuario pidió o pegó

Si no se indica operación, haz **sincronizar** (leer lo nuevo de Antigravity, actualizar STATE.md, marcar contradicciones). Entrega tu informe de ≤ 20 líneas.
