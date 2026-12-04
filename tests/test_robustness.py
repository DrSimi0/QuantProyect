import math
import sys

import numpy as np
import pandas as pd
import pytest

from src.backtester import backtest
from src.robustness import (
    bootstrap_bloques,
    dsr,
    dsr_detalle,
    permutacion,
    psr,
    sensibilidad,
    var_sr_desde_trials,
    veredicto,
    walk_forward,
)

TOOLKIT = "C:/Users/leono/OneDrive/Documentos/QUANT TRADING/AI QUANTS LAB/core/toolkit"


def _df_desde_retornos(ret):
    """DataFrame con Close sintético a partir de retornos diarios (sin red)."""
    idx = pd.bdate_range("2010-01-01", periods=len(ret))
    close = 100.0 * np.cumprod(1.0 + np.asarray(ret, dtype=float))
    return pd.DataFrame({"Close": close}, index=idx)


def _senal_sma(df, ventana=20, banda=0.0):
    """Señal causal de ejemplo: long si el cierre supera su media móvil (trailing)."""
    sma = df["Close"].rolling(ventana).mean()
    return (df["Close"] > sma * (1.0 + banda)).astype(float)


def test_psr_ruido_puro_tiene_media_cercana_a_medio():
    # Bajo H0 (SR verdadero = 0), PSR ~ Uniforme(0,1): la media sobre muchas muestras es ~0.5
    valores = []
    for s in range(300):
        ret = np.random.default_rng(s).normal(0.0, 0.01, 1000)
        valores.append(psr(ret, sr_bench=0.0))
    assert abs(np.mean(valores) - 0.5) < 0.05


def test_psr_crece_con_sharpe_y_baja_con_benchmark():
    ret = np.random.default_rng(1).normal(0.001, 0.01, 1500)
    assert psr(ret, 0.0) > psr(ret, 0.05) > psr(ret, 0.2)


def test_dsr_menor_o_igual_que_psr_y_decrece_con_k():
    ret = np.random.default_rng(2).normal(0.0008, 0.01, 1500)
    p = psr(ret)
    assert dsr(ret, 1) == pytest.approx(p)
    valores = {k: dsr(ret, k) for k in (2, 10, 100, 1000)}
    assert all(v <= p + 1e-12 for v in valores.values())
    assert valores[2] > valores[10] > valores[100] > valores[1000]


def test_permutacion_senal_aleatoria_no_es_extrema():
    ret = np.random.default_rng(3).normal(0.0, 0.01, 800)
    df = _df_desde_retornos(ret)
    posicion = pd.Series(np.random.default_rng(4).integers(0, 2, len(df)).astype(float), index=df.index)
    res = permutacion(df, posicion, n=200, seed=42, cost_bps=10)
    assert res["n"] == 200
    assert 0.02 < res["p_valor"] < 0.98


def test_permutacion_posicion_constante_da_p_uno():
    # Un desplazamiento circular de una serie constante no cambia nada: todas las permutaciones igualan al real
    ret = np.random.default_rng(5).normal(0.0, 0.01, 300)
    df = _df_desde_retornos(ret)
    posicion = pd.Series(1.0, index=df.index)
    res = permutacion(df, posicion, n=50, seed=42, cost_bps=0)
    assert res["p_valor"] == pytest.approx(1.0)


def test_bootstrap_determinista_con_seed():
    ret = np.random.default_rng(6).normal(0.0005, 0.01, 600)
    a = bootstrap_bloques(ret, n=200, bloque=21, seed=42)
    b = bootstrap_bloques(ret, n=200, bloque=21, seed=42)
    c = bootstrap_bloques(ret, n=200, bloque=21, seed=7)
    assert np.array_equal(a["sharpe"], b["sharpe"])
    assert np.array_equal(a["max_dd"], b["max_dd"])
    assert not np.array_equal(a["sharpe"], c["sharpe"])
    assert len(a["sharpe"]) == 200
    p = a["percentiles"]["sharpe"]
    assert p["p5"] <= p["p50"] <= p["p95"]
    assert np.all(a["max_dd"] <= 0)
    assert 0.0 <= a["prob_sharpe_neg"] <= 1.0


def test_veredicto_no_concluyente_con_pocos_trades():
    res = {"n_trades": 10, "dsr": 0.99, "wfe": 0.9, "p_valor": 0.01, "sharpe_mc_p5": 0.5}
    v, motivos = veredicto(res)
    assert v == "NO_CONCLUYENTE"
    assert isinstance(motivos, list) and motivos


