import importlib.util

import numpy as np
import pandas as pd
import pytest

from src.config import DEFAULT_PARAMS, MIN_BARS
from src.indicators import agregar_indicadores
from src.strategies import (
    STRATEGIES,
    _maquina,
    estados_e1, estados_e2, estados_e3, estados_e4,
    mandato_global,
    senal_e1, senal_e2, senal_e3, senal_e4, senal_e5,
    senales_individuales,
    squeeze_activo,
)

CORTES = [260, 401, 777, 1000, 1333]  # índices t donde se trunca la serie


def _ohlcv_sintetico(n=1500, seed=11):
    """Tramos alcista / rango / bajista con oscilación senoidal y ruido (datos sintéticos)."""
    rng = np.random.default_rng(seed)
    deriva = np.repeat([0.002, 0.0, -0.002, 0.0, 0.0015], n // 5 + 1)[:n]
    tendencia = np.cumsum(deriva)
    ciclo = 0.04 * np.sin(2 * np.pi * np.arange(n) / 37)
    ruido = rng.normal(0, 0.008, n)
    close = np.exp(np.log(100.0) + tendencia + ciclo + ruido)
    previo = np.r_[close[0], close[:-1]]
    open_ = previo * (1 + rng.normal(0, 0.002, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, n)))
    vol = rng.integers(1_000, 10_000, n).astype(float)
    idx = pd.bdate_range("2012-01-02", periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx
    )


@pytest.fixture(scope="module")
def df():
    return _ohlcv_sintetico()


def _racha_max(x) -> int:
    mejor = actual = 0
    for v in np.asarray(x):
        actual = actual + 1 if v else 0
        mejor = max(mejor, actual)
    return mejor


# ---------- Causalidad: truncamiento ----------
@pytest.mark.parametrize("nombre", ["E1", "E2", "E3", "E4"])
def test_senal_truncada_en_t_coincide_con_serie_completa(df, nombre):
    fn = {"E1": senal_e1, "E2": senal_e2, "E3": senal_e3, "E4": senal_e4}[nombre]
    completa = fn(df)
    for t in CORTES:
        parcial = fn(df.iloc[: t + 1])
        assert len(parcial) == t + 1
        assert np.array_equal(completa.values[: t + 1], parcial.values), f"{nombre} no causal en t={t}"


@pytest.mark.parametrize("nombre", ["E1", "E2", "E3", "E4"])
def test_estados_L_y_S_truncados_coinciden(df, nombre):
    est = {"E1": estados_e1, "E2": estados_e2, "E3": estados_e3, "E4": estados_e4}[nombre]
    L, S = est(df)
    for t in CORTES:
        Lp, Sp = est(df.iloc[: t + 1])
        assert np.array_equal(L.values[: t + 1], Lp.values)
        assert np.array_equal(S.values[: t + 1], Sp.values)


def test_senales_individuales_truncadas_coinciden(df):
    completa = senales_individuales(df)
    for t in CORTES:
        parcial = senales_individuales(df.iloc[: t + 1])
        assert np.array_equal(completa.values[: t + 1], parcial.values)


# ---------- Forma de la salida ----------
@pytest.mark.parametrize("nombre", ["E1", "E2", "E3", "E4"])
def test_valores_en_menos1_0_1_con_indice_de_df(df, nombre):
    fn = STRATEGIES[nombre]["fn"]
    s = fn(df)
    assert isinstance(s, pd.Series)
    assert s.dtype == float
    assert s.index.equals(df.index)
    assert set(np.unique(s.values)) <= {-1.0, 0.0, 1.0}


@pytest.mark.parametrize("nombre", ["E1", "E2", "E3", "E4"])
def test_long_only_L_nunca_negativo_y_senal_es_L_menos_S(df, nombre):
    est = {"E1": estados_e1, "E2": estados_e2, "E3": estados_e3, "E4": estados_e4}[nombre]
    fn = STRATEGIES[nombre]["fn"]
    L, S = est(df)
    assert set(np.unique(L.values)) <= {0.0, 1.0}
    assert (L.values >= 0).all()
    assert set(np.unique(S.values)) <= {0.0, 1.0}
    assert np.array_equal(fn(df).values, (L - S).values)
    # Hay operaciones de ambos lados en el dato sintético (la prueba no es vacía)
    assert L.sum() > 0 and S.sum() > 0, f"{nombre} sin entradas en datos sintéticos"


