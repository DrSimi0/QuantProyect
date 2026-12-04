"""Tests del escáner sin red: descargas sustituidas por datos sintéticos (V5 no es estrategia: sin E5).

La hora actual se simula con `scanner.ahora_utc` (monkeypatch). HOY es jueves 2026-12-03; el
sintético termina en HOY, así que su última barra es la del día HOY.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src import config, scanner

HOY = pd.Timestamp("2026-12-03")
AHORA = pd.Timestamp("2026-12-03 22:00")      # después del cierre: la barra de HOY ya es válida
ANTES_CIERRE = pd.Timestamp("2026-12-03 15:00")  # intradía: la barra de HOY aún no está cerrada
RAIZ = Path(__file__).resolve().parents[1]
MANDATOS_VALIDOS = {"COMPRA / MANTENER LARGO", "LIQUIDAR A CASH", "NEUTRAL", "ALERTA: VOLATILIDAD"}


def _df_sintetico(seed: int, n: int = 1000) -> pd.DataFrame:
    """OHLCV de paseo aleatorio con n barras diarias (suficiente para MIN_BARS y WARMUP)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=HOY, periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    abre = close * (1 + rng.normal(0, 0.003, n))
    alto = np.maximum(close, abre) * (1 + np.abs(rng.normal(0, 0.004, n)))
    bajo = np.minimum(close, abre) * (1 - np.abs(rng.normal(0, 0.004, n)))
    vol = rng.integers(1_000_000, 5_000_000, n).astype(float)
    return pd.DataFrame({"Open": abre, "High": alto, "Low": bajo, "Close": close, "Volume": vol}, index=idx)


@pytest.fixture
def descargas_falsas(monkeypatch):
    """Sustituye la descarga por datos sintéticos; 'MALO' falla a propósito."""
    def falsa_descarga(ticker, hoy):
        if ticker.startswith("MALO"):
            raise ConnectionError("sin red simulada")
        return _df_sintetico(seed=sum(map(ord, ticker)))

    monkeypatch.setattr(scanner, "descargar_historia", falsa_descarga)
    monkeypatch.setattr(scanner, "ahora_utc", lambda: AHORA)


@pytest.fixture
def rutas_tmp(monkeypatch, tmp_path):
    """Redirige JSON/CSV/v5_hoy a tmp_path (v5_hoy no existe salvo que el test lo cree)."""
    ruta_json = tmp_path / "latest_market_scan.json"
    ruta_csv = tmp_path / "signals_log.csv"
    monkeypatch.setattr(scanner, "RUTA_JSON", ruta_json)
    monkeypatch.setattr(scanner, "RUTA_CSV", ruta_csv)
    monkeypatch.setattr(scanner, "RUTA_V5_HOY", tmp_path / "v5_hoy.json")
    monkeypatch.setattr(config, "TICKERS_BASE", ["AAA", "BBB", "MALO.MX"])
    return ruta_json, ruta_csv


# ==========================================
# Barras incompletas (hora UTC simulada)
# ==========================================
@pytest.mark.parametrize("ahora, ticker, esperado", [
    (pd.Timestamp("2026-12-03 15:00"), "AAPL", False),   # intradía, no cripto
    (pd.Timestamp("2026-12-03 20:59"), "AAPL", False),   # justo antes de 21:00 UTC
    (pd.Timestamp("2026-12-03 21:00"), "AAPL", True),    # 21:00 UTC: barra cerrada
    (pd.Timestamp("2026-12-03 23:59"), "WALMEX.MX", True),
    (pd.Timestamp("2026-12-03 15:00"), "BTC-USD", False),  # cripto: el día no cierra
    (pd.Timestamp("2026-12-03 23:59"), "BTC-USD", False),  # cripto: ni de noche
    (pd.Timestamp("2026-12-04 08:00"), "BTC-USD", True),   # cripto: el día ya pasó
    (pd.Timestamp("2026-12-04 08:00"), "AAPL", True),
])
def test_barra_cerrada_segun_hora_utc(ahora, ticker, esperado):
    assert scanner.barra_cerrada(HOY, ticker, ahora) is esperado


