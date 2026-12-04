"""Escáner diario de señales (E1–E4) y recomendación cuantitativa V5 (ejecutado por GitHub Actions o a mano).

V5 no es una estrategia: con --v5 recalcula la cartera V5, que se publica como recomendación de
acciones para analizar (no es una señal de compra).

Uso:
    python src/scanner.py          # escaneo diario de TICKERS_BASE
    python src/scanner.py --v5     # recalcula la cartera V5 y después el escaneo diario

Salidas (en data/):
    latest_market_scan.json  {"escaneo": [objetos por ticker o {"Activo", "error"}],
                              "recomendacion_cuant": {tickers, pesos, fecha, regimen} o null}
    signals_log.csv           append de las filas válidas, sin duplicar Activo+Fecha
    v5_holdings.csv, v5_hoy.json  solo con --v5

Causalidad: las señales usan solo barras cerradas en UTC. La barra incompleta se descarta: en cripto,
la del día actual; en el resto, la del día actual si se ejecuta antes de las 21:00 UTC. Sin red en los tests.
"""
import argparse
import csv
import json
import sys
from datetime import timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:  # permite `python src/scanner.py` y `python -m src.scanner`
    sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src import config, data, portfolio_v5, strategies  # noqa: E402
from src.indicators import agregar_indicadores  # noqa: E402

DATA_DIR = RAIZ / "data"
RUTA_JSON = DATA_DIR / "latest_market_scan.json"
RUTA_CSV = DATA_DIR / "signals_log.csv"
RUTA_V5_HOLDINGS = DATA_DIR / "v5_holdings.csv"
RUTA_V5_HOY = DATA_DIR / "v5_hoy.json"

COLUMNAS = ["Activo", "Fecha", "Cierre", "Divisa", "E1", "E2", "E3", "E4",
            "Mandato_Global_Sugerido", "Squeeze", "RSI_14", "ADX", "Fase"]
NO_ELEGIBLE = "NO ELEGIBLE"
ANIOS_EVALUACION_V5 = 2
CALENDARIO_DIAS = int((config.WARMUP_BARS / 252 + 1) * 365) + 30  # WARMUP_BARS + 1 año, con margen
HORA_CIERRE_UTC = 21  # a partir de esta hora UTC la barra diaria de un activo no cripto se considera cerrada


def ahora_utc() -> pd.Timestamp:
    """Instante actual en UTC, sin zona horaria (naive)."""
    return pd.Timestamp.now(tz="UTC").tz_localize(None)


def barra_cerrada(fecha, ticker: str, ahora: pd.Timestamp) -> bool:
    """True si la barra diaria con esa fecha está cerrada en el instante `ahora` (UTC).

    - Fecha anterior a hoy (UTC): cerrada.
    - Fecha posterior a hoy: no cerrada.
    - Fecha == hoy: cripto (ppy 365) nunca cerrada; el resto, cerrada desde HORA_CIERRE_UTC.
    """
    f = pd.Timestamp(fecha).normalize()
    hoy = ahora.normalize()
    if f < hoy:
        return True
    if f > hoy:
        return False
    if config.ppy(ticker) == 365:
        return False
    return ahora.hour >= HORA_CIERRE_UTC


def recortar_barra_incompleta(df: pd.DataFrame, ticker: str, ahora: pd.Timestamp) -> pd.DataFrame:
    """Quita la última barra si no está cerrada en `ahora`. Solo se quita una barra."""
    if df is None or df.empty:
        return df
    if barra_cerrada(df.index[-1], ticker, ahora):
        return df
    return df.iloc[:-1]


def descargar_historia(ticker: str, hoy: pd.Timestamp) -> pd.DataFrame:
    """OHLCV desde hoy - (WARMUP_BARS + 1 año) hasta la última barra disponible."""
    inicio = (hoy - timedelta(days=CALENDARIO_DIAS)).strftime("%Y-%m-%d")
    return data.descargar(ticker, start=inicio)


def _entero(valor):
    """Entero de una señal en {-1, 0, 1}, o None si es NaN."""
    return None if pd.isna(valor) else int(valor)


def _finito(valor, decimales: int) -> float:
    """Redondeo; lanza ValueError si el valor no es finito."""
    x = float(valor)
    if not np.isfinite(x):
        raise ValueError("valor no finito en la última barra")
    return round(x, decimales)


