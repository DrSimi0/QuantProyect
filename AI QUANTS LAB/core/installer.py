"""Instalador del AI QUANTS LAB (lo llama install.ps1).

Global:
  - toolkit `quantlab` importable (archivo .pth en site-packages de usuario)
  - familia Claude  -> ~/.claude/agents/qlab-*.md, ~/.claude/skills/qlab-*/  + hook vigilante en ~/.claude/settings.json
  - familia Antigravity -> ~/.gemini/config/plugins/ai-quants-lab/ (agentes, skills, reglas, hook)
Proyecto (--project):
  - .quantlab/ (project.yaml, trials.jsonl, shared/), bloque en CLAUDE.md y AGENTS.md,
    "agent": "qlab-orquestador" en .claude/settings.json del proyecto.
Siempre hace copia de seguridad antes de sobrescribir y nunca borra archivos ajenos.
"""
from __future__ import annotations

import argparse
import json
import shutil
import site
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
CORE = LAB / "core"
HOME = Path.home()
TS = time.strftime("%Y%m%d_%H%M%S")
BACKUP = HOME / ".quantlab_backups" / TS
MARK_BEGIN = "<!-- AI-QUANTS-LAB:BEGIN -->"
MARK_END = "<!-- AI-QUANTS-LAB:END -->"
GUARD_MATCHER = "Read|Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell|Grep|Glob"


def posix(p: Path) -> str:
    return str(p).replace("\\", "/")


def subst(text: str) -> str:
    return text.replace("{{QLAB_HOME}}", posix(CORE)).replace("{{QLAB_LAB}}", str(LAB))


def backup(path: Path) -> None:
    if path.exists():
        rel = path.relative_to(path.anchor)
        dst = BACKUP / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if path.is_dir() else shutil.copy2)(path, dst)


def copy_tree_subst(src: Path, dst: Path) -> int:
    n = 0
    for f in src.rglob("*"):
        if f.is_dir() or "__pycache__" in f.parts:
            continue
        out = dst / f.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix in (".md", ".json", ".yaml", ".yml", ".txt", ".py"):
            out.write_text(subst(f.read_text(encoding="utf-8")), encoding="utf-8")
        else:
            shutil.copy2(f, out)
        n += 1
    return n


def load_json(path: Path) -> dict:
    if path.is_file() and path.read_text(encoding="utf-8").strip():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return {}


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def guard_cmd(family: str) -> str:
    return f'python "{posix(CORE / "guard" / "guard_hook.py")}" --family {family}'


def merge_claude_hook(settings: Path) -> None:
    backup(settings)
    data = load_json(settings)
    pre = data.setdefault("hooks", {}).setdefault("PreToolUse", [])
    pre[:] = [g for g in pre if not any("guard_hook.py" in h.get("command", "") for h in g.get("hooks", []))]
    pre.append({"matcher": GUARD_MATCHER, "hooks": [{"type": "command", "command": guard_cmd("claude"), "timeout": 15}]})
    save_json(settings, data)


# ---------------------------------------------------------------- global
def install_toolkit() -> str:
    usersite = Path(site.getusersitepackages())
    usersite.mkdir(parents=True, exist_ok=True)
    (usersite / "ai_quants_lab.pth").write_text(str(CORE / "toolkit") + "\n", encoding="ascii")
    r = subprocess.run([sys.executable, "-c", "import quantlab,sys; sys.stdout.write(quantlab.__file__)"],
                       capture_output=True, text=True, cwd=str(HOME))
    if r.returncode != 0:
        raise SystemExit(f"quantlab no se pudo importar: {r.stderr}")
    return r.stdout


