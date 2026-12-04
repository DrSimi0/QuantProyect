"""Estrategias E1–E5 (especificación: .quantlab/shared/research_notes/formalizacion_E1_E4.md).

Causalidad: el valor en t usa solo datos <= t (indicadores de src.indicators causales;
las reglas solo miran t y barras anteriores). Las señales son estados sostenidos en
{-1, 0, 1} = L - S, donde L y S son dos máquinas de estados independientes (largo y corto).
No aplican posiciones ni costes: eso es de src.backtester.
"""
import importlib.util
import math

import numpy as np
import pandas as pd

from src.config import DEFAULT_PARAMS, MIN_BARS
from src.indicators import agregar_indicadores

RSI_NEUTRO = 50  # nivel de salida RSI de E2 (fijo en la formalización)
ADX_FUERZA_IND = 25  # umbral de fuerza de tendencia para IND_ADX (el ADX mide fuerza; el DMI, dirección)

_INDICADORES_REQUERIDOS = [
    "SMA_20", "SMA_50", "SMA_200", "EMA_50", "EMA_200", "MB_20", "UB_20", "LB_20",
    "Bandwidth", "BW_MIN125", "%K", "%D", "OBV", "OBV_EMA20", "MACD_Line", "Signal_Line",
    "+DI", "-DI", "ADX", "RSI_14", "SAR_Trend",
]


# ==========================================
# Utilidades de causalidad
# ==========================================
def _con_indicadores(df: pd.DataFrame) -> pd.DataFrame:
    """Devuelve df con indicadores; si faltan, los calcula (sobre una copia)."""
    if all(c in df.columns for c in _INDICADORES_REQUERIDOS):
        return df
    return agregar_indicadores(df)


def _params(nombre: str, p: dict) -> dict:
    """Combina los defaults de config con los parámetros dados; rechaza claves desconocidas."""
    base = dict(DEFAULT_PARAMS[nombre])
    desconocidos = set(p) - set(base)
    if desconocidos:
        raise TypeError(f"{nombre}: parámetros desconocidos {sorted(desconocidos)}")
    base.update(p)
    return base


def _cruce_arriba(x: pd.Series, y: pd.Series) -> pd.Series:
    """cu(x,y)[t] = x[t] > y[t] y x[t-1] <= y[t-1]. NaN => falso."""
    return (x > y) & (x.shift(1) <= y.shift(1))


def _cruce_abajo(x: pd.Series, y: pd.Series) -> pd.Series:
    """cd(x,y)[t] = x[t] < y[t] y x[t-1] >= y[t-1]. NaN => falso."""
    return (x < y) & (x.shift(1) >= y.shift(1))


def _reciente(evento: pd.Series, k: int) -> pd.Series:
    """reciente(ev,k)[t] = ev[t] o ev[t-1] o ... o ev[t-k+1]."""
    return evento.astype(float).rolling(k, min_periods=1).max().fillna(0.0).astype(bool)


# ==========================================
# Máquina de estados de un lado (L o S)
# ==========================================
def _maquina(setup: np.ndarray, salida: np.ndarray, max_edad=None) -> np.ndarray:
    """Estado {0,1} sostenido de un lado.

    - Entrada solo en el borde falso->verdadero de `setup`; un borde con posición abierta se ignora.
    - `salida` tiene prioridad sobre la entrada: si salida[t] es verdadera, no entra en t.
    - Time-stop: con max_edad=N, la posición sale al acumular N barras (vale 1 en N barras).
    """
    T = len(setup)
    out = np.zeros(T)
    pos, edad, prev = 0, 0, False
    for t in range(T):
        borde = bool(setup[t]) and not prev
        prev = bool(setup[t])
        salio = False
        if pos == 1:
            edad += 1
            if salida[t] or (max_edad is not None and edad >= max_edad):
                pos, salio = 0, True
        if pos == 0 and not salio and borde and not salida[t]:
            pos, edad = 1, 0
        out[t] = pos
    return out


