"""Metricas de rendimiento con convenciones explicitas.

Convenciones:
- `returns`: retornos simples por periodo (0.01 = 1 %), NO por trade, salvo que se diga.
- Sharpe/Sortino se anualizan con sqrt(periods_per_year) (supone retornos iid;
  ver `stats.sharpe_lo_adjusted` si hay autocorrelacion).
- Sortino usa desviacion a la baja con denominador de muestra completa.
- `pnl`: P&L en dinero por trade (futuros); el drawdown se mide sobre la curva de capital.
"""
from __future__ import annotations

import math
import re
from typing import Dict, Optional, Sequence

import numpy as np
import pandas as pd


def periods_per_year_for(timeframe: str, session_hours: float = 6.5, days_per_year: int = 252) -> float:
    """'1d'->252, '1w'->52, '1mo'->12, '5m'->(6.5h*60/5)*252, crypto: days_per_year=365, session_hours=24."""
    tf = timeframe.strip().lower()
    if tf in ("1d", "d", "daily"):
        return float(days_per_year)
    if tf in ("1w", "w", "weekly"):
        return 52.0
    if tf in ("1mo", "mo", "monthly", "1month"):
        return 12.0
    m = re.fullmatch(r"(\d+)\s*(m|min|h)", tf)
    if not m:
        raise ValueError(f"timeframe no reconocido: {timeframe}")
    n, unit = int(m.group(1)), m.group(2)
    minutes = n * 60 if unit == "h" else n
    return (session_hours * 60.0 / minutes) * days_per_year


def _arr(x) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    return a[~np.isnan(a)]


def sharpe(returns, periods_per_year: float = 252, rf_per_period: float = 0.0) -> float:
    r = _arr(returns) - rf_per_period
    if r.size < 2:
        return float("nan")
    sd = r.std(ddof=1)
    return float("nan") if sd == 0 else float(r.mean() / sd * math.sqrt(periods_per_year))


def sortino(returns, periods_per_year: float = 252, target: float = 0.0) -> float:
    r = _arr(returns) - target
    if r.size < 2:
        return float("nan")
    dd = math.sqrt(np.mean(np.minimum(r, 0.0) ** 2))
    return float("nan") if dd == 0 else float(r.mean() / dd * math.sqrt(periods_per_year))


def equity_from_returns(returns, start: float = 1.0) -> np.ndarray:
    return start * np.cumprod(1.0 + _arr(returns))


def equity_from_pnl(pnl, start: float = 0.0) -> np.ndarray:
    return start + np.cumsum(_arr(pnl))


def max_drawdown(equity) -> Dict[str, float]:
    """Pico a valle sobre la curva de capital. Devuelve abs y pct (pct solo si equity>0)."""
    e = _arr(equity)
    if e.size == 0:
        return {"abs": 0.0, "pct": 0.0}
    peaks = np.maximum.accumulate(e)
    dd_abs = peaks - e
    with np.errstate(divide="ignore", invalid="ignore"):
        dd_pct = np.where(peaks > 0, dd_abs / peaks, np.nan)
    return {"abs": float(dd_abs.max()), "pct": float(np.nanmax(dd_pct)) if np.isfinite(dd_pct).any() else float("nan")}


def cagr(returns, periods_per_year: float = 252) -> float:
    r = _arr(returns)
    if r.size == 0:
        return float("nan")
    growth = float(np.prod(1.0 + r))
    years = r.size / periods_per_year
    return float("nan") if growth <= 0 or years <= 0 else growth ** (1.0 / years) - 1.0


def calmar(returns, periods_per_year: float = 252) -> float:
    mdd = max_drawdown(equity_from_returns(returns))["pct"]
    c = cagr(returns, periods_per_year)
    return float("nan") if not mdd or math.isnan(mdd) else c / mdd


def trade_stats(pnl) -> Dict[str, float]:
    """Estadisticas por trade a partir de P&L (dinero o %) de cada trade."""
    p = _arr(pnl)
    n = int(p.size)
    if n == 0:
        return {"n_trades": 0}
    wins, losses = p[p > 0], p[p < 0]
    gross_win, gross_loss = float(wins.sum()), float(-losses.sum())
    avg_win = float(wins.mean()) if wins.size else 0.0
    avg_loss = float(-losses.mean()) if losses.size else 0.0
    eq = equity_from_pnl(p)
    mdd = max_drawdown(np.concatenate([[0.0], eq]))["abs"]
    net = float(p.sum())
    return {
        "n_trades": n,
        "net": net,
        "win_rate": float(wins.size / n),
        "profit_factor": float("inf") if gross_loss == 0 and gross_win > 0 else (gross_win / gross_loss if gross_loss else float("nan")),
        "expectancy": float(p.mean()),
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "payoff_ratio": float(avg_win / avg_loss) if avg_loss else float("nan"),
        "max_dd_abs": float(mdd),
        "recovery_factor": float(net / mdd) if mdd else float("nan"),
        "max_consec_losses": int(_max_run(p < 0)),
    }


def _max_run(mask: np.ndarray) -> int:
    best = cur = 0
    for v in mask:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def kelly_fraction(win_rate: float, payoff_ratio: float) -> float:
    """Kelly discreto f* = p - (1-p)/b. Usar fraccion (1/4-1/2) en la practica."""
    if payoff_ratio <= 0:
        return float("nan")
    return win_rate - (1.0 - win_rate) / payoff_ratio


def kelly_continuous(mean_excess: float, variance: float) -> float:
    """Kelly continuo f* = mu / sigma^2 (mismo periodo)."""
    return float("nan") if variance <= 0 else mean_excess / variance


def daily_returns_from_trades(trades: pd.DataFrame, capital: float, date_col: str = "exit_time",
                              pnl_col: str = "pnl", calendar: Optional[Sequence] = None) -> pd.Series:
    """Agrega P&L por dia de salida y lo convierte en retorno sobre capital fijo.
    Incluye dias sin trades (retorno 0) si se pasa `calendar`: omitirlos infla el Sharpe."""
    s = trades.groupby(pd.to_datetime(trades[date_col]).dt.normalize())[pnl_col].sum() / capital
    if calendar is not None:
        s = s.reindex(pd.DatetimeIndex(calendar).normalize(), fill_value=0.0)
    return s.sort_index()


def summary(returns=None, pnl=None, periods_per_year: float = 252) -> Dict[str, float]:
    out: Dict[str, float] = {}
    if returns is not None:
        r = _arr(returns)
        out.update({
            "n_periods": int(r.size),
            "sharpe": sharpe(r, periods_per_year),
            "sortino": sortino(r, periods_per_year),
            "cagr": cagr(r, periods_per_year),
            "max_dd_pct": max_drawdown(equity_from_returns(r))["pct"],
            "calmar": calmar(r, periods_per_year),
            "vol_ann": float(r.std(ddof=1) * math.sqrt(periods_per_year)) if r.size > 1 else float("nan"),
        })
    if pnl is not None:
        out.update(trade_stats(pnl))
    return out
