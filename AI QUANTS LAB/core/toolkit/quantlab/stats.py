"""Confianza estadistica: PSR, MinTRL, DSR (Bailey & Lopez de Prado), PBO via CSCV
(Bailey, Borwein, Lopez de Prado, Zhu) y ajuste de Lo (2002).

IMPORTANTE: PSR/DSR/MinTRL trabajan con el Sharpe NO anualizado (por periodo) y
T = numero de observaciones de ese periodo.
"""
from __future__ import annotations

import itertools
import math
from typing import Dict, Optional, Sequence

import numpy as np
from scipy import stats as st

EULER_GAMMA = 0.5772156649015329


def _moments(returns) -> Dict[str, float]:
    r = np.asarray(returns, dtype=float)
    r = r[~np.isnan(r)]
    sd = r.std(ddof=1)
    return {
        "T": int(r.size),
        "sr": float(r.mean() / sd) if sd > 0 else float("nan"),
        "skew": float(st.skew(r, bias=False)),
        "kurt": float(st.kurtosis(r, fisher=False, bias=False)),  # NO exceso (normal = 3)
    }


def psr(sr: float, T: int, skew: float = 0.0, kurt: float = 3.0, sr_benchmark: float = 0.0) -> float:
    """Probabilistic Sharpe Ratio: P(SR verdadero > sr_benchmark)."""
    denom = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr ** 2
    if T < 2 or denom <= 0:
        return float("nan")
    z = (sr - sr_benchmark) * math.sqrt(T - 1) / math.sqrt(denom)
    return float(st.norm.cdf(z))


def psr_from_returns(returns, sr_benchmark: float = 0.0) -> float:
    m = _moments(returns)
    return psr(m["sr"], m["T"], m["skew"], m["kurt"], sr_benchmark)


def min_trl(sr: float, skew: float = 0.0, kurt: float = 3.0, sr_benchmark: float = 0.0,
            alpha: float = 0.05) -> float:
    """Minimum Track Record Length (en numero de observaciones del periodo de `sr`)."""
    if sr <= sr_benchmark:
        return float("inf")
    z = st.norm.ppf(1.0 - alpha)
    return float(1.0 + (1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr ** 2) * (z / (sr - sr_benchmark)) ** 2)


def expected_max_sr(n_trials: int, var_trials_sr: float) -> float:
    """SR0: maximo esperado del Sharpe entre K ensayos sin habilidad (por periodo)."""
    if n_trials < 2:
        return 0.0
    k = float(n_trials)
    return float(math.sqrt(var_trials_sr) * ((1 - EULER_GAMMA) * st.norm.ppf(1 - 1 / k)
                                              + EULER_GAMMA * st.norm.ppf(1 - 1 / (k * math.e))))


def dsr(sr: float, T: int, n_trials: int, var_trials_sr: float, skew: float = 0.0, kurt: float = 3.0) -> Dict[str, float]:
    """Deflated Sharpe Ratio = PSR con benchmark SR0 (seleccion entre K ensayos).

    `var_trials_sr`: varianza de los Sharpe (por periodo) de TODOS los ensayos probados.
    Si no se conoce, una aproximacion conservadora es usar la de la rejilla registrada en trials.jsonl.
    """
    sr0 = expected_max_sr(n_trials, var_trials_sr)
    return {"sr0": sr0, "dsr": psr(sr, T, skew, kurt, sr0), "n_trials": int(n_trials)}


def dsr_from_returns(returns, n_trials: int, var_trials_sr: float) -> Dict[str, float]:
    m = _moments(returns)
    out = dsr(m["sr"], m["T"], n_trials, var_trials_sr, m["skew"], m["kurt"])
    out.update({"sr_per_period": m["sr"], "T": m["T"], "skew": m["skew"], "kurt": m["kurt"]})
    return out


def sharpe_lo_adjusted(returns, periods_per_year: float, max_lag: Optional[int] = None) -> float:
    """Sharpe anualizado con el factor de Lo (2002) para autocorrelacion:
    eta(q) = q / sqrt(q + 2*sum_{k=1}^{q-1} (q-k) rho_k)."""
    r = np.asarray(returns, dtype=float)
    r = r[~np.isnan(r)]
    q = int(round(periods_per_year))
    lags = min(max_lag or q - 1, r.size - 2, q - 1)
    sd = r.std(ddof=1)
    if sd == 0 or r.size < 3:
        return float("nan")
    rc = r - r.mean()
    denom0 = np.dot(rc, rc)
    rho = [np.dot(rc[:-k], rc[k:]) / denom0 for k in range(1, lags + 1)]
    s = q + 2.0 * sum((q - k) * rho[k - 1] for k in range(1, lags + 1))
    if s <= 0:
        return float("nan")
    return float(r.mean() / sd * q / math.sqrt(s))


def pbo_cscv(perf: np.ndarray, n_splits: int = 16, metric: str = "sharpe") -> Dict[str, float]:
    """Probability of Backtest Overfitting via CSCV.

    perf: matriz T x N (filas = periodos, columnas = configuraciones probadas) de retornos.
    n_splits: S bloques (par). Combinaciones C(S, S/2) -> limita S a <= 16.
    Devuelve PBO = P(logit <= 0), mediana de logits y degradacion media IS->OOS.
    """
    M = np.asarray(perf, dtype=float)
    T, N = M.shape
    if n_splits % 2 or n_splits < 2:
        raise ValueError("n_splits debe ser par")
    if N < 2:
        raise ValueError("se necesitan >= 2 configuraciones")
    blocks = np.array_split(np.arange(T), n_splits)

    def score(rows):
        X = M[rows]
        if metric == "sharpe":
            sd = X.std(axis=0, ddof=1)
            return np.where(sd > 0, X.mean(axis=0) / np.where(sd > 0, sd, 1), -np.inf)
        return X.sum(axis=0)

    logits, is_best, oos_of_best = [], [], []
    for combo in itertools.combinations(range(n_splits), n_splits // 2):
        is_rows = np.concatenate([blocks[i] for i in combo])
        oos_rows = np.concatenate([blocks[i] for i in range(n_splits) if i not in combo])
        s_is, s_oos = score(is_rows), score(oos_rows)
        n_star = int(np.argmax(s_is))
        rank = st.rankdata(s_oos)[n_star]  # 1..N
        w = rank / (N + 1.0)
        logits.append(math.log(w / (1.0 - w)))
        is_best.append(s_is[n_star])
        oos_of_best.append(s_oos[n_star])
    logits = np.array(logits)
    return {
        "pbo": float(np.mean(logits <= 0)),
        "logit_median": float(np.median(logits)),
        "n_combinations": int(logits.size),
        "is_best_mean": float(np.mean(is_best)),
        "oos_of_best_mean": float(np.mean(oos_of_best)),
    }


def holm(pvalues: Sequence[float], alpha: float = 0.05) -> Dict[str, list]:
    """Correccion de Holm-Bonferroni. Devuelve p ajustados y rechazos."""
    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p)
    m = p.size
    adj = np.empty(m)
    running = 0.0
    for i, idx in enumerate(order):
        running = max(running, min(1.0, (m - i) * p[idx]))
        adj[idx] = running
    return {"p_adjusted": adj.tolist(), "reject": (adj <= alpha).tolist()}