def _calentamiento(n: int) -> np.ndarray:
    """True en las primeras MIN_BARS barras del df recibido (historia insuficiente para las reglas)."""
    return np.arange(n) < MIN_BARS


def _estados(setup_l, salida_l, setup_s, salida_s, index, max_edad=None):
    """Ejecuta L y S por separado. Devuelve (L, S) como Series float en {0,1}.

    Historia mínima: en las primeras MIN_BARS barras del df recibido el setup es falso y la
    salida verdadera, así que L = S = 0. Es posición dentro del df recibido (no de la fecha),
    y es causal: el valor en t no depende de barras posteriores a t.
    """
    cal = _calentamiento(len(index))
    setup_l = np.asarray(setup_l, dtype=bool) & ~cal
    setup_s = np.asarray(setup_s, dtype=bool) & ~cal
    salida_l = np.asarray(salida_l, dtype=bool) | cal
    salida_s = np.asarray(salida_s, dtype=bool) | cal
    L = _maquina(setup_l, salida_l, max_edad)
    S = _maquina(setup_s, salida_s, max_edad)
    if np.any((L == 1) & (S == 1)):
        raise ValueError("L y S activos a la vez: revisar reglas de salida")
    return pd.Series(L, index=index, dtype=float), pd.Series(S, index=index, dtype=float)


# ==========================================
# E1 — Tendencia MACD con filtro ADX (sin +DI/-DI)
# ==========================================
def estados_e1(df: pd.DataFrame, **p) -> tuple[pd.Series, pd.Series]:
    """(L, S) de E1. Largo: EMA_50>EMA_200, ADX>adx_min, MACD>Signal y cruce MACD alcista
    en las últimas ventana_cruce barras. Salida: cruce MACD bajista o EMA_50<EMA_200.
    Corto espejo. Sin time-stop.
    """
    q = _params("E1", p)
    d = _con_indicadores(df)
    up = _cruce_arriba(d["MACD_Line"], d["Signal_Line"])
    dn = _cruce_abajo(d["MACD_Line"], d["Signal_Line"])
    alcista = d["EMA_50"] > d["EMA_200"]
    bajista = d["EMA_50"] < d["EMA_200"]
    fuerte = d["ADX"] > q["adx_min"]
    setup_l = alcista & fuerte & (d["MACD_Line"] > d["Signal_Line"]) & _reciente(up, q["ventana_cruce"])
    setup_s = bajista & fuerte & (d["MACD_Line"] < d["Signal_Line"]) & _reciente(dn, q["ventana_cruce"])
    return _estados(setup_l, dn | bajista, setup_s, up | alcista, d.index)


def senal_e1(df: pd.DataFrame, **p) -> pd.Series:
    """Señal E1 en {-1, 0, 1} = L - S."""
    L, S = estados_e1(df, **p)
    return L - S


# ==========================================
# E2 — Reversión Bollinger + RSI en rango (ADX bajo), time-stop
# ==========================================
def estados_e2(df: pd.DataFrame, **p) -> tuple[pd.Series, pd.Series]:
    """(L, S) de E2. Largo: Close<LB_20, RSI<rsi_sobreventa, ADX<adx_max.
    Salida: Close>=MB_20 o RSI>50. Time-stop: max_barras. Corto espejo con rsi_sobrecompra
    y salida Close<=MB_20 o RSI<50.
    """
    q = _params("E2", p)
    d = _con_indicadores(df)
    rsi, adx, cierre = d["RSI_14"], d["ADX"], d["Close"]
    rango = adx < q["adx_max"]
    setup_l = (cierre < d["LB_20"]) & (rsi < q["rsi_sobreventa"]) & rango
    salida_l = (cierre >= d["MB_20"]) | (rsi > RSI_NEUTRO)
    setup_s = (cierre > d["UB_20"]) & (rsi > q["rsi_sobrecompra"]) & rango
    salida_s = (cierre <= d["MB_20"]) | (rsi < RSI_NEUTRO)
    return _estados(setup_l, salida_l, setup_s, salida_s, d.index, max_edad=q["max_barras"])


