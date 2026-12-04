"""Carga de `.quantlab/project.yaml` (configuracion por proyecto)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml

CONFIG_REL = Path(".quantlab") / "project.yaml"


def find_project_root(start: Optional[Path] = None) -> Optional[Path]:
    """Sube desde `start` hasta encontrar `.quantlab/project.yaml`."""
    p = Path(start or Path.cwd()).resolve()
    for cand in [p, *p.parents]:
        if (cand / CONFIG_REL).is_file():
            return cand
    return None


def load_config(root: Optional[Path] = None) -> Dict[str, Any]:
    root = root or find_project_root()
    if root is None:
        raise FileNotFoundError("No se encontro .quantlab/project.yaml (ejecuta install.ps1 -Project <ruta>).")
    with open(Path(root) / CONFIG_REL, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}
    cfg["_root"] = str(Path(root).resolve())
    return cfg


def periods_per_year(cfg: Dict[str, Any]) -> float:
    """Periodos por ano para anualizar segun `market.timeframe` del project.yaml."""
    m = cfg.get("market", {}) or {}
    if m.get("periods_per_year"):
        return float(m["periods_per_year"])
    from .metrics import periods_per_year_for
    return periods_per_year_for(m.get("timeframe", "1d"),
                                session_hours=m.get("session_hours", 6.5),
                                days_per_year=m.get("trading_days_per_year", 252))
