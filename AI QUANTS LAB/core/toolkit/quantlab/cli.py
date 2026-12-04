"""CLI de quantlab: los agentes la llaman en vez de calcular "a mano".

Ejemplos:
  python -m quantlab metrics trades.csv --pnl-col pnl
  python -m quantlab metrics equity.csv --returns-col ret --timeframe 5m
  python -m quantlab robust trades.csv --pnl-col pnl --ruin-dd 2500
  python -m quantlab psr --sr 0.08 --T 750 --skew -0.3 --kurt 5
  python -m quantlab dsr --returns-file daily.csv --returns-col ret --strategy mi_estrategia
  python -m quantlab pbo matrix.csv            (filas=periodos, columnas=configs)
  python -m quantlab check                     (valida .quantlab/project.yaml)
  python -m quantlab trials --strategy X       (K y varianza de Sharpe registrados)
Salida: JSON en stdout (corto, para no gastar tokens).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import ledger, metrics, montecarlo, stats, verdict
from .config import find_project_root, load_config, periods_per_year
from .splits import Splits


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) else (round(f, 6) if math.isfinite(f) else str(f))
    if isinstance(o, np.integer):
        return int(o)
    return o


def _out(d) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(json.dumps(_clean(d), ensure_ascii=False, indent=1, default=str))


def _read(path: str) -> pd.DataFrame:
    p = Path(path)
    return pd.read_parquet(p) if p.suffix in (".parquet", ".pq") else pd.read_csv(p)


def _ppy(args) -> float:
    if getattr(args, "ppy", None):
        return float(args.ppy)
    if getattr(args, "timeframe", None):
        return metrics.periods_per_year_for(args.timeframe, args.session_hours, args.days)
    root = find_project_root()
    return periods_per_year(load_config(root)) if root else 252.0


def cmd_metrics(a):
    df = _read(a.file)
    r = df[a.returns_col].to_numpy() if a.returns_col else None
    p = df[a.pnl_col].to_numpy() if a.pnl_col else None
    if r is None and p is None:
        raise SystemExit("indica --returns-col y/o --pnl-col")
    m = metrics.summary(returns=r, pnl=p, periods_per_year=_ppy(a))
    if r is not None:
        m["psr_vs_0"] = stats.psr_from_returns(r)
        m["sharpe_lo_adjusted"] = stats.sharpe_lo_adjusted(r, _ppy(a))
    m["periods_per_year_used"] = _ppy(a)
    m["flags"] = verdict.plausibility_flags(m)
    _out(m)


def cmd_robust(a):
    df = _read(a.file)
    out = {}
    if a.pnl_col:
        p = df[a.pnl_col].to_numpy()
        out["trade_stats"] = metrics.trade_stats(p)
        out["mc_bootstrap"] = montecarlo.trade_bootstrap(p, a.sims, True, ruin_drawdown=a.ruin_dd)
        out["mc_permutation_order"] = montecarlo.trade_bootstrap(p, a.sims, False, ruin_drawdown=a.ruin_dd)
        out["sign_flip"] = montecarlo.sign_flip_test(p)
    if a.returns_col:
        r = df[a.returns_col].to_numpy()
        out["block_bootstrap"] = montecarlo.block_bootstrap(r, a.sims, a.block, _ppy(a))
        out["psr_vs_0"] = stats.psr_from_returns(r)
    _out(out)


def cmd_psr(a):
    _out({"psr": stats.psr(a.sr, a.T, a.skew, a.kurt, a.benchmark),
          "min_trl": stats.min_trl(a.sr, a.skew, a.kurt, a.benchmark, a.alpha),
          "note": "sr por periodo (no anualizado); kurt no-exceso (normal=3)"})


def cmd_dsr(a):
    if a.returns_file:
        r = _read(a.returns_file)[a.returns_col].to_numpy()
        K, var = a.trials, a.var_sr
        if a.strategy and (K is None or var is None):
            tc = ledger.trial_count(a.strategy)
            K = K or tc["K"]
            var = var if var is not None else tc["var_sr_per_period"]
        if not K or var is None:
            raise SystemExit("faltan --trials y --var-sr (o registra ensayos en trials.jsonl)")
        _out(stats.dsr_from_returns(r, int(K), float(var)))
    else:
        _out(stats.dsr(a.sr, a.T, a.trials, a.var_sr, a.skew, a.kurt))


def cmd_pbo(a):
    M = _read(a.file).select_dtypes("number").to_numpy()
    _out(stats.pbo_cscv(M, a.splits))


def cmd_check(a):
    root = find_project_root()
    if root is None:
        _out({"ok": False, "error": "no hay .quantlab/project.yaml"})
        return
    cfg = load_config(root)
    problems = []
    try:
        s = Splits.from_config(cfg)
        sp = {k: str(v.date()) if v is not None else None for k, v in s.__dict__.items()}
    except Exception as e:  # noqa: BLE001
        problems.append(f"splits: {e}")
        sp = None
    if not (cfg.get("sealed_paths") or []):
        problems.append("sealed_paths vacio: el hook no protege ninguna ruta de VAL/OOS")
    if not cfg.get("costs"):
        problems.append("costs vacio: define comision y slippage")
    tc = ledger.trial_count(None, root)
    _out({"ok": not problems, "root": str(root), "splits": sp, "platform": cfg.get("platform"),
          "sealed_paths": cfg.get("sealed_paths"), "trials_is": tc["K"], "problems": problems})


def cmd_trials(a):
    _out(ledger.trial_count(a.strategy, partition=a.partition))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="quantlab")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def ppy_args(p):
        p.add_argument("--ppy", type=float, help="periodos por ano (si no, timeframe o project.yaml)")
        p.add_argument("--timeframe", help="1d, 1w, 1mo, 5m, 1h ...")
        p.add_argument("--session-hours", type=float, default=6.5)
        p.add_argument("--days", type=int, default=252)

    p = sub.add_parser("metrics"); p.add_argument("file"); p.add_argument("--returns-col"); p.add_argument("--pnl-col")
    ppy_args(p); p.set_defaults(fn=cmd_metrics)
    p = sub.add_parser("robust"); p.add_argument("file"); p.add_argument("--returns-col"); p.add_argument("--pnl-col")
    p.add_argument("--sims", type=int, default=5000); p.add_argument("--block", type=int, default=20)
    p.add_argument("--ruin-dd", type=float); ppy_args(p); p.set_defaults(fn=cmd_robust)
    p = sub.add_parser("psr"); p.add_argument("--sr", type=float, required=True); p.add_argument("--T", type=int, required=True)
    p.add_argument("--skew", type=float, default=0.0); p.add_argument("--kurt", type=float, default=3.0)
    p.add_argument("--benchmark", type=float, default=0.0); p.add_argument("--alpha", type=float, default=0.05)
    p.set_defaults(fn=cmd_psr)
    p = sub.add_parser("dsr"); p.add_argument("--returns-file"); p.add_argument("--returns-col", default="ret")
    p.add_argument("--strategy"); p.add_argument("--sr", type=float); p.add_argument("--T", type=int)
    p.add_argument("--trials", type=int); p.add_argument("--var-sr", type=float)
    p.add_argument("--skew", type=float, default=0.0); p.add_argument("--kurt", type=float, default=3.0)
    p.set_defaults(fn=cmd_dsr)
    p = sub.add_parser("pbo"); p.add_argument("file"); p.add_argument("--splits", type=int, default=16)
    p.set_defaults(fn=cmd_pbo)
    p = sub.add_parser("check"); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("trials"); p.add_argument("--strategy"); p.add_argument("--partition", default="is")
    p.set_defaults(fn=cmd_trials)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