def test_veredicto_fragil_robusta_y_faltantes():
    base = {"n_trades": 500, "dsr": 0.99, "wfe": 0.9, "p_valor": 0.01, "sharpe_mc_p5": 0.5}
    assert veredicto(base)[0] == "ROBUSTA"
    assert veredicto({**base, "p_valor": 0.2})[0] == "FRAGIL"
    assert veredicto({**base, "sharpe_mc_p5": -0.1})[0] == "FRAGIL"
    assert veredicto({**base, "dsr": 0.5})[0] == "FRAGIL"
    assert veredicto({**base, "wfe": None})[0] == "NO_CONCLUYENTE"


def test_walk_forward_tramos_anclados_y_sin_solape():
    ret = np.random.default_rng(8).normal(0.0004, 0.01, 1200)
    df = _df_desde_retornos(ret)
    res = walk_forward(df, _senal_sma, {"ventana": 20}, n_folds=5, cost_bps=10)
    tabla = res["tabla"]
    assert len(tabla) == 5
    assert (tabla["train_ini"] == df.index[0]).all()
    assert (tabla["train_fin"] < tabla["test_ini"]).all()
    assert tabla["n_train"].is_monotonic_increasing
    assert math.isnan(res["wfe"]) or math.isfinite(res["wfe"])


def test_sensibilidad_matriz_2_parametros_y_meseta():
    ret = np.random.default_rng(9).normal(0.0004, 0.01, 800)
    df = _df_desde_retornos(ret)
    grid = {"ventana": [10, 20, 30], "banda": [0.0, 0.01]}
    m = sensibilidad(df, _senal_sma, grid, cost_bps=10)
    assert m.shape == (3, 2)
    assert list(m.index) == [10, 20, 30] and list(m.columns) == [0.0, 0.01]
    assert {"sharpe_centro", "desv_vecinos_centro", "desv_media"} <= set(m.attrs["meseta"])
    with pytest.raises(ValueError):
        sensibilidad(df, _senal_sma, {"ventana": [10, 20]}, cost_bps=10)


def _toolkit_stats():
    if TOOLKIT not in sys.path:
        sys.path.insert(0, TOOLKIT)
    try:
        from quantlab import stats
    except Exception:
        return None
    return stats


def test_psr_dsr_coinciden_con_toolkit_quantlab():
    stats = _toolkit_stats()
    if stats is None:
        pytest.skip("quantlab no importable con el python global")
    ret = np.random.default_rng(10).normal(0.0006, 0.01, 1200)
    assert psr(ret, 0.0) == pytest.approx(stats.psr_from_returns(ret, 0.0), rel=1e-9)
    v = 1.0 / (len(ret) - 1)  # varianza explícita común para ambas implementaciones
    for k in (5, 50):
        ours = dsr(ret, k, var_sr=v)
        theirs = stats.dsr_from_returns(ret, n_trials=k, var_trials_sr=v)["dsr"]
        assert ours == pytest.approx(theirs, rel=1e-9)


# ---------- p-valor de la permutación ----------
def _senal_lookahead(df):
    """Posición que mira el futuro (solo para probar el límite del p-valor): acierta siempre."""
    return (df["Close"].pct_change().shift(-1) > 0).astype(float).fillna(0.0)


def test_p_valor_formula_con_correccion_de_uno():
    ret = np.random.default_rng(11).normal(0.0, 0.01, 400)
    df = _df_desde_retornos(ret)
    posicion = pd.Series(np.random.default_rng(12).integers(0, 2, len(df)).astype(float), index=df.index)
    res = permutacion(df, posicion, n=100, seed=42, cost_bps=0)
    cuenta = int((res["sharpe_perm"] >= res["sharpe_real"]).sum())
    assert res["p_valor"] == pytest.approx((1 + cuenta) / (1 + res["n"]))


def test_p_valor_nunca_es_cero():
    ret = np.random.default_rng(13).normal(0.0, 0.01, 400)
    df = _df_desde_retornos(ret)
    res = permutacion(df, _senal_lookahead(df), n=200, seed=42, cost_bps=0)
    assert res["p_valor"] > 0
    assert res["p_valor"] >= 1.0 / (1 + res["n"]) - 1e-12


# ---------- Ventana de evaluación (inicio) ----------
def test_permutacion_con_inicio_usa_la_misma_ventana_que_el_backtest():
    ret = np.random.default_rng(14).normal(0.0004, 0.01, 800)
    df = _df_desde_retornos(ret)
    posicion = _senal_sma(df, ventana=10)
    inicio = df.index[300]
    res = permutacion(df, posicion, n=30, seed=42, cost_bps=10, inicio=inicio)
    esperado = backtest(df, posicion, cost_bps=10, inicio=inicio)["metricas"]["sharpe"]
    assert res["sharpe_real"] == pytest.approx(esperado)
    assert res["n"] == 30