def fila_ticker(ticker: str, df: pd.DataFrame) -> dict:
    """Calcula la fila del escáner con la última barra de df. Lanza ValueError si no es posible."""
    if len(df) < config.MIN_BARS:
        raise ValueError(f"historia insuficiente: {len(df)} barras < MIN_BARS={config.MIN_BARS}")
    d = agregar_indicadores(df)

    # E1–E4: un NaN en la última barra es un fallo de datos, no "no elegible"
    senales = {
        "E1": _entero(strategies.senal_e1(d).iloc[-1]),
        "E2": _entero(strategies.senal_e2(d).iloc[-1]),
        "E3": _entero(strategies.senal_e3(d).iloc[-1]),
        "E4": _entero(strategies.senal_e4(d).iloc[-1]),
    }
    for nombre, valor in senales.items():
        if valor is None:
            raise ValueError(f"{nombre} sin valor en la última barra")

    squeeze = bool(strategies.squeeze_activo(d))
    adx = _finito(d["ADX"].iloc[-1], 2)

    fila = {
        "Activo": ticker,
        "Fecha": d.index[-1].strftime("%Y-%m-%d"),
        "Cierre": _finito(d["Close"].iloc[-1], 2),
        "Divisa": config.divisa(ticker),
        **senales,
        "Mandato_Global_Sugerido": strategies.mandato_global(senales, squeeze),
        "Squeeze": squeeze,
        "RSI_14": _finito(d["RSI_14"].iloc[-1], 2),
        "ADX": adx,
        "Fase": "tendencia" if adx > strategies.ADX_FUERZA_IND else "rango",
    }
    return fila


def analizar_ticker(ticker: str, ahora: pd.Timestamp) -> dict:
    """Fila del ticker o {"Activo", "error"} si falla la descarga o el cálculo. Nunca lanza.

    Usa solo barras cerradas en `ahora` (UTC): la barra incompleta de hoy se descarta.
    """
    try:
        df = descargar_historia(ticker, ahora.normalize())
        if df is None or df.empty:
            raise ValueError("sin datos de Yahoo Finance")
        df = recortar_barra_incompleta(df, ticker, ahora)
        return fila_ticker(ticker, df)
    except Exception as exc:  # un ticker no debe abortar el escaneo
        return {"Activo": ticker, "error": f"{type(exc).__name__}: {exc}"}


def escanear(tickers: list[str], ahora: pd.Timestamp) -> list[dict]:
    """Analiza todos los tickers (en orden). Devuelve una fila o un registro de error por ticker."""
    return [analizar_ticker(t, ahora) for t in tickers]


def recomendacion_cuant(ruta: Path = RUTA_V5_HOY) -> dict | None:
    """Recomendación cuantitativa (Top-5 de V5) desde v5_hoy.json, o None si no existe o no es legible."""
    if not ruta.is_file():
        return None
    try:
        hoy = json.loads(ruta.read_text(encoding="utf-8"))
        top = hoy.get("top") or []
        if not top:
            return None
        return {
            "fecha": hoy.get("fecha"),
            "regimen": hoy.get("regimen"),
            "regimen_hoy": hoy.get("regimen_hoy"),
            "tickers": [str(r["ticker"]) for r in top],
            "pesos": {str(r["ticker"]): float(r["peso"]) for r in top},
        }
    except (OSError, ValueError, KeyError, TypeError):
        return None


def escribir_json(filas: list[dict], ruta: Path = RUTA_JSON, rec: dict | None = None) -> Path:
    """Escribe el escaneo y la recomendación cuantitativa en JSON (UTF-8, sin NaN).

    Formato: {"escaneo": [filas], "recomendacion_cuant": {...} o null}.
    """
    ruta.parent.mkdir(parents=True, exist_ok=True)
    payload = {"escaneo": filas, "recomendacion_cuant": rec}
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, allow_nan=False)
    return ruta


def anexar_csv(filas: list[dict], ruta: Path = RUTA_CSV, ahora: pd.Timestamp | None = None) -> int:
    """Añade al CSV las filas de barras cerradas (en `ahora`, UTC) cuyo par (Activo, Fecha) no existe ya.

    Devuelve cuántas añadió. Si el CSV existente tiene otra cabecera (p. ej. el esquema antiguo),
    no se añade nada: mezclar columnas corrompería el histórico. Se avisa por stderr para decidir a mano.
    """
    ahora = ahora_utc() if ahora is None else ahora
    validas = [f for f in filas if "error" not in f and barra_cerrada(f["Fecha"], f["Activo"], ahora)]
    existentes: set[tuple[str, str]] = set()
    if ruta.exists():
        with open(ruta, newline="", encoding="utf-8") as fh:
            lector = csv.reader(fh)
            cabecera = next(lector, None)
            if cabecera != COLUMNAS:
                print(f"AVISO: {ruta.name} tiene otra cabecera; no se anexa. Revisar el esquema.",
                      file=sys.stderr)
                return 0
            existentes = {(r[0], r[1]) for r in lector if len(r) >= 2}
    nuevas = []
    for fila in validas:
        clave = (fila["Activo"], fila["Fecha"])
        if clave not in existentes:
            existentes.add(clave)
            nuevas.append(fila)
    if not nuevas:
        return 0
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir_cabecera = not ruta.exists()
    with open(ruta, "a", newline="", encoding="utf-8") as fh:
        escritor = csv.DictWriter(fh, fieldnames=COLUMNAS)
        if escribir_cabecera:
            escritor.writeheader()
        escritor.writerows(nuevas)
    return len(nuevas)


