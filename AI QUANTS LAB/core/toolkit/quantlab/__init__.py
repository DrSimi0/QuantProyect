"""AI QUANTS LAB toolkit.

Calculos deterministas que usan los agentes (Claude y Antigravity) para no
"razonar" numeros: metricas, splits IS/VAL/OOS, walk-forward, Monte Carlo,
PSR/DSR/MinTRL, PBO (CSCV), sensibilidad y registro de ensayos.
"""
from . import metrics, stats, splits, montecarlo, walkforward, sensitivity, ledger, config, verdict

__all__ = ["metrics", "stats", "splits", "montecarlo", "walkforward",
           "sensitivity", "ledger", "config", "verdict"]
__version__ = "0.1.0"
