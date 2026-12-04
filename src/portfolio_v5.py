"""Cartera V5 "Las 3 mejoras": port fiel del notebook
estrategias/Stocks_Auto_Analisis_V5_Las3Mejoras.ipynb (celdas c36 a c46).

Reglas (idénticas al notebook):
- Universo: miembros del S&P 500 en cada fecha (point-in-time, cargar_miembros).
- Filtros: volumen medio > 1 M de acciones y cobertura de precios >= 95 % en la ventana.
- Cada fin de trimestre, ventana de 1260 sesiones:
  Score = 0.35*Sharpe + 0.25*Rend + 0.25*(1+MaxDD) + 0.15*(1/vol), normalizado min-max.
  Top 5 y pesos de Máximo Sharpe (SLSQP, 0-100 %), con rf = ^IRX[t]/100.
- Filtro de régimen: a fin de mes (y en cada señal), SPY > SMA200 -> invertido;
  si no -> efectivo que rinde el T-Bill diario (1+irx)^(1/252)-1.
- Ejecución al cierre de la sesión t+1 con acciones enteras:
  floor(valor * w * (1-2*costo) / precio). Costo 0.001 por dólar operado y por lado.

SESGOS DECLARADOS (no eliminados):
1. Pesos del Score, SMA200 y ventana se eligieron mirando los mismos 20 años del backtest:
   no hay validación fuera de muestra. Los resultados están sobreajustados a ese periodo.
2. Supervivencia parcial: Yahoo no tiene precios de muchas empresas quebradas o adquiridas.
   Sin precio, la empresa queda fuera del universo; el sesgo se reduce pero no desaparece.
3. Volumen en acciones (no en dólares): el filtro favorece acciones de precio bajo.
4. auto_adjust=True: precios ajustados por splits y dividendos (retorno total). Las
   acciones enteras se calculan con precios ajustados, no con los precios que se pagaron.
5. Ejecución al cierre idealizada: sin impacto de mercado ni retrasos.

Causalidad: la señal de t usa solo datos <= t; la posición se ejecuta al cierre de t+1.
construir_cartera corta todos los datos a fecha_fin antes de calcular.
"""
import bisect
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.optimize as sco
from scipy.stats import spearmanr

SEED = 42
ANIOS = 20
VENTANA = 1260            # sesiones de la ventana de análisis (5 años)
TOP_N = 5
VOL_MIN = 1_000_000       # volumen medio diario en acciones
COBERTURA_MIN = 0.95
SMA_REGIMEN = 200
CAPITAL = 100_000.0
COSTO = 0.001             # por dólar operado y por lado (como el notebook)
RUTA_HOLDINGS = "data/v5_holdings.csv"
RAIZ = Path(__file__).resolve().parents[1]
URL_API_COMPOSICION = "https://api.github.com/repos/fja05680/sp500/contents/"
URL_RAW_COMPOSICION = "https://raw.githubusercontent.com/fja05680/sp500/master/"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Descarga por lotes con reintentos (yfinance limita por ritmo: YFRateLimitError o lotes vacíos)
LOTE_TICKERS = 40                     # tickers por llamada a yf.download (threads=False)
PAUSA_LOTE_S = (2.0, 4.0)             # pausa aleatoria (jitter) entre lotes y entre tickers sueltos
PAUSA_CONFIRMACION_S = (1.0, 2.0)     # pausa corta antes de confirmar un vacío sin error (sin backoff)
REINTENTOS = 5                        # reintentos SOLO tras excepción: backoff 5, 10, 20, 40, 80 s
BACKOFF_BASE_S = 5.0
TIEMPO_MAX_DESCARGA_S = 2700          # tope por descarga (universo, y ^IRX aparte); al agotarse, lo pendiente falla
COBERTURA_MIN = 0.85                  # descarga válida si cobertura_efectiva >= 85 %
FALLIDOS_MAX = 0.05                   # y fallidos <= 5 % de los miembros de la ventana
IS_FIN = pd.Timestamp("2019-12-31")   # solo las descargas con fecha_fin <= IS_FIN se cachean en disco
CARPETA_CACHE_IS = RAIZ.parents[0] / "data" / "is" / "v5_cache"   # QuantProyect/data/is/v5_cache
def _sleep(segundos: float) -> None:
    """Espera (time.sleep resuelto en cada llamada, para que tests puedan parchearlo)."""
    time.sleep(segundos)


_ahora = time.monotonic               # inyectable en tests


# ==========================================
# Descarga (red). construir_cartera acepta datos inyectados.
# ==========================================
def cargar_miembros() -> dict:
    """Composición diaria histórica del S&P 500: {fecha: set(tickers)} (repo fja05680, como c38)."""
    from io import StringIO
    from urllib.parse import quote

    import requests

    repo = requests.get(URL_API_COMPOSICION, headers=HEADERS, timeout=30).json()
    nombres = [f["name"] for f in repo if isinstance(f, dict) and "Historical Components" in f.get("name", "")]
    nombre = next((n for n in nombres if "Updated" in n), nombres[0])
    texto = requests.get(URL_RAW_COMPOSICION + quote(nombre), timeout=120).text
    comp = pd.read_csv(StringIO(texto), parse_dates=["date"])
    return {pd.Timestamp(d): set(t.replace(".", "-") for t in s.split(","))
            for d, s in zip(comp["date"], comp["tickers"])}


def inicio_descarga(fecha_fin, anios=ANIOS, margen_anios=6) -> pd.Timestamp:
    """Primera fecha descargada para una fecha_fin dada."""
    return pd.Timestamp(fecha_fin).normalize() - pd.DateOffset(years=anios + margen_anios)


