"""Presentación del Terminal Quant: tema, componentes HTML y estilo de gráficos.

Solo presentación, sin lógica quant. Streamlit se importa dentro de las funciones que pintan,
así `badge` y `layout_plotly` se pueden probar sin Streamlit instalado.

Convención: aplicar_tema, ticker_tape y kpi_card PINTAN en la app; badge y punto_live
DEVUELVEN HTML (str) para que la app lo componga.
"""
from __future__ import annotations

import html
import math
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RUTA_CSS = RAIZ / "assets" / "style.css"

# Paleta (docs/CONTRATO.md)
BG = "#0B0E14"
PANEL = "#131722"
PANEL2 = "#1C212C"
BORDE = "#2A2E39"
TEXTO = "#D1D4DC"
TEXTO_SEC = "#787B86"
ACENTO = "#2962FF"
AMBAR = "#FFA028"
ALCISTA = "#26A69A"
BAJISTA = "#EF5350"


def _st():
    """Importa streamlit solo cuando se pinta algo."""
    import streamlit as st
    return st


def _rgba(color_hex: str, alfa: float) -> str:
    """Convierte #RRGGBB a rgba(r,g,b,alfa)."""
    h = color_hex.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alfa})"


def _es_nan(valor) -> bool:
    try:
        return math.isnan(float(valor))
    except (TypeError, ValueError):
        return True


def aplicar_tema() -> None:
    """Inyecta assets/style.css (fuentes, fondo, animaciones). Degrada con aviso si falta."""
    st = _st()
    try:
        css = RUTA_CSS.read_text(encoding="utf-8")
    except OSError:
        st.warning("No se encontró assets/style.css: se usa el tema base de Streamlit.")
        return
    # Sin líneas en blanco: en markdown un bloque HTML termina en la primera línea vacía.
    css_limpio = "\n".join(linea for linea in css.splitlines() if linea.strip())
    st.markdown(f"<style>{css_limpio}</style>", unsafe_allow_html=True)


def ticker_tape(items: list[dict], animar: bool = False) -> None:
    """Cinta de precios (marquee CSS). items: [{'ticker', 'precio', 'cambio_pct'}].

    cambio_pct en tanto por cien (0.85 = +0.85 %). El contenido va duplicado (segunda copia
    aria-hidden) para el bucle -50 % del keyframe. En reduced-motion la copia se oculta y la
    cinta pasa a flex-wrap (style.css). animar=True solo en el primer render de la sesión.
    """
    st = _st()
    if not items:
        st.caption("Sin cotizaciones disponibles.")
        return
    segmentos = []
    for it in items:
        ticker = html.escape(str(it.get("ticker", "")))
        precio = it.get("precio")
        cambio = it.get("cambio_pct")
        txt_precio = "—" if _es_nan(precio) else f"{float(precio):,.2f}"
        if _es_nan(cambio):
            txt_cambio = '<span class="qt-neu">—</span>'
        else:
            clase = "qt-up" if float(cambio) >= 0 else "qt-down"
            txt_cambio = f'<span class="{clase}">{float(cambio):+.2f}%</span>'
        segmentos.append(
            f'<span class="qt-tape-item"><b>{ticker}</b>&nbsp;{txt_precio}&nbsp;{txt_cambio}</span>'
        )
    bloque = "".join(segmentos)
    clase_tape = "qt-tape qt-entrada" if animar else "qt-tape"
    st.markdown(
        f'<div class="{clase_tape}"><div class="qt-tape-track">'
        f'<div class="qt-tape-seg">{bloque}</div>'
        f'<div class="qt-tape-seg qt-tape-dup" aria-hidden="true">{bloque}</div>'
        f"</div></div>",
        unsafe_allow_html=True,
    )


def badge(senal) -> str:
    """Pill HTML de la señal: COMPRA (>0), VENTA (<0), NEUTRAL (0), NO ELEGIBLE (NaN).

    El fondo es el color al 15 %.
    """
    if _es_nan(senal):
        texto, color = "NO ELEGIBLE", AMBAR
    elif float(senal) > 0:
        texto, color = "COMPRA", ALCISTA
    elif float(senal) < 0:
        texto, color = "VENTA", BAJISTA
    else:
        texto, color = "NEUTRAL", TEXTO_SEC
    return (
        f'<span class="qt-badge" style="background:{_rgba(color, 0.15)};color:{color};'
        f'border:1px solid {_rgba(color, 0.35)}">{texto}</span>'
    )


TONOS_KPI = {"alcista": "qt-up", "bajista": "qt-down", "neutral": "qt-neu"}


def kpi_card(titulo, valor, delta=None, tono: str = "neutral") -> None:
    """Tarjeta KPI estilo glass. delta: texto (se escapa). tono: 'alcista' | 'bajista' | 'neutral'.

    El tono lo decide el llamador (p. ej. signo de estrategia − B&H); no se infiere del texto.
    """
    st = _st()
    if tono not in TONOS_KPI:
        raise ValueError(f"tono de KPI no válido: {tono!r} (usar 'alcista', 'bajista' o 'neutral')")
    bloque_delta = ""
    if delta is not None:
        bloque_delta = f'<div class="qt-kpi-d {TONOS_KPI[tono]}">{html.escape(str(delta))}</div>'
    st.markdown(
        f'<div class="qt-kpi"><div class="qt-kpi-t">{html.escape(str(titulo))}</div>'
        f'<div class="qt-kpi-v">{html.escape(str(valor))}</div>{bloque_delta}</div>',
        unsafe_allow_html=True,
    )


def punto_live() -> str:
    """Indicador LIVE con punto pulsante (pulso de 1.5 s en style.css)."""
    return '<span class="qt-live"><span class="qt-live-dot"></span>LIVE</span>'


def layout_plotly(fig):
    """Aplica el estilo terminal a una figura Plotly (fondo #131722, rejilla #2A2E39)."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor=PANEL,
        plot_bgcolor=PANEL,
        font=dict(family="Inter, sans-serif", color=TEXTO, size=12),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
        margin=dict(l=10, r=10, t=40, b=10),
        hoverlabel=dict(bgcolor=PANEL2, bordercolor=BORDE),
    )
    fig.update_xaxes(gridcolor=BORDE, zerolinecolor=BORDE, linecolor=BORDE)
    fig.update_yaxes(gridcolor=BORDE, zerolinecolor=BORDE, linecolor=BORDE)
    return fig
