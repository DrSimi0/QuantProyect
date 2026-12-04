import math

import numpy as np
import pandas as pd

from src.backtester import backtest


def _precios(valores):
    idx = pd.bdate_range("2020-01-01", periods=len(valores))
    return pd.DataFrame({"Close": valores}, index=idx)


def test_cada_pata_cuesta_media_ida_vuelta_y_round_trip_cuesta_bps():
    # Precio plano: el único efecto en el retorno son los costes
    df = _precios([100.0] * 6)
    senal = pd.Series([0, 1, 1, 0, 0, 0], index=df.index, dtype=float)
    bps = 10
    res = backtest(df, senal, cost_bps=bps, long_only=True)

    ret = res["ret"]
    # Señal en t=1 -> entrada ejecutada en t=2; señal en t=3 -> salida ejecutada en t=4
    assert math.isclose(ret.iloc[2], -bps / 2e4, rel_tol=1e-12)  # una pata = bps/2
    assert math.isclose(ret.iloc[4], -bps / 2e4, rel_tol=1e-12)
    assert math.isclose(ret.sum(), -bps / 1e4, rel_tol=1e-12)    # round-trip = bps
    assert res["metricas"]["n_trades"] == 1


def test_reversion_mas1_a_menos1_a_0_cuesta_dos_bps():
    # 0 -> +1 -> -1 -> 0: costes |Δ| = 1 + 2 + 1 = 4 unidades de bps/2
    df = _precios([100.0] * 6)
    senal = pd.Series([0, 1, -1, 0, 0, 0], index=df.index, dtype=float)
    bps = 10
    res = backtest(df, senal, cost_bps=bps, long_only=False)

    ret = res["ret"]
    assert math.isclose(ret.iloc[2], -bps / 2e4, rel_tol=1e-12)  # entrada a +1
    assert math.isclose(ret.iloc[3], -bps / 1e4, rel_tol=1e-12)  # cambio +1 -> -1 (2 patas)
    assert math.isclose(ret.iloc[4], -bps / 2e4, rel_tol=1e-12)  # salida a 0
    assert math.isclose(ret.sum(), -2 * bps / 1e4, rel_tol=1e-12)


def test_shift_posicion_en_t_gana_retorno_de_t_mas_1():
    df = _precios([100.0, 105.0, 110.0, 99.0, 99.0])
    senal = pd.Series([0, 1, 0, 0, 0], index=df.index, dtype=float)
    res = backtest(df, senal, cost_bps=0, long_only=True)
    ret = res["ret"]

    # La señal de t=1 no gana el retorno de t=1 (105/100-1) ...
    assert ret.iloc[1] == 0.0
    # ... sino el de t=2 (110/105-1)
    assert math.isclose(ret.iloc[2], 110 / 105 - 1, rel_tol=1e-12)
    # Y la salida (señal 0 en t=2) deja de ganar en t=3
    assert ret.iloc[3] == 0.0


def test_long_only_recorta_posiciones_cortas():
    df = _precios([100.0, 110.0, 99.0, 108.9])
    senal = pd.Series([0, -1, -1, -1], index=df.index, dtype=float)
    res = backtest(df, senal, cost_bps=0, long_only=True)
    assert (res["ret"] == 0.0).all()


def test_metricas_desde_inicio():
    df = _precios([100.0, 110.0, 121.0, 133.1, 146.41])
    senal = pd.Series(1.0, index=df.index)
    inicio = df.index[2]
    res = backtest(df, senal, cost_bps=0, inicio=inicio)
    # Barras >= inicio (t=2,3,4): tres retornos de 10% -> retorno total 1.1^3 - 1
    assert res["metricas"]["n_trades"] == 1
    assert math.isclose(res["metricas"]["retorno_total"], 1.1 ** 3 - 1, rel_tol=1e-9)


def test_buy_hold_y_equity_coherentes():
    df = _precios([100.0, 110.0, 99.0])
    senal = pd.Series(0.0, index=df.index)
    res = backtest(df, senal, cost_bps=0)
    assert math.isclose(res["bh_equity"].iloc[-1], 99.0 / 100.0, rel_tol=1e-12)
    assert res["metricas"]["exposicion"] == 0.0
    assert np.isclose(res["metricas_bh"]["exposicion"], 1.0)


def test_equity_y_bh_rebasados_a_1_en_la_ventana():
    df = _precios([100.0, 110.0, 121.0, 133.1, 146.41])
    senal = pd.Series(1.0, index=df.index)
    res = backtest(df, senal, cost_bps=0, inicio=df.index[2])
    # Base 1.0 en la barra previa a inicio y antes; la ventana acumula 3 retornos del 10 %
    assert res["equity"].iloc[0] == 1.0 and res["equity"].iloc[1] == 1.0
    assert res["bh_equity"].iloc[0] == 1.0 and res["bh_equity"].iloc[1] == 1.0
    assert math.isclose(res["equity"].iloc[-1], 1.1 ** 3, rel_tol=1e-12)
    assert math.isclose(res["bh_equity"].iloc[-1], 1.1 ** 3, rel_tol=1e-12)
    assert math.isclose(res["equity"].iloc[-1] - 1.0, res["metricas"]["retorno_total"], rel_tol=1e-12)


def test_posicion_heredada_en_inicio_paga_una_pata_de_entrada():
    # Posición abierta antes de inicio y sin cambio en inicio: se cobra media ida y vuelta en inicio
    df = _precios([100.0] * 6)
    senal = pd.Series(1.0, index=df.index)
    bps = 10
    res = backtest(df, senal, cost_bps=bps, inicio=df.index[3])
    assert math.isclose(res["ret"].iloc[3], -bps / 2e4, rel_tol=1e-12)
    assert res["ret"].iloc[4] == 0.0
    assert math.isclose(res["metricas"]["retorno_total"], -bps / 2e4, rel_tol=1e-12)


def test_entrada_justo_en_inicio_se_cobra_una_sola_vez():
    # Posición nueva en inicio: el coste de entrada ya lo cubre el cambio de posición (sin doble cobro)
    df = _precios([100.0] * 6)
    senal = pd.Series([0, 0, 1, 1, 1, 1], index=df.index, dtype=float)
    bps = 10
    res = backtest(df, senal, cost_bps=bps, inicio=df.index[3])
    assert math.isclose(res["ret"].iloc[3], -bps / 2e4, rel_tol=1e-12)
    assert math.isclose(res["metricas"]["retorno_total"], -bps / 2e4, rel_tol=1e-12)