def universo_en_ventana(miembros: dict, inicio, fin) -> list:
    """Tickers (sin SPY) miembros del S&P 500 en algún momento de [inicio, fin].

    Incluye el conjunto vigente en `inicio` y los cambios posteriores hasta `fin`. Es un superconjunto
    de lo que usa construir_cartera (miembros en cada fecha de señal), así que no omite nada necesario.
    """
    inicio, fin = pd.Timestamp(inicio), pd.Timestamp(fin)
    mapa = {pd.Timestamp(k): set(v) for k, v in miembros.items() if pd.Timestamp(k) <= fin}
    claves = sorted(mapa)
    base = [c for c in claves if c <= inicio]
    sel = ([base[-1]] if base else []) + [c for c in claves if c > inicio]
    tickers = set()
    for c in sel:
        tickers |= mapa[c]
    return sorted(tickers - {"SPY"})


def _ruta_cache(carpeta, ticker: str, inicio, fin) -> Path:
    """Archivo de caché: TICKER_inicio_fin.csv.gz (el nombre lleva la fecha_fin)."""
    seguro = re.sub(r"[^A-Za-z0-9.-]", "_", ticker)
    return Path(carpeta) / f"{seguro}_{pd.Timestamp(inicio):%Y-%m-%d}_{pd.Timestamp(fin):%Y-%m-%d}.csv.gz"


def _leer_cache(carpeta, ticker: str, inicio, fin):
    """DataFrame(Close, Volume) de la caché, o None si no existe o está corrupta."""
    ruta = _ruta_cache(carpeta, ticker, inicio, fin)
    if not ruta.exists():
        return None
    try:
        d = pd.read_csv(ruta, index_col=0, parse_dates=True)
    except Exception:  # archivo corrupto: se vuelve a descargar
        return None
    if d.empty or not {"Close", "Volume"} <= set(d.columns):
        return None
    return d[["Close", "Volume"]].astype(float)


def _guardar_cache(carpeta, ticker: str, inicio, fin, datos: pd.DataFrame) -> None:
    """Escribe la caché. Guardia: nunca se cachea una descarga con fecha_fin posterior a 2019-12-31."""
    if pd.Timestamp(fin) > IS_FIN:
        raise ValueError(f"no se cachea en disco una descarga con fecha_fin {pd.Timestamp(fin).date()}")
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    datos[["Close", "Volume"]].to_csv(_ruta_cache(carpeta, ticker, inicio, fin),
                                      compression="gzip", date_format="%Y-%m-%d")


