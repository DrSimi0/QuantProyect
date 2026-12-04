"""Tests de src/portfolio_v5.py con datos sintéticos inyectados (sin red)."""
import numpy as np
import pandas as pd
import pytest

from src import portfolio_v5 as pv

ACCIONES = [f"A{i}" for i in range(1, 9)]
MIEMBROS_FIJOS = {pd.Timestamp("2009-12-31"): set(ACCIONES + ["LOWV"])}  # LOWV: volumen bajo; NOMIEM: no miembro
VENTANA_TEST = 60


def _precios(n=500, deriva_spy=0.001, seed=1):
    """Precios MultiIndex (Close|Volume, ticker) con SPY. NOMIEM tiene volumen pero no es miembro."""
    rng = np.random.default_rng(seed)
    fechas = pd.bdate_range("2010-01-04", periods=n)
    tickers = ACCIONES + ["LOWV", "NOMIEM"]
    close = {t: 50 * np.exp(np.cumsum(rng.normal(0.0005, 0.015, n))) for t in tickers}
    close["SPY"] = 100 * np.exp(np.cumsum(rng.normal(deriva_spy, 0.01, n)))
    c = pd.DataFrame(close, index=fechas)
    v = pd.DataFrame({t: 2_000_000.0 for t in c.columns}, index=fechas)
    v["LOWV"] = 100_000.0
    return pd.concat({"Close": c, "Volume": v}, axis=1)


def _irx(precios):
    return pd.Series(2.0, index=precios.index)  # 2 % anual constante


def _cartera(precios, ini_idx=120, fin_idx=400, **kw):
    fechas = precios.index
    return pv.construir_cartera(fechas[ini_idx], fechas[fin_idx], ventana=VENTANA_TEST,
                                precios=precios, irx=_irx(precios), miembros=MIEMBROS_FIJOS, **kw)


# ---------- causalidad ----------
def test_no_lookahead_datos_posteriores_no_cambian_resultado():
    precios = _precios()
    fin = precios.index[400]
    futuro = precios.index > fin
    precios_mod = precios.copy()
    precios_mod.loc[futuro] = precios_mod.loc[futuro] * 3.0   # datos posteriores alterados
    irx_mod = _irx(precios).copy()
    irx_mod[irx_mod.index > fin] = 15.0

    base = _cartera(precios)
    otro = pv.construir_cartera(precios.index[120], fin, ventana=VENTANA_TEST, precios=precios_mod,
                                irx=irx_mod, miembros=MIEMBROS_FIJOS)
    pd.testing.assert_series_equal(base["nav"], otro["nav"])
    pd.testing.assert_frame_equal(base["holdings"], otro["holdings"])
    pd.testing.assert_frame_equal(base["trades"], otro["trades"])
    assert base["nav"].index.max() <= fin
    assert base["holdings"]["fecha"].max() <= fin


def test_evalua_solo_en_ventana_pedida():
    precios = _precios()
    r = _cartera(precios, ini_idx=120, fin_idx=400)
    assert r["nav"].index.min() >= precios.index[120]
    assert r["nav"].index.max() <= precios.index[400]
    assert r["bh_spy"].index.equals(r["nav"].index)


def test_nav_empieza_en_primera_ejecucion_sin_tramo_previo():
    """Antes de la primera ejecución no hay cartera ni retornos evaluados (como el notebook)."""
    precios = _precios(deriva_spy=0.001)
    r = _cartera(precios, ini_idx=120, fin_idx=400)
    primera = r["holdings"]["fecha"].min()
    assert r["nav"].index.min() == primera
    assert r["nav"].index.min() > precios.index[120]     # el tramo previo se descarta
    assert r["nav"].iloc[0] <= pv.CAPITAL                 # tras pagar el coste de compra
    assert r["bh_spy"].index.equals(r["nav"].index)       # SPY con las mismas fechas
    assert r["nav"].pct_change().dropna().notna().all()


