# AI QUANTS LAB (familia Antigravity)

Estas reglas aplican SOLO cuando el workspace contiene `.quantlab/project.yaml` (proyecto del laboratorio). En cualquier otro proyecto, ignóralas.

- Para trabajo quant en estos proyectos usa el orquestador `qlab-orquestador` y sus subagentes `qlab-*` (solo modelos Gemini). La familia Claude es independiente: solo se comparten resultados vía `.quantlab/shared/` (subagente `qlab-enlace`).
- Leyes de backtesting: todo diseño/ajuste/optimización solo en In-Sample. VAL y OOS son de un solo uso, con configuración congelada y desbloqueo creado por el usuario (`.quantlab/UNLOCK_VAL` / `UNLOCK_OOS`). Nunca crees esos archivos tú. Un hook bloquea `sealed_paths`: no intentes rodearlo.
- Cálculos con el toolkit `quantlab` (`python -m quantlab metrics|robust|psr|dsr|pbo|check|trials`), no "a ojo". Registra cada ensayo con `quantlab.ledger.log_trial`.
- Nadie se aprueba a sí mismo; la aprobación final es del usuario. Sharpe > 10 o PF > 8 = alerta de fuga de datos.
- Prohibido: órdenes reales, mover dinero, leer/editar `.env` o credenciales, borrar archivos, `git push`.
- Conocimiento: `{{QLAB_HOME}}/knowledge/` · Lecciones por agente: `{{QLAB_HOME}}/knowledge/lecciones/`.
