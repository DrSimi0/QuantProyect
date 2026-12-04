# AI QUANTS LAB — mantenimiento

Este repo ES el laboratorio (fuente única). Los proyectos de trading lo instalan con `install.ps1`.

- Dos familias **estrictamente separadas**: `claude/` (solo modelos Claude) y `antigravity/` (solo Gemini). No mezclar modelos entre familias. Comparten resultados solo por `.quantlab/shared/` (agente `qlab-enlace`).
- Editar agentes en `claude/agents/`; los de Antigravity se generan con `antigravity/build_antigravity.py`, salvo `qlab-orquestador` y `qlab-enlace` (a mano en `antigravity/src/`). Tras cambiar algo: `powershell -ExecutionPolicy Bypass -File install.ps1`.
- `{{QLAB_HOME}}` = `core/` (lo sustituye el instalador). El conocimiento y las lecciones viven en `core/knowledge/`; no duplicar.
- Antes de dar algo por bueno: `python -m pytest core/toolkit core/guard -q`; para cambios de prompts, `python evals/run_evals.py --family <f> --cases <ids>` (gasta cuota: pocos casos).
- El usuario es principiante y habla español: explicar decisiones en español sencillo. Plan Claude Pro (20 USD): minimizar tokens de Opus.
