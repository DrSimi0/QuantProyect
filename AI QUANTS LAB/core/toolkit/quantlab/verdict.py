"""Veredicto compuesto de robustez y banderas de plausibilidad.

Umbrales por defecto (editables en project.yaml -> thresholds). Son convenciones
practicas, no leyes: ver core/knowledge/robustez.md.
"""
from __future__ import annotations

from typing import Any, Dict, List

DEFAULTS = {
    "min_trades": 100,          # < 30 = sin significancia; 30-100 = debil
    "dsr_min": 0.95,
    "psr_min": 0.95,
    "pbo_max": 0.5,             # > 0.5: lo mas probable es sobreajuste
    "wfe_min": 0.5,
    "wf_pct_pos_min": 0.6,
    "peak_nb_ratio_min": 0.5,
    "mc_p_ruin_max": 0.05,
    "sharpe_alert": 3.0,        # Sharpe diario anualizado > 3 en backtest: revisar
    "sharpe_impossible": 10.0,  # > 10: casi seguro fuga de datos
    "pf_alert": 4.0,
    "pf_impossible": 8.0,
}


def plausibility_flags(m: Dict[str, Any], th: Dict[str, Any] = DEFAULTS) -> List[str]:
    th = {**DEFAULTS, **(th or {})}
    flags = []
    sr, pf, n = m.get("sharpe"), m.get("profit_factor"), m.get("n_trades")
    if sr is not None and sr > th["sharpe_impossible"]:
        flags.append(f"ALERTA_PLAUSIBILIDAD: Sharpe {sr:.2f} > {th['sharpe_impossible']} (probable fuga/lookahead)")
    elif sr is not None and sr > th["sharpe_alert"]:
        flags.append(f"REVISAR: Sharpe {sr:.2f} > {th['sharpe_alert']}")
    if pf is not None and pf > th["pf_impossible"]:
        flags.append(f"ALERTA_PLAUSIBILIDAD: PF {pf:.2f} > {th['pf_impossible']}")
    elif pf is not None and pf > th["pf_alert"]:
        flags.append(f"REVISAR: PF {pf:.2f} > {th['pf_alert']}")
    if n is not None and n < 30:
        flags.append(f"MUESTRA_INSUFICIENTE: {n} trades < 30")
    elif n is not None and n < th["min_trades"]:
        flags.append(f"MUESTRA_DEBIL: {n} trades < {th['min_trades']}")
    if m.get("win_rate") is not None and m["win_rate"] > 0.9 and (n or 0) > 30:
        flags.append("REVISAR: win rate > 90 % (martingala, stops ausentes o lookahead)")
    return flags


def robustness_verdict(r: Dict[str, Any], th: Dict[str, Any] = DEFAULTS) -> Dict[str, Any]:
    """r puede contener: n_trades, dsr, psr, pbo, wfe_median, pct_windows_oos_positive,
    peak_neighborhood_ratio, p_ruin. Faltantes -> cuentan como 'sin evidencia'."""
    th = {**DEFAULTS, **(th or {})}
    checks = {
        "n_trades": (r.get("n_trades"), lambda v: v >= th["min_trades"]),
        "dsr": (r.get("dsr"), lambda v: v >= th["dsr_min"]),
        "pbo": (r.get("pbo"), lambda v: v <= th["pbo_max"]),
        "wfe": (r.get("wfe_median"), lambda v: v >= th["wfe_min"]),
        "wf_pct_pos": (r.get("pct_windows_oos_positive"), lambda v: v >= th["wf_pct_pos_min"]),
        "plateau": (r.get("peak_neighborhood_ratio"), lambda v: v >= th["peak_nb_ratio_min"]),
        "mc_ruin": (r.get("p_ruin"), lambda v: v <= th["mc_p_ruin_max"]),
    }
    passed, failed, missing = [], [], []
    for k, (v, ok) in checks.items():
        if v is None or v != v:  # None o NaN
            missing.append(k)
        elif ok(v):
            passed.append(k)
        else:
            failed.append(k)
    critical = {"n_trades", "dsr", "pbo"}
    if failed and (critical & set(failed) or len(failed) >= 2):
        v = "FRAGIL"
    elif len(passed) >= 5 and not failed:
        v = "ROBUSTA"
    else:
        v = "NO_CONCLUYENTE"
    return {"verdict": v, "passed": passed, "failed": failed, "missing": missing,
            "note": "Veredicto del toolkit, no aprobacion: la decision final es del usuario."}
