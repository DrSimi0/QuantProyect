---
name: qlab-iniciar-proyecto
description: "Configura el AI QUANTS LAB en el proyecto actual. Pregunta al usuario plataforma, mercado, timeframe, fechas IS/VAL/OOS, rutas de datos y costes, rellena .quantlab/project.yaml y lo valida. Úsala cuando no exista .quantlab/project.yaml, cuando el usuario diga \"configura el laboratorio aquí\" o quiera cambiar particiones o costes."
argument-hint: "[descripcion breve del proyecto]"
---

# Iniciar el laboratorio en un proyecto

1. Si no existe `.quantlab/`, dile al usuario que ejecute (una vez):
   `powershell -ExecutionPolicy Bypass -File "{{QLAB_LAB}}\install.ps1" -Project "<ruta del proyecto>"`
   Eso crea `.quantlab/project.yaml` desde la plantilla, `.quantlab/shared/`, y conecta el hook vigilante.
2. Inspecciona el proyecto sin leer datos: lista carpetas de datos, extensiones, nombres de archivos con fechas, archivos de la plataforma (`*.cs` NinjaScript, `*.pine`, `main.py` LEAN, `*.pla`/`*.els` MultiCharts, uso de `alpaca`).
3. Pregunta al usuario SOLO lo que no puedas deducir (en una sola tanda, con opciones):
   - plataforma y lenguaje; instrumentos y timeframe;
   - fechas de IS / VAL / OOS (propón por defecto ~60/20/20 cronológico: es convención, no ley);
   - qué carpetas/archivos contienen datos de VAL y OOS (→ `sealed_paths`); si hoy están mezclados en un único archivo, propón separarlos o sellar el archivo completo y trabajar con un extracto IS;
   - comisión ida y vuelta, slippage en ticks, valor del tick; límites prop firm si aplica.
4. Rellena `.quantlab/project.yaml` (sustituye todos los `<...>`; nada de placeholders sin rellenar).
5. Ejecuta `python -m quantlab check` y corrige hasta `ok: true`.
6. Crea `.quantlab/shared/STATE.md` desde `{{QLAB_HOME}}/templates/STATE.md` si no existe.
7. Explica al usuario en 5 líneas: qué quedó sellado, cómo desbloquear VAL/OOS (crear a mano `.quantlab/UNLOCK_VAL`/`UNLOCK_OOS`, válido solo ese día) y cómo empezar (`/qlab-nueva-estrategia <idea>`).