def senal_e2(df: pd.DataFrame, **p) -> pd.Series:
    """Señal E2 en {-1, 0, 1} = L - S."""
    L, S = estados_e2(df, **p)
    return L - S


# ==========================================
# E3 — Ruptura tras squeeze de Bollinger, confirmada por OBV y SAR
# ==========================================
def _squeeze_serie(d: pd.DataFrame, tol: float, ventana: int) -> pd.Series:
    """reciente(Bandwidth <= tol*BW_MIN125, ventana). BW_MIN125 incluye t; NaN => falso."""
    sq = d["Bandwidth"] <= tol * d["BW_MIN125"]
    return _reciente(sq, ventana)


def squeeze_activo(df: pd.DataFrame, **p) -> bool:
    """True si hubo squeeze (Bandwidth <= tol_squeeze*BW_MIN125) en las últimas ventana_squeeze barras."""
    q = _params("E3", p)
    if len(df) == 0:
        return False
    d = _con_indicadores(df)
    return bool(_squeeze_serie(d, q["tol_squeeze"], q["ventana_squeeze"]).iloc[-1])


def estados_e3(df: pd.DataFrame, **p) -> tuple[pd.Series, pd.Series]:
    """(L, S) de E3. Largo: squeeze reciente, Close>UB_20, OBV>OBV_EMA20, SAR_Trend=+1.
    Salida: Close<SMA_20 o SAR_Trend=-1. Corto espejo. Sin time-stop.
    """
    q = _params("E3", p)
    d = _con_indicadores(df)
    rec = _squeeze_serie(d, q["tol_squeeze"], q["ventana_squeeze"])
    cierre, sar = d["Close"], d["SAR_Trend"]
    setup_l = rec & (cierre > d["UB_20"]) & (d["OBV"] > d["OBV_EMA20"]) & (sar == 1)
    salida_l = (cierre < d["SMA_20"]) | (sar == -1)
    setup_s = rec & (cierre < d["LB_20"]) & (d["OBV"] < d["OBV_EMA20"]) & (sar == -1)
    salida_s = (cierre > d["SMA_20"]) | (sar == 1)
    return _estados(setup_l, salida_l, setup_s, salida_s, d.index)


def senal_e3(df: pd.DataFrame, **p) -> pd.Series:
    """Señal E3 en {-1, 0, 1} = L - S."""
    L, S = estados_e3(df, **p)
    return L - S


# ==========================================
# E4 — Cruce estocástico en extremo con filtro SMA_200, time-stop y salida por giro SAR
# ==========================================
def estados_e4(df: pd.DataFrame, **p) -> tuple[pd.Series, pd.Series]:
    """(L, S) de E4. Largo: Close>SMA_200, cruce %K/%D alcista con K[t-1] y D[t-1] < nivel_sobreventa.
    Salida: Close<SMA_200 o giro SAR a bajista; time-stop max_barras. Corto espejo con
    nivel_sobrecompra y salida Close>SMA_200 o giro SAR a alcista.
    """
    q = _params("E4", p)
    d = _con_indicadores(df)
    k, dd = d["%K"], d["%D"]
    k1, d1 = k.shift(1), dd.shift(1)
    sar = d["SAR_Trend"]
    giro_baj = (sar.shift(1) == 1) & (sar == -1)
    giro_alc = (sar.shift(1) == -1) & (sar == 1)
    cierre, sma = d["Close"], d["SMA_200"]
    nv_s, nv_c = q["nivel_sobreventa"], q["nivel_sobrecompra"]
    setup_l = (cierre > sma) & _cruce_arriba(k, dd) & (k1 < nv_s) & (d1 < nv_s)
    salida_l = (cierre < sma) | giro_baj
    setup_s = (cierre < sma) & _cruce_abajo(k, dd) & (k1 > nv_c) & (d1 > nv_c)
    salida_s = (cierre > sma) | giro_alc
    return _estados(setup_l, salida_l, setup_s, salida_s, d.index, max_edad=q["max_barras"])