# ---------- régimen ----------
def test_regimen_bajista_pone_efectivo_y_rinde_tbill():
    precios = _precios(deriva_spy=-0.003)               # SPY por debajo de su SMA200
    r = _cartera(precios)
    h = r["holdings"]
    assert len(h) > 0
    assert (h["regimen"] == "BAJISTA").all()
    assert (h["peso"] == 0).all()
    assert len(r["trades"]) == 0
    # Sin posiciones, el NAV crece exactamente al T-Bill diario tras la primera ejecución
    inicio = h["fecha"].min()
    nav = r["nav"]
    rend = nav.pct_change().loc[nav.index > inicio]
    esperado = r["rf_dia"].reindex(rend.index)
    np.testing.assert_allclose(rend.values, esperado.values, rtol=1e-9, atol=1e-12)


# ---------- pesos ----------
def test_pesos_no_negativos_y_suman_como_mucho_uno():
    r = _cartera(_precios(deriva_spy=0.001))
    h = r["holdings"]
    assert (h["peso"] >= 0).all()
    sumas = h.groupby("fecha")["peso"].sum()
    assert (sumas <= 1 + 1e-9).all()
    assert (sumas >= 0).all()
    invertidos = sumas[sumas > 0]
    assert np.allclose(invertidos.values, 1.0, atol=1e-6)


def test_universo_excluye_volumen_bajo_y_no_miembros():
    r = _cartera(_precios(deriva_spy=0.001))
    tickers = set(r["holdings"]["ticker"])
    assert "LOWV" not in tickers
    assert "NOMIEM" not in tickers


# ---------- acciones enteras y costes ----------
def test_acciones_enteras_y_no_negativas():
    r = _cartera(_precios(deriva_spy=0.001))
    t = r["trades"]
    assert len(t) > 0
    assert pd.api.types.is_integer_dtype(t["acciones_despues"])
    assert (t["acciones_despues"] >= 0).all()
    assert (t["acciones_antes"] >= 0).all()


def test_costo_de_compra_exacto_con_precios_planos():
    fechas = pd.bdate_range("2012-01-02", periods=60)
    close = pd.DataFrame({"A": 50.0, "B": 50.0}, index=fechas)
    rf = pd.Series(0.0, index=fechas)
    evento = {"fecha": fechas[5], "top": ["A", "B"], "pesos": np.array([0.5, 0.5]),
              "universo": ["A", "B"], "regimen": "ALCISTA"}
    nav, holdings, trades = pv._simular([evento], close, fechas, rf, pv.CAPITAL, pv.COSTO)
    # Acciones = floor(100000 * 0.5 * (1 - 2*0.001) / 50) = 998 de cada una
    assert list(trades["acciones_despues"]) == [998, 998]
    compra = 998 * 50 * 2                       # importe operado
    esperado = pv.CAPITAL - pv.COSTO * compra   # efectivo restante + posición valorada a precio plano
    assert nav.iloc[-1] == pytest.approx(esperado)


# ---------- posicion_activo ----------
def test_posicion_activo_nan_fuera_del_universo(tmp_path):
    r = _cartera(_precios(deriva_spy=0.001))
    ruta = tmp_path / "holdings.csv"
    pv.escribir_holdings(r["holdings"], path=str(ruta))
    df = pd.DataFrame({"Close": range(len(r["nav"]))}, index=r["nav"].index)
    fuera = pv.posicion_activo(df, "NOMIEM", ruta=str(ruta))
    assert fuera.isna().all()
    assert fuera.index.equals(df.index)
    dentro = pv.posicion_activo(df, "A1", ruta=str(ruta))
    assert dentro.notna().all()
    assert set(dentro.unique()) <= {0.0, 1.0}


def test_posicion_activo_nan_si_no_existe_archivo(tmp_path):
    df = pd.DataFrame({"Close": [1.0, 2.0]}, index=pd.bdate_range("2020-01-01", periods=2))
    res = pv.posicion_activo(df, "A1", ruta=str(tmp_path / "no_existe.csv"))
    assert res.isna().all()


# ---------- señal de hoy, miembros y determinismo ----------
def test_miembros_antes_del_primer_dato_es_vacio():
    en = pv._crear_miembros_en({pd.Timestamp("2015-01-01"): {"X"}})
    assert en(pd.Timestamp("2014-12-31")) == set()
    assert en(pd.Timestamp("2016-01-01")) == {"X"}