def _json_seguro(obj):
    """Conversor para json.dump: tipos numpy y fechas."""
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, (pd.Timestamp, pd.Timedelta)):
        return str(obj)
    raise TypeError(f"no serializable: {type(obj).__name__}")


def recalcular_v5(hoy: pd.Timestamp, dir_datos: Path = DATA_DIR) -> dict:
    """Recalcula la cartera V5 (2 años de evaluación, ventana 1260) y escribe holdings y cartera de hoy."""
    miembros = portfolio_v5.cargar_miembros()
    diag_u, diag_i = {}, {}
    precios = portfolio_v5.descargar_universo(hoy, miembros=miembros, diag=diag_u)
    irx = portfolio_v5.descargar_irx(hoy, diag=diag_i)
    cobertura = portfolio_v5.resumen_cobertura(precios, miembros, portfolio_v5.inicio_descarga(hoy), hoy,
                                               descarga=diag_u, irx=irx)
    cobertura["irx_diag"] = {k: diag_i[k] for k in ("n_solicitados", "sin_datos", "fallidos", "tiempo_s") if k in diag_i}
    if cobertura["cobertura"] < portfolio_v5.COBERTURA_MIN:
        print(f"AVISO V5: cobertura de descarga {cobertura['cobertura']:.1%} < "
              f"{portfolio_v5.COBERTURA_MIN:.0%} ({cobertura['n_descargados']} descargados de "
              f"{cobertura['n_miembros']} miembros; fallidos: {cobertura['n_fallidos']}). "
              "La cartera V5 puede estar incompleta.", file=sys.stderr)
    ini = hoy - pd.DateOffset(years=ANIOS_EVALUACION_V5)

    cartera = portfolio_v5.construir_cartera(
        ini, hoy, top_n=config.DEFAULT_PARAMS["E5"]["top_n"], ventana=config.WARMUP_V5,
        precios=precios, irx=irx, miembros=miembros)
    portfolio_v5.escribir_holdings(cartera["holdings"], dir_datos / RUTA_V5_HOLDINGS.name)

    hoy_v5 = portfolio_v5.cartera_hoy(precios=precios, irx=irx, miembros=miembros,
                                      ventana=config.WARMUP_V5, top_n=config.DEFAULT_PARAMS["E5"]["top_n"])
    payload = {
        "fecha": hoy_v5["fecha"],
        "regimen": hoy_v5["regimen"],
        "regimen_hoy": hoy_v5["regimen_hoy"],
        "top": [{"ticker": r.ticker, "score": float(r.score), "peso": float(r.peso)}
                for r in hoy_v5["top"].itertuples()],
        "evaluacion": {"inicio": str(ini.date()), "fin": str(hoy.date())},
        "ventana": config.WARMUP_V5,
        "top_n": config.DEFAULT_PARAMS["E5"]["top_n"],
        "metricas": cartera["metricas"],
        "cobertura": cobertura,
    }
    with open(dir_datos / RUTA_V5_HOY.name, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, default=_json_seguro)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Escáner diario de señales (E1–E4) y recomendación cuantitativa V5.")
    parser.add_argument("--v5", action="store_true", help="recalcula la cartera V5 antes del escaneo")
    args = parser.parse_args(argv)

    ahora = ahora_utc()
    codigo = 0
    if args.v5:
        # Primero V5: escribe v5_holdings.csv y v5_hoy.json antes del escaneo diario
        try:
            recalcular_v5(ahora.normalize())
            print("V5: holdings y cartera de hoy actualizados.")
        except Exception as exc:
            print(f"ERROR V5: {type(exc).__name__}: {exc}", file=sys.stderr)
            codigo = 1

    filas = escanear(config.TICKERS_BASE, ahora)
    errores = [f for f in filas if "error" in f]
    for err in errores:
        print(f"ERROR {err['Activo']}: {err['error']}", file=sys.stderr)
    if len(errores) == len(filas):
        print("Ningún ticker válido: no se sobrescribe el JSON anterior.", file=sys.stderr)
        return 1

    escribir_json(filas, RUTA_JSON, recomendacion_cuant(RUTA_V5_HOY))  # rutas leídas al llamar (tests)
    anadidas = anexar_csv(filas, RUTA_CSV, ahora)
    print(f"Escaneo: {len(filas) - len(errores)} OK, {len(errores)} errores; "
          f"{anadidas} filas nuevas en signals_log.csv.")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
