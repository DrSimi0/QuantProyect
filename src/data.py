"""Descarga y recorte de datos de mercado. Sin decoradores de Streamlit (la caché la pone app.py).

Los datos se descargan en memoria y se recortan a la partición activa. Este módulo no
accede a las rutas selladas del proyecto (ver .quantlab/project.yaml).

Particiones: las fechas de fin de IS, VAL y OOS son SIEMPRE las de SPLITS. El único
ajuste posible es el inicio de IS cuando la historia no cubre 2010-01-01 (ver splits_para_detalle).
"""
import pandas as pd
import yfinance as yf

from src.config import MIN_BARS, SPLITS

COLUMNAS_OHLCV = ["Open", "High", "Low", "Close", "Volume"]
TOLERANCIA_COBERTURA = pd.Timedelta(days=7)  # una serie que empieza hasta 7 días después de IS cubre IS
MIN_BARS_IS = 252                             # barras mínimas de IS antes de marcar 'insuficiente'


def descargar(ticker, start=None, end=None, period=None) -> pd.DataFrame:
    """Descarga OHLCV diario ajustado (auto_adjust) y lo devuelve tz-naive y ordenado.

    `end` es exclusivo (convención de yfinance). Sin start/end/period descarga 'max'.
    """
    kwargs = {"auto_adjust": True, "progress": False}
    if start is not None or end is not None:
        kwargs["start"] = start
        kwargs["end"] = end
    else:
        kwargs["period"] = period or "max"
    raw = yf.download(ticker, **kwargs)
    if raw is None or raw.empty:
        return pd.DataFrame(columns=COLUMNAS_OHLCV, dtype=float)

    # yfinance devuelve MultiIndex (Price, Ticker): nos quedamos con el nivel de precio
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    df = raw[[c for c in COLUMNAS_OHLCV if c in raw.columns]].copy()

    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df.index.name = None
    df = df.sort_index().dropna(subset=["Open", "High", "Low", "Close"])
    return df


def splits_para_detalle(df: pd.DataFrame) -> dict:
    """Particiones del activo con banderas.

    Reglas:
    - Fin de IS, VAL y OOS: siempre los de SPLITS (fijos).
    - Si la primera barra es posterior a SPLITS['is'] + 7 días (TOLERANCIA_COBERTURA), no hay
      cobertura de IS: fallback = IS empieza en la barra con índice MIN_BARS (250 barras de
      warm-up mínimo tras la primera barra). Solo cambia el inicio de IS.
    - insuficiente=True si IS resultante tiene < 252 barras.

    Devuelve {'particiones': {'is','val','oos': (ini, fin)}, 'fallback': bool,
              'insuficiente': bool, 'barras_is': int}. Fechas 'YYYY-MM-DD'.
    """
    if df is None or len(df) == 0:
        raise ValueError("splits_para: el DataFrame está vacío")
    idx = df.index.sort_values()
    ini_is, fin_is = SPLITS["is"]

    particiones = {k: tuple(v) for k, v in SPLITS.items()}
    fallback = idx[0] > pd.Timestamp(ini_is) + TOLERANCIA_COBERTURA
    if fallback:
        pos = min(MIN_BARS, len(idx) - 1)
        particiones["is"] = (idx[pos].strftime("%Y-%m-%d"), fin_is)

    ini_eff = pd.Timestamp(particiones["is"][0])
    barras_is = int(((idx >= ini_eff) & (idx <= pd.Timestamp(fin_is))).sum())
    return {
        "particiones": particiones,
        "fallback": bool(fallback),
        "insuficiente": barras_is < MIN_BARS_IS,
        "barras_is": barras_is,
    }


def splits_para(df: pd.DataFrame) -> dict:
    """Particiones para el activo (ver splits_para_detalle). Devuelve solo
    {'is': (ini, fin), 'val': (...), 'oos': (...)} con fechas 'YYYY-MM-DD'."""
    return splits_para_detalle(df)["particiones"]


def assert_dentro(df: pd.DataFrame, particion: str) -> None:
    """Falla (AssertionError) si df contiene barras posteriores al fin de la partición.

    Solo comprueba el fin: un recorte puede incluir warm-up anterior al inicio de la partición.
    El fin de cada partición es fijo (SPLITS), así que no depende de la historia del df.
    """
    if particion not in SPLITS:
        raise ValueError(f"Partición desconocida: {particion!r}")
    fin = pd.Timestamp(SPLITS[particion][1])
    if len(df) and df.index.max() > fin:
        raise AssertionError(
            f"Datos posteriores al fin de {particion!r} ({fin.date()}): "
            f"última barra {df.index.max().date()}"
        )


def recortar(df: pd.DataFrame, particion: str, warmup: int) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Recorta df a la partición activa con `warmup` barras previas.

    Devuelve (df_recortado, inicio_evaluacion). Las métricas se calculan solo desde
    inicio_evaluacion (primera barra >= inicio de la partición). Verifica con assert_dentro
    que el recorte no contiene datos posteriores al fin de la partición.
    """
    if particion not in SPLITS:
        raise ValueError(f"Partición desconocida: {particion!r}")
    df = df.sort_index()
    ini, fin = splits_para(df)[particion]
    idx_ini = df.index.searchsorted(pd.Timestamp(ini), side="left")
    idx_fin = df.index.searchsorted(pd.Timestamp(fin), side="right")
    if idx_ini >= len(df) or idx_fin <= idx_ini:
        raise ValueError(f"Sin datos en la partición {particion!r} ({ini} -> {fin})")
    inicio_eval = df.index[idx_ini]
    desde = max(0, idx_ini - int(warmup))
    recorte = df.iloc[desde:idx_fin].copy()
    assert_dentro(recorte, particion)
    return recorte, inicio_eval
