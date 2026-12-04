"""Sensibilidad de parametros: meseta vs pico.

Entrada: DataFrame con una fila por configuracion probada, columnas de
parametros + una columna de metrica (p.ej. 'sharpe'). Se asume rejilla regular.
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd


def _neighbors(grid: pd.DataFrame, params: List[str], row: pd.Series) -> pd.DataFrame:
    """Vecinos a +-1 paso en cada eje (incluye diagonales), excluyendo el propio punto."""
    mask = np.ones(len(grid), dtype=bool)
    for p in params:
        vals = np.sort(grid[p].unique())
        i = int(np.searchsorted(vals, row[p]))
        lo, hi = vals[max(0, i - 1)], vals[min(len(vals) - 1, i + 1)]
        mask &= (grid[p] >= lo).to_numpy() & (grid[p] <= hi).to_numpy()
    same = np.ones(len(grid), dtype=bool)
    for p in params:
        same &= (grid[p] == row[p]).to_numpy()
    return grid[mask & ~same]


def neighborhood_table(grid: pd.DataFrame, params: List[str], metric: str = "sharpe") -> pd.DataFrame:
    out = grid.copy()
    means, mins, pos = [], [], []
    for _, row in grid.iterrows():
        nb = _neighbors(grid, params, row)[metric]
        means.append(nb.mean() if len(nb) else np.nan)
        mins.append(nb.min() if len(nb) else np.nan)
        pos.append((nb > 0).mean() if len(nb) else np.nan)
    out["nb_mean"], out["nb_min"], out["nb_pct_positive"] = means, mins, pos
    return out


def plateau_report(grid: pd.DataFrame, params: List[str], metric: str = "sharpe") -> Dict:
    """Compara el mejor punto (pico) con el centro de la mejor meseta (max media vecinal)."""
    t = neighborhood_table(grid, params, metric)
    peak = t.loc[t[metric].idxmax()]
    plateau = t.loc[t["nb_mean"].idxmax()]
    # El ratio solo tiene sentido con un pico positivo (dividir dos Sharpe negativos engana)
    ratio = float(peak["nb_mean"] / peak[metric]) if peak[metric] > 0 else float("nan")
    if not peak[metric] > 0:
        shape = "SIN_VENTAJA"
    else:
        shape = "MESETA" if ratio >= 0.7 else ("INTERMEDIO" if ratio >= 0.5 else "PICO_AISLADO")
    return {
        "peak": {p: peak[p] for p in params} | {metric: float(peak[metric]), "nb_mean": float(peak["nb_mean"])},
        "plateau_center": {p: plateau[p] for p in params} | {metric: float(plateau[metric]),
                                                             "nb_mean": float(plateau["nb_mean"])},
        "peak_neighborhood_ratio": ratio,           # < 0.5 -> pico aislado (fragil)
        "pct_grid_positive": float((t[metric] > 0).mean()),
        "n_configs": int(len(t)),
        "verdict": shape,
    }


def jitter_degradation(eval_fn, params: Dict[str, float], rel: float = 0.1, n: int = 50, seed: int = 42) -> Dict:
    """Perturba cada parametro numerico +-rel y mide la caida de la metrica. eval_fn(params)->float."""
    rng = np.random.default_rng(seed)
    base = float(eval_fn(params))
    vals = []
    for _ in range(n):
        p2 = {k: (v * (1 + rng.uniform(-rel, rel)) if isinstance(v, (int, float)) else v) for k, v in params.items()}
        p2 = {k: (int(round(v)) if isinstance(params[k], int) else v) for k, v in p2.items()}
        vals.append(float(eval_fn(p2)))
    vals = np.array(vals)
    return {"base": base, "median": float(np.median(vals)), "p5": float(np.percentile(vals, 5)),
            "median_degradation": float(1 - np.median(vals) / base) if base else float("nan")}
