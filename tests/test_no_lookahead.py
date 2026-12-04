import numpy as np
import pandas as pd

from src.indicators import agregar_indicadores

COLUMNAS_CONTRATO = [
    "SMA_20", "SMA_50", "SMA_200", "EMA_20", "EMA_50", "EMA_200", "MB_20", "UB_20", "LB_20",
    "Bandwidth", "BW_MIN125", "Pct_B", "%K", "%D", "OBV", "OBV_EMA20", "MACD_Line",
    "Signal_Line", "Histograma", "+DI", "-DI", "ADX", "RSI_14", "SAR", "SAR_Trend",
]


def _ohlcv_sintetico(n=600, seed=7):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    open_ = close * (1 + rng.normal(0, 0.003, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.005, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.005, n)))
    vol = rng.integers(1_000, 10_000, n).astype(float)
    idx = pd.bdate_range("2012-01-02", periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx
    )


def test_contrato_columnas_presentes():
    out = agregar_indicadores(_ohlcv_sintetico())
    faltan = [c for c in COLUMNAS_CONTRATO if c not in out.columns]
    assert faltan == []


def test_sar_es_series_alineada():
    out = agregar_indicadores(_ohlcv_sintetico(100))
    assert isinstance(out["SAR"], pd.Series) and out["SAR"].index.equals(out.index)
    assert isinstance(out["SAR_Trend"], pd.Series)


def test_no_lookahead_valores_hasta_t_identicos():
    """Recalcular con datos truncados en t no debe cambiar ningún valor <= t."""
    df = _ohlcv_sintetico(600)
    completo = agregar_indicadores(df)
    for t in [260, 333, 450, 599]:
        truncado = agregar_indicadores(df.iloc[: t + 1])
        for col in COLUMNAS_CONTRATO:
            a = completo[col].iloc[: t + 1].to_numpy(dtype=float)
            b = truncado[col].to_numpy(dtype=float)
            assert np.allclose(a, b, equal_nan=True), f"lookahead en {col} con t={t}"


def test_agregar_indicadores_no_muta_entrada():
    df = _ohlcv_sintetico(120)
    antes = list(df.columns)
    agregar_indicadores(df)
    assert list(df.columns) == antes
