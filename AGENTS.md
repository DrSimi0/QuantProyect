<!-- AI-QUANTS-LAB:BEGIN -->
## AI QUANTS LAB
Este proyecto usa el AI QUANTS LAB. Configuración: `.quantlab/project.yaml` (particiones IS/VAL/OOS, rutas selladas, costes).
- Trabajo quant → orquestador `qlab-orquestador` y sus especialistas `qlab-*`. Resultados compartidos entre Claude y Antigravity en `.quantlab/shared/`.
- Leyes: diseño/optimización solo en IS; VAL y OOS un solo uso con desbloqueo del usuario (`.quantlab/UNLOCK_VAL` / `UNLOCK_OOS`). El hook vigilante bloquea `sealed_paths`.
- Cálculos con `python -m quantlab ...`; cada ensayo se registra en `.quantlab/trials.jsonl`.
- Nadie se aprueba a sí mismo; la aprobación final es del usuario.
<!-- AI-QUANTS-LAB:END -->
