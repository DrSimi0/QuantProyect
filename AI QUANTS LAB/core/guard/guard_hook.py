"""Vigilante determinista (0 tokens) para Claude Code y Antigravity.

Bloquea, ANTES de que se ejecute una herramienta:
  1. leer/escribir/ejecutar algo que toque `sealed_paths` (particiones VAL/OOS selladas)
     salvo desbloqueo vigente creado por el USUARIO;
  2. comandos con patrones prohibidos (`forbidden_commands`, p.ej. ordenes reales);
  3. que un agente cree/edite archivos de desbloqueo (`.quantlab/UNLOCK_*`).

Configuracion: `.quantlab/project.yaml` del proyecto (si no existe, no hace nada).
Desbloqueo (solo el usuario, a mano):  .quantlab/UNLOCK_VAL  o  .quantlab/UNLOCK_OOS
  -> vale el dia en que se crea; el hook lo registra en .quantlab/guard.log.

Uso:
  Claude:      python guard_hook.py --family claude        (exit 2 = bloqueo, motivo en stderr)
  Antigravity: python guard_hook.py --family antigravity   (stdout JSON {"decision": "deny", ...})
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml  # type: ignore
except Exception:  # noqa: BLE001
    yaml = None

CFG_REL = Path(".quantlab") / "project.yaml"
UNLOCK_RE = re.compile(r"\.quantlab[\\/]+UNLOCK_", re.I)
WRITE_TOOLS = {"write", "edit", "multiedit", "notebookedit", "write_file", "edit_file", "write_to_file",
               "replace_file_content", "multi_replace_file_content"}


def find_root(start: str | None) -> Path | None:
    if not start:
        return None
    p = Path(start).resolve()
    for c in [p, *p.parents]:
        if (c / CFG_REL).is_file():
            return c
    return None


def load_cfg(root: Path) -> dict:
    txt = (root / CFG_REL).read_text(encoding="utf-8")
    if yaml is not None:
        return yaml.safe_load(txt) or {}
    # Fallback minimo sin PyYAML: listas "- item" bajo sealed_paths / forbidden_commands
    cfg: dict = {"sealed_paths": [], "forbidden_commands": []}
    key = None
    for line in txt.splitlines():
        s = line.strip()
        if re.match(r"^(sealed_paths|forbidden_commands)\s*:", s):
            key = s.split(":")[0]
        elif key and s.startswith("- "):
            cfg[key].append(s[2:].strip().strip("'\""))
        elif s and not line.startswith((" ", "\t", "-")):
            key = None
    return cfg


PATH_KEY_RE = re.compile(r"path|file|target|dir|notebook", re.I)
CODE_EXT = {".py", ".ipynb", ".cs", ".pine", ".ps1", ".sh", ".bat", ".js", ".ts", ".r", ".jl", ".el", ".els",
            ".pla", ".pln", ".cpp", ".java", ".sql"}
UNLOCK_WRITE_RE = re.compile(
    r"(>{1,2}|new-item|\bni\b|set-content|add-content|out-file|touch|copy|cp\s|mv\s|move|write_text|open\()"
    r"[^|;&\n]*\.quantlab[\\/]+unlock_", re.I)


def split_args(args) -> tuple[list[str], list[str]]:
    """(valores de claves tipo ruta, resto de textos)."""
    paths, other = [], []
    if isinstance(args, dict):
        for k, v in args.items():
            (paths if PATH_KEY_RE.search(str(k)) and isinstance(v, str) else other).extend(strings_in(v))
    else:
        other = strings_in(args)
    return paths, other


def strings_in(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(strings_in(v))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out.extend(strings_in(v))
    return out


def norm(s: str) -> str:
    return s.replace("\\", "/").lower()


def literal_prefix(glob: str) -> str:
    g = norm(glob)
    cut = min([i for i in (g.find("*"), g.find("?"), g.find("[")) if i >= 0] or [len(g)])
    return g[:cut].rstrip("/")


def touches_sealed(texts: list[str], root: Path, sealed: list[str]) -> str | None:
    root_n = norm(str(root)).rstrip("/") + "/"
    for t in texts:
        tn = norm(t)
        # tokens que parecen rutas (dentro de comandos o codigo)
        tokens = set(re.split(r"[\s'\"`(),;=<>|]+", tn)) | {tn}
        for g in sealed:
            gp = literal_prefix(g)
            if gp and len(gp) >= 3 and gp in tn:
                return g
            for tok in tokens:
                if not tok:
                    continue
                rel = tok[len(root_n):] if tok.startswith(root_n) else tok.lstrip("./")
                if fnmatch.fnmatch(rel, norm(g)):
                    return g
    return None


def unlocked(root: Path, glob: str, cfg: dict) -> bool:
    part = None
    for name, globs in (cfg.get("sealed_by_partition") or {}).items():
        if glob in (globs or []):
            part = name.upper()
    candidates = [f"UNLOCK_{part}"] if part else ["UNLOCK_OOS", "UNLOCK_VAL"]
    today = dt.date.today()
    for c in candidates:
        f = root / ".quantlab" / c
        if f.is_file() and dt.date.fromtimestamp(f.stat().st_mtime) == today:
            return True
    return False


def log(root: Path, rec: dict) -> None:
    try:
        with open(root / ".quantlab" / "guard.log", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": dt.datetime.now().isoformat(timespec="seconds"), **rec},
                                ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass


def decide(payload: dict, family: str) -> tuple[bool, str]:
    if family == "claude":
        tool = str(payload.get("tool_name", ""))
        args = payload.get("tool_input", {}) or {}
        cwd = payload.get("cwd") or os.getcwd()
    else:
        tc = payload.get("toolCall", {}) or {}
        tool = str(tc.get("name", ""))
        args = tc.get("args", {}) or {}
        cwd = payload.get("cwd") or (payload.get("workspacePaths") or [None])[0] or os.getcwd()
    is_write = tool.lower() in WRITE_TOOLS
    path_args, other_args = split_args(args)
    if is_write:
        # escritura: se mira la ruta destino; el contenido solo si el destino es codigo
        is_code = any(Path(p).suffix.lower() in CODE_EXT for p in path_args)
        texts = path_args + (other_args if is_code else [])
        unlock_hit = any(UNLOCK_RE.search(p) for p in path_args)
    else:
        texts = path_args + other_args
        unlock_hit = any(UNLOCK_WRITE_RE.search(t) for t in texts)
    # 3) los agentes nunca crean desbloqueos (en cualquier proyecto)
    if unlock_hit:
        return False, "Solo el usuario puede crear .quantlab/UNLOCK_*: los agentes no autorizan particiones selladas."
    root = find_root(cwd)
    if root is None:
        # puede que el archivo pertenezca a un proyecto aunque el cwd no
        for t in texts:
            if re.search(r"[\\/]", t) and len(t) < 400:
                root = find_root(str(Path(t).parent)) if Path(t).is_absolute() else None
                if root:
                    break
    if root is None:
        return True, ""
    cfg = load_cfg(root)
    # 2) comandos prohibidos
    for pat in cfg.get("forbidden_commands") or []:
        if any(norm(pat) in norm(t) for t in texts):
            log(root, {"blocked": "forbidden_command", "tool": tool, "pattern": pat, "family": family})
            return False, f"Patron prohibido en este proyecto: '{pat}' (forbidden_commands en .quantlab/project.yaml)."
    # 1) rutas selladas
    g = touches_sealed(texts, root, cfg.get("sealed_paths") or [])
    if g and not unlocked(root, g, cfg):
        log(root, {"blocked": "sealed_path", "tool": tool, "glob": g, "family": family})
        return False, (f"BLOQUEADO por el vigilante: '{g}' es una particion sellada (VAL/OOS). "
                       "Solo se usa una vez, con la configuracion congelada y con autorizacion del usuario "
                       "(el usuario crea .quantlab/UNLOCK_VAL o UNLOCK_OOS hoy). No intentes rodear este bloqueo.")
    if g:
        log(root, {"allowed_unlocked": g, "tool": tool, "family": family})
    return True, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", choices=["claude", "antigravity"], required=True)
    a = ap.parse_args()
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:  # noqa: BLE001
        payload = {}
    try:
        ok, reason = decide(payload, a.family)
    except Exception as e:  # noqa: BLE001  # nunca romper la sesion por un fallo del hook
        ok, reason = True, f"guard error: {e}"
    if a.family == "claude":
        if not ok:
            sys.stderr.write(reason + "\n")
            return 2
        return 0
    # Antigravity: sin opinion -> stdout VACIO (flujo normal de permisos; comprobado: "{}" equivale a denegar)
    if not ok:
        sys.stdout.write(json.dumps({"decision": "deny", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
