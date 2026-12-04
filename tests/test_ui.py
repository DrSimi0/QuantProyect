"""Tests de src/ui.py: componentes puros (no requieren Streamlit ni red)."""
import importlib.util
import math
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src import ui  # noqa: E402


def test_badge_senales():
    assert "COMPRA" in ui.badge(1.0)
    assert "VENTA" in ui.badge(-1.0)
    assert "NEUTRAL" in ui.badge(0.0)
    assert "NO ELEGIBLE" in ui.badge(math.nan)


def test_badge_fondo_al_15_por_ciento():
    html = ui.badge(1.0)
    assert "rgba(38,166,154,0.15)" in html  # alcista #26A69A al 15 %
    assert "#26A69A" in html


def test_badge_acepta_none_como_no_elegible():
    assert "NO ELEGIBLE" in ui.badge(None)


def test_punto_live_tiene_clase_pulso():
    assert "qt-live-dot" in ui.punto_live()


def test_rgba_convierte_hex():
    assert ui._rgba("#2962FF", 0.5) == "rgba(41,98,255,0.5)"


def test_layout_plotly_aplica_paleta():
    if importlib.util.find_spec("plotly") is None:
        return  # Python sin plotly (p. ej. el del sistema): se omite
    import plotly.graph_objects as go
    fig = ui.layout_plotly(go.Figure())
    assert fig.layout.paper_bgcolor == ui.PANEL
    assert fig.layout.plot_bgcolor == ui.PANEL
    assert fig.layout.xaxis.gridcolor == ui.BORDE


if __name__ == "__main__":
    for nombre, fn in list(globals().items()):
        if nombre.startswith("test_") and callable(fn):
            fn()
            print("OK", nombre)