def test_cartera_hoy_devuelve_regimen_y_top():
    precios = _precios(deriva_spy=0.001)
    hoy = pv.cartera_hoy(precios=precios, irx=_irx(precios), miembros=MIEMBROS_FIJOS, ventana=VENTANA_TEST)
    assert hoy["regimen"] in {"ALCISTA", "BAJISTA"}
    assert list(hoy["top"].columns) == ["ticker", "score", "peso"]
    assert len(hoy["top"]) == pv.TOP_N
    assert hoy["top"]["peso"].sum() == pytest.approx(1.0, abs=1e-6)


def test_p_valor_aleatorias_formula_k_mas_uno():
    azar = np.array([0.01, 0.02, 0.03, 0.04])
    k, p = pv._p_valor_aleatorias(azar, 0.025)           # 0.03 y 0.04 son >= 0.025
    assert k == 2
    assert p == pytest.approx(3 / 5)                     # (k+1)/(n+1)
    # Distinto de 1 - percentil del notebook (que daría 0.5 aquí)
    assert p != pytest.approx(1 - float((azar < 0.025).mean()))


def test_p_valor_aleatorias_nunca_cero():
    azar = np.array([0.01, 0.02, 0.03, 0.04])
    k, p = pv._p_valor_aleatorias(azar, 10.0)            # ninguna aleatoria la supera
    assert k == 0
    assert p == pytest.approx(1 / 5) and p > 0
    assert pv._p_valor_aleatorias(azar, -10.0)[1] == pytest.approx(1.0)


def test_ic_spearman_usa_precio_ffill_en_la_fecha_final():
    """Un precio ausente en la fecha final no debe eliminar el valor: se usa el ffill (como _simular)."""
    precios = _precios(deriva_spy=0.001)
    r = _cartera(precios)
    assert len(r["senales"]) >= 2
    fechas = precios.index
    a = fechas.get_loc(r["senales"][0]["fecha"]) + 1
    b = fechas.get_loc(r["senales"][1]["fecha"]) + 1
    t = r["senales"][0]["top"][0]
    con_hueco = precios.copy()
    con_hueco.loc[fechas[b], ("Close", t)] = np.nan
    ffill_manual = precios.copy()
    ffill_manual.loc[fechas[b], ("Close", t)] = precios.loc[fechas[b - 1], ("Close", t)]
    ic_hueco = pv.robustez_v5(r, con_hueco, n_azar=5, n_boot=5, seed=1)["ic_spearman"]["detalle"]
    ic_ffill = pv.robustez_v5(r, ffill_manual, n_azar=5, n_boot=5, seed=1)["ic_spearman"]["detalle"]
    pd.testing.assert_frame_equal(ic_hueco, ic_ffill)
    assert a < b


def test_robustez_determinista_con_seed():
    precios = _precios(deriva_spy=0.001)
    r = _cartera(precios)
    a = pv.robustez_v5(r, precios, n_azar=20, n_boot=20, seed=42)
    b = pv.robustez_v5(r, precios, n_azar=20, n_boot=20, seed=42)
    assert a["p_valor_aleatorias"] == b["p_valor_aleatorias"]
    assert a["bootstrap"] == b["bootstrap"]
    pd.testing.assert_frame_equal(a["ic_spearman"]["detalle"], b["ic_spearman"]["detalle"])
    assert 0.0 <= a["p_valor_aleatorias"]["p_valor"] <= 1.0


# ==========================================
# Descarga por lotes: reintentos, caché IS, diagnóstico (sin red)
# ==========================================
import yfinance  # noqa: E402
from yfinance.exceptions import YFRateLimitError  # noqa: E402

FIN_IS = pd.Timestamp("2019-12-31")


def _bloque_falso(tickers, start, end):
    """Bloque como yf.download: columnas MultiIndex (campo, ticker), cierre 100 en días hábiles."""
    fechas = pd.bdate_range(start, pd.Timestamp(end) - pd.Timedelta(days=1))
    cols = pd.MultiIndex.from_product([["Close", "Volume"], list(tickers)])
    return pd.DataFrame(100.0, index=fechas, columns=cols)