def senal_e4(df: pd.DataFrame, **p) -> pd.Series:
    """Señal E4 en {-1, 0, 1} = L - S."""
    L, S = estados_e4(df, **p)
    return L - S


# ==========================================
# E5 — Cartera V5 (módulo de Antigravity, import perezoso)
# ==========================================
_V5_DISPONIBLE = importlib.util.find_spec("src.portfolio_v5") is not None


def senal_e5(df: pd.DataFrame, ticker: str = "", **p) -> pd.Series:
    """E5 = portfolio_v5.posicion_activo(df, ticker). Si src/portfolio_v5.py no existe, NaN."""
    if not _V5_DISPONIBLE:
        return pd.Series(np.nan, index=df.index, dtype=float)
    from src import portfolio_v5  # import perezoso: evita cargar la cartera si no se usa
    return portfolio_v5.posicion_activo(df, ticker, **p).astype(float)


# ==========================================
# Señales individuales por indicador
# ==========================================
def _signo(a: pd.Series, b) -> pd.Series:
    """+1 si a>b, -1 si a<b, 0 si iguales o NaN."""
    return (a > b).astype(float) - (a < b).astype(float)


def senales_individuales(df: pd.DataFrame) -> pd.DataFrame:
    """Ocho columnas IND_* en {-1, 0, 1}, una por familia de indicador. Reglas de estado (sin umbrales
    salvo ADX_FUERZA_IND en IND_ADX):

    - IND_SMA:   +1 si SMA_20 > SMA_50, -1 si SMA_20 < SMA_50.
    - IND_BB:    lectura de TENDENCIA: +1 si Close > MB_20 (media de Bollinger), -1 si Close < MB_20.
                 No mide sobrecompra ni sobreventa (eso lo harían las bandas).
    - IND_STOCH: lectura de MOMENTUM: +1 si %K > %D, -1 si %K < %D. No mide zonas de
                 sobrecompra/sobreventa.
    - IND_OBV:   +1 si OBV > OBV_EMA20, -1 si OBV < OBV_EMA20.
    - IND_MACD:  +1 si MACD_Line > Signal_Line, -1 si MACD_Line < Signal_Line.
    - IND_ADX:   +1 si ADX > 25 y +DI > -DI; -1 si ADX > 25 y -DI > +DI; 0 si ADX <= 25.
                 El ADX mide la FUERZA de la tendencia y el DMI su DIRECCIÓN: solo con tendencia fuerte
                 se da signo.
    - IND_RSI:   lectura de MOMENTUM: +1 si RSI_14 > 50, -1 si RSI_14 < 50. No mide
                 sobrecompra ni sobreventa (los niveles 70/30 son de E2, no de aquí).
    - IND_SAR:   SAR_Trend (+1 alcista, -1 bajista; NaN => 0).

    Historia mínima: en las primeras MIN_BARS barras del df recibido las ocho columnas valen 0.
    """
    d = _con_indicadores(df)
    out = pd.DataFrame(index=d.index)
    out["IND_SMA"] = _signo(d["SMA_20"], d["SMA_50"])
    out["IND_BB"] = _signo(d["Close"], d["MB_20"])
    out["IND_STOCH"] = _signo(d["%K"], d["%D"])
    out["IND_OBV"] = _signo(d["OBV"], d["OBV_EMA20"])
    out["IND_MACD"] = _signo(d["MACD_Line"], d["Signal_Line"])
    out["IND_ADX"] = _signo(d["+DI"], d["-DI"]).where(d["ADX"] > ADX_FUERZA_IND, 0.0)
    out["IND_RSI"] = _signo(d["RSI_14"], RSI_NEUTRO)
    out["IND_SAR"] = d["SAR_Trend"].fillna(0.0).astype(float)
    out.iloc[:MIN_BARS, :] = 0.0  # historia mínima
    return out