# ---------- Time-stop ----------
def test_time_stop_e2_maximo_10_barras(df):
    L, S = estados_e2(df)
    assert _racha_max(L.values) <= DEFAULT_PARAMS["E2"]["max_barras"]
    assert _racha_max(S.values) <= DEFAULT_PARAMS["E2"]["max_barras"]


def test_time_stop_e4_maximo_20_barras(df):
    L, S = estados_e4(df)
    assert _racha_max(L.values) <= DEFAULT_PARAMS["E4"]["max_barras"]
    assert _racha_max(S.values) <= DEFAULT_PARAMS["E4"]["max_barras"]


# ---------- Máquina de estados: reglas (a)-(d) ----------
def test_maquina_entra_solo_en_borde_y_setup_bajo_no_cierra():
    setup = np.array([0, 1, 1, 1, 0, 1, 0], dtype=bool)
    salida = np.array([0, 0, 0, 0, 1, 0, 0], dtype=bool)
    # Entrada en el borde t=1; los 1 seguidos no reinician nada; salida en t=4;
    # nuevo borde en t=5 entra otra vez; setup bajando a 0 sin salida no cierra la posición.
    assert _maquina(setup, salida).tolist() == [0, 1, 1, 1, 0, 1, 1]


def test_maquina_salida_veta_entrada_en_la_misma_barra():
    setup = np.array([0, 1, 0], dtype=bool)
    salida = np.array([0, 1, 0], dtype=bool)
    assert _maquina(setup, salida).tolist() == [0, 0, 0]


def test_maquina_time_stop_y_sin_reentrada_mientras_setup_sigue():
    setup = np.ones(8, dtype=bool)  # setup sostenido: sin bordes nuevos tras la salida
    out = _maquina(setup, np.zeros(8, dtype=bool), max_edad=3)
    assert out.tolist() == [1, 1, 1, 0, 0, 0, 0, 0]


def test_maquina_time_stop_luego_reentra_con_nuevo_borde():
    setup = np.array([1, 1, 1, 1, 0, 1, 1], dtype=bool)
    out = _maquina(setup, np.zeros(7, dtype=bool), max_edad=3)
    assert out.tolist() == [1, 1, 1, 0, 0, 1, 1]


# ---------- Mandato global ----------
@pytest.mark.parametrize(
    "senales, squeeze, esperado",
    [
        ({"E1": 1, "E2": 0}, False, "COMPRA / MANTENER LARGO"),   # n=2, S=1 >= 1
        ({"E1": 1, "E2": -1}, False, "NEUTRAL"),                   # n=2, S=0
        ({"E1": -1, "E2": -1}, False, "LIQUIDAR A CASH"),          # n=2, S=-2 <= -1
        ({"E1": 1, "E2": 1, "E3": 0}, False, "COMPRA / MANTENER LARGO"),  # n=3, S=2 >= 2
        ({"E1": 1, "E2": 0, "E3": -1}, False, "NEUTRAL"),          # n=3, S=0
        ({"E1": -1, "E2": -1, "E3": 0}, False, "LIQUIDAR A CASH"),  # n=3, S=-2 <= -2
        ({"E1": 1, "E2": 1, "E3": 0, "E4": 0}, False, "COMPRA / MANTENER LARGO"),  # n=4, S=2
        ({"E1": 1, "E2": 0, "E3": 0, "E4": 0}, False, "NEUTRAL"),  # n=4, S=1 < 2
        ({"E1": -1, "E2": -1, "E3": 0, "E4": 1}, False, "NEUTRAL"),  # n=4, S=-1 > -2
        ({"E1": -1, "E2": -1, "E3": 0, "E4": 0}, False, "LIQUIDAR A CASH"),  # n=4, S=-2
        ({"E1": 1, "E2": 1, "E3": 1, "E4": 1}, True, "ALERTA: VOLATILIDAD"),  # squeeze manda
        ({"E1": -1, "E2": -1}, True, "ALERTA: VOLATILIDAD"),
        ({}, False, "NEUTRAL"),                                     # n=0 (decisión documentada)
        ({"E1": float("nan"), "E2": 1}, False, "NEUTRAL"),          # NaN => NEUTRAL
    ],
)
def test_mandato_global_casos_limite(senales, squeeze, esperado):
    assert mandato_global(senales, squeeze) == esperado


# ---------- Squeeze ----------
def test_squeeze_activo_devuelve_bool(df):
    assert isinstance(squeeze_activo(df), bool)


