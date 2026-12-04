"""Monte Carlo sobre trades/retornos y test de permutacion.

- `trade_bootstrap`: remuestreo con reemplazo (incertidumbre del edge) o
  permutacion sin reemplazo (solo cambia el orden -> distribucion de drawdown).
- `block_bootstrap`: bloques circulares para series autocorrelacionadas.
- `permutation_pvalue`: p-valor de una metrica contra precios sinteticos que
  conservan la distribucion de retornos pero destruyen su orden (Masters/Aronson).
"""
from __future__ import annotations

from typing import Callable, Dict, Optional

import numpy as np

from .metrics import max_drawdown, sharpe


def _dist(x: np.ndarray) -> Dict[str, float]:
    return {f"p{q}": float(np.percentile(x, q)) for q in (5, 25, 50, 75, 95)}


def trade_bootstrap(pnl, n_sims: int = 5000, replace: bool = True, start_equity: float = 0.0,
                    ruin_drawdown: Optional[float] = None, seed: int = 42) -> Dict:
    """pnl: P&L por trade (dinero). ruin_drawdown: DD absoluto que se considera ruina (p.ej. trailing DD prop)."""
    p = np.asarray(pnl, dtype=float)
    p = p[~np.isnan(p)]
    rng = np.random.default_rng(seed)
    n = p.size
    finals, mdds = np.empty(n_sims), np.empty(n_sims)
    for i in range(n_sims):
        s = rng.choice(p, size=n, replace=True) if replace else rng.permutation(p)
        eq = start_equity + np.concatenate([[0.0], np.cumsum(s)])
        finals[i] = eq[-1] - start_equity
        mdds[i] = max_drawdown(eq)["abs"]
    out = {
        "n_trades": int(n), "n_sims": n_sims, "method": "bootstrap" if replace else "permutation",
        "net": _dist(finals), "max_dd": _dist(mdds),
        "p_loss": float(np.mean(finals <= 0)),
        "historical_max_dd": max_drawdown(np.concatenate([[0.0], np.cumsum(p)]))["abs"],
    }
    if ruin_drawdown is not None:
        out["p_ruin"] = float(np.mean(mdds >= ruin_drawdown))
    return out


def block_bootstrap(returns, n_sims: int = 5000, block: int = 20, periods_per_year: float = 252,
                    seed: int = 42) -> Dict:
    """Bootstrap circular por bloques sobre retornos por periodo -> IC del Sharpe y DD."""
    r = np.asarray(returns, dtype=float)
    r = r[~np.isnan(r)]
    n = r.size
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    srs, mdds = np.empty(n_sims), np.empty(n_sims)
    for i in range(n_sims):
        starts = rng.integers(0, n, size=n_blocks)
        idx = (starts[:, None] + np.arange(block)[None, :]).ravel() % n
        s = r[idx[:n]]
        srs[i] = sharpe(s, periods_per_year)
        mdds[i] = max_drawdown(np.cumprod(1 + s))["pct"]
    return {"n": int(n), "block": block, "sharpe": _dist(srs), "max_dd_pct": _dist(mdds),
            "p_sharpe_le_0": float(np.mean(srs <= 0))}


def synthetic_prices(close, rng: np.random.Generator) -> np.ndarray:
    """Permuta los log-retornos: misma distribucion, orden destruido."""
    c = np.asarray(close, dtype=float)
    lr = np.diff(np.log(c))
    return c[0] * np.exp(np.concatenate([[0.0], np.cumsum(rng.permutation(lr))]))


def permutation_pvalue(metric_fn: Callable[[np.ndarray], float], close, n_perm: int = 1000,
                       seed: int = 42) -> Dict[str, float]:
    """metric_fn(close_array) -> metrica de la estrategia (p.ej. Sharpe) corriendo la estrategia COMPLETA
    (incluida su optimizacion si la tiene). p = (1 + #perm >= real) / (1 + n_perm)."""
    rng = np.random.default_rng(seed)
    real = float(metric_fn(np.asarray(close, dtype=float)))
    perm = np.array([metric_fn(synthetic_prices(close, rng)) for _ in range(n_perm)])
    return {"real": real, "p_value": float((1 + np.sum(perm >= real)) / (1 + n_perm)),
            "perm_median": float(np.median(perm)), "n_perm": n_perm}


def sign_flip_test(trade_returns, n_perm: int = 10000, seed: int = 42) -> Dict[str, float]:
    """Test rapido: H0 media de trades = 0 (invierte signos al azar)."""
    x = np.asarray(trade_returns, dtype=float)
    x = x[~np.isnan(x)]
    rng = np.random.default_rng(seed)
    real = x.mean()
    signs = rng.choice([-1.0, 1.0], size=(n_perm, x.size))
    perm = (signs * np.abs(x)).mean(axis=1)
    return {"mean": float(real), "p_value": float((1 + np.sum(perm >= real)) / (1 + n_perm))}