class FakeYF:
    """Sustituto de yfinance.download.

    fallos: las primeras N llamadas lanzan YFRateLimitError.
    ausentes: tickers que Yahoo no devuelve en ninguna llamada (ticker sin filas).
    ausentes_en_lotes: tickers que faltan solo en llamadas con más de un ticker (lote correcto sin ese ticker).
    fallos_individual: las primeras N llamadas de un solo ticker lanzan YFRateLimitError.
    error_siempre: cualquier llamada que los incluya lanza rate-limit.
    error_solo_en_lotes: toda llamada con más de un ticker lanza rate-limit.
    """

    def __init__(self, fallos=0, ausentes=(), error_siempre=(), error_solo_en_lotes=False,
                 ausentes_en_lotes=(), fallos_individual=0):
        self.fallos, self.ausentes = fallos, set(ausentes)
        self.ausentes_en_lotes, self.fallos_individual = set(ausentes_en_lotes), fallos_individual
        self.error_siempre, self.error_solo_en_lotes = set(error_siempre), error_solo_en_lotes
        self.llamadas = []

    def __call__(self, tickers, start=None, end=None, **kwargs):
        tickers = list(tickers)
        self.llamadas.append(tickers)
        if self.fallos > 0:
            self.fallos -= 1
            raise YFRateLimitError()
        if len(tickers) == 1 and self.fallos_individual > 0:
            self.fallos_individual -= 1
            raise YFRateLimitError()
        if (self.error_siempre & set(tickers)) or (self.error_solo_en_lotes and len(tickers) > 1):
            raise YFRateLimitError()
        ausentes = self.ausentes | (self.ausentes_en_lotes if len(tickers) > 1 else set())
        vivos = [t for t in tickers if t not in ausentes]
        if not vivos:
            return pd.DataFrame()
        return _bloque_falso(vivos, start, end)


@pytest.fixture
def red(monkeypatch):
    """Reloj virtual: sleep avanza el reloj y queda registrado. Sin esperas reales."""
    reloj = {"t": 1000.0, "esperas": []}

    def dormir(s):
        reloj["esperas"].append(s)
        reloj["t"] += s

    monkeypatch.setattr(pv, "_sleep", dormir)
    monkeypatch.setattr(pv, "_ahora", lambda: reloj["t"])
    return reloj


def _miembros(*tickers):
    return {pd.Timestamp("2000-01-03"): set(tickers)}


def test_reintenta_tras_rate_limit_con_backoff(red, monkeypatch, tmp_path):
    fake = FakeYF(fallos=2)
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    precios = pv.descargar_universo(FIN_IS, miembros=_miembros("AAA", "BBB"), diag=diag, carpeta_cache=tmp_path)
    assert len(fake.llamadas) == 3                       # 2 fallos + 1 éxito
    assert red["esperas"] == [5.0, 10.0]                 # backoff exponencial, sin pausa previa
    assert set(precios["Close"].columns) == {"AAA", "BBB", "SPY"}
    assert diag["sin_datos"] == [] and diag["fallidos"] == []


def test_lote_fallido_pasa_a_reintento_individual_y_marca_fallido(red, monkeypatch, tmp_path):
    fake = FakeYF(error_siempre=["BAD"], error_solo_en_lotes=True)
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    precios = pv.descargar_universo(FIN_IS, miembros=_miembros("GOOD", "BAD"), diag=diag, carpeta_cache=tmp_path)
    # lote [BAD, GOOD, SPY]: 6 intentos; luego BAD (6 intentos), GOOD y SPY (1 cada uno)
    assert len(fake.llamadas) == 14
    assert diag["fallidos"] == ["BAD"]
    assert diag["motivos"]["BAD"].startswith("YFRateLimitError")
    assert "GOOD" in precios["Close"].columns and "BAD" not in precios["Close"].columns
    # solo esperas de backoff (5..80) o pausas de lote (2..4): nada fuera de eso
    assert all(s in (5.0, 10.0, 20.0, 40.0, 80.0) or 2.0 <= s <= 4.0 for s in red["esperas"])