def test_walk_forward_con_inicio_parte_folds_dentro_de_la_ventana():
    ret = np.random.default_rng(15).normal(0.0004, 0.01, 1200)
    df = _df_desde_retornos(ret)
    inicio = df.index[300]
    res = walk_forward(df, _senal_sma, {"ventana": 20}, n_folds=5, cost_bps=10, inicio=inicio)
    tabla = res["tabla"]
    assert (tabla["train_ini"] == inicio).all()
    assert (tabla["test_ini"] >= inicio).all()
    assert tabla["test_fin"].max() == df.index[-1]


# ---------- DSR: bandera aproximado y varianza desde ensayos ----------
def test_dsr_detalle_marca_aproximado_sin_var_sr():
    ret = np.random.default_rng(16).normal(0.0008, 0.01, 1500)
    assert dsr_detalle(ret, 10)["aproximado"] is True
    assert dsr_detalle(ret, 10, var_sr=0.001)["aproximado"] is False
    d1 = dsr_detalle(ret, 1)
    assert d1["sr_star"] == 0.0 and d1["aproximado"] is False
    assert set(dsr_detalle(ret, 10)) == {"dsr", "sr_star", "aproximado"}


def test_dsr_float_coincide_con_detalle():
    ret = np.random.default_rng(17).normal(0.0008, 0.01, 1500)
    assert dsr(ret, 10) == pytest.approx(dsr_detalle(ret, 10)["dsr"])


def _escribir_trials(path, filas):
    import json
    with open(path, "w", encoding="utf-8") as fh:
        for f in filas:
            fh.write(json.dumps(f) + "\n")


def test_var_sr_desde_trials_estima_varianza_con_dos_o_mas(tmp_path):
    p = tmp_path / "trials.jsonl"
    _escribir_trials(p, [
        {"strategy": "E1", "partition": "is", "metrics": {"sr_per_period": 0.02}},
        {"strategy": "E1", "partition": "is", "metrics": {"sr_per_period": 0.06}},
        {"strategy": "E2", "partition": "is", "metrics": {"sr_per_period": 0.50}},
        {"strategy": "E1", "partition": "val", "metrics": {"sr_per_period": 0.90}},
    ])
    assert var_sr_desde_trials(p, strategy="E1") == pytest.approx(np.var([0.02, 0.06], ddof=1))
    assert var_sr_desde_trials(p) == pytest.approx(np.var([0.02, 0.06, 0.50], ddof=1))


def test_var_sr_desde_trials_none_con_menos_de_dos(tmp_path):
    p = tmp_path / "trials.jsonl"
    _escribir_trials(p, [{"strategy": "E1", "partition": "is", "metrics": {"sr_per_period": 0.02}}])
    assert var_sr_desde_trials(p) is None
    assert var_sr_desde_trials(tmp_path / "no_existe.jsonl") is None


# ---------- Veredicto: control de Sharpe anual ----------
_BASE_ROBUSTA = {"n_trades": 500, "dsr": 0.99, "wfe": 0.9, "p_valor": 0.01, "sharpe_mc_p5": 0.5}


def test_veredicto_sharpe_mayor_que_10_fuerza_fragil():
    v, motivos = veredicto({**_BASE_ROBUSTA, "sharpe_anual": 12.0})
    assert v == "FRAGIL"
    assert any("posible fuga/lookahead" in m for m in motivos)


def test_veredicto_sharpe_mayor_que_10_fragil_aunque_pocos_trades():
    v, _ = veredicto({**_BASE_ROBUSTA, "n_trades": 10, "sharpe_anual": 12.0})
    assert v == "FRAGIL"


def test_veredicto_alerta_sin_cambiar_veredicto():
    v, motivos = veredicto({**_BASE_ROBUSTA, "sharpe_anual": 5.0})
    assert v == "ROBUSTA"
    assert any(m.startswith("ALERTA:") for m in motivos)


def test_veredicto_sin_sharpe_anual_o_bajo_no_alerta():
    assert veredicto(_BASE_ROBUSTA)[0] == "ROBUSTA"
    v, motivos = veredicto({**_BASE_ROBUSTA, "sharpe_anual": 2.0})
    assert v == "ROBUSTA" and not any(m.startswith("ALERTA:") for m in motivos)
