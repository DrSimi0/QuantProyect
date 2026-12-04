"""Construye el plugin de Antigravity del AI QUANTS LAB.

- Agentes: traduce claude/agents/qlab-*.md -> formato Antigravity (tools nativas,
  model flash/pro, subagent true). qlab-orquestador y qlab-enlace se toman de
  antigravity/src/ (escritos a mano porque difieren).
- Skills: copia claude/skills/* adaptando lo especifico de Claude.
- Reglas, plugin.json y hooks.json.
Salida: antigravity/plugin/ai-quants-lab/ (con {{QLAB_HOME}}/{{QLAB_LAB}} sin sustituir;
install.ps1 los sustituye al instalar).

Uso: python antigravity/build_antigravity.py
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SRC_CLAUDE = LAB / "claude"
SRC_AG = LAB / "antigravity" / "src"
OUT = LAB / "antigravity" / "plugin" / "ai-quants-lab"

HAND_WRITTEN = {"qlab-orquestador", "qlab-enlace"}
MODEL_MAP = {"haiku": "flash", "sonnet": "pro", "opus": "inherit", "inherit": "inherit"}
TOOL_MAP = {
    "Read": ["read_file"], "Grep": ["read_file"], "Glob": ["read_file"],
    "Edit": ["edit_file"], "MultiEdit": ["edit_file"], "Write": ["write_file"],
    "Bash": ["run_command", "manage_task"], "PowerShell": ["run_command", "manage_task"],
    "WebSearch": ["search_web"], "WebFetch": ["search_web"],
}
BODY_SUBS = [
    (r"\(familia Claude\)", "(familia Antigravity)"),
    (r"directorio temporal del sistema", "directorio temporal del sistema (o la carpeta scratch de la conversación)"),
]


def split_front(text: str):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise ValueError("sin frontmatter")
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip()
    return fm, m.group(2)


def convert_agent(path: Path) -> str:
    fm, body = split_front(path.read_text(encoding="utf-8"))
    disallowed = {t.strip() for t in fm.get("disallowedTools", "").split(",") if t.strip()}
    tools: list[str] = []
    for t in [x.strip() for x in fm.get("tools", "").split(",") if x.strip()]:
        if t in disallowed:
            continue
        for nt in TOOL_MAP.get(t, []):
            if nt not in tools:
                tools.append(nt)
    read_only = bool(disallowed & {"Edit", "Write"})
    for pat, rep in BODY_SUBS:
        body = re.sub(pat, rep, body)
    model = MODEL_MAP.get(fm.get("model", "inherit"), "inherit")
    note = ("\n> Modo solo lectura: no crees ni edites archivos del proyecto; los scripts de comprobación van en la carpeta scratch.\n"
            if read_only else "")
    note += ("> Si la terminal no está disponible (modo headless), haz lo posible con lectura de archivos y di qué no pudiste ejecutar.\n")
    return ("---\n"
            f"name: {fm['name']}\n"
            f"description: {fm['description']}\n"
            "subagent: true\n"
            "mainAgent: false\n"
            f"model: {model}\n"
            f"tools: [{', '.join(tools)}]\n"
            "---\n" + note + body)


def convert_skill(text: str) -> str:
    fm_m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    fm_lines, body = fm_m.group(1).splitlines(), fm_m.group(2)
    agent = None
    keep = []
    for line in fm_lines:
        k = line.split(":", 1)[0].strip()
        if k == "agent":
            agent = line.split(":", 1)[1].strip()
        if k in ("name", "description"):
            keep.append(line)
    body = body.replace("$ARGUMENTS", "lo que el usuario pidió o pegó")
    if agent:
        body = (f"Delega esta tarea en el subagente `{agent}` (invoke_subagent) con un encargo autocontenido "
                f"que incluya el texto/rutas del usuario, y devuelve su informe resumido.\n\n" + body)
    return "---\n" + "\n".join(keep) + "\n---\n" + body


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "agents").mkdir(parents=True)
    (OUT / "rules").mkdir()
    for p in sorted((SRC_CLAUDE / "agents").glob("qlab-*.md")):
        dst = OUT / "agents" / p.name
        if p.stem in HAND_WRITTEN:
            shutil.copy(SRC_AG / p.name, dst)
        else:
            dst.write_text(convert_agent(p), encoding="utf-8")
    for d in sorted((SRC_CLAUDE / "skills").iterdir()):
        if (d / "SKILL.md").is_file():
            (OUT / "skills" / d.name).mkdir(parents=True)
            (OUT / "skills" / d.name / "SKILL.md").write_text(
                convert_skill((d / "SKILL.md").read_text(encoding="utf-8")), encoding="utf-8")
    shutil.copy(SRC_AG / "rules" / "AGENTS.md", OUT / "rules" / "AGENTS.md")
    (OUT / "plugin.json").write_text(json.dumps({
        "name": "ai-quants-lab",
        "description": "AI QUANTS LAB: orquestador + 10 subagentes quant (Gemini), vigilante IS/VAL/OOS y enlace con la familia Claude.",
        "author": "AI QUANTS LAB"}, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "hooks.json").write_text(json.dumps({
        "qlab-vigilante": {"PreToolUse": [{"matcher": "*", "hooks": [{
            "type": "command",
            "command": "python \"{{QLAB_HOME}}/guard/guard_hook.py\" --family antigravity",
            "timeout": 10}]}]}}, indent=2), encoding="utf-8")
    n_agents = len(list((OUT / "agents").glob("*.md")))
    n_skills = len(list((OUT / "skills").glob("*/SKILL.md")))
    print(f"plugin construido en {OUT} | agentes: {n_agents} | skills: {n_skills}")


if __name__ == "__main__":
    main()