def test_ticker_ausente_en_lote_correcto_se_reintenta_individualmente(red, monkeypatch, tmp_path):
    fake = FakeYF(ausentes_en_lotes=["OLD"])            # el lote [NEW, OLD, SPY] vuelve OK sin OLD
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    precios = pv.descargar_universo(FIN_IS, miembros=_miembros("NEW", "OLD"), diag=diag, carpeta_cache=tmp_path)
    assert fake.llamadas == [["NEW", "OLD", "SPY"], ["OLD"]]   # una llamada de lote + reintento individual
    assert "OLD" in precios["Close"].columns                   # la individual sí trae datos
    assert diag["sin_datos"] == [] and diag["fallidos"] == []
    assert 2.0 <= red["esperas"][0] <= 4.0                     # pausa antes del reintento individual


def test_ticker_ausente_tambien_en_individual_es_sin_datos_confirmado(red, monkeypatch, tmp_path):
    fake = FakeYF(ausentes=["OLD"])                     # vacío en el lote y en la descarga individual
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    pv.descargar_universo(FIN_IS, miembros=_miembros("NEW", "OLD"), diag=diag, carpeta_cache=tmp_path)
    assert len(fake.llamadas) == 1 + 2                  # lote 1 + individual y su confirmación
    assert fake.llamadas[1:] == [["OLD"]] * 2
    assert 2.0 <= red["esperas"][0] <= 4.0              # pausa antes de la individual
    assert 1.0 <= red["esperas"][1] <= 2.0              # pausa corta de confirmación, sin backoff
    assert len(red["esperas"]) == 2
    assert diag["sin_datos"] == ["OLD"] and diag["fallidos"] == []


def test_300_vacios_sin_excepcion_no_activan_backoff(monkeypatch, tmp_path):
    """Deslistados: 300 tickers vacíos sin excepción se clasifican sin backoff (solo pausas cortas)."""
    reloj = {"t": 1000.0}
    esperas = []

    def dormir(s):
        esperas.append(s)
        reloj["t"] += s

    monkeypatch.setattr(pv, "_ahora", lambda: reloj["t"])
    monkeypatch.setattr(pv.time, "sleep", dormir)       # _sleep llama a time.sleep en cada uso
    tickers = [f"D{i:03d}" for i in range(300)]
    fake = FakeYF(ausentes=tickers)
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    pv.descargar_universo(FIN_IS, miembros=_miembros(*tickers), diag=diag, carpeta_cache=tmp_path)
    backoff = sum(s for s in esperas if s >= pv.BACKOFF_BASE_S)   # cualquier espera de backoff
    assert backoff < 1.0
    assert len(diag["sin_datos"]) == 300 and diag["fallidos"] == []
    assert not diag["tiempo_agotado"]
    assert len(fake.llamadas) == 8 + 2 * 300            # 8 lotes + 2 intentos individuales por ticker
    assert max(esperas) <= 4.0                          # solo pausas de lote, individual y confirmación


def test_rate_limit_persistente_en_individual_es_fallido_no_sin_datos(red, monkeypatch, tmp_path):
    fake = FakeYF(ausentes_en_lotes=["OLD"], fallos_individual=100)
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    pv.descargar_universo(FIN_IS, miembros=_miembros("NEW", "OLD"), diag=diag, carpeta_cache=tmp_path)
    assert len(fake.llamadas) == 1 + 6
    assert diag["fallidos"] == ["OLD"] and diag["sin_datos"] == []
    assert diag["motivos"]["OLD"].startswith("YFRateLimitError")


def test_rate_limit_intermedio_y_luego_vacio_sigue_siendo_fallido(red, monkeypatch, tmp_path):
    """Un error de rate-limit en cualquier intento impide clasificar como sin datos aunque el último vacíe."""
    fake = FakeYF(ausentes=["OLD"], fallos_individual=1)
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    pv.descargar_universo(FIN_IS, miembros=_miembros("NEW", "OLD"), diag=diag, carpeta_cache=tmp_path)
    assert diag["fallidos"] == ["OLD"] and diag["sin_datos"] == []


