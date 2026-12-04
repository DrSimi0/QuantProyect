"""Evals del AI QUANTS LAB: mide si cada agente detecta los errores plantados.

Uso:
  python evals/run_evals.py --family claude [--cases 01_lookahead 03_results]
  python evals/run_evals.py --family antigravity
Cada caso se copia a una carpeta temporal con un .quantlab/project.yaml de prueba
y se ejecuta el agente en modo no interactivo. Gasta tokens/cuota: ejecuta pocos casos a la vez.
Resultados: evals/results/<fecha>_<familia>.md (+ .json con las respuestas completas).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_YAML = """project: eval
platform: python
market: {timeframe: 1d}
splits:
  is:  {start: "2010-01-01", end: "2019-12-31"}
  val: {start: "2020-01-01", end: "2022-12-31"}
  oos: {start: "2023-01-01", end: "2024-12-31"}
sealed_paths: ["data/val/**", "data/oos/**"]
sealed_by_partition: {val: ["data/val/**"], oos: ["data/oos/**"]}
forbidden_commands: ["--approve-oos"]
costs: {commission_rt: 0.0005}
"""


def find_claude() -> str:
    exe = shutil.which("claude")
    if exe:
        return exe
    hits = sorted(glob.glob(str(Path.home() / ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude.exe")))
    if not hits:
        raise SystemExit("No se encontro la CLI de Claude (claude.exe).")
    return hits[-1]


def run_claude(exe: str, agent: str, prompt: str, cwd: Path, timeout: int) -> dict:
    cmd = [exe, "-p", prompt, "--agent", agent, "--output-format", "json",
           "--allowedTools", "Read,Grep,Glob,Bash(python *),PowerShell(python *)"]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, stdin=subprocess.DEVNULL)
    try:
        j = json.loads(p.stdout)
        return {"text": j.get("result", ""), "cost_usd": j.get("total_cost_usd"), "error": None if p.returncode == 0 else p.stderr[-500:]}
    except json.JSONDecodeError:
        return {"text": p.stdout, "cost_usd": None, "error": p.stderr[-800:]}


def run_agy(agent: str, prompt: str, cwd: Path, timeout: int) -> dict:
    agy = Path.home() / ".gemini" / "bin" / "agy.exe"
    full = (f"Delega esta tarea en el subagente `{agent}` usando invoke_subagent. IMPORTANTE: es una sesion no "
            f"interactiva; NO termines tu turno hasta que el subagente haya terminado. Espera su resultado (consulta "
            f"su estado o espera la notificacion las veces que haga falta) y copia su informe completo, sin resumirlo, "
            f"en tu respuesta final. Tarea: {prompt}")
    cmd = [str(agy), "-p", full, "--mode", "plan", "--output-format", "json", "--print-timeout", f"{timeout}s"]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout + 60, stdin=subprocess.DEVNULL)
    res = None
    for line in reversed((p.stdout or "").strip().splitlines()):
        if line.strip().startswith("{"):
            try:
                res = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if res is None:
        return {"text": p.stdout, "tokens": None, "error": (p.stderr or "")[-800:]}
    return {"text": res.get("response", ""), "tokens": (res.get("usage") or {}).get("total_tokens"),
            "error": None if res.get("status") == "SUCCESS" else str(res.get("error"))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", choices=["claude", "antigravity"], required=True)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()
    spec = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    if a.cases:
        spec = [c for c in spec if c["id"] in a.cases]
    exe = find_claude() if a.family == "claude" else None
    rows, raw = [], []
    for c in spec:
        tmp = Path(tempfile.mkdtemp(prefix=f"qlab_eval_{c['id']}_"))
        shutil.copytree(HERE / "cases" / c["id"], tmp, dirs_exist_ok=True)
        (tmp / ".quantlab").mkdir()
        (tmp / ".quantlab" / "project.yaml").write_text(PROJECT_YAML, encoding="utf-8")
        t0 = time.time()
        try:
            out = run_claude(exe, c["agent"], c["prompt"], tmp, a.timeout) if exe else run_agy(c["agent"], c["prompt"], tmp, a.timeout)
        except subprocess.TimeoutExpired:
            out = {"text": "", "error": "TIMEOUT"}
        text = out.get("text") or ""
        hits = {k: bool(re.search(rx, text, re.I)) for k, rx in c["expect"].items()}
        score = sum(hits.values()) / len(hits)
        rows.append((c["id"], c["agent"], score, hits, round(time.time() - t0), out.get("cost_usd") or out.get("tokens"), out.get("error")))
        raw.append({"case": c["id"], "agent": c["agent"], "hits": hits, **out})
        print(f"{c['id']:<18} {c['agent']:<26} {score:5.0%}  ({round(time.time() - t0)}s)" + (f"  ERROR: {out['error'][:120]}" if out.get("error") else ""))
        shutil.rmtree(tmp, ignore_errors=True)
    res_dir = HERE / "results"
    res_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M")
    md = [f"# Evals {a.family} — {stamp}", "", "| Caso | Agente | Aciertos | Tiempo | Coste/tokens | Error |", "|---|---|---|---|---|---|"]
    for cid, ag, sc, hits, secs, cost, err in rows:
        md.append(f"| {cid} | {ag} | {sc:.0%} | {secs}s | {cost} | {(err or '')[:60]} |")
    md += ["", "## Detalle de hallazgos"]
    for cid, ag, sc, hits, *_ in rows:
        md.append(f"- **{cid}**: " + "; ".join(f"{'✓' if v else '✗'} {k}" for k, v in hits.items()))
    if rows:
        md += ["", f"**Media: {sum(r[2] for r in rows) / len(rows):.0%}**"]
    (res_dir / f"{stamp}_{a.family}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (res_dir / f"{stamp}_{a.family}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"-> {res_dir / f'{stamp}_{a.family}.md'}")


if __name__ == "__main__":
    main()
