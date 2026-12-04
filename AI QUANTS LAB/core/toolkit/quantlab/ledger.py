"""Registros append-only del proyecto.

- `.quantlab/trials.jsonl`: cada configuracion probada (cuenta K para el DSR) y cada
  uso de VAL/OOS (un solo uso por configuracion congelada).
- `.quantlab/shared/ledger.jsonl`: resultados compartidos entre las familias
  Claude y Antigravity (lo sincroniza el agente qlab-enlace).
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from .config import find_project_root


def _root(root: Optional[Path]) -> Path:
    r = root or find_project_root()
    if r is None:
        raise FileNotFoundError("No hay .quantlab/ en este proyecto (ejecuta install.ps1 -Project).")
    return Path(r)


def _append(path: Path, rec: Dict[str, Any]) -> Dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    return rec


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not Path(path).is_file():
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def config_hash(strategy: str, params: Dict[str, Any]) -> str:
    blob = json.dumps({"s": strategy, "p": params}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def log_trial(strategy: str, params: Dict[str, Any], metrics: Dict[str, Any], partition: str = "is",
              family: str = "claude", agent: str = "", root: Optional[Path] = None, approved_by_user: bool = False
              ) -> Dict[str, Any]:
    """Registra un ensayo. VAL/OOS: un solo uso por config y exige approved_by_user."""
    path = _root(root) / ".quantlab" / "trials.jsonl"
    part = partition.lower()
    h = config_hash(strategy, params)
    if part in ("val", "oos"):
        if not approved_by_user:
            raise PermissionError(f"{part.upper()} requiere aprobacion explicita del usuario.")
        used = [t for t in read_jsonl(path) if t.get("partition") == part and t.get("config_hash") == h]
        if used:
            raise PermissionError(f"{part.upper()} ya se uso para esta configuracion ({h}) el {used[0]['ts']}.")
    return _append(path, {"strategy": strategy, "partition": part, "config_hash": h, "params": params,
                          "metrics": metrics, "family": family, "agent": agent})


def trial_count(strategy: Optional[str] = None, root: Optional[Path] = None, partition: str = "is") -> Dict[str, Any]:
    """K (n de ensayos) y varianza de los Sharpe por periodo registrados (para DSR)."""
    rows = [t for t in read_jsonl(_root(root) / ".quantlab" / "trials.jsonl")
            if t.get("partition") == partition and (strategy is None or t.get("strategy") == strategy)]
    srs = [t["metrics"].get("sr_per_period") for t in rows if t.get("metrics", {}).get("sr_per_period") is not None]
    return {"K": len(rows), "var_sr_per_period": float(np.var(srs, ddof=1)) if len(srs) > 1 else None}


def share(family: str, agent: str, task: str, verdict: str, summary: str, artifacts: Optional[List[str]] = None,
          metrics: Optional[Dict[str, Any]] = None, strategy: str = "", root: Optional[Path] = None) -> Dict[str, Any]:
    """Publica un resultado en el ledger compartido entre familias."""
    return _append(_root(root) / ".quantlab" / "shared" / "ledger.jsonl",
                   {"family": family, "agent": agent, "strategy": strategy, "task": task, "verdict": verdict,
                    "summary": summary, "artifacts": artifacts or [], "metrics": metrics or {}})


def unseen_from(other_family: str, since_ts: Optional[str] = None, root: Optional[Path] = None) -> List[Dict[str, Any]]:
    rows = read_jsonl(_root(root) / ".quantlab" / "shared" / "ledger.jsonl")
    return [r for r in rows if r.get("family") == other_family and (since_ts is None or r["ts"] > since_ts)]