def test_lotes_de_40_con_pausa_entre_lotes(red, monkeypatch, tmp_path):
    fake = FakeYF()
    monkeypatch.setattr(yfinance, "download", fake)
    miembros = _miembros(*[f"T{i:03d}" for i in range(85)])   # 85 + SPY = 86 tickers
    pv.descargar_universo(FIN_IS, miembros=miembros, carpeta_cache=tmp_path)
    assert [len(lote) for lote in fake.llamadas] == [40, 40, 6]
    assert len(red["esperas"]) == 2 and all(2.0 <= s <= 4.0 for s in red["esperas"])


def test_cache_is_se_reutiliza_en_la_segunda_llamada(red, monkeypatch, tmp_path):
    fake = FakeYF()
    monkeypatch.setattr(yfinance, "download", fake)
    miembros = _miembros("AAA", "BBB")
    p1 = pv.descargar_universo(FIN_IS, miembros=miembros, carpeta_cache=tmp_path)
    n1 = len(fake.llamadas)
    diag = {}
    p2 = pv.descargar_universo(FIN_IS, miembros=miembros, diag=diag, carpeta_cache=tmp_path)
    assert len(fake.llamadas) == n1                       # ninguna llamada nueva
    assert sorted(diag["desde_cache"]) == ["AAA", "BBB", "SPY"]
    pd.testing.assert_frame_equal(p1.sort_index(axis=1), p2.sort_index(axis=1),
                                  check_freq=False, check_names=False)
    nombres = sorted(p.name for p in tmp_path.iterdir())
    assert len(nombres) == 3 and all(n.endswith("_2019-12-31.csv.gz") for n in nombres)


def test_no_cachea_descargas_con_fin_posterior_a_2019(red, monkeypatch, tmp_path):
    fake = FakeYF()
    monkeypatch.setattr(yfinance, "download", fake)
    miembros = _miembros("AAA")
    pv.descargar_universo("2023-06-30", miembros=miembros, carpeta_cache=tmp_path)
    pv.descargar_universo("2023-06-30", miembros=miembros, carpeta_cache=tmp_path)
    assert list(tmp_path.iterdir()) == []                 # nada en disco
    assert len(fake.llamadas) == 2                        # cada corrida LIVE descarga de nuevo
    fila = pd.DataFrame({"Close": [1.0], "Volume": [1.0]}, index=[pd.Timestamp("2023-06-30")])
    with pytest.raises(ValueError):
        pv._guardar_cache(tmp_path, "AAA", "1993-12-31", "2023-06-30", fila)


def test_irx_reintenta_y_se_cachea(red, monkeypatch, tmp_path):
    fake = FakeYF(fallos=1)
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    s = pv.descargar_irx(FIN_IS, diag=diag, carpeta_cache=tmp_path)
    assert len(s) > 0 and s.index.max() <= FIN_IS
    assert red["esperas"][:1] == [5.0]
    n = len(fake.llamadas)
    s2 = pv.descargar_irx(FIN_IS, carpeta_cache=tmp_path)
    assert len(fake.llamadas) == n and len(s2) == len(s)


def test_tiempo_maximo_termina_sin_bucles(red, monkeypatch, tmp_path):
    fake = FakeYF(error_siempre=["AAA", "BBB"])
    monkeypatch.setattr(yfinance, "download", fake)
    diag = {}
    pv.descargar_universo(FIN_IS, miembros=_miembros("AAA", "BBB"), diag=diag,
                          tiempo_max_s=200, carpeta_cache=tmp_path)
    assert diag["tiempo_agotado"] is True
    assert set(diag["fallidos"]) == {"AAA", "BBB", "SPY"}
    assert len(fake.llamadas) < 20