def test_barra_de_dia_anterior_siempre_cerrada_y_futura_nunca():
    assert scanner.barra_cerrada(pd.Timestamp("2026-12-02"), "BTC-USD", AHORA) is True
    assert scanner.barra_cerrada(pd.Timestamp("2026-12-04"), "AAPL", AHORA) is False


def test_recortar_quita_solo_la_ultima_barra_si_esta_abierta():
    df = _df_sintetico(seed=1, n=300)
    assert df.index[-1] == HOY
    assert scanner.recortar_barra_incompleta(df, "AAPL", ANTES_CIERRE).index[-1] == pd.Timestamp("2026-12-02")
    assert len(scanner.recortar_barra_incompleta(df, "AAPL", ANTES_CIERRE)) == len(df) - 1
    assert len(scanner.recortar_barra_incompleta(df, "AAPL", AHORA)) == len(df)
    assert len(scanner.recortar_barra_incompleta(df, "BTC-USD", AHORA)) == len(df) - 1


def test_escaneo_intradia_no_usa_la_barra_de_hoy(monkeypatch, descargas_falsas):
    monkeypatch.setattr(scanner, "ahora_utc", lambda: ANTES_CIERRE)
    fila = scanner.analizar_ticker("AAA", ANTES_CIERRE)
    assert fila["Fecha"] == "2026-12-02"
    assert fila["Cierre"] == pytest.approx(round(float(_df_sintetico(seed=sum(map(ord, "AAA")))["Close"].iloc[-2]), 2))


def test_escaneo_tras_cierre_usa_la_barra_de_hoy(descargas_falsas):
    assert scanner.analizar_ticker("AAA", AHORA)["Fecha"] == "2026-12-03"


def test_csv_solo_recibe_barras_cerradas(rutas_tmp):
    _, ruta_csv = rutas_tmp
    base = {"Divisa": "USD", **{k: 0 for k in ["E1", "E2", "E3", "E4"]},
            "Mandato_Global_Sugerido": "NEUTRAL", "Squeeze": False, "RSI_14": 50.0, "ADX": 20.0,
            "Fase": "rango", "Cierre": 1.0}
    filas = [
        {**base, "Activo": "AAPL", "Fecha": "2026-12-02"},     # cerrada
        {**base, "Activo": "AAPL", "Fecha": "2026-12-03"},     # hoy, antes de las 21:00: fuera
        {**base, "Activo": "BTC-USD", "Fecha": "2026-12-03"},  # hoy cripto: fuera
    ]
    assert scanner.anexar_csv(filas, ruta_csv, ANTES_CIERRE) == 1     # solo AAPL 12-02
    assert scanner.anexar_csv(filas, ruta_csv, AHORA) == 1            # AAPL 12-03 ya cerrada; BTC 12-03 sigue abierta
    lineas = ruta_csv.read_text(encoding="utf-8").strip().splitlines()
    assert len(lineas) == 1 + 2
    assert "BTC-USD" not in ruta_csv.read_text(encoding="utf-8")


# ==========================================
# Contrato y comportamiento del escaneo
# ==========================================
def test_json_contiene_claves_y_valores_validos(descargas_falsas):
    filas = scanner.escanear(["AAA", "BBB"], AHORA)
    assert len(filas) == 2
    for fila in filas:
        assert set(scanner.COLUMNAS) <= set(fila), "faltan columnas del contrato"
        assert fila["Mandato_Global_Sugerido"] in MANDATOS_VALIDOS
        assert fila["Fase"] in {"tendencia", "rango"}
        assert fila["Divisa"] == "USD"
        for clave in ["E1", "E2", "E3", "E4"]:
            assert fila[clave] in (-1, 0, 1)
    por_ticker = {f["Activo"]: f for f in filas}
    assert "E5" not in scanner.COLUMNAS and all("E5" not in f for f in filas)
    assert por_ticker["BBB"]["Fecha"] == HOY.strftime("%Y-%m-%d")