# ==========================================
# Registro de estrategias
# ==========================================
STRATEGIES: dict[str, dict] = {
    "E1": {
        "nombre": "Tendencia MACD + ADX",
        "descripcion": "Cruce MACD reciente en tendencia EMA50/EMA200 con ADX > adx_min. Sin filtro DMI.",
        "familias": ["tendencia", "momentum"],
        "indicadores": ["EMA_50", "EMA_200", "MACD_Line", "Signal_Line", "ADX"],
        "params": dict(DEFAULT_PARAMS["E1"]),
        "fn": senal_e1,
    },
    "E2": {
        "nombre": "Reversión Bollinger + RSI (rango)",
        "descripcion": "Reversión desde banda inferior con RSI bajo y ADX < adx_max. Time-stop max_barras.",
        "familias": ["reversion", "oscilador"],
        "indicadores": ["LB_20", "UB_20", "MB_20", "RSI_14", "ADX"],
        "params": dict(DEFAULT_PARAMS["E2"]),
        "fn": senal_e2,
    },
    "E3": {
        "nombre": "Ruptura tras squeeze",
        "descripcion": "Ruptura de Bollinger tras squeeze reciente, confirmada por OBV y SAR.",
        "familias": ["volatilidad", "volumen"],
        "indicadores": ["Bandwidth", "BW_MIN125", "UB_20", "LB_20", "OBV", "OBV_EMA20", "SAR_Trend", "SMA_20"],
        "params": dict(DEFAULT_PARAMS["E3"]),
        "fn": senal_e3,
    },
    "E4": {
        "nombre": "Cruce estocástico en extremo + SMA200",
        "descripcion": "Cruce %K/%D en zona extrema con filtro SMA_200. Salida por giro SAR. Time-stop max_barras.",
        "familias": ["oscilador", "tendencia"],
        "indicadores": ["%K", "%D", "SMA_200", "SAR_Trend"],
        "params": dict(DEFAULT_PARAMS["E4"]),
        "fn": senal_e4,
    },
    "E5": {
        "nombre": "Cartera V5 (portfolio_v5)",
        "descripcion": (
            "Posición de la cartera V5 del ticker." if _V5_DISPONIBLE
            else "Cartera V5: src/portfolio_v5.py no disponible; devuelve NaN."
        ),
        "familias": ["cartera"],
        "indicadores": [],
        "params": dict(DEFAULT_PARAMS["E5"]),
        "fn": senal_e5,
    },
}


# ==========================================
# Mandato global
# ==========================================
def mandato_global(senales: dict[str, float], squeeze: bool) -> str:
    """Mandato a partir de las señales de E1..E5.

    squeeze -> "ALERTA: VOLATILIDAD". Si no, con S = suma y n = número de señales:
    S >= ceil(n/2) -> "COMPRA / MANTENER LARGO"; S <= -ceil(n/2) -> "LIQUIDAR A CASH"; si no "NEUTRAL".
    Casos no cubiertos por el contrato (decisión de implementación): n = 0 -> "NEUTRAL";
    un valor NaN (p. ej. E5 no elegible) hace S = NaN y el resultado es "NEUTRAL".
    """
    if squeeze:
        return "ALERTA: VOLATILIDAD"
    n = len(senales)
    if n == 0:
        return "NEUTRAL"
    s = sum(senales.values())
    umbral = math.ceil(n / 2)
    if s >= umbral:
        return "COMPRA / MANTENER LARGO"
    if s <= -umbral:
        return "LIQUIDAR A CASH"
    return "NEUTRAL"
