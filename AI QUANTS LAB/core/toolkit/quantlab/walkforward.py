"""Walk-forward: ejecutor generico y Walk-Forward Efficiency (Pardo).

El usuario aporta dos funciones:
    optimize(train_df) -> params           (solo ve datos de entrenamiento)
    evaluate(df, params) -> pd.Series      (retornos por periodo de la estrategia)
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List

import numpy as np
import pandas as pd

from .metrics import cagr, sharpe
from .splits import walk_forward_windows


def run_walk_forward(df: pd.DataFrame, optimize: Callable[[pd.DataFrame], Any],
                     evaluate: Callable[[pd.DataFrame, Any], pd.Series],
                     train: str = "3Y", test: str = "1Y", anchored: bool = False,
                     periods_per_year: float = 252) -> Dict[str, Any]:
    idx = pd.DatetimeIndex(df.index)
    rows: List[Dict[str, Any]] = []
    oos_parts = []
    for w in walk_forward_windows(idx, train, test, anchored):
        tr = df[(idx >= w["train_start"]) & (idx < w["train_end"])]
        te = df[(idx >= w["test_start"]) & (idx < w["test_end"])]
        if len(tr) < 2 or len(te) < 2:
            continue
        params = optimize(tr)
        r_is, r_oos = evaluate(tr, params), evaluate(te, params)
        oos_parts.append(r_oos)
        rows.append({**{k: str(v.date()) for k, v in w.items()}, "params": params,
                     "is_sharpe": sharpe(r_is, periods_per_year), "oos_sharpe": sharpe(r_oos, periods_per_year),
                     "is_cagr": cagr(r_is, periods_per_year), "oos_cagr": cagr(r_oos, periods_per_year)})
    oos = pd.concat(oos_parts) if oos_parts else pd.Series(dtype=float)
    return {"windows": rows, "oos_returns": oos, **wfe(rows), "oos_sharpe_total": sharpe(oos, periods_per_year)}


def wfe(windows: List[Dict[str, Any]]) -> Dict[str, float]:
    """WFE = rendimiento anualizado OOS / rendimiento anualizado IS (por ventana y agregado).
    Guia habitual (Pardo): >= 0.5 aceptable; > 1 sospechoso de suerte/regimen."""
    if not windows:
        return {"wfe_median": float("nan"), "pct_windows_oos_positive": float("nan")}
    ratios = [w["oos_cagr"] / w["is_cagr"] for w in windows
              if w.get("is_cagr") and w["is_cagr"] > 0 and np.isfinite(w.get("oos_cagr", np.nan))]
    pos = [w["oos_sharpe"] > 0 for w in windows if np.isfinite(w.get("oos_sharpe", np.nan))]
    return {"wfe_median": float(np.median(ratios)) if ratios else float("nan"),
            "pct_windows_oos_positive": float(np.mean(pos)) if pos else float("nan"),
            "n_windows": len(windows)}