def install_claude() -> str:
    agents_dst, skills_dst = HOME / ".claude" / "agents", HOME / ".claude" / "skills"
    n = 0
    for f in sorted((LAB / "claude" / "agents").glob("qlab-*.md")):
        dst = agents_dst / f.name
        backup(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(subst(f.read_text(encoding="utf-8")), encoding="utf-8")
        n += 1
    m = 0
    for d in sorted((LAB / "claude" / "skills").glob("qlab-*")):
        dst = skills_dst / d.name
        backup(dst)
        if dst.exists():
            shutil.rmtree(dst)
        copy_tree_subst(d, dst)
        m += 1
    merge_claude_hook(HOME / ".claude" / "settings.json")
    return f"{n} agentes, {m} skills, hook en ~/.claude/settings.json"


def install_antigravity() -> str:
    subprocess.run([sys.executable, str(LAB / "antigravity" / "build_antigravity.py")], check=True,
                   capture_output=True)
    src = LAB / "antigravity" / "plugin" / "ai-quants-lab"
    dst = HOME / ".gemini" / "config" / "plugins" / "ai-quants-lab"
    if not (HOME / ".gemini").exists():
        return "Antigravity no encontrado (~/.gemini no existe): omitido"
    backup(dst)
    if dst.exists():
        shutil.rmtree(dst)
    n = copy_tree_subst(src, dst)
    return f"plugin en {dst} ({n} archivos)"


# ---------------------------------------------------------------- proyecto
def upsert_block(path: Path, block: str) -> None:
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    new = f"{MARK_BEGIN}\n{block.strip()}\n{MARK_END}"
    if MARK_BEGIN in text and MARK_END in text:
        pre, rest = text.split(MARK_BEGIN, 1)
        _, post = rest.split(MARK_END, 1)
        text = pre + new + post
    else:
        backup(path)
        text = (text.rstrip() + "\n\n" if text.strip() else "") + new + "\n"
    path.write_text(text, encoding="utf-8")


PROJECT_BLOCK = """
## AI QUANTS LAB
Este proyecto usa el AI QUANTS LAB. Configuración: `.quantlab/project.yaml` (particiones IS/VAL/OOS, rutas selladas, costes).
- Trabajo quant → orquestador `qlab-orquestador` y sus especialistas `qlab-*`. Resultados compartidos entre Claude y Antigravity en `.quantlab/shared/`.
- Leyes: diseño/optimización solo en IS; VAL y OOS un solo uso con desbloqueo del usuario (`.quantlab/UNLOCK_VAL` / `UNLOCK_OOS`). El hook vigilante bloquea `sealed_paths`.
- Cálculos con `python -m quantlab ...`; cada ensayo se registra en `.quantlab/trials.jsonl`.
- Nadie se aprueba a sí mismo; la aprobación final es del usuario.
"""


def install_project(project: Path, default_agent: bool, project_hook: bool) -> list[str]:
    project = project.resolve()
    if not project.is_dir():
        raise SystemExit(f"No existe la carpeta del proyecto: {project}")
    q = project / ".quantlab"
    for d in (q, q / "shared" / "handoffs", q / "shared" / "requests"):
        d.mkdir(parents=True, exist_ok=True)
    done = []
    if not (q / "project.yaml").exists():
        shutil.copy2(CORE / "templates" / "project.yaml", q / "project.yaml")
        done.append("creado .quantlab/project.yaml (rellenar con /qlab-iniciar-proyecto)")
    else:
        done.append("project.yaml existente conservado")
    for f in (q / "trials.jsonl", q / "shared" / "ledger.jsonl"):
        f.touch(exist_ok=True)
    if not (q / "shared" / "STATE.md").exists():
        shutil.copy2(CORE / "templates" / "STATE.md", q / "shared" / "STATE.md")
    upsert_block(project / "CLAUDE.md", PROJECT_BLOCK)
    upsert_block(project / "AGENTS.md", PROJECT_BLOCK)
    done.append("bloque AI QUANTS LAB en CLAUDE.md y AGENTS.md")
    settings = project / ".claude" / "settings.json"
    if default_agent or project_hook:
        backup(settings)
        data = load_json(settings)
        if default_agent:
            data["agent"] = "qlab-orquestador"
            done.append('"agent": "qlab-orquestador" en .claude/settings.json')
        save_json(settings, data)
        if project_hook:
            merge_claude_hook(settings)
            done.append("hook vigilante en .claude/settings.json del proyecto")
    gi = project / ".gitignore"
    if (project / ".git").exists() or gi.exists():
        lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
        add = [x for x in (".quantlab/UNLOCK_*", ".quantlab/guard.log") if x not in lines]
        if add:
            gi.write_text("\n".join(lines + add) + "\n", encoding="utf-8")
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project")
    ap.add_argument("--project-only", action="store_true")
    ap.add_argument("--no-default-agent", action="store_true")
    ap.add_argument("--skip-claude", action="store_true")
    ap.add_argument("--skip-antigravity", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(f"AI QUANTS LAB -> {LAB}")
    if not a.project_only:
        print("  toolkit:", install_toolkit())
        if not a.skip_claude:
            print("  Claude:", install_claude())
        if not a.skip_antigravity:
            print("  Antigravity:", install_antigravity())
    if a.project:
        for line in install_project(Path(a.project), not a.no_default_agent, project_hook=a.project_only):
            print("  proyecto:", line)
    if BACKUP.exists():
        print(f"  copias de seguridad: {BACKUP}")
    print("Listo. Reinicia Claude Code / Antigravity para que carguen los agentes.")


if __name__ == "__main__":
    main()