def _llamar_yf(tickers, inicio, fin):
    """Única llamada a yfinance (sustituible en tests). Devuelve el DataFrame crudo de yf.download."""
    import yfinance as yf

    return yf.download(list(tickers), start=pd.Timestamp(inicio).strftime("%Y-%m-%d"),
                       end=(pd.Timestamp(fin) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
                       progress=False, auto_adjust=True, threads=False)


def _extraer(bloque: pd.DataFrame, tickers) -> dict:
    """{ticker: DataFrame(Close, Volume)} de los tickers con al menos un cierre en el bloque."""
    if not isinstance(bloque.columns, pd.MultiIndex):   # yfinance aplana columnas con un solo ticker
        bloque = bloque.copy()
        bloque.columns = pd.MultiIndex.from_product([bloque.columns, list(tickers)])
    idx = pd.DatetimeIndex(bloque.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    bloque = bloque.set_axis(idx.normalize(), axis=0)
    out = {}
    for t in tickers:
        if ("Close", t) not in bloque.columns:
            continue
        close = pd.to_numeric(bloque[("Close", t)], errors="coerce")
        if close.notna().sum() == 0:
            continue
        if ("Volume", t) in bloque.columns:
            vol = pd.to_numeric(bloque[("Volume", t)], errors="coerce")
        else:
            vol = pd.Series(np.nan, index=bloque.index)
        d = pd.DataFrame({"Close": close, "Volume": vol}).dropna(subset=["Close"]).sort_index()
        out[t] = d.astype(float)
    return out


def _pausa() -> None:
    _sleep(random.uniform(*PAUSA_LOTE_S))


def _bajar(tickers, inicio, fin, limite):
    """Una llamada a yfinance para `tickers`, con reintentos (backoff exponencial) SOLO tras excepción.

    Devuelve (datos, estado, motivo). estado: 'ok' (algún ticker con datos), 'vacio' (respuesta vacía
    sin ninguna excepción: un solo intento, sin backoff), 'error' (excepciones persistentes tras
    REINTENTOS reintentos) o 'tiempo'. Una respuesta vacía tras un error no confirma ausencia: se sigue
    reintentando con backoff y, si no llega dato, queda como 'error'.
    """
    ultimo_error = None
    for k in range(REINTENTOS + 1):
        if _ahora() >= limite:
            return {}, "tiempo", "tiempo maximo de descarga agotado"
        try:
            bloque = _llamar_yf(tickers, inicio, fin)
            datos = _extraer(bloque, tickers) if bloque is not None and not bloque.empty else {}
        except Exception as exc:  # YFRateLimitError, red, formato inesperado
            ultimo_error = f"{type(exc).__name__}: {exc}"
            if k < REINTENTOS:
                _sleep(BACKOFF_BASE_S * 2 ** k)
            continue
        if datos:
            return datos, "ok", ""
        if ultimo_error is None:          # vacío sin excepción: no hay nada que reintentar con backoff
            return {}, "vacio", "respuesta vacia"
        if k < REINTENTOS:                # vacío tras un error: no confirma ausencia, se reintenta
            _sleep(BACKOFF_BASE_S * 2 ** k)
    return {}, "error", ultimo_error


def _descargar_tickers(tickers, inicio, fin, tiempo_max_s, carpeta_cache):
    """Descarga por lotes con caché IS. Devuelve (datos {ticker: DataFrame}, diagnóstico).

    1) Caché (solo fin <= 2019-12-31). 2) Lotes de LOTE_TICKERS. 3) Cada ticker pendiente por separado,
    con pausa: los de lotes fallidos y los ausentes en lotes correctos. Solo un vacío sin errores queda
    como sin_datos; un error (rate-limit) persistente queda como fallido. Todo acotado: número de
    llamadas finito y tope de tiempo_max_s segundos.
    """
    t0 = _ahora()
    limite = t0 + tiempo_max_s
    cacheable = pd.Timestamp(fin) <= IS_FIN
    datos, desde_cache, pendientes = {}, [], []
    for t in tickers:
        hit = _leer_cache(carpeta_cache, t, inicio, fin) if cacheable else None
        if hit is not None:
            datos[t] = hit
            desde_cache.append(t)
        else:
            pendientes.append(t)

    def guardar(t):
        if cacheable:
            try:
                _guardar_cache(carpeta_cache, t, inicio, fin, datos[t])
            except OSError as exc:
                print(f"AVISO: no se pudo cachear {t}: {exc}", file=sys.stderr)

    sin_datos, fallidos, motivos, sueltos = [], [], {}, []
    tiempo_agotado = False
    lotes = [pendientes[i:i + LOTE_TICKERS] for i in range(0, len(pendientes), LOTE_TICKERS)]
    for n, lote in enumerate(lotes):
        if n:
            _pausa()
        res, estado, motivo = _bajar(lote, inicio, fin, limite)
        if estado == "tiempo":
            tiempo_agotado = True
            fallidos += lote
            continue
        if estado == "ok":
            for t in lote:
                if t in res:
                    datos[t] = res[t]
                    guardar(t)
                else:  # ausente en un lote correcto: se reintenta individualmente, no se da por sin datos
                    sueltos.append(t)
        else:  # error o vacío tras reintentos: cada ticker se reintenta por separado al final
            sueltos += lote
            for t in lote:
                motivos[t] = motivo

    for t in sueltos:
        _pausa()
        res, estado, motivo = _bajar([t], inicio, fin, limite)
        if estado == "vacio":   # vacío sin error: una confirmación tras pausa corta, sin backoff
            _sleep(random.uniform(*PAUSA_CONFIRMACION_S))
            res, estado, motivo = _bajar([t], inicio, fin, limite)
        if estado == "ok":
            datos[t] = res[t]
            guardar(t)
        elif estado == "vacio":  # vacío sin ningún error de rate-limit en todos sus intentos: sin datos confirmado
            sin_datos.append(t)
        elif estado == "tiempo":
            tiempo_agotado = True
            fallidos.append(t)
            motivos[t] = motivo
        else:
            fallidos.append(t)
            motivos[t] = motivo

    fallidos_set = set(fallidos)
    diag = {
        "n_solicitados": len(tickers), "lotes": len(lotes), "desde_cache": sorted(desde_cache),
        "sin_datos": sorted(set(sin_datos)), "fallidos": sorted(fallidos_set),
        "motivos": {t: m for t, m in motivos.items() if t in fallidos_set},
        "tiempo_agotado": tiempo_agotado, "tiempo_s": round(_ahora() - t0, 1),
    }
    return datos, diag


def descargar_universo(fecha_fin, anios=ANIOS, margen_anios=6, miembros=None, diag=None,
                       tiempo_max_s=TIEMPO_MAX_DESCARGA_S, carpeta_cache=CARPETA_CACHE_IS) -> pd.DataFrame:
    """Precios ajustados (yfinance, auto_adjust) de los miembros point-in-time de la ventana + SPY, hasta fecha_fin.

    Devuelve DataFrame MultiIndex (campo, ticker) con 'Close' y 'Volume', solo con tickers que tienen datos.
    diag (dict, opcional) recibe el diagnóstico: n_solicitados, sin_datos, fallidos, tiempo_s, etc.
    Usar resumen_cobertura para la cobertura. Caché en disco solo si fecha_fin <= 2019-12-31.
    """
    fin = pd.Timestamp(fecha_fin).normalize()
    inicio = inicio_descarga(fin, anios, margen_anios)
    if miembros is None:
        miembros = cargar_miembros()
    tickers = universo_en_ventana(miembros, inicio, fin) + ["SPY"]
    datos, info = _descargar_tickers(tickers, inicio, fin, tiempo_max_s, carpeta_cache)
    if diag is not None:
        diag.update(info)
    if not datos:
        return pd.DataFrame()
    close = pd.DataFrame({t: d["Close"] for t, d in datos.items()})
    volume = pd.DataFrame({t: d["Volume"] for t, d in datos.items()})
    return pd.concat({"Close": close, "Volume": volume}, axis=1).sort_index().loc[:fin]


def descargar_irx(fecha_fin, anios=ANIOS, margen_anios=6, diag=None,
                  tiempo_max_s=TIEMPO_MAX_DESCARGA_S, carpeta_cache=CARPETA_CACHE_IS) -> pd.Series:
    """^IRX (T-Bill 13 semanas) en porcentaje anual, hasta fecha_fin. Serie vacía si no hay datos tras reintentos.

    diag y caché como en descargar_universo.
    """
    fin = pd.Timestamp(fecha_fin).normalize()
    inicio = inicio_descarga(fin, anios, margen_anios)
    datos, info = _descargar_tickers(["^IRX"], inicio, fin, tiempo_max_s, carpeta_cache)
    if diag is not None:
        diag.update(info)
    if "^IRX" not in datos:
        return pd.Series(dtype=float)
    return datos["^IRX"]["Close"].dropna().loc[:fin]


def resumen_cobertura(precios: pd.DataFrame, miembros: dict, inicio, fin,
                      descarga=None, irx=None) -> dict:
    """Dos coberturas de la descarga sobre los miembros de la ventana (sin SPY).

    - cobertura_total = descargados / miembros.
    - cobertura_efectiva = descargados / (miembros - sin_datos_confirmados).
    - Descargado = miembro con al menos un cierre en precios.
    - sin_datos_confirmados = tickers que la descarga individual devolvió vacíos sin error de rate-limit
      (descarga['sin_datos']). Son, en buena parte, empresas deslistadas: sesgo de supervivencia.
    - fallidos = resto de miembros sin datos (rate-limit persistente, tiempo agotado...).
    'cobertura' es alias de cobertura_efectiva (compatibilidad con scanner.py).
    descarga: diccionario de descargar_universo(diag=...). Si falta, lo no descargado cuenta como fallido.
    """
    descarga = descarga or {}
    universo = universo_en_ventana(miembros, inicio, fin)
    con_datos = set()
    if isinstance(precios.columns, pd.MultiIndex) and "Close" in precios.columns.get_level_values(0):
        close = precios["Close"]
        con_datos = {c for c in close.columns if close[c].notna().any()}
    sin_conf = set(descarga.get("sin_datos", []))
    desc = [t for t in universo if t in con_datos]
    sin = [t for t in universo if t not in con_datos and t in sin_conf]
    fall = [t for t in universo if t not in con_datos and t not in sin_conf]
    n_miembros = len(universo)
    esperados = n_miembros - len(sin)
    cob_total = len(desc) / n_miembros if n_miembros > 0 else 0.0
    cob_efectiva = len(desc) / esperados if esperados > 0 else 0.0
    return {
        "n_solicitados": int(descarga.get("n_solicitados", n_miembros + 1)),
        "n_miembros": n_miembros,
        "n_descargados": len(desc),
        "n_sin_datos": len(sin),
        "n_fallidos": len(fall),
        "cobertura_total": float(cob_total),
        "cobertura_efectiva": float(cob_efectiva),
        "cobertura": float(cob_efectiva),
        "umbral": COBERTURA_MIN,
        "umbral_fallidos": FALLIDOS_MAX,
        "spy_descargado": "SPY" in con_datos,
        "irx_descargado": irx is not None and len(irx) > 0,
        "sin_datos": sin,
        "fallidos": fall,
        "tiempo_s": descarga.get("tiempo_s"),
        "tiempo_agotado": bool(descarga.get("tiempo_agotado", False)),
        "desde_cache": len(descarga.get("desde_cache", [])),
    }


def motivos_descarga_invalida(cobertura: dict) -> list:
    """Motivos por los que la descarga no es válida para calcular (lista vacía = válida).

    Aborta si cobertura_efectiva < COBERTURA_MIN, si fallidos > FALLIDOS_MAX de los miembros,
    o si falta SPY o ^IRX.
    """
    motivos = []
    if cobertura["cobertura_efectiva"] < cobertura["umbral"]:
        motivos.append(f"cobertura efectiva {100 * cobertura['cobertura_efectiva']:.1f} % < "
                       f"{100 * cobertura['umbral']:.0f} %")
    n_miembros = cobertura["n_miembros"]
    if n_miembros and cobertura["n_fallidos"] / n_miembros > cobertura["umbral_fallidos"]:
        motivos.append(f"fallidos {cobertura['n_fallidos']} de {n_miembros} "
                       f"({100 * cobertura['n_fallidos'] / n_miembros:.1f} %) > "
                       f"{100 * cobertura['umbral_fallidos']:.0f} %")
    if not cobertura["spy_descargado"]:
        motivos.append("SPY sin datos")
    if not cobertura["irx_descargado"]:
        motivos.append("^IRX sin datos")
    return motivos


def descarga_valida(cobertura: dict) -> bool:
    """True si hay SPY, ^IRX, cobertura_efectiva >= 85 % y fallidos <= 5 % de los miembros."""
    return not motivos_descarga_invalida(cobertura)


# ==========================================
# Utilidades internas
# ==========================================
def _separar(precios: pd.DataFrame, fin) -> tuple:
    """Devuelve (close, volume, spy) cortados a fin, sin SPY en close/volume y sin tickers vacíos."""
    if not isinstance(precios.columns, pd.MultiIndex):
        raise ValueError("precios debe tener columnas MultiIndex (campo, ticker)")
    p = precios.sort_index().loc[:pd.Timestamp(fin)]
    close = p["Close"].astype(float)
    volume = p["Volume"].astype(float)
    if "SPY" not in close.columns:
        raise ValueError("precios debe incluir SPY (filtro de régimen)")
    spy = close["SPY"]
    close = close.drop(columns=["SPY"])
    volume = volume.drop(columns=["SPY"], errors="ignore")
    con_datos = close.columns[close.notna().any()]
    return close[con_datos], volume[con_datos], spy


def _rf_diario(irx_pct: pd.Series, fechas: pd.DatetimeIndex) -> tuple:
    """(irx decimal alineado a fechas, tasa diaria). Solo ffill: no se usan datos futuros."""
    irx = pd.Series(irx_pct).sort_index().astype(float)
    irx_dec = (irx.reindex(irx.index.union(fechas)).ffill().reindex(fechas).fillna(0.0)) / 100.0
    return irx_dec, (1 + irx_dec) ** (1 / 252) - 1


def _crear_miembros_en(miembros: dict):
    """Función t -> set de tickers vigentes en t (último cambio <= t). Antes del primer dato: vacío."""
    mapa = {pd.Timestamp(k): set(v) for k, v in miembros.items()}
    claves = sorted(mapa)

    def en(t):
        k = bisect.bisect_right(claves, pd.Timestamp(t))
        return mapa[claves[k - 1]] if k > 0 else set()

    return en


def _cierres(fechas: pd.DatetimeIndex, freq: str) -> list:
    """Última sesión de cada periodo (QE trimestral, ME mensual)."""
    s = pd.Series(fechas, index=fechas)
    return [pd.Timestamp(x) for x in s.resample(freq).last().dropna().values]


def _max_sharpe(mu: np.ndarray, cov: np.ndarray, rf: float) -> np.ndarray:
    """Pesos long-only (0-100 %) de máximo Sharpe con SLSQP."""
    n = len(mu)

    def neg_sharpe(w):
        return -((w @ mu - rf) / np.sqrt(w @ cov @ w))

    res = sco.minimize(neg_sharpe, np.full(n, 1 / n), method="SLSQP", bounds=[(0, 1)] * n,
                       constraints=({"type": "eq", "fun": lambda x: x.sum() - 1},))
    w = np.clip(res.x, 0, None)
    return w / w.sum()


def _senal_en(close, volume, i, rf_t, miembros_t, ventana, top_n):
    """Pasos 1-7 del notebook (senal_bt) con datos hasta la fila i incluida.

    Devuelve None si no hay historia suficiente o no hay elegibles.
    """
    if i + 1 < ventana:
        return None
    vent_p = close.iloc[i + 1 - ventana:i + 1]
    vent_v = volume.iloc[i + 1 - ventana:i + 1]
    cob = vent_p.notna().mean()
    en_indice = cob.index.isin(list(miembros_t))
    filtro = (cob >= COBERTURA_MIN) & (vent_v.mean() > VOL_MIN) & vent_p.iloc[-1].notna() & en_indice
    elegibles = cob.index[filtro]
    if len(elegibles) == 0:
        return None
    p = vent_p[elegibles].dropna()
    r = p / p.shift(1) - 1
    r = r.dropna()
    mu, vol = r.mean() * 252, r.std() * np.sqrt(252)
    df = pd.DataFrame({"Rendimiento": mu, "Sharpe": (mu - rf_t) / vol,
                       "Control_DD": 1 + (p / p.cummax() - 1).min(), "Baja_Vol": 1 / vol})
    nrm = (df - df.min()) / (df.max() - df.min())
    score = 0.35 * nrm["Sharpe"] + 0.25 * nrm["Rendimiento"] + 0.25 * nrm["Control_DD"] + 0.15 * nrm["Baja_Vol"]
    top = score.nlargest(top_n).index.tolist()
    if not top:
        return None
    cov5 = r[top].cov().values * 252
    w = _max_sharpe(mu[top].values, cov5, rf_t)
    return {"fecha": close.index[i], "top": top, "pesos": w, "score": score,
            "universo": list(elegibles), "exp_ret": float(w @ mu[top].values),
            "exp_vol": float(np.sqrt(w @ cov5 @ w)), "n_univ": int(len(elegibles))}


def _construir_eventos(senales, fechas, spy, sma):
    """Eventos de cartera. Régimen a fin de mes: SPY > SMA200 -> invertido en la última señal."""
    por_fecha = {s["fecha"]: s for s in senales}
    f0, fin = senales[0]["fecha"], fechas[-1]
    calendario = sorted(d for d in (set(_cierres(fechas, "ME")) | set(por_fecha)) if f0 <= d < fin)
    eventos, actual, estado = [], None, None
    for d in calendario:
        if d in por_fecha:
            actual = por_fecha[d]
        alcista = bool(spy.loc[d] > sma.loc[d])
        if d in por_fecha or alcista != estado:
            if alcista:
                eventos.append({"fecha": d, "top": actual["top"], "pesos": actual["pesos"],
                                "universo": actual["universo"], "regimen": "ALCISTA"})
            else:
                eventos.append({"fecha": d, "top": [], "pesos": np.array([]),
                                "universo": actual["universo"], "regimen": "BAJISTA"})
            estado = alcista
    return eventos


def _simular(eventos, close, fechas, rf_dia, capital, costo):
    """Ejecuta cada evento al cierre de la sesión siguiente, con acciones enteras.

    Devuelve (nav desde la primera ejecución, holdings, trades) o None si no hay eventos ejecutables.
    """
    px = close.ffill()
    exec_idx = {}
    for e in eventos:
        j = fechas.get_loc(e["fecha"]) + 1
        if j < len(fechas):
            exec_idx[j] = e
    if not exec_idx:
        return None
    inicio = min(exec_idx)
    efectivo, acciones = float(capital), pd.Series(dtype=float)
    nav, holdings, trades = {}, [], []
    for i in range(inicio, len(fechas)):
        if i > inicio:
            efectivo *= 1 + rf_dia.iloc[i]          # el efectivo rinde el T-Bill diario
        if i in exec_idx:
            e, precios = exec_idx[i], px.iloc[i]
            valor = efectivo + (acciones * precios[acciones.index]).sum()
            objetivo = pd.Series(np.floor(valor * e["pesos"] * (1 - 2 * costo) / precios[e["top"]].values),
                                 index=e["top"], dtype=float)
            universo = sorted(set(e["universo"]) | set(acciones.index) | set(objetivo.index))
            despues = objetivo.reindex(universo, fill_value=0.0)
            antes = acciones.reindex(universo, fill_value=0.0)
            delta = despues - antes
            precio_u = precios[universo]
            monto = (delta.abs() * precio_u).sum()
            efectivo -= (delta * precio_u).sum() + monto * costo
            acciones = objetivo[objetivo > 0]
            pesos_map = dict(zip(e["top"], e["pesos"]))
            for t in universo:
                holdings.append({"fecha": fechas[i], "ticker": t,
                                 "peso": float(pesos_map.get(t, 0.0)), "regimen": e["regimen"]})
                if delta[t] != 0:
                    trades.append({"fecha": fechas[i], "senal": e["fecha"], "ticker": t,
                                   "acciones_antes": int(antes[t]), "acciones_despues": int(despues[t]),
                                   "precio": float(precio_u[t]), "monto": float(delta[t] * precio_u[t])})
        nav[fechas[i]] = efectivo + (acciones * px.iloc[i][acciones.index]).sum()
    cols_h = ["fecha", "ticker", "peso", "regimen"]
    cols_t = ["fecha", "senal", "ticker", "acciones_antes", "acciones_despues", "precio", "monto"]
    return (pd.Series(nav, dtype=float), pd.DataFrame(holdings, columns=cols_h),
            pd.DataFrame(trades, columns=cols_t))


def _metricas(nav: pd.Series, rf_dia: pd.Series, bench: pd.Series = None) -> dict:
    """Métricas del notebook (metricas_bt). sr_per_period sirve para quantlab.ledger.log_trial."""
    r = nav.pct_change().dropna()
    ex = r - rf_dia.reindex(r.index).fillna(0.0)
    anios = (nav.index[-1] - nav.index[0]).days / 365.25
    cagr = (nav.iloc[-1] / nav.iloc[0]) ** (1 / anios) - 1
    dd = nav / nav.cummax() - 1
    neg = ex[ex < 0]
    anual = pd.concat([pd.Series([nav.iloc[0]], index=[nav.index[0] - pd.Timedelta(days=1)]),
                       nav.resample("YE").last()]).pct_change().dropna()
    sd = ex.std()
    m = {"Valor final": float(nav.iloc[-1]), "CAGR": float(cagr), "Volatilidad": float(r.std() * np.sqrt(252)),
         "Sharpe": float(ex.mean() / sd * np.sqrt(252)),
         "Sortino": float(ex.mean() * 252 / (np.sqrt((neg ** 2).sum() / len(ex)) * np.sqrt(252))),
         "Max Drawdown": float(dd.min()),
         "Calmar": float(cagr / abs(dd.min())) if dd.min() < 0 else float("nan"),
         "VaR 95% diario": float(np.percentile(r, 5)), "Mejor año": float(anual.max()),
         "Peor año": float(anual.min()), "sr_per_period": float(ex.mean() / sd)}
    if bench is not None:
        b = bench.reindex(nav.index).pct_change().dropna().reindex(r.index)
        bx = b - rf_dia.reindex(r.index).fillna(0.0)
        beta = np.cov(ex, bx)[0, 1] / bx.var()
        m.update({"Beta vs SPY": float(beta), "Alfa anual": float((ex.mean() - beta * bx.mean()) * 252),
                  "Correlación vs SPY": float(r.corr(b))})
    return m


# ==========================================
# API pública
# ==========================================
def construir_cartera(fecha_ini, fecha_fin, top_n=TOP_N, ventana=VENTANA, costo=COSTO,
                      precios=None, irx=None, miembros=None) -> dict:
    """Backtest walk-forward de la cartera V5 evaluado SOLO en [fecha_ini, fecha_fin].

    precios: DataFrame MultiIndex (campo 'Close'|'Volume', ticker) con SPY, como yfinance.
    irx: Series de ^IRX en porcentaje anual. miembros: {fecha: set(tickers)} (cargar_miembros).
    Los datos previos a fecha_ini solo sirven de ventana. Nada posterior a fecha_fin se usa.
    Si algún argumento es None se descarga (requiere red).

    Devuelve dict con: nav (Series desde la primera sesión de ejecución hasta fin; antes de ella no
    hay cartera ni retornos evaluados), holdings (fecha, ticker, peso, regimen; fecha =
    sesión de ejecución), trades, metricas, bh_spy (SPY reescalado a CAPITAL, mismas fechas que nav), metricas_bh,
    eventos y senales (con score, para robustez_v5).
    """
    ini, fin = pd.Timestamp(fecha_ini).normalize(), pd.Timestamp(fecha_fin).normalize()
    if precios is None:
        precios = descargar_universo(fin, miembros=miembros)
    if irx is None:
        irx = descargar_irx(fin)
    if miembros is None:
        miembros = cargar_miembros()

    close, volume, spy = _separar(precios, fin)
    fechas = close.index
    irx_dec, rf_dia = _rf_diario(irx, fechas)
    miembros_en = _crear_miembros_en(miembros)
    sma = spy.rolling(SMA_REGIMEN).mean()

    # Señales trimestrales (como fechas_reb del notebook)
    fechas_reb = [d for d in _cierres(fechas, "QE") if ini - pd.Timedelta(days=1) <= d < fechas[-1]]
    senales = []
    for d in fechas_reb:
        i = fechas.get_loc(d)
        s = _senal_en(close, volume, i, float(irx_dec.iloc[i]), miembros_en(d), ventana, top_n)
        if s is not None:
            senales.append(s)
    if not senales:
        raise ValueError("Sin señales válidas en el periodo (historia insuficiente o universo vacío)")

    eventos = _construir_eventos(senales, fechas, spy, sma)
    sim = _simular(eventos, close, fechas, rf_dia, CAPITAL, costo)
    if sim is None:
        raise ValueError("Ningún evento es ejecutable dentro de los datos disponibles")
    nav_ej, holdings, trades = sim

    # NAV y métricas empiezan en la primera sesión de ejecución (como el notebook). Antes no hay
    # cartera ni retornos: no se evalúa un tramo de efectivo previo. El SPY B&H usa las mismas fechas
    # para que V5 y SPY sean comparables y el bootstrap pareado tenga la misma longitud.
    nav = nav_ej[(nav_ej.index >= ini) & (nav_ej.index <= fin)]
    spy_s = spy.reindex(nav.index)
    bh = CAPITAL * spy_s / spy_s.iloc[0]
    rf_s = rf_dia.reindex(nav.index)

    return {
        "nav": nav, "holdings": holdings, "trades": trades,
        "metricas": _metricas(nav, rf_s, spy_s), "bh_spy": bh, "metricas_bh": _metricas(bh, rf_s),
        "eventos": eventos, "senales": senales,
        "fecha_ini": ini, "fecha_fin": fin, "top_n": top_n, "ventana": ventana, "costo": costo,
        "rf_dia": rf_dia,
    }


def cartera_hoy(precios=None, irx=None, miembros=None, ventana=VENTANA, top_n=TOP_N) -> dict:
    """Estado actual: régimen de fin de mes (SPY vs SMA200) y Top 5 con pesos de la última sesión.

    Devuelve dict(fecha, regimen, regimen_hoy, top[ticker, score, peso]).
    'regimen' es el que aplica la estrategia (fin de mes); 'regimen_hoy' es SPY vs SMA200 hoy.
    Si regimen es BAJISTA, la cartera está en efectivo aunque 'top' muestre candidatos.
    """
    hoy = pd.Timestamp.today().normalize()
    if precios is None:
        precios = descargar_universo(hoy, miembros=miembros)
    if irx is None:
        irx = descargar_irx(hoy)
    if miembros is None:
        miembros = cargar_miembros()

    close, volume, spy = _separar(precios, hoy)
    fechas = close.index
    irx_dec, _ = _rf_diario(irx, fechas)
    sma = spy.rolling(SMA_REGIMEN).mean()
    miembros_en = _crear_miembros_en(miembros)

    i = len(fechas) - 1
    s = _senal_en(close, volume, i, float(irx_dec.iloc[i]), miembros_en(fechas[i]), ventana, top_n)
    fin_mes = _cierres(fechas, "ME")[-1]
    alcista_fm = bool(spy.loc[fin_mes] > sma.loc[fin_mes])
    alcista_hoy = bool(spy.iloc[-1] > sma.iloc[-1])
    if s is None:
        top = pd.DataFrame(columns=["ticker", "score", "peso"])
    else:
        top = pd.DataFrame({"ticker": s["top"], "score": s["score"][s["top"]].values,
                            "peso": s["pesos"]})
    return {"fecha": fechas[i], "regimen": "ALCISTA" if alcista_fm else "BAJISTA",
            "regimen_hoy": "ALCISTA" if alcista_hoy else "BAJISTA", "top": top}


def _resolver_ruta(path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else RAIZ / p


def escribir_holdings(holdings: pd.DataFrame, path=RUTA_HOLDINGS) -> Path:
    """Escribe fecha, ticker, peso, regimen en CSV (ruta relativa a la raíz del repo)."""
    destino = _resolver_ruta(path)
    destino.parent.mkdir(parents=True, exist_ok=True)
    out = holdings[["fecha", "ticker", "peso", "regimen"]].copy()
    out["fecha"] = pd.to_datetime(out["fecha"]).dt.strftime("%Y-%m-%d")
    out.to_csv(destino, index=False)
    return destino


def posicion_activo(df: pd.DataFrame, ticker: str, **p) -> pd.Series:
    """1 si ticker está en la cartera V5 en cada fecha de df, 0 si no.

    Lee data/v5_holdings.csv (o p['ruta']): estado sostenido entre eventos y 0 en régimen bajista.
    NaN si el archivo no existe o el ticker no aparece en ningún registro (no elegible).
    Los kwargs adicionales (top_n, ventana, ...) se ignoran.
    """
    nan = pd.Series(np.nan, index=df.index, dtype=float)
    ruta = _resolver_ruta(p.get("ruta", RUTA_HOLDINGS))
    if not ruta.exists():
        return nan
    h = pd.read_csv(ruta, parse_dates=["fecha"])
    h = h[h["ticker"].astype(str) == ticker]
    if h.empty:
        return nan
    estado = ((h["peso"] > 0) & (h["regimen"] == "ALCISTA")).astype(float)
    estado.index = pd.DatetimeIndex(h["fecha"])
    estado = estado.groupby(level=0).last().sort_index()
    fechas = pd.DatetimeIndex(pd.to_datetime(df.index))
    out = estado.reindex(estado.index.union(fechas)).ffill().reindex(fechas).fillna(0.0)
    out.index = df.index
    return out.astype(float)


def _backtest_pesos(pesos, columnas, n, idx_e, R, RF, costo):
    """Motor vectorizado del notebook (backtest_pesos) para carteras de prueba (pesos que derivan)."""
    inicio = idx_e[0] + 1
    nav = np.empty(n - inicio)
    nav[0] = v = 1.0
    previo = {}
    for k, i0 in enumerate(idx_e):
        a = i0 + 1
        b = idx_e[k + 1] + 1 if k + 1 < len(idx_e) else n - 1
        cols, w = list(columnas[k]), np.asarray(pesos[k], dtype=float)
        nuevo = dict(zip(cols, w))
        v *= 1 - costo * sum(abs(nuevo.get(c, 0) - previo.get(c, 0)) for c in set(nuevo) | set(previo))
        nav[a - inicio] = v
        if b > a and not cols:
            nav[a + 1 - inicio:b + 1 - inicio] = v * np.cumprod(1 + RF[a + 1:b + 1])
            v = nav[b - inicio]
            previo = {}
        elif b > a:
            crec = np.cumprod(1 + R[a + 1:b + 1][:, cols], axis=0)
            nav[a + 1 - inicio:b + 1 - inicio] = v * (crec @ w)
            v = nav[b - inicio]
            wf = w * crec[-1]
            previo = dict(zip(cols, wf / wf.sum()))
        else:
            previo = nuevo
    return nav  # nav[0] corresponde a fechas[inicio]


def _cagr_nav(nav_arr, fechas, inicio):
    """CAGR de un array de NAV que empieza en fechas[inicio] y acaba en fechas[-1]."""
    dias = (fechas[-1] - fechas[inicio]).days
    return nav_arr[-1] ** (365.25 / dias) - 1


def _mc_bootstrap(serie, n_paths, horizonte, bloque, seed, capital):
    """Bootstrap por bloques de la serie de retornos diarios. Misma semilla => mismos bloques."""
    r = (serie / serie.shift(1) - 1).dropna().values
    rng = np.random.default_rng(seed)
    finales, mdds = np.empty(n_paths), np.empty(n_paths)
    for p in range(n_paths):
        idx = rng.integers(0, len(r) - bloque, size=horizonte // bloque + 1)
        rr = np.concatenate([r[j:j + bloque] for j in idx])[:horizonte]
        v = capital * np.cumprod(1 + rr)
        finales[p] = v[-1]
        mdds[p] = (v / np.maximum.accumulate(v) - 1).min()
    return finales, mdds


def _p_valor_aleatorias(cagr_azar, cagr_estr: float) -> tuple:
    """(k, p): k = carteras aleatorias con CAGR >= el de la estrategia; p = (k+1)/(n+1).

    La corrección +1 (misma convención que robustness.py) evita p = 0. DIFIERE DEL NOTEBOOK, que
    usaba p = 1 - percentil = P(azar >= estrategia) sin corrección, y que puede dar exactamente 0.
    """
    azar = np.asarray(cagr_azar, dtype=float)
    k = int((azar >= cagr_estr).sum())
    return k, (k + 1) / (len(azar) + 1)


def robustez_v5(resultado: dict, precios: pd.DataFrame, n_azar=500, n_boot=2000, seed=SEED,
                bloque=21, horizonte=None) -> dict:
    """Pruebas de robustez del notebook (c44 y c46) sobre un resultado de construir_cartera.

    - p_valor_aleatorias: CAGR de la estrategia vs n_azar carteras de top_n elegidas al azar del
      mismo universo, mismas fechas y mismo filtro. p = (k+1)/(n+1), k = nº de aleatorias con CAGR >=
      el de la estrategia (nunca 0). Difiere del notebook, que usaba 1 - percentil.
    - ic_spearman: Spearman entre Score y retorno futuro hasta la siguiente señal. El retorno usa
      precios con ffill (carry-forward), igual que la simulación (_simular): un precio ausente en la
      fecha final no elimina el valor de la fila.
    - bootstrap: bootstrap pareado por bloques de 21 días, horizonte de 20 años.
    precios se corta a fecha_fin del resultado.
    """
    fin = resultado["fecha_fin"]
    close, _, _ = _separar(precios, fin)
    fechas = close.index
    rf_dia = resultado["rf_dia"].reindex(fechas).fillna(0.0)
    R =(close / close.shift(1) - 1).fillna(0.0).values
    RF = rf_dia.values
    col_idx = {c: j for j, c in enumerate(close.columns)}
    eventos = resultado["eventos"]
    costo, top_n = resultado["costo"], resultado["top_n"]
    idx_e = [fechas.get_loc(e["fecha"]) for e in eventos]
    n = len(fechas)

    # 1. Estrategia vs carteras aleatorias
    cols_e = [[col_idx[c] for c in e["top"]] for e in eventos]
    cagr_estr = _cagr_nav(_backtest_pesos([e["pesos"] for e in eventos], cols_e, n, idx_e, R, RF, costo),
                          fechas, idx_e[0] + 1)
    univ = [[col_idx[c] for c in e["universo"]] if e["top"] else [] for e in eventos]
    rng = np.random.default_rng(seed)
    cagr_azar = []
    for _ in range(n_azar):
        cols_k = [list(rng.choice(c, min(top_n, len(c)), replace=False)) if c else [] for c in univ]
        pesos_k = [rng.dirichlet(np.ones(len(cl))) if cl else np.array([]) for cl in cols_k]
        cagr_azar.append(_cagr_nav(_backtest_pesos(pesos_k, cols_k, n, idx_e, R, RF, costo),
                                   fechas, idx_e[0] + 1))
    cagr_azar = np.array(cagr_azar)
    k, p_valor = _p_valor_aleatorias(cagr_azar, cagr_estr)
    p_aleat = {"cagr_estrategia": float(cagr_estr), "cagr_azar_mediana": float(np.median(cagr_azar)),
               "cagr_azar_p5": float(np.percentile(cagr_azar, 5)),
               "cagr_azar_p95": float(np.percentile(cagr_azar, 95)),
               "percentil": float((cagr_azar < cagr_estr).mean()), "k_azar_mayores": k,
               "p_valor": p_valor, "n_azar": n_azar, "seed": seed}

    # 2. IC de Spearman por señal (score vs retorno hasta la siguiente señal)
    senales = resultado["senales"]
    px = close.ffill()    # carry-forward, coherente con _simular (ver docstring)
    filas = []
    for k, s in enumerate(senales):
        a = fechas.get_loc(s["fecha"]) + 1
        b = fechas.get_loc(senales[k + 1]["fecha"]) + 1 if k + 1 < len(senales) else n - 1
        if b - a < 10 or b >= n:
            continue
        fwd = (px.iloc[b] / px.iloc[a] - 1).reindex(s["score"].index).dropna()
        sc = s["score"].reindex(fwd.index)
        ok = sc.notna() & fwd.notna()
        if ok.sum() < 3:
            continue
        filas.append({"fecha": s["fecha"], "ic": float(spearmanr(sc[ok], fwd[ok]).statistic)})
    ics = pd.DataFrame(filas)
    ic_med = float(ics["ic"].mean()) if len(ics) else float("nan")
    ic_t = float(ic_med / ics["ic"].std() * np.sqrt(len(ics))) if len(ics) > 1 else float("nan")
    ic_spearman = {"medio": ic_med, "t": ic_t, "n": int(len(ics)), "detalle": ics}

    # 3. Bootstrap pareado: estrategia y SPY con los mismos bloques
    horizonte = horizonte or 252 * ANIOS
    fin_e, mdd_e = _mc_bootstrap(resultado["nav"], n_boot, horizonte, bloque, seed + 1, CAPITAL)
    fin_s, mdd_s = _mc_bootstrap(resultado["bh_spy"], n_boot, horizonte, bloque, seed + 1, CAPITAL)

    def resumen(fin_, mdd_):
        return {"valor_p5": float(np.percentile(fin_, 5)), "valor_mediana": float(np.median(fin_)),
                "valor_p95": float(np.percentile(fin_, 95)), "caida_max_mediana": float(np.median(mdd_)),
                "prob_caida_50": float((mdd_ < -0.5).mean()), "prob_perder_capital": float((fin_ < CAPITAL).mean())}

    bootstrap = {"estrategia": resumen(fin_e, mdd_e), "spy": resumen(fin_s, mdd_s),
                 "prob_estrategia_mayor_spy": float((fin_e > fin_s).mean()),
                 "n_paths": n_boot, "bloque": bloque, "horizonte": horizonte, "seed": seed + 1}
    return {"p_valor_aleatorias": p_aleat, "ic_spearman": ic_spearman, "bootstrap": bootstrap}