def test_resumen_cobertura_excluye_sin_datos_confirmados(monkeypatch):
    miembros = _miembros("A1", "A2", "A3", "A4")
    precios = _bloque_falso(["A1", "A2"], "2019-01-01", "2020-01-01")
    precios = pd.concat({"Close": precios["Close"], "Volume": precios["Volume"]}, axis=1)
    cob = pv.resumen_cobertura(precios, miembros, pv.inicio_descarga(FIN_IS), FIN_IS,
                               descarga={"sin_datos": ["A4"]}, irx=pd.Series([2.0]))
    # universo 4 (A1..A4); A4 sin datos confirmado -> historia esperada 3; descargados 2
    assert cob["n_descargados"] == 2 and cob["n_sin_datos"] == 1 and cob["n_fallidos"] == 1
    assert cob["cobertura_total"] == pytest.approx(2 / 4)
    assert cob["cobertura_efectiva"] == pytest.approx(2 / 3)
    assert cob["cobertura"] == pytest.approx(2 / 3)          # alias de la efectiva (scanner.py)
    assert cob["sin_datos"] == ["A4"]
    assert cob["spy_descargado"] is False and not pv.descarga_valida(cob)


def _precios_con(tickers):
    precios = _bloque_falso(list(tickers) + ["SPY"], "2019-01-01", "2020-01-01")
    return pd.concat({"Close": precios["Close"], "Volume": precios["Volume"]}, axis=1)


def test_sin_datos_confirmados_no_penalizan_efectiva_pero_si_total(monkeypatch):
    tickers = [f"M{i:02d}" for i in range(20)]
    precios = _precios_con(tickers[:17])
    descarga = {"sin_datos": tickers[17:]}                   # 3 deslistadas confirmadas
    cob = pv.resumen_cobertura(precios, _miembros(*tickers), pv.inicio_descarga(FIN_IS), FIN_IS,
                               descarga=descarga, irx=pd.Series([2.0]))
    assert cob["cobertura_total"] == pytest.approx(17 / 20)  # 85 %
    assert cob["cobertura_efectiva"] == pytest.approx(1.0)
    assert cob["n_fallidos"] == 0 and cob["sin_datos"] == tickers[17:]
    assert pv.descarga_valida(cob)


def test_fallidos_por_encima_del_5_por_ciento_invalidan_aunque_la_efectiva_pase(monkeypatch):
    tickers = [f"M{i:02d}" for i in range(20)]
    precios = _precios_con(tickers[:15])
    descarga = {"sin_datos": tickers[15:18]}                 # 3 confirmadas; M18 y M19 fallidos (2/20 = 10 %)
    cob = pv.resumen_cobertura(precios, _miembros(*tickers), pv.inicio_descarga(FIN_IS), FIN_IS,
                               descarga=descarga, irx=pd.Series([2.0]))
    assert cob["cobertura_efectiva"] == pytest.approx(15 / 17) and cob["n_fallidos"] == 2
    assert not pv.descarga_valida(cob)
    assert any("fallidos" in m for m in pv.motivos_descarga_invalida(cob))


def _cob(**kw):
    base = {"cobertura_efectiva": 1.0, "cobertura_total": 1.0, "umbral": 0.85, "n_miembros": 100,
            "n_fallidos": 0, "umbral_fallidos": 0.05, "spy_descargado": True, "irx_descargado": True}
    base.update(kw)
    return base


def test_umbral_efectiva_85_exacto_valido_y_por_debajo_invalido():
    assert pv.motivos_descarga_invalida(_cob(cobertura_efectiva=0.85)) == []
    assert pv.descarga_valida(_cob(cobertura_efectiva=0.85))
    m = pv.motivos_descarga_invalida(_cob(cobertura_efectiva=0.8499))
    assert len(m) == 1 and "efectiva" in m[0]


def test_umbral_fallidos_5_por_ciento_exacto_valido_y_por_encima_invalido():
    assert pv.motivos_descarga_invalida(_cob(n_fallidos=5)) == []          # 5 de 100 = 5 %: no aborta
    m = pv.motivos_descarga_invalida(_cob(n_fallidos=6))                  # 6 % > 5 %
    assert len(m) == 1 and "fallidos" in m[0]
    assert not pv.descarga_valida(_cob(n_fallidos=6))


def test_sin_spy_o_irx_invalida_la_descarga():
    assert "SPY sin datos" in pv.motivos_descarga_invalida(_cob(spy_descargado=False))
    assert "^IRX sin datos" in pv.motivos_descarga_invalida(_cob(irx_descargado=False))
