"""Smoke test de app.py con streamlit.testing.v1.AppTest y datos sintéticos (sin red).

Funciones planas (sin fixtures) para poder ejecutarlas con pytest o con:
    vrnv\\Scripts\\python.exe tests\\test_app_smoke.py
Si Streamlit no está instalado en el Python que ejecuta, el test se omite con un aviso.

La robustez se sustituye por un doble con las mismas firmas cuando scipy no está instalado
(p. ej. vrnv): así el test de "solo con botón" no depende de scipy ni tarda minutos.
"""
import importlib.util
import sys
import types
import zlib
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import src  # noqa: E402  (paquete del núcleo; los parches apuntan a sus atributos)
from src import strategies  # noqa: E402

FIN_SINTETICO = "2026-12-04"
COLUMNAS = ["Open", "High", "Low", "Close", "Volume"]


def _sintetico(ticker: str) -> pd.DataFrame:
    """OHLCV diario de random walk determinista por ticker (semilla estable entre procesos)."""
    idx = pd.bdate_range("2005-01-03", FIN_SINTETICO)
    rng = np.random.default_rng(zlib.crc32(ticker.encode()))
    n = len(idx)
    cierre = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    apertura = cierre * (1 + rng.normal(0, 0.002, n))
    alto = np.maximum(apertura, cierre) * (1 + np.abs(rng.normal(0, 0.004, n)))
    bajo = np.minimum(apertura, cierre) * (1 - np.abs(rng.normal(0, 0.004, n)))
    return pd.DataFrame({"Open": apertura, "High": alto, "Low": bajo, "Close": cierre,
                         "Volume": rng.integers(1_000_000, 5_000_000, n).astype(float)}, index=idx)