def test_escaneo_no_duplica_filas_del_csv(descargas_falsas, rutas_tmp):
    ruta_json, ruta_csv = rutas_tmp
    filas = scanner.escanear(["AAA", "BBB"], AHORA)
    assert scanner.anexar_csv(filas, ruta_csv, AHORA) == 2
    assert scanner.anexar_csv(filas, ruta_csv, AHORA) == 0  # segunda corrida: mismas Activo+Fecha
    lineas = ruta_csv.read_text(encoding="utf-8").strip().splitlines()
    assert lineas[0].split(",") == scanner.COLUMNAS
    assert len(lineas) == 1 + 2


def test_main_genera_json_y_csv_y_ticker_fallido_no_aborta(descargas_falsas, rutas_tmp):
    ruta_json, ruta_csv = rutas_tmp
    assert scanner.main([]) == 0
    assert scanner.main([]) == 0  # repetir el día no duplica

    registros = json.loads(ruta_json.read_text(encoding="utf-8"))
    assert set(registros) == {"escaneo", "recomendacion_cuant"}
    assert registros["recomendacion_cuant"] is None   # sin v5_hoy.json
    por_ticker = {r["Activo"]: r for r in registros["escaneo"]}
    assert set(por_ticker) == {"AAA", "BBB", "MALO.MX"}
    assert "error" in por_ticker["MALO.MX"]
    assert "E1" not in por_ticker["MALO.MX"]
    assert por_ticker["AAA"]["Divisa"] == "USD"
    assert "E5" not in por_ticker["BBB"]

    lineas = ruta_csv.read_text(encoding="utf-8").strip().splitlines()
    assert len(lineas) == 1 + 2  # cabecera + AAA y BBB, sin el ticker fallido ni duplicados


def test_main_intradia_no_escribe_barra_de_hoy(monkeypatch, descargas_falsas, rutas_tmp):
    ruta_json, ruta_csv = rutas_tmp
    monkeypatch.setattr(scanner, "ahora_utc", lambda: ANTES_CIERRE)
    assert scanner.main([]) == 0
    registros = json.loads(ruta_json.read_text(encoding="utf-8"))["escaneo"]
    assert {r["Fecha"] for r in registros if "error" not in r} == {"2026-12-02"}
    assert "2026-12-03" not in ruta_csv.read_text(encoding="utf-8")


def test_recomendacion_cuant_desde_v5_hoy(monkeypatch, descargas_falsas, rutas_tmp, tmp_path):
    ruta_json, _ = rutas_tmp
    hoy = {"fecha": "2026-12-03 00:00:00", "regimen": "BAJISTA", "regimen_hoy": "ALCISTA",
           "top": [{"ticker": "TRV", "score": 0.77, "peso": 0.6}, {"ticker": "LLY", "score": 0.75, "peso": 0.4}],
           "cobertura": {"cobertura": 0.99}}
    (tmp_path / "v5_hoy.json").write_text(json.dumps(hoy), encoding="utf-8")
    assert scanner.main([]) == 0
    rec = json.loads(ruta_json.read_text(encoding="utf-8"))["recomendacion_cuant"]
    assert rec == {"fecha": "2026-12-03 00:00:00", "regimen": "BAJISTA", "regimen_hoy": "ALCISTA",
                   "tickers": ["TRV", "LLY"], "pesos": {"TRV": 0.6, "LLY": 0.4}}


