---
name: qlab-leccion
description: "Entrena a un agente del AI QUANTS LAB guardando una lección aprendida (error cometido, corrección del usuario o caso nuevo) en su archivo de lecciones, que el agente lee antes de cada tarea. Úsala cuando el usuario corrija a un agente, diga \"aprende esto\", \"que no vuelva a pasar\" o \"recuerda esto para el agente X\"."
argument-hint: "<agente> <lección>"
---

# Guardar una lección

Las lecciones son el "entrenamiento" de los agentes (no hay fine-tuning): cada agente lee `{{QLAB_HOME}}/knowledge/lecciones/<agente>.md` antes de trabajar. El mismo archivo lo leen las dos familias (Claude y Antigravity).

1. Identifica el agente (`qlab-...`). Si la lección aplica a todos, usa `_todos.md` y añade su lectura al orquestador.
2. Redacta UNA línea accionable y verificable:
   `- YYYY-MM-DD · <contexto> · <qué salió mal o qué corrigió el usuario> · REGLA: <qué hacer siempre/nunca>`
   Mal: "ser más cuidadoso". Bien: "REGLA: en NinjaTrader con Calculate.OnEachTick, comprobar IsFirstTickOfBar antes de entrar".
3. Antes de añadir, lee el archivo: si ya existe una regla equivalente, refínala en vez de duplicar. Máx. ~40 reglas por archivo: si se supera, consolida las parecidas.
4. Añade la línea al final del archivo (no borres las demás).
5. Si la lección revela un caso de prueba útil, propón añadirlo a `{{QLAB_LAB}}/evals/cases/` (error plantado + qué debe detectar el agente).
6. Confirma al usuario en 1–2 líneas qué regla quedó guardada y para qué agente.