def _descargar_falso(ticker, start=None, end=None, period=None):
    """Sustituto de src.data.descargar: respeta start y end (end exclusivo) como yfinance."""
    df = _sintetico(ticker)
    if start is not None:
        df = df[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df[df.index < pd.Timestamp(end)]
    return df.copy()


def _robustez_falsa() -> types.ModuleType:
    """Doble de src.robustness con las mismas firmas y valores fijos (ver docstring del módulo)."""
    mod = types.ModuleType("robustness_falso")
    mod.bootstrap_bloques = mock.Mock(side_effect=lambda ret, n=1000, bloque=21, seed=42: {
        "percentiles": {"sharpe": {"p5": -0.1, "p50": 0.0, "p95": 0.1}}})
    mod.permutacion = mock.Mock(side_effect=lambda df, posicion, n=500, seed=42, **kw: {"p_valor": 0.5})
    mod.walk_forward = mock.Mock(side_effect=lambda df, fn, params, n_folds=5, **kw: {"wfe": 0.6})
    mod.psr = mock.Mock(side_effect=lambda ret, sr_bench=0.0: 0.5)
    mod.dsr_detalle = mock.Mock(side_effect=lambda ret, k, var_sr=None: {
        "dsr": 0.5, "sr_star": 0.0, "aproximado": True})
    mod.veredicto = mock.Mock(side_effect=lambda res, aplica_wfe=True: ("NO_CONCLUYENTE", ["motivo de prueba"]))
    return mod


@contextmanager
def _app(descargar=None):
    """AppTest de app.py con la descarga parcheada durante todo el test (incluidos los at.run())."""
    from streamlit.testing.v1 import AppTest
    import streamlit as st

    st.cache_data.clear()  # cada test parte de cachés vacías
    with mock.patch("src.data.descargar", side_effect=descargar or _descargar_falso) as desc:
        yield AppTest.from_file(str(RAIZ / "app.py"), default_timeout=300), desc


def _sin_excepciones(at) -> None:
    assert not at.exception, [e.value for e in at.exception]


def _pulsar(at, boton_key: str) -> None:
    [b for b in at.button if b.key == boton_key][0].click()
    at.run()
    _sin_excepciones(at)


def _fijar(at, control_key: str, valor) -> None:
    [s for s in at.slider if s.key == control_key][0].set_value(valor)
    at.run()
    _sin_excepciones(at)


def _streamlit_disponible() -> bool:
    return importlib.util.find_spec("streamlit") is not None


def test_app_arranca_sin_excepciones():
    if not _streamlit_disponible():
        print("SKIP test_app_arranca_sin_excepciones: streamlit no instalado en este Python")
        return
    with _app() as (at, _):
        at.run()
        _sin_excepciones(at)
        etiquetas = [t.label for t in at.tabs]  # AppTest incluye también las pestañas anidadas
        for esperada in ["📈 Análisis Gráfico", "📋 Desglose Técnico", "⚙️ Evaluación y Backtesting"]:
            assert esperada in etiquetas, etiquetas
        assert not at.error, [e.value for e in at.error]
        assert at.session_state["K"] == 1
        # Ningún bloque debe caer en su aviso de error (salvo la falta de scipy, que es un aviso legítimo)
        fallos = [w.value for w in at.warning if ("no disponible" in w.value or "no calculada" in w.value)
                  and "scipy" not in w.value]
        assert not fallos, fallos


def test_app_congelar_y_val_sin_desbloqueo():
    if not _streamlit_disponible():
        print("SKIP test_app_congelar: streamlit no instalado en este Python")
        return
    with _app() as (at, _):
        at.run()
        _pulsar(at, "btn_congelar")
        assert at.session_state["congelado"] is not None
        assert at.session_state["congelado"]["K"] == 1
        assert not at.error, [e.value for e in at.error]
        textos = [i.value for i in at.info] + [w.value for w in at.warning]
        assert not any("UNLOCK" in t or "desbloqueo" in t.lower() for t in textos), textos
        assert any("Exploración educativa" in w.value for w in at.warning)
        assert any(s.disabled for s in at.slider), "los parámetros congelados deben ser no editables"


def test_cambio_tras_congelar_descongela_y_sube_k():
    if not _streamlit_disponible():
        print("SKIP test_cambio_tras_congelar: streamlit no instalado en este Python")
        return
    with _app() as (at, _):
        at.run()
        _pulsar(at, "btn_congelar")
        _fijar(at, "p_E1_adx_min", 30)
        assert at.session_state["congelado"] is None
        assert at.session_state["K"] == 2
        assert not at.error, [e.value for e in at.error]


def test_descarga_vacia_no_se_cachea():
    """Un DataFrame vacío lanza excepción dentro de la caché: aviso sin cachear; la siguiente vez descarga."""
    if not _streamlit_disponible():
        print("SKIP test_descarga_vacia_no_se_cachea: streamlit no instalado en este Python")
        return
    estado = {"vacio": True}

    def descargar(ticker, start=None, end=None, period=None):
        if estado["vacio"]:
            return pd.DataFrame(columns=COLUMNAS, dtype=float)  # contrato de src.data.descargar sin datos
        return _descargar_falso(ticker, start, end, period)

    with _app(descargar) as (at, desc):
        at.run()
        _sin_excepciones(at)
        avisos = [w.value for w in at.warning]
        assert any("No se pudieron cargar datos de SPY" in a for a in avisos), avisos
        llamadas_vacias = desc.call_count
        estado["vacio"] = False
        at.run()
        _sin_excepciones(at)
        avisos = [w.value for w in at.warning]
        assert not any("No se pudieron cargar datos" in a for a in avisos), avisos
        assert desc.call_count > llamadas_vacias, "el DataFrame vacío no debe quedar cacheado"
        assert at.session_state["K"] == 1


def test_estrategia_que_falla_no_tumba_a_las_demas():
    """E4 lanza excepción: aparece su aviso y E1 (y el resto) siguen mostrándose."""
    if not _streamlit_disponible():
        print("SKIP test_estrategia_que_falla: streamlit no instalado en este Python")
        return

    def boom(*args, **kwargs):
        raise RuntimeError("fallo de prueba")

    with mock.patch.dict(strategies.STRATEGIES["E4"], {"fn": boom}):
        with _app() as (at, _):
            at.run()
            [m for m in at.multiselect if m.key == "estrategias"][0].set_value(["E1", "E4"])
            at.run()
            _sin_excepciones(at)
            avisos = [w.value for w in at.warning]
            assert any("E4 no calculada" in a for a in avisos), avisos
            kpis = [m.value for m in at.markdown]
            assert any("**E1** ·" in k for k in kpis), "E1 debe seguir mostrándose"


def test_robustez_no_se_calcula_sin_boton():
    """La robustez solo se calcula al pulsar «▶ Calcular robustez»; sims acotado a 100–500."""
    if not _streamlit_disponible():
        print("SKIP test_robustez_no_se_calcula_sin_boton: streamlit no instalado en este Python")
        return
    fake = _robustez_falsa()
    with mock.patch.object(src, "robustness", fake, create=True):
        with _app() as (at, _):
            at.run()
            _sin_excepciones(at)
            assert not fake.bootstrap_bloques.called, "no debe calcularse sin botón"
            assert not fake.permutacion.called
            assert any("Robustez no calculada" in i.value for i in at.info), [i.value for i in at.info]
            slider = [s for s in at.slider if s.key == "sims_rob"][0]
            assert (slider.min, slider.max, slider.value) == (100, 500, 200), (slider.min, slider.max, slider.value)

            _pulsar(at, "btn_rob")
            assert fake.bootstrap_bloques.called, "el botón debe lanzar el cálculo"
            assert not any("Robustez no calculada" in i.value for i in at.info)
            llamadas = fake.bootstrap_bloques.call_count

            _fijar(at, "sims_rob", 150)  # otra firma: no recalcula, pide volver a pulsar
            assert fake.bootstrap_bloques.call_count == llamadas
            assert any("Robustez no calculada" in i.value for i in at.info)


def test_origen_recomendacion_ofrece_top5_y_panel():
    """Con data/v5_hoy.json: el origen «Recomendación» ofrece su Top-5 y el panel lo muestra con su aviso."""
    if not _streamlit_disponible():
        print("SKIP test_origen_recomendacion: streamlit no instalado en este Python")
        return
    import json
    hoy = json.loads((RAIZ / "data" / "v5_hoy.json").read_text(encoding="utf-8"))
    top = [r["ticker"] for r in hoy["top"]]
    with _app() as (at, _):
        at.run()
        assert [s.key for s in at.selectbox if s.key == "ticker_base"], "Tendencias por defecto"
        [r for r in at.radio if r.key == "origen_activo"][0].set_value(
            "Recomendación por análisis cuantitativo")
        at.run()
        _sin_excepciones(at)
        rec = [s for s in at.selectbox if s.key == "ticker_rec"][0]
        assert [o.split(" · ")[0] for o in rec.options] == top, (rec.options, top)  # etiqueta «TICKER · peso x%»
        textos = [m.value for m in at.markdown] + [i.value for i in at.info] + [c.value for c in at.caption]
        assert any("Recomendación por análisis cuantitativo" in t for t in textos)
        assert any("no es una señal de compra" in t for t in textos + [i.value for i in at.info])


def test_origen_recomendacion_sin_archivo_avisa_sin_fallar():
    """Sin data/v5_hoy.json: aviso en el grupo y la app sigue (usa Tendencias)."""
    if not _streamlit_disponible():
        print("SKIP test_origen_sin_archivo: streamlit no instalado en este Python")
        return
    from pathlib import Path as _Path
    original = _Path.is_file

    def sin_v5(self):
        if self.name == "v5_hoy.json":
            return False
        return original(self)

    with mock.patch.object(_Path, "is_file", sin_v5):
        with _app() as (at, _):
            at.run()
            [r for r in at.radio if r.key == "origen_activo"][0].set_value(
                "Recomendación por análisis cuantitativo")
            at.run()
            _sin_excepciones(at)
            assert any("Recomendación no disponible" in w.value for w in at.warning), [w.value for w in at.warning]
            assert [s.key for s in at.selectbox if s.key == "ticker_base"]


def test_v5_hoy_con_peso_null_cae_a_tendencias_sin_fallar():
    """data/v5_hoy.json con peso null: formato inesperado; la barra lateral cae a Tendencias con aviso."""
    if not _streamlit_disponible():
        print("SKIP test_v5_hoy_peso_null: streamlit no instalado en este Python")
        return
    import json
    import tempfile
    from pathlib import Path as _Path
    hoy = {"fecha": "2026-12-04", "regimen": "ALCISTA", "regimen_hoy": "ALCISTA",
           "top": [{"ticker": "AAPL", "peso": None, "score": 1.2}, {"ticker": "MSFT", "peso": 0.2, "score": 1.1}]}
    with tempfile.TemporaryDirectory() as tmp:  # equivalente a tmp_path, sin fixture (el módulo también corre como script)
        ruta = _Path(tmp) / "v5_hoy.json"
        ruta.write_text(json.dumps(hoy), encoding="utf-8")
        original_is_file, original_read_text = _Path.is_file, _Path.read_text

        def is_file(self):
            return original_is_file(ruta) if self.name == "v5_hoy.json" else original_is_file(self)

        def read_text(self, *args, **kwargs):
            if self.name == "v5_hoy.json":
                return original_read_text(ruta, *args, **kwargs)
            return original_read_text(self, *args, **kwargs)

        with mock.patch.object(_Path, "is_file", is_file), mock.patch.object(_Path, "read_text", read_text):
            with _app() as (at, _):
                at.run()
                [r for r in at.radio if r.key == "origen_activo"][0].set_value(
                    "Recomendación por análisis cuantitativo")
                at.run()
                _sin_excepciones(at)
                assert [s.key for s in at.selectbox if s.key == "ticker_base"], "debe caer a Tendencias"
                avisos = [w.value for w in at.warning]
                assert any("Recomendación no disponible" in w and "formato inesperado" in w for w in avisos), avisos


def test_app_no_registra_ensayos():
    """La app no registra nada: sin ledger, sin trials.jsonl, sin variables de entorno de registro."""
    codigo = (RAIZ / "app.py").read_text(encoding="utf-8")
    for prohibido in ("log_trial", "quantlab", "trials.jsonl", "QLAB_REGISTRO"):
        assert prohibido not in codigo, prohibido


if __name__ == "__main__":
    for nombre, fn in list(globals().items()):
        if nombre.startswith("test_") and callable(fn):
            fn()
            print("OK", nombre)