def test_recomendacion_cuant_vacia_o_rota_es_none(tmp_path):
    ruta = tmp_path / "v5_hoy.json"
    assert scanner.recomendacion_cuant(ruta) is None            # falta
    ruta.write_text('{"fecha": "x", "top": []}', encoding="utf-8")
    assert scanner.recomendacion_cuant(ruta) is None            # vacía
    ruta.write_text("no es json", encoding="utf-8")
    assert scanner.recomendacion_cuant(ruta) is None            # rota


def test_main_v5_recalcula_antes_del_escaneo(monkeypatch, descargas_falsas, rutas_tmp):
    orden = []
    monkeypatch.setattr(scanner, "recalcular_v5", lambda hoy, dir_datos=None: orden.append(("v5", hoy)))
    original = scanner.escanear

    def espia(tickers, ahora):
        orden.append(("escaneo", ahora))
        return original(tickers, ahora)
    monkeypatch.setattr(scanner, "escanear", espia)

    assert scanner.main(["--v5"]) == 0
    assert [paso for paso, _ in orden] == ["v5", "escaneo"]
    assert orden[0][1] == HOY                     # V5 usa el día UTC


def test_todos_fallidos_no_sobrescribe_json(monkeypatch, rutas_tmp):
    ruta_json, _ = rutas_tmp
    ruta_json.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(scanner, "descargar_historia", lambda t, h: (_ for _ in ()).throw(OSError("off")))
    assert scanner.main([]) == 1
    assert ruta_json.read_text(encoding="utf-8") == "[]"  # no se sobrescribe


def test_csv_con_otra_cabecera_no_se_modifica(descargas_falsas, tmp_path):
    ruta_csv = tmp_path / "signals_log.csv"
    original = "Activo,Fecha,Cierre_USD\nAAPL,2026-10-16,343.46\n"
    ruta_csv.write_text(original, encoding="utf-8")
    filas = scanner.escanear(["AAA"], AHORA)
    assert scanner.anexar_csv(filas, ruta_csv, AHORA) == 0
    assert ruta_csv.read_text(encoding="utf-8") == original


def test_script_arranca_desde_ruta_directa():
    """`python src/scanner.py --help` debe importar el paquete sin errores (sin red)."""
    res = subprocess.run([sys.executable, str(RAIZ / "src" / "scanner.py"), "--help"],
                         capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, res.stderr
    assert "--v5" in res.stdout


def test_recalcular_v5_guarda_cobertura_y_avisa_si_baja(monkeypatch, tmp_path, capsys):
    """Cobertura 4 de 10 miembros (< 85 %): v5_hoy.json la lleva y stderr avisa. Sin red."""
    from src import portfolio_v5 as pv
    fin = pd.Timestamp("2025-12-31")
    idx = pd.bdate_range("2004-01-01", fin)
    nombres = ["AAA", "BBB", "CCC", "DDD", "SPY"]
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, (len(idx), len(nombres))), axis=0))
    vol = np.full(close.shape, 5_000_000.0)
    precios = pd.concat({"Close": pd.DataFrame(close, index=idx, columns=nombres),
                         "Volume": pd.DataFrame(vol, index=idx, columns=nombres)}, axis=1)
    miembros = {pd.Timestamp("2000-01-03"): set(nombres) - {"SPY"} | {f"ZZZ{i}" for i in range(6)}}
    monkeypatch.setattr(pv, "cargar_miembros", lambda: miembros)
    monkeypatch.setattr(pv, "descargar_universo", lambda fecha_fin, miembros=None, **k: precios)
    monkeypatch.setattr(pv, "descargar_irx", lambda fecha_fin, **k: pd.Series(2.0, index=idx))

    scanner.recalcular_v5(fin, dir_datos=tmp_path)

    payload = json.loads((tmp_path / "v5_hoy.json").read_text(encoding="utf-8"))
    assert payload["cobertura"]["n_descargados"] == 4 and payload["cobertura"]["n_miembros"] == 10
    assert payload["cobertura"]["cobertura"] == pytest.approx(0.4)
    assert "AVISO V5" in capsys.readouterr().err
