# AI QUANTS LAB

Laboratorio exportable de agentes de IA para trading cuantitativo, con **dos familias gemelas**:
- **Claude Code**: Opus orquesta y delega en Sonnet y Haiku.
- **Antigravity**: Gemini, con el orquestador en el modelo que elijas y los subagentes en Pro y Flash.

Las dos familias comparten resultados en `.quantlab/shared/`.

**Empieza por [GUIA.md](GUIA.md).**

## Estructura
```
install.ps1                 instalador (global y/o -Project <ruta>) → core/installer.py
GUIA.md                     guía en español para principiante
core/                       fuente única compartida ({{QLAB_HOME}} apunta aquí)
  knowledge/                bases de conocimiento (deep research) + lecciones/ por agente
  toolkit/quantlab/         paquete Python: métricas, splits, WF, Monte Carlo, PSR/DSR/PBO, ledger, CLI
  guard/guard_hook.py       vigilante determinista (hook) para Claude y Antigravity
  templates/                project.yaml, handoff.md, STATE.md
claude/agents/, claude/skills/          familia Claude (11 agentes, 6 skills)
antigravity/src/ + build_antigravity.py  familia Antigravity → antigravity/plugin/ai-quants-lab/
evals/                      casos con errores plantados + run_evals.py
reports/                    informe del deep research
research_notes/             notas de investigación con fuentes
```

## Mantenimiento
- **Mejorar un agente**: edita `claude/agents/qlab-X.md`.
  - El orquestador y el enlace de Antigravity se editan aparte, en `antigravity/src/`.
  - Después ejecuta `install.ps1`, que reconstruye y reinstala las dos familias.
- **Tests**:
  ```
  python -m pytest core/toolkit -q
  python -m pytest core/guard -q
  ```
- **Evals**:
  ```
  python evals/run_evals.py --family claude|antigravity [--cases ...]
  ```
