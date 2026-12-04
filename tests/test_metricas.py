import math

import numpy as np
import pandas as pd

from src.backtester import metricas


def test_metricas_serie_conocida():
    # r = [0.10, -0.05, 0.02], ppy=252, rf=0
    r = pd.Series([0.10, -0.05, 0.02])
    m = metricas(r, ppy=252, rf=0.0)

    eq_final = 1.10 * 0.95 * 1.02
    assert math.isclose(m["retorno_total"], eq_final - 1, rel_tol=1e-12)
    assert math.isclose(m["cagr"], eq_final ** (252 / 3) - 1, rel_tol=1e-12)
    # Curva 1.10, 1.045, 1.0659 -> peor caída desde el pico 1.10 = 1.045/1.10 - 1 = -5%
    assert math.isclose(m["max_dd"], -0.05, rel_tol=1e-9)

    # Sharpe y Sortino con fórmulas explícitas
    exceso = r.values
    sharpe = exceso.mean() / exceso.std(ddof=1) * math.sqrt(252)
    dd_baja = math.sqrt(np.mean(np.minimum(exceso, 0.0) ** 2))
    sortino = exceso.mean() / dd_baja * math.sqrt(252)
    assert math.isclose(m["sharpe"], sharpe, rel_tol=1e-9)
    assert math.isclose(m["sortino"], sortino, rel_tol=1e-9)
    assert math.isclose(m["vol_anual"], exceso.std(ddof=1) * math.sqrt(252), rel_tol=1e-9)


def test_metricas_rf_resta_por_periodo():
    r = pd.Series([0.01, 0.02, -0.01, 0.015])
    base = metricas(r, ppy=252, rf=0.0)
    con_rf = metricas(r, ppy=252, rf=0.0252)  # 0.0001 por periodo
    ex = r - 0.0001
    assert math.isclose(con_rf["sharpe"], ex.mean() / ex.std() * math.sqrt(252), rel_tol=1e-9)
    assert con_rf["sharpe"] < base["sharpe"]


def test_max_dd_pico_inicial_es_uno():
    # Primera barra ya pierde 50%: el drawdown debe medirse contra 1, no contra la primera barra
    m = metricas(pd.Series([-0.5, 0.0]), ppy=252)
    assert math.isclose(m["max_dd"], -0.5, rel_tol=1e-12)


def test_metricas_serie_insuficiente_es_nan():
    m = metricas(pd.Series([0.01]), ppy=252)
    assert all(math.isnan(m[k]) for k in ["sharpe", "sortino", "cagr", "max_dd"])