def test_squeeze_activo_detecta_squeeze_forzado():
    # Serie plana: Bandwidth constante => Bandwidth <= 1.1*BW_MIN125 en todas las barras
    n = 400
    idx = pd.bdate_range("2012-01-02", periods=n)
    plana = pd.DataFrame({"Open": 100.0, "High": 100.5, "Low": 99.5, "Close": 100.0,
                          "Volume": 1000.0}, index=idx)
    assert squeeze_activo(plana) is True


# ---------- Parámetros ----------
def test_defaults_de_formalizacion():
    assert DEFAULT_PARAMS["E1"] == {"adx_min": 25, "ventana_cruce": 3}
    assert DEFAULT_PARAMS["E2"] == {"rsi_sobreventa": 30, "rsi_sobrecompra": 70,
                                    "adx_max": 25, "max_barras": 10}
    assert DEFAULT_PARAMS["E3"] == {"tol_squeeze": 1.1, "ventana_squeeze": 5}
    assert DEFAULT_PARAMS["E4"] == {"nivel_sobreventa": 20, "nivel_sobrecompra": 80,
                                    "max_barras": 20}


def test_parametro_desconocido_falla(df):
    with pytest.raises(TypeError):
        senal_e2(df, adx_maximo=25)


# ---------- Registro y E5 ----------
def test_registro_tiene_E1_a_E5_con_campos():
    assert set(STRATEGIES) == {"E1", "E2", "E3", "E4", "E5"}
    for clave, ficha in STRATEGIES.items():
        for campo in ["nombre", "descripcion", "familias", "indicadores", "params", "fn"]:
            assert campo in ficha, f"{clave} sin campo {campo}"
        assert callable(ficha["fn"])


def test_senales_individuales_ocho_columnas(df):
    ind = senales_individuales(df)
    assert list(ind.columns) == ["IND_SMA", "IND_BB", "IND_STOCH", "IND_OBV",
                                 "IND_MACD", "IND_ADX", "IND_RSI", "IND_SAR"]
    assert ind.index.equals(df.index)
    assert set(np.unique(ind.values)) <= {-1.0, 0.0, 1.0}


def test_e5_sin_modulo_devuelve_nan(df):
    if importlib.util.find_spec("src.portfolio_v5") is None:
        s = senal_e5(df, "SPY")
        assert s.isna().all() and s.index.equals(df.index)
    else:
        pytest.skip("src/portfolio_v5.py existe: la comprobación NaN no aplica")


# ---------- Historia mínima (MIN_BARS) ----------
_FN_E = {"E1": senal_e1, "E2": senal_e2, "E3": senal_e3, "E4": senal_e4}


@pytest.mark.parametrize("nombre", ["E1", "E2", "E3", "E4"])
def test_historia_minima_estados_cero_en_primeras_barras(df, nombre):
    L, S = {"E1": estados_e1, "E2": estados_e2, "E3": estados_e3, "E4": estados_e4}[nombre](df)
    assert (L.iloc[:MIN_BARS] == 0).all() and (S.iloc[:MIN_BARS] == 0).all()


@pytest.mark.parametrize("nombre", ["E1", "E2", "E3", "E4"])
def test_serie_corta_sin_warmup_da_cero(df, nombre):
    # 200 barras: menos que MIN_BARS, así que ninguna señal puede dispararse
    corta = df.iloc[:200]
    assert (_FN_E[nombre](corta) == 0).all()


def test_historia_minima_ind_cero_en_primeras_barras(df):
    ind = senales_individuales(df)
    assert (ind.iloc[:MIN_BARS].values == 0).all()
    assert (senales_individuales(df.iloc[:200]).values == 0).all()


def test_historia_minima_no_vacia_despues_del_warmup(df):
    # La prueba no es vacía: hay señales de E1–E4 tras el periodo de calentamiento
    total = sum(np.abs(_FN_E[n](df).values[MIN_BARS:]).sum() for n in _FN_E)
    assert total > 0


# ---------- IND_ADX: umbral de fuerza + signo del DMI ----------
def test_ind_adx_fuerza_con_umbral_25_y_signo_dmi(df):
    d = agregar_indicadores(df)
    fuerte = d["ADX"] > 25
    esperado = np.where(fuerte, np.sign(d["+DI"] - d["-DI"]), 0.0)
    ind = senales_individuales(df)["IND_ADX"].values
    assert np.array_equal(ind[MIN_BARS:], esperado[MIN_BARS:])
    assert (~fuerte.iloc[MIN_BARS:]).any(), "el test necesita barras con ADX <= 25"
    assert (ind[MIN_BARS:][~fuerte.values[MIN_BARS:]] == 0).all()
