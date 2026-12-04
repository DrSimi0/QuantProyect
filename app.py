"""QUANT TERMINAL: interfaz Streamlit del Terminal Quant (solo presentación).

La lógica quant vive en src/ (data, indicators, strategies, backtester, robustness).
Esta app compone resultados. Una descarga por ticker (desde 2005) se cachea y las particiones
se recortan en memoria (data.recortar). Indicadores y backtests se cachean por firma. La
robustez solo se calcula al pulsar su botón. Ningún bloque tumba la página ni una estrategia
tumba a las demás. Contrato: docs/CONTRATO.md (v1.1 a v1.3).

La app NO registra ensayos: K es solo de la sesión. Los resultados oficiales son los que
exporta scripts/run_caso.py (data/oficial/ o reports/ local, solo lectura).
"""
from __future__ import annotations

import html
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

# Debe ser la primera llamada de Streamlit de la página
st.set_page_config(page_title="QUANT TERMINAL", page_icon="📈", layout="wide")

RAIZ_REPO = Path(__file__).resolve().parent
RAIZ_PROYECTO = RAIZ_REPO                        # layout plano: reports/ (respaldo local) está en la raíz
if str(RAIZ_REPO) not in sys.path:
    sys.path.insert(0, str(RAIZ_REPO))

try:
    from src import backtester, config, data, indicators, strategies, ui
except Exception as exc:  # sin núcleo no hay terminal: aviso claro, sin traza
    st.error(f"No se pudo cargar el núcleo src/: {type(exc).__name__}: {exc}")
    st.stop()

try:
    from src import robustness
    ERROR_ROBUSTEZ = None
except Exception as exc:  # p. ej. scipy ausente: el resto de la app sigue funcionando
    robustness = None
    ERROR_ROBUSTEZ = f"{type(exc).__name__}: {exc}"

# ==========================================
# Constantes de presentación
# ==========================================
HORIZONTES = {"6 meses": 183, "1 año": 365, "2 años": 730, "5 años": 1826}
COLOR_ESTRATEGIA = {"E1": "#2962FF", "E2": "#FFA028", "E3": "#AB47BC", "E4": "#26C6DA"}
RUTA_V5_HOY = RAIZ_REPO / "data" / "v5_hoy.json"   # recomendación cuantitativa (escáner --v5)
ORIGEN_TENDENCIAS = "Tendencias"
ORIGEN_RECOMENDACION = "Recomendación por análisis cuantitativo"
AVISO_RECOMENDACION = "Sugerencia de qué analizar; no es una señal de compra."
TEXTO_SCORE = ("Score = 0.35·Sharpe + 0.25·Rendimiento + 0.25·(1+MaxDD) + 0.15·(1/volatilidad), normalizado "
               "min-max. Top-5 con pesos de Máx. Sharpe; revisión trimestral.")
COLOR_BH = "#787B86"
VEREDICTO_COLOR = {"ROBUSTA": ui.ALCISTA, "FRAGIL": ui.BAJISTA, "NO_CONCLUYENTE": ui.AMBAR}
FAMILIA_IND = {
    "IND_SMA": "tendencia", "IND_BB": "tendencia", "IND_ADX": "tendencia", "IND_SAR": "tendencia",
    "IND_STOCH": "momentum", "IND_MACD": "momentum", "IND_RSI": "momentum", "IND_OBV": "volumen",
}
# Sliders (mín, máx, paso, tipo): máximo 3 parámetros libres por estrategia (regla del laboratorio).
# Solo nombres reales de config.DEFAULT_PARAMS; el resto queda fijo y se muestra como texto.
RANGOS = {
    "E1": {"adx_min": (10, 40, 1, int), "ventana_cruce": (1, 10, 1, int)},
    "E2": {"rsi_sobreventa": (10, 45, 1, int), "adx_max": (10, 40, 1, int), "max_barras": (2, 30, 1, int)},
    "E3": {"tol_squeeze": (1.0, 1.5, 0.05, float), "ventana_squeeze": (1, 15, 1, int)},
    "E4": {"nivel_sobreventa": (5, 40, 1, int), "nivel_sobrecompra": (60, 95, 1, int),
           "max_barras": (2, 40, 1, int)},
}
MONEDA_EJEMPLO = 10_000  # base para expresar el retorno en divisa del activo
INICIO_HISTORIA = "2005-01-01"  # una sola descarga por ticker, desde aquí hasta hoy
TTL_CACHE = 3600         # segundos
MAX_ENTRADAS = 32        # tope por caché de st.cache_data (memoria: Streamlit Cloud 1 GB)
SIMS_MIN, SIMS_MAX, SIMS_DEF = 100, 500, 200


# ==========================================
# Utilidades
# ==========================================
def _vacio(valor) -> bool:
    """True si el valor es None, NaN o no numérico."""
    try:
        return math.isnan(float(valor))
    except (TypeError, ValueError):
        return True


def _fmt(valor, dec=2) -> str:
    return "—" if _vacio(valor) else f"{float(valor):,.{dec}f}"


def _ticker_valido(texto: str) -> bool:
    return bool(re.fullmatch(r"[A-Z0-9.\-=^]{1,15}", texto))


def _signo_pct(valor) -> str:
    """Fracción a porcentaje con signo (+12.34 %, -18.20 %)."""
    return "—" if _vacio(valor) else f"{float(valor) * 100:+,.2f} %"


def _pct(valor) -> str:
    """Fracción a porcentaje sin signo (volatilidad, win rate, exposición)."""
    return "—" if _vacio(valor) else f"{float(valor) * 100:,.2f} %"


def _num_signo(valor, dec=2) -> str:
    return "—" if _vacio(valor) else f"{float(valor):+,.{dec}f}"


def _monto(retorno, divisa: str) -> str:
    """Resultado de invertir MONEDA_EJEMPLO en la divisa del activo, con signo."""
    return "—" if _vacio(retorno) else f"{float(retorno) * MONEDA_EJEMPLO:+,.0f} {divisa}"


def _filas_metricas(serie: str, m: dict, divisa: str) -> dict:
    """Fila de presentación: primero las 4 métricas obligatorias, después las extra."""
    trades = None if _vacio(m.get("n_trades")) else f"{int(m['n_trades'])}"
    return {
        "Serie": serie,
        "Retorno Total": _signo_pct(m.get("retorno_total")),
        "Volatilidad Anualizada": _pct(m.get("vol_anual")),
        "Max Drawdown": _signo_pct(m.get("max_dd")),
        "Sharpe": _num_signo(m.get("sharpe")),
        f"Resultado por {MONEDA_EJEMPLO:,} {divisa}": _monto(m.get("retorno_total"), divisa),
        "CAGR": _signo_pct(m.get("cagr")),
        "Sortino": _num_signo(m.get("sortino")),
        "Trades": "—" if trades is None else trades,
        "Win rate": _pct(m.get("win_rate")),
        "Exposición": _pct(m.get("exposicion")),
    }


# ==========================================
# Descargas y recortes (caché de la app; data.py no tiene caché)
# ==========================================
@st.cache_data(ttl=TTL_CACHE, max_entries=MAX_ENTRADAS, show_spinner=False)
def _historia(ticker: str) -> pd.DataFrame:
    """Historia de INICIO_HISTORIA a hoy: una descarga por ticker.

    Un DataFrame vacío lanza excepción dentro de la función cacheada: así NO se guarda en
    caché y la siguiente pulsación vuelve a descargar. El llamador la captura con st.warning.
    """
    df = data.descargar(ticker, start=INICIO_HISTORIA, end=None)
    if df is None or df.empty:
        raise ValueError("sin datos (ticker desconocido o sin red)")
    return df


def _ventana(ticker: str, ventana: str) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Recorte en memoria de la historia. Devuelve (df recortado, inicio de evaluación).

    ventana = 'is' | 'val' | 'oos': partición con warm-up (data.recortar; sin datos posteriores al fin).
    ventana = 'hor:<días>:<fecha>': horizonte visible con warm-up previo, hasta hoy.
    """
    hist = _historia(ticker)
    if ventana in config.SPLITS:
        return data.recortar(hist, ventana, config.WARMUP_BARS)
    dias = int(ventana.split(":")[1])
    inicio = pd.Timestamp(date.today() - timedelta(days=dias))
    dias_warmup = int(config.WARMUP_BARS * 365 / 252) + 30
    desde = int(hist.index.searchsorted(inicio - pd.Timedelta(days=dias_warmup), side="left"))
    return hist.iloc[desde:].copy(), inicio


@st.cache_data(ttl=TTL_CACHE, max_entries=MAX_ENTRADAS, show_spinner=False)
def _indicadores(ticker: str, ventana: str):
    """agregar_indicadores sobre la ventana, cacheado por (ticker, ventana)."""
    rec, inicio = _ventana(ticker, ventana)
    return indicators.agregar_indicadores(rec), inicio


def _cinta_datos() -> list[dict]:
    """Último cierre y variación diaria de TICKERS_BASE (un fallo deja guiones, no rompe la página)."""
    items = []
    for t in config.TICKERS_BASE:
        try:
            df = _historia(t)
            cierres = df["Close"].dropna()
            precio = float(cierres.iloc[-1])
            cambio = 100.0 * (cierres.iloc[-1] / cierres.iloc[-2] - 1) if len(cierres) >= 2 else None
            items.append({"ticker": t, "precio": precio, "cambio_pct": cambio})
        except Exception:
            items.append({"ticker": t, "precio": None, "cambio_pct": None})
    return items


# ==========================================
# Señales y backtests
# ==========================================
def _senal(nombre: str, df_ind: pd.DataFrame, ticker: str, params: dict) -> pd.Series:
    """Señal de una estrategia E1–E4 sobre el df con indicadores."""
    fn = strategies.STRATEGIES[nombre]["fn"]
    senal = fn(df_ind, **params)
    return pd.Series(senal, index=df_ind.index).astype(float)


def _correr(df_ind, ticker, nombre, params, inicio, coste, long_only, rf) -> dict:
    """Señal + backtest (con costes). Señal todo NaN => no_elegible."""
    senal = _senal(nombre, df_ind, ticker, params)
    if senal.isna().all():
        return {"no_elegible": True, "senal": senal}
    res = backtester.backtest(
        df_ind, senal, cost_bps=coste, rf=rf, ppy=config.ppy(ticker),
        long_only=long_only, inicio=inicio,
    )
    return {"no_elegible": False, "senal": senal, "res": res}


@st.cache_data(ttl=TTL_CACHE, max_entries=MAX_ENTRADAS, show_spinner=False)
def _backtest(ticker: str, ventana: str, nombre: str, params: dict, coste: int, long_only: bool,
              rf: float) -> dict:
    """Señal + backtest cacheados por firma (ticker, ventana, estrategia, params, coste, long_only, rf)."""
    df_ind, inicio = _indicadores(ticker, ventana)
    return _correr(df_ind, ticker, nombre, params, inicio, coste, long_only, rf)


def _correr_seguro(ventana: str, ticker: str, nombre: str, params: dict, cfg: dict) -> dict:
    """Una estrategia que falla no tumba a las demás: devuelve 'error'."""
    try:
        return _backtest(ticker, ventana, nombre, params, int(cfg["coste"]), bool(cfg["long_only"]),
                         float(cfg["rf"]))
    except Exception as exc:
        return {"no_elegible": True, "error": f"{type(exc).__name__}: {exc}"}


# ==========================================
# Componentes de presentación de resultados
# ==========================================
def _diferencia(m: dict, bh: dict, clave: str) -> float:
    """Estrategia − B&H para una métrica (NaN si falta alguna)."""
    a, b = m.get(clave), bh.get(clave)
    return math.nan if _vacio(a) or _vacio(b) else float(a) - float(b)


def _tono(diferencia: float, menor_es_mejor: bool = False) -> str:
    """'alcista' si la estrategia es mejor que B&H, 'bajista' si peor, 'neutral' si empata o falta dato.

    MaxDD (valores negativos): diferencia > 0 significa menos negativo, o sea mejor => alcista.
    Volatilidad: menor_es_mejor=True (menor volatilidad => alcista).
    """
    if _vacio(diferencia) or float(diferencia) == 0:
        return "neutral"
    mejor = float(diferencia) > 0
    if menor_es_mejor:
        mejor = not mejor
    return "alcista" if mejor else "bajista"


def _kpi_cards(nombre: str, r: dict, ticker: str) -> None:
    """Cuatro tarjetas obligatorias (Retorno Total, Volatilidad Anualizada, Max Drawdown, Sharpe) vs B&H."""
    m, bh = r["res"]["metricas"], r["res"]["metricas_bh"]
    st.markdown(f"**{nombre}** · {strategies.STRATEGIES[nombre]['nombre']}")
    tarjetas = [
        ("Retorno Total", _signo_pct(m.get("retorno_total")), f"B&H {_signo_pct(bh.get('retorno_total'))}",
         _tono(_diferencia(m, bh, "retorno_total"))),
        ("Volatilidad Anualizada", _pct(m.get("vol_anual")), f"B&H {_pct(bh.get('vol_anual'))}",
         _tono(_diferencia(m, bh, "vol_anual"), menor_es_mejor=True)),
        ("Max Drawdown", _signo_pct(m.get("max_dd")), f"B&H {_signo_pct(bh.get('max_dd'))}",
         _tono(_diferencia(m, bh, "max_dd"))),
        ("Sharpe", _num_signo(m.get("sharpe")), f"B&H {_num_signo(bh.get('sharpe'))}",
         _tono(_diferencia(m, bh, "sharpe"))),
    ]
    for col, (titulo, valor, delta, tono) in zip(st.columns(4), tarjetas):
        with col:
            ui.kpi_card(titulo, valor, delta, tono=tono)
    st.caption(f"Color: frente a B&H (verde = mejor, rojo = peor). Divisa del activo: {config.divisa(ticker)}; "
               "porcentajes y ratios, sin conversión FX.")


def _tabla_metricas(resultados: dict, ticker: str) -> pd.DataFrame:
    """Tabla de métricas por estrategia más la fila de Buy & Hold (divisa del activo)."""
    divisa = config.divisa(ticker)
    filas, bh = [], None
    for nombre, r in resultados.items():
        if r.get("no_elegible"):
            filas.append({"Serie": f"{nombre} ({'error' if 'error' in r else 'no elegible'})"})
            continue
        bh = bh or r["res"]["metricas_bh"]
        filas.append(_filas_metricas(nombre, r["res"]["metricas"], divisa))
    if bh is not None:
        filas.append(_filas_metricas("Buy & Hold", bh, divisa))
    return pd.DataFrame(filas)


def _grafico_equity(resultados: dict, inicio, titulo: str) -> None:
    fig = go.Figure()
    bh = None
    for nombre, r in resultados.items():
        if r.get("no_elegible"):
            continue
        eq = r["res"]["equity"]
        eq = eq[eq.index >= inicio]
        fig.add_trace(go.Scatter(x=eq.index, y=eq.values, name=nombre, mode="lines",
                                 line=dict(color=COLOR_ESTRATEGIA.get(nombre), width=1.8)))
        bh = bh if bh is not None else r["res"]["bh_equity"]
    if bh is not None:
        bh = bh[bh.index >= inicio]
        fig.add_trace(go.Scatter(x=bh.index, y=bh.values, name="Buy & Hold", mode="lines",
                                 line=dict(color=COLOR_BH, width=1.4, dash="dot")))
    fig.update_layout(title=titulo, height=380, yaxis_title="Capital (base 1)")
    st.plotly_chart(ui.layout_plotly(fig))


def _nota_divisa(ticker: str) -> None:
    st.caption(f"Divisa del activo: {config.divisa(ticker)} (moneda local, sin conversión FX) · "
               f"periodos/año: {config.ppy(ticker)} · resultado por cada {MONEDA_EJEMPLO:,} "
               f"{config.divisa(ticker)} invertidos")


def _texto_valor_ind(nombre: str, f: pd.Series) -> str:
    """Valor del indicador en la última barra, legible."""
    g = f.get
    if nombre == "IND_SMA":
        return f"SMA20 {_fmt(g('SMA_20'))} · SMA50 {_fmt(g('SMA_50'))}"
    if nombre == "IND_BB":
        return f"Close {_fmt(g('Close'))} · MB20 {_fmt(g('MB_20'))}"
    if nombre == "IND_STOCH":
        return f"%K {_fmt(g('%K'))} · %D {_fmt(g('%D'))}"
    if nombre == "IND_OBV":
        return f"OBV {_fmt(g('OBV'), 0)} · EMA20 {_fmt(g('OBV_EMA20'), 0)}"
    if nombre == "IND_MACD":
        return f"MACD {_fmt(g('MACD_Line'), 3)} · Señal {_fmt(g('Signal_Line'), 3)}"
    if nombre == "IND_ADX":
        return f"ADX {_fmt(g('ADX'))} · +DI {_fmt(g('+DI'))} · −DI {_fmt(g('-DI'))}"
    if nombre == "IND_RSI":
        return f"RSI14 {_fmt(g('RSI_14'))}"
    if nombre == "IND_SAR":
        tendencia = g("SAR_Trend")
        etiqueta = "—" if _vacio(tendencia) else ("alcista" if tendencia > 0 else "bajista")
        return f"SAR {_fmt(g('SAR'))} · {etiqueta}"
    return "—"


# ==========================================
# Pestaña 1: Análisis gráfico
# ==========================================
def _grafico_analisis(df_ind, ticker, nombres, params, resultados, inicio_vis) -> None:
    vis = df_ind[df_ind.index >= inicio_vis]
    if vis.empty:
        st.warning("No hay barras en el horizonte elegido.")
        return

    # Overlays: solo los indicadores que usan las estrategias elegidas
    usados = set()
    for n in nombres:
        usados.update(strategies.STRATEGIES[n]["indicadores"])
    overlays = [(c, c, color) for c, color in [
        ("EMA_50", "#FFA028"), ("EMA_200", "#B0BEC5"), ("SMA_200", "#90CAF9"),
        ("MB_20", COLOR_BH), ("UB_20", "#5C6BC0"), ("LB_20", "#5C6BC0")] if c in usados]
    mostrar_sar = "SAR_Trend" in usados and "SAR" in vis.columns

    # Subpaneles de osciladores según las estrategias elegidas (sin duplicados)
    osc: dict[str, list] = {}
    if "E1" in nombres:
        osc.setdefault("MACD", []).append("MACD")
        osc.setdefault("ADX", []).append("ADX")
    if "E2" in nombres:
        osc.setdefault("RSI 14", []).append("RSI")
        osc.setdefault("ADX", []).append("ADX")
    if "E3" in nombres:
        osc.setdefault("Bandwidth", []).append("BW")
    if "E4" in nombres:
        osc.setdefault("Estocástico", []).append("STOCH")

    filas = 1 + len(osc)
    alturas = [0.6] + [0.4 / len(osc)] * len(osc) if osc else [1.0]
    fig = make_subplots(rows=filas, cols=1, shared_xaxes=True, vertical_spacing=0.03,
                        row_heights=alturas)
    fig.add_trace(go.Candlestick(
        x=vis.index, open=vis["Open"], high=vis["High"], low=vis["Low"], close=vis["Close"],
        name=ticker, increasing_line_color=ui.ALCISTA, decreasing_line_color=ui.BAJISTA), row=1, col=1)

    for col, nombre_traza, color in overlays:
        if col in vis.columns:
            fig.add_trace(go.Scatter(x=vis.index, y=vis[col], name=nombre_traza, mode="lines",
                                     line=dict(color=color, width=1.2)), row=1, col=1)
    if mostrar_sar:
        fig.add_trace(go.Scatter(x=vis.index, y=vis["SAR"], name="SAR", mode="markers",
                                 marker=dict(color="#FFA028", size=3)), row=1, col=1)

    # Marcadores de entrada/salida por estrategia (fechas de ejecución del backtest)
    for n in nombres:
        r = resultados.get(n, {})
        if r.get("no_elegible") or "res" not in r:
            continue
        tr = r["res"]["trades"]
        xe, ye, xs, ys = [], [], [], []
        for _, t in tr.iterrows():
            if t["entrada"] in vis.index:
                xe.append(t["entrada"])
                ye.append(float(vis.at[t["entrada"], "Low"]) * 0.985)
            if t["salida"] in vis.index:
                xs.append(t["salida"])
                ys.append(float(vis.at[t["salida"], "High"]) * 1.015)
        color = COLOR_ESTRATEGIA.get(n)
        fig.add_trace(go.Scatter(x=xe, y=ye, mode="markers", name=f"{n} entrada",
                                 marker=dict(symbol="triangle-up", size=10, color=color)), row=1, col=1)
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=f"{n} salida",
                                 marker=dict(symbol="triangle-down", size=10, color=color)), row=1, col=1)

    # Osciladores
    for i, (titulo, _) in enumerate(osc.items(), start=2):
        if titulo == "MACD":
            fig.add_trace(go.Bar(x=vis.index, y=vis["Histograma"], name="Histograma",
                                 marker_color=COLOR_BH), row=i, col=1)
            fig.add_trace(go.Scatter(x=vis.index, y=vis["MACD_Line"], name="MACD", mode="lines",
                                     line=dict(color="#2962FF")), row=i, col=1)
            fig.add_trace(go.Scatter(x=vis.index, y=vis["Signal_Line"], name="Señal", mode="lines",
                                     line=dict(color="#FFA028")), row=i, col=1)
        elif titulo == "ADX":
            for col, color in [("ADX", "#D1D4DC"), ("+DI", ui.ALCISTA), ("-DI", ui.BAJISTA)]:
                fig.add_trace(go.Scatter(x=vis.index, y=vis[col], name=col, mode="lines",
                                         line=dict(color=color, width=1)), row=i, col=1)
            fig.add_hline(y=25, line_dash="dot", line_color=ui.BORDE, row=i, col=1)
        elif titulo == "RSI 14":
            fig.add_trace(go.Scatter(x=vis.index, y=vis["RSI_14"], name="RSI 14", mode="lines",
                                     line=dict(color="#AB47BC")), row=i, col=1)
            p2 = params.get("E2", config.DEFAULT_PARAMS["E2"])
            fig.add_hline(y=p2["rsi_sobreventa"], line_dash="dot", line_color=ui.ALCISTA, row=i, col=1)
            fig.add_hline(y=p2["rsi_sobrecompra"], line_dash="dot", line_color=ui.BAJISTA, row=i, col=1)
        elif titulo == "Bandwidth":
            fig.add_trace(go.Scatter(x=vis.index, y=vis["Bandwidth"], name="Bandwidth", mode="lines",
                                     line=dict(color="#26C6DA")), row=i, col=1)
            fig.add_trace(go.Scatter(x=vis.index, y=vis["BW_MIN125"], name="BW mín. 125", mode="lines",
                                     line=dict(color=COLOR_BH, dash="dot")), row=i, col=1)
        elif titulo == "Estocástico":
            fig.add_trace(go.Scatter(x=vis.index, y=vis["%K"], name="%K", mode="lines",
                                     line=dict(color="#26C6DA")), row=i, col=1)
            fig.add_trace(go.Scatter(x=vis.index, y=vis["%D"], name="%D", mode="lines",
                                     line=dict(color="#FFA028")), row=i, col=1)
            p4 = params.get("E4", config.DEFAULT_PARAMS["E4"])
            fig.add_hline(y=p4["nivel_sobreventa"], line_dash="dot", line_color=ui.ALCISTA, row=i, col=1)
            fig.add_hline(y=p4["nivel_sobrecompra"], line_dash="dot", line_color=ui.BAJISTA, row=i, col=1)

    fig.update_xaxes(rangeslider_visible=False)
    fig.update_layout(height=260 + 170 * len(osc) + 120, title=f"{ticker} · velas, overlays y entradas/salidas")
    st.plotly_chart(ui.layout_plotly(fig))


# ==========================================
# Pestaña 2: Desglose técnico
# ==========================================
def _badges_y_mandato(df_ind, nombres, params, resultados) -> None:
    columnas = st.columns(len(nombres))
    senales_last = {}
    for col, n in zip(columnas, nombres):
        r = resultados.get(n, {})
        s = r.get("senal")
        valor = float(s.iloc[-1]) if s is not None and len(s) else math.nan
        senales_last[n] = valor
        col.markdown(f"**{n}** · {strategies.STRATEGIES[n]['nombre']}<br>{ui.badge(valor)}",
                     unsafe_allow_html=True)

    try:
        p3 = params.get("E3", config.DEFAULT_PARAMS["E3"])
        squeeze = strategies.squeeze_activo(df_ind, **p3)
    except Exception as exc:
        st.warning(f"Squeeze no calculado: {type(exc).__name__}: {exc}")
        squeeze = False

    mandato = strategies.mandato_global(senales_last, squeeze)
    n = len(nombres)
    umbral = math.ceil(n / 2)
    hay_nan = any(_vacio(v) for v in senales_last.values())
    suma = "indefinida (hay NO ELEGIBLE)" if hay_nan else str(int(sum(senales_last.values())))
    st.markdown(f"#### Mandato global sugerido: **{mandato}**")
    st.markdown(
        f'<div class="qt-nota">Regla: n = {n} señales, umbral ±{umbral} (= ceil(n/2)). '
        f"S = suma de señales = {suma}. Compra si S ≥ {umbral}; liquidar a cash si S ≤ −{umbral}; "
        f"con squeeze activo: «ALERTA: VOLATILIDAD»; en otro caso NEUTRAL. "
        f"Squeeze activo: {'sí' if squeeze else 'no'}.</div>",
        unsafe_allow_html=True)


def _heatmap(df_ind, nombres, resultados) -> None:
    ultimos = 30
    z, y = [], []
    fechas = None
    for n in nombres:
        s = resultados.get(n, {}).get("senal")
        if s is None:
            continue
        cola = s.iloc[-ultimos:]
        fechas = cola.index if fechas is None else fechas
        z.append(cola.values)
        y.append(n)
    if not z:
        st.caption("Sin señales para el mapa de calor.")
        return
    fig = go.Figure(go.Heatmap(
        z=np.array(z), x=[f.strftime("%Y-%m-%d") for f in fechas], y=y,
        zmin=-1, zmax=1, showscale=False,
        colorscale=[[0.0, ui.BAJISTA], [0.5, ui.BORDE], [1.0, ui.ALCISTA]],
        hovertemplate="%{y} · %{x}: %{z}<extra></extra>"))
    fig.update_layout(height=200 + 25 * len(y), title="Señales últimos 30 días (−1 bajista · 0 neutral · 1 alcista)")
    fig.update_xaxes(tickangle=-45)
    st.plotly_chart(ui.layout_plotly(fig))


def _tabla_indicadores(df_ind) -> None:
    sen = strategies.senales_individuales(df_ind)
    ultima = df_ind.iloc[-1]
    filas = []
    for col in sen.columns:
        valor = float(sen[col].iloc[-1])
        filas.append({
            "Indicador": col,
            "Familia": FAMILIA_IND.get(col, "—"),
            "Señal": f"{int(valor):+d}" if not _vacio(valor) else "—",
            "Valor del indicador": _texto_valor_ind(col, ultima),
        })
    st.dataframe(pd.DataFrame(filas), hide_index=True)
    st.caption("Familias: tendencia (SMA, BB, ADX, SAR) · momentum (Estocástico, MACD, RSI) · "
               "volumen (OBV). No hay señal individual de volatilidad: la volatilidad se evalúa en E3.")


def _numero_valido(valor) -> bool:
    """True si es un número finito (no bool, no None, no texto)."""
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


def _leer_recomendacion() -> tuple[dict | None, str | None]:
    """Recomendación cuantitativa (Top-5 de data/v5_hoy.json). Devuelve (datos, motivo si no hay).

    No recalcula nada (la cartera es pesada): solo lee el archivo que genera el escáner con --v5.
    """
    if not RUTA_V5_HOY.is_file():
        return None, "falta data/v5_hoy.json (lo genera el escáner con --v5)"
    try:
        hoy = json.loads(RUTA_V5_HOY.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"data/v5_hoy.json no legible ({type(exc).__name__})"
    top = hoy.get("top") if isinstance(hoy, dict) else None
    if not top:
        return None, "data/v5_hoy.json está vacío (sin Top-5)"
    if not isinstance(top, list):
        return None, "data/v5_hoy.json con formato inesperado"
    # peso y score (si existe la clave) deben ser números finitos; null o texto -> formato inesperado
    if not all(isinstance(r, dict) and isinstance(r.get("ticker"), str) and _numero_valido(r.get("peso"))
               and ("score" not in r or _numero_valido(r["score"])) for r in top):
        return None, "data/v5_hoy.json con formato inesperado"
    return hoy, None


def _panel_recomendacion(ticker: str) -> None:
    """Desglose de la recomendación cuantitativa: Top-5, pesos, régimen, fecha, cobertura y Score."""
    hoy, motivo = _leer_recomendacion()
    if hoy is None:
        st.info(f"Recomendación por análisis cuantitativo pendiente: {motivo}.")
        return
    top = pd.DataFrame(hoy.get("top", []))
    regimen, regimen_hoy = str(hoy.get("regimen", "—")), str(hoy.get("regimen_hoy", "—"))
    fecha = str(hoy.get("fecha", "—"))[:10]
    if "BAJISTA" in (regimen, regimen_hoy):
        st.warning(f"Régimen BAJISTA (SPY por debajo de su SMA200; fin de mes: {regimen}, hoy: {regimen_hoy}). "
                   "La cartera V5 estaría en efectivo: estos candidatos no se aplicarían.")
    st.markdown(f"**Fecha:** {fecha} · **Régimen (fin de mes):** {regimen} · "
                f"**SPY vs SMA200 hoy:** {regimen_hoy} · **Activo {html.escape(ticker)}:** "
                f"{'dentro del Top-5' if ticker in set(top.get('ticker', pd.Series(dtype=str)).astype(str)) else 'fuera del Top-5'}")
    cob = hoy.get("cobertura") or {}
    if cob.get("cobertura") is not None:
        st.caption(f"Cobertura de datos: {float(cob['cobertura']):.1%} "
                   f"({cob.get('n_descargados', '—')} de {cob.get('n_miembros', '—')} miembros descargados).")
    if not top.empty:
        tabla = pd.DataFrame({
            "Ticker": top["ticker"].astype(str),
            "Score": top["score"].map(lambda x: f"{float(x):.3f}") if "score" in top else "—",
            "Peso": top["peso"].map(lambda x: f"{float(x):.1%}") if "peso" in top else "—",
        })
        st.dataframe(tabla, hide_index=True)
    st.caption(TEXTO_SCORE)
    st.info(AVISO_RECOMENDACION)


# ==========================================
# Pestaña 3: Evaluación
# ==========================================
def _leer_oficial(particion: str):
    """Resultados oficiales (solo lectura). Busca primero data/oficial y luego reports/ local (salida de run_caso)."""
    for base in (RAIZ_REPO / "data" / "oficial" / f"caso_{particion}",
                 RAIZ_PROYECTO / "reports" / f"caso_{particion}"):
        ruta = base / "resumen.json"
        if ruta.is_file():
            return json.loads(ruta.read_text(encoding="utf-8")), base
    return None, None


def _vol_desde_equity(base: Path, ticker: str, columna: str, ppy: int) -> float | None:
    """Volatilidad anualizada desde equity_<ticker>.csv: std de retornos diarios × √ppy.

    Se usa solo si el resumen no trae vol_anual. Devuelve None si el archivo o la columna faltan.
    """
    ruta = base / f"equity_{ticker}.csv"
    if not ruta.is_file():
        return None
    try:
        eq = pd.read_csv(ruta, index_col=0, parse_dates=True)
        if columna not in eq.columns:
            return None
        ret = eq[columna].astype(float).pct_change().replace([np.inf, -np.inf], np.nan).dropna()
        return float(ret.std() * math.sqrt(ppy)) if len(ret) >= 2 else None
    except Exception:
        return None


def _render_oficial(particion: str, divisa_sel: str) -> None:
    try:
        res, base = _leer_oficial(particion)
    except Exception as exc:
        st.warning(f"No se pudo leer el resumen oficial {particion.upper()}: {type(exc).__name__}: {exc}")
        return
    if res is None:
        if particion == "is":
            st.info("Resultados oficiales IS no generados: scripts/run_caso.py --particion is.")
        else:
            st.info(f"Resultados oficiales {particion.upper()} pendientes: los genera el laboratorio "
                    "tras la aprobación del usuario.")
        return

    vr = "aproximada" if res.get("var_sr_aproximado") else "desde trials"
    st.caption(f"Partición {particion.upper()} · generado {res.get('generado')} · costes "
               f"{res.get('costes_bps_rt')} bps ida y vuelta · K={res.get('k_dsr')} · var_sr {vr}")
    st.caption("Divisa: USD y MXN en moneda local, sin conversión FX. Volatilidad anualizada: la del "
               "resumen o, si no viene, la calculada desde equity_<ticker>.csv (std de retornos × √ppy).")

    tabla = []
    for f in res.get("filas", []):
        if divisa_sel != "Todas" and f.get("divisa") != divisa_sel:
            continue
        div, t = f.get("divisa", "USD"), str(f.get("ticker", ""))
        ppy = int(f.get("ppy") or config.ppy(t))
        vol_est = f.get("vol_anual")
        if _vacio(vol_est):
            vol_est = _vol_desde_equity(base, t, str(f.get("estrategia")), ppy)
        vol_bh = f.get("vol_bh")
        if _vacio(vol_bh):
            vol_bh = _vol_desde_equity(base, t, "BuyHold", ppy)
        m_est = {"retorno_total": f.get("retorno_total"), "vol_anual": vol_est,
                 "max_dd": f.get("max_dd"), "sharpe": f.get("sharpe"), "cagr": f.get("cagr"),
                 "n_trades": f.get("n_trades")}
        m_bh = {"retorno_total": f.get("retorno_bh"), "vol_anual": vol_bh,
                "max_dd": f.get("max_dd_bh"), "sharpe": f.get("sharpe_bh"), "cagr": f.get("cagr_bh")}
        tabla.append({"Ticker": t, **_filas_metricas(str(f.get("estrategia")), m_est, div)})
        tabla.append({"Ticker": t, **_filas_metricas("Buy & Hold", m_bh, div)})
    if tabla:
        st.dataframe(pd.DataFrame(tabla), hide_index=True)
    else:
        st.caption("Sin filas para el filtro de divisa elegido.")

    st.markdown("**Veredicto agregado por estrategia** (equiponderado, ppy 252)")
    for e, a in res.get("agregado", {}).items():
        v = a.get("veredicto", "—")
        color = VEREDICTO_COLOR.get(v, ui.TEXTO_SEC)
        st.markdown(f'<span style="color:{color};font-weight:600">'
                    f"{html.escape(str(e))} · {html.escape(str(v))}</span>", unsafe_allow_html=True)
        for motivo in a.get("motivos", []):
            st.markdown(f"- {motivo}")
    if res.get("excluidos"):
        st.caption("Excluidos: " + "; ".join(f"{x.get('ticker')} ({x.get('motivo')})" for x in res["excluidos"]))

    tickers = sorted({f.get("ticker") for f in res.get("filas", []) if f.get("ticker")})
    if tickers:
        t_sel = st.selectbox("Curva de capital", tickers, key=f"oficial_eq_{particion}")
        ruta_eq = base / f"equity_{t_sel}.csv"
        if ruta_eq.is_file():
            eq = pd.read_csv(ruta_eq, parse_dates=["fecha"], index_col="fecha")
            fig = go.Figure()
            for col in eq.columns:
                fig.add_trace(go.Scatter(x=eq.index, y=eq[col], name=col, mode="lines",
                                         line=dict(color=COLOR_ESTRATEGIA.get(col, COLOR_BH),
                                                   dash="dot" if col == "BuyHold" else None)))
            fig.update_layout(height=360, title=f"{t_sel} · equity (base 1)")
            st.plotly_chart(ui.layout_plotly(fig))


def _render_metricas_tab(resultados, ticker, inicio, titulo) -> None:
    for n, r in resultados.items():
        if "error" in r:
            st.warning(f"{n} no calculada: {r['error']}. Las demás estrategias sí se muestran.")
        elif r.get("no_elegible"):
            st.caption(f"{n}: NO ELEGIBLE (sin señal válida para este activo).")
        else:
            _kpi_cards(n, r, ticker)
    st.dataframe(_tabla_metricas(resultados, ticker), hide_index=True)
    _nota_divisa(ticker)
    _grafico_equity(resultados, inicio, titulo)


def _params_congelados(particion: str, fz: dict) -> None:
    """Parámetros congelados como widgets deshabilitados (no editables en VAL/OOS)."""
    for k in fz["estrategias"]:
        with st.expander(f"Parámetros congelados {k}"):
            for nombre, (mn, mx, paso, tipo) in RANGOS[k].items():
                st.slider(nombre, min_value=tipo(mn), max_value=tipo(mx), value=tipo(fz["params"][k][nombre]),
                          step=tipo(paso), disabled=True, key=f"fz_{particion}_{k}_{nombre}")
            fijos = {p: v for p, v in config.DEFAULT_PARAMS[k].items() if p not in RANGOS[k]}
            st.caption("Fijos: " + (", ".join(f"{p} = {v}" for p, v in fijos.items()) or "ninguno"))


def _render_particion(particion: str, fz: dict | None) -> None:
    """VAL/OOS en modo exploración: solo tras congelar, con los parámetros congelados (no editables)."""
    if fz is None:
        st.info("Deshabilitado: pulsa «Congelar configuración» (arriba) para usar VAL y OOS con estos parámetros.")
        return
    st.markdown(f"**K (sesión):** {fz['K']} · **Activo:** {fz['ticker']} · "
                f"**Estrategias:** {', '.join(fz['estrategias'])}")
    _params_congelados(particion, fz)
    try:
        _, inicio = _indicadores(fz["ticker"], particion)
    except Exception as exc:
        st.warning(f"{particion.upper()} no calculada: {type(exc).__name__}: {exc}")
        return
    # Cada estrategia por separado: un fallo avisa y las demás siguen (ver _correr_seguro)
    resultados = {n: _correr_seguro(particion, fz["ticker"], n, fz["params"][n], fz) for n in fz["estrategias"]}
    st.caption(f"Ventana {particion.upper()} desde {inicio.date()} · configuración congelada (no se reajusta aquí).")
    _render_metricas_tab(resultados, fz["ticker"], inicio, f"{particion.upper()} · configuración congelada")


def _calcular_robustez(is_ctx, cfg, sims: int, K: int) -> dict:
    """Robustez IS de todas las estrategias con barra de progreso. Un fallo no tumba a las demás."""
    filas, motivos_por = [], {}
    total = max(1, len(cfg["estrategias"]))
    barra = st.progress(0.0, text="Robustez IS…")
    for i, n in enumerate(cfg["estrategias"], start=1):
        r = is_ctx["resultados"].get(n, {})
        if "error" in r:
            filas.append({"Estrategia": n, "Veredicto": f"ERROR: {r['error']}"})
        elif r.get("no_elegible"):
            filas.append({"Estrategia": n, "Veredicto": "NO ELEGIBLE"})
        else:
            try:
                filas.append(_robustez_estrategia(n, r, is_ctx, cfg, sims, K, motivos_por))
            except Exception as exc:
                filas.append({"Estrategia": n, "Veredicto": f"ERROR {type(exc).__name__}: {exc}"})
        barra.progress(i / total, text=f"Robustez IS · {n} ({i}/{total})")
    barra.empty()
    return {"filas": filas, "motivos": motivos_por}


def _render_robustez(is_ctx, cfg, K: int) -> None:
    """La robustez NO se calcula al cargar ni al mover controles: solo al pulsar el botón.

    Resultados guardados en session_state por firma (configuración + sims + K).
    """
    if robustness is None:
        st.info(f"Robustez no disponible: instala scipy (`pip install scipy`). Detalle: {ERROR_ROBUSTEZ}")
        return
    if is_ctx is None:
        st.info("Sin datos IS para la robustez.")
        return
    sims = st.slider("Simulaciones bootstrap/permutación", SIMS_MIN, SIMS_MAX, SIMS_DEF, 50, key="sims_rob")
    st.caption("Sharpe por periodo: bootstrap, PSR y DSR. Sharpe anualizado: permutación, "
               "walk-forward y veredicto. Walk-forward solo en IS.")
    firma = json.dumps({"cfg": cfg, "sims": int(sims), "K": int(K)}, sort_keys=True, default=str)
    if st.button("▶ Calcular robustez", key="btn_rob", type="primary"):
        guardados = ss.robustez
        guardados[firma] = _calcular_robustez(is_ctx, cfg, int(sims), int(K))
        while len(guardados) > 8:                      # memoria: conserva las 8 últimas firmas
            guardados.pop(next(iter(guardados)))
    resultado = ss.robustez.get(firma)
    if resultado is None:
        st.info("Robustez no calculada para esta configuración. Pulsa «▶ Calcular robustez» "
                "(tarda unos segundos; no se recalcula al mover otros controles).")
        return
    st.dataframe(pd.DataFrame(resultado["filas"]), hide_index=True)
    st.caption("* DSR con varianza aproximada (la app no consulta registros de ensayos). "
               "K = configuraciones IS probadas en esta sesión.")
    for n, mots in resultado["motivos"].items():
        st.markdown(f"**{n}**")
        for mot in mots:
            st.markdown(f"- {mot}")


def _robustez_estrategia(n, r, is_ctx, cfg, sims, K, motivos_por) -> dict:
    ind, inicio = is_ctx["ind"], is_ctx["inicio"]
    ppy = config.ppy(is_ctx["ticker"])
    senal = r["senal"]
    kw = dict(cost_bps=cfg["coste"], ppy=ppy, long_only=cfg["long_only"], inicio=inicio, rf=cfg["rf"])
    res = r["res"]
    ret_ev = res["ret"][res["ret"].index >= inicio]
    m = res["metricas"]

    boot = robustness.bootstrap_bloques(ret_ev, n=sims, bloque=21, seed=42)
    p5_anual = boot["percentiles"]["sharpe"]["p5"] * math.sqrt(ppy)
    perm = robustness.permutacion(ind, senal, n=sims, seed=42, **kw)

    wfe = robustness.walk_forward(ind, strategies.STRATEGIES[n]["fn"], cfg["params"][n],
                                  n_folds=5, **kw)["wfe"]

    psr = robustness.psr(ret_ev)
    # var_sr=None: la app no consulta el registro de ensayos. El DSR es aproximado y se marca con *.
    dd = robustness.dsr_detalle(ret_ev, k=max(1, int(K)), var_sr=None)
    res_v = {"n_trades": m["n_trades"], "dsr": dd["dsr"], "wfe": wfe, "p_valor": perm["p_valor"],
             "sharpe_mc_p5": p5_anual, "sharpe_anual": m["sharpe"]}
    veredicto, motivos = robustness.veredicto(res_v, aplica_wfe=True)
    motivos_por[n] = motivos

    pct = boot["percentiles"]["sharpe"]
    return {
        "Estrategia": n,
        "Trades": m["n_trades"],
        "Sharpe periodo": _fmt(_sr_periodo(ret_ev), 4),
        "Sharpe anual": _fmt(m["sharpe"]),
        "PSR": _fmt(psr, 3),
        f"DSR (K={max(1, int(K))})": _fmt(dd["dsr"], 3) + (" *" if dd["aproximado"] else ""),
        "Boot p5/p50/p95 (periodo)": f"{pct['p5']:.4f} / {pct['p50']:.4f} / {pct['p95']:.4f}",
        "p-valor perm.": _fmt(perm["p_valor"], 3),
        "WFE": "—" if wfe is None else _fmt(wfe, 3),
        "Veredicto": veredicto,
    }


def _sr_periodo(ret: pd.Series) -> float:
    sd = ret.std()
    return float(ret.mean() / sd) if sd and sd > 0 else math.nan


# ==========================================
# Flujo principal
# ==========================================
ss = st.session_state
ss.setdefault("K", 0)                    # configuraciones IS probadas en la sesión (no se registran)
ss.setdefault("sig_vista", None)
ss.setdefault("congelado", None)         # configuración congelada para VAL/OOS (modo exploración)
ss.setdefault("aviso_descongelo", False)
ss.setdefault("robustez", {})            # resultados de robustez por firma (solo tras pulsar el botón)
ss.setdefault("entrada_vista", False)    # animación de entrada: solo en el primer render de la sesión


def _html_estado(ticker: str, K: int, ultimo: str) -> str:
    """Barra de estado compacta: activo, divisa, K (sesión), congelado/abierto y último dato."""
    estado = "🔒 congelado" if ss.congelado is not None else "🔓 abierto"
    return ('<div class="qt-status">'
            f"<span>Activo <b>{html.escape(ticker)}</b></span>"
            f"<span>Divisa <b>{html.escape(config.divisa(ticker))}</b></span>"
            f"<span>K (sesión) <b>{K}</b></span>"
            f"<span>Estado <b>{estado}</b></span>"
            f"<span>Último dato <b>{html.escape(ultimo)}</b></span>"
            "</div>")


primera_vista = not ss.entrada_vista
ss.entrada_vista = True
ui.aplicar_tema()
cab_izq, cab_der = st.columns([4, 1])
clase_entrada = " qt-entrada" if primera_vista else ""
cab_izq.markdown(f'<div class="qt-titulo{clase_entrada}">QUANT <span>TERMINAL</span></div>',
                 unsafe_allow_html=True)
cab_der.markdown(f"<div style='text-align:right;padding-top:.6rem'>{ui.punto_live()}</div>",
                 unsafe_allow_html=True)
ui.ticker_tape(_cinta_datos(), animar=primera_vista)
barra_estado = st.empty()

# ----- Sidebar -----
with st.sidebar:
    st.markdown("### Configuración")
    origen = st.radio("Origen del activo", [ORIGEN_TENDENCIAS, ORIGEN_RECOMENDACION], key="origen_activo")
    rec, motivo_rec = _leer_recomendacion()
    if origen == ORIGEN_RECOMENDACION and rec is not None:
        pesos = {str(r["ticker"]): float(r["peso"]) for r in rec["top"]}
        base = st.selectbox("Top-5 recomendado", list(pesos), key="ticker_rec",
                            format_func=lambda t: f"{t} · peso {pesos[t]:.1%}")
        st.caption(f"Régimen {rec.get('regimen', '—')} · fecha {str(rec.get('fecha', '—'))[:10]}. {AVISO_RECOMENDACION}")
    else:
        if origen == ORIGEN_RECOMENDACION:
            st.warning(f"Recomendación no disponible: {motivo_rec}. Se usa Tendencias.")
        base = st.selectbox("Activo", config.TICKERS_BASE, index=0, key="ticker_base")
    libre = st.text_input("Otro ticker (emisoras .MX o ETFs)", value="", key="ticker_libre").strip().upper()
    ticker = libre or base
    horizonte = st.selectbox("Horizonte del gráfico", list(HORIZONTES), index=1, key="horizonte")
    estrategias = st.multiselect(
        "Estrategias (de 2 a 4)", list(strategies.STRATEGIES), default=["E1", "E2", "E3", "E4"],
        format_func=lambda k: f"{k} · {strategies.STRATEGIES[k]['nombre']} [{', '.join(strategies.STRATEGIES[k]['familias'])}]",
        key="estrategias")
    estrategias = sorted(estrategias)

    params = {}
    for k in estrategias:
        with st.expander(f"Parámetros {k}"):
            params[k] = {}
            for nombre, (mn, mx, paso, tipo) in RANGOS[k].items():
                params[k][nombre] = st.slider(
                    nombre, min_value=tipo(mn), max_value=tipo(mx), value=tipo(config.DEFAULT_PARAMS[k][nombre]),
                    step=tipo(paso), key=f"p_{k}_{nombre}")
            fijos = {p: v for p, v in config.DEFAULT_PARAMS[k].items() if p not in RANGOS[k]}
            st.caption("Fijos: " + (", ".join(f"{p} = {v}" for p, v in fijos.items()) or "ninguno"))
            params[k] = {**config.DEFAULT_PARAMS[k], **params[k]}  # juego completo para las estrategias

    coste = st.number_input("Coste ida y vuelta (bps)", min_value=0, max_value=200,
                            value=int(config.COST_BPS_RT), step=1, key="coste")
    rf = st.number_input("Tasa libre de riesgo anual", min_value=0.0, max_value=0.2, value=0.0,
                         step=0.005, format="%.3f", key="rf")
    long_only = st.checkbox("Solo largo (long-only)", value=True, key="long_only")

cfg = {"ticker": ticker, "estrategias": estrategias,
       "params": {k: params.get(k, {}) for k in estrategias},
       "coste": int(coste), "long_only": bool(long_only), "rf": float(rf)}
sig = json.dumps(cfg, sort_keys=True, default=str)

# K de la sesión: sube con cada cambio de configuración. Cambiar tras congelar la descongela.
if ss.sig_vista != sig:
    if ss.sig_vista is not None and ss.congelado is not None:
        ss.congelado = None
        ss.aviso_descongelo = True
    ss.K += 1
    ss.sig_vista = sig
K = ss.K

barra_estado.markdown(_html_estado(ticker, K, "—"), unsafe_allow_html=True)
if not 2 <= len(estrategias) <= 4:
    st.warning("Elige entre 2 y 4 estrategias en la barra lateral.")
    st.stop()

dias_horizonte = HORIZONTES[horizonte]
inicio_vis = pd.Timestamp(date.today() - timedelta(days=dias_horizonte))
ventana_hor = f"hor:{dias_horizonte}:{date.today().isoformat()}"

# ----- Datos e indicadores del horizonte (una descarga por ticker, recorte en memoria) -----
try:
    if not _ticker_valido(ticker):
        raise ValueError("ticker con caracteres no válidos")
    df_ind, _ = _indicadores(ticker, ventana_hor)
    if df_ind.empty:
        raise ValueError("sin barras en el horizonte")
except Exception as exc:
    st.warning(f"No se pudieron cargar datos de {ticker}: {type(exc).__name__}: {exc}")
    st.stop()

ultimo = df_ind.index[-1].date().isoformat()
barra_estado.markdown(_html_estado(ticker, K, ultimo), unsafe_allow_html=True)

barras_warmup = int((df_ind.index < inicio_vis).sum())
if barras_warmup < config.MIN_BARS:
    st.markdown(f'<div class="qt-nota">Warm-up insuficiente: {barras_warmup} barras antes del horizonte '
                f"(mínimo {config.MIN_BARS}). Las señales del inicio pueden no ser fiables.</div>",
                unsafe_allow_html=True)

# ----- Señales y backtest en el horizonte visible (por estrategia: un fallo no tumba a las demás) -----
resultados_hor = {}
for n in estrategias:
    resultados_hor[n] = _correr_seguro(ventana_hor, ticker, n, params[n], cfg)
    if "error" in resultados_hor[n]:
        st.warning(f"{n} no calculada en el horizonte: {resultados_hor[n]['error']}")

# ----- Contexto IS (exploración y robustez) -----
is_ctx, error_is = None, None
try:
    ind_is, inicio_is = _indicadores(ticker, "is")
    info_is = data.splits_para_detalle(_historia(ticker))
    res_is = {n: _correr_seguro("is", ticker, n, params[n], cfg) for n in estrategias}
    is_ctx = {"ind": ind_is, "inicio": inicio_is, "info": info_is, "resultados": res_is, "ticker": ticker}
except Exception as exc:
    error_is = f"{type(exc).__name__}: {exc}"

tab_graf, tab_desg, tab_eval = st.tabs(["📈 Análisis Gráfico", "📋 Desglose Técnico", "⚙️ Evaluación y Backtesting"])

# ----- Pestaña 1 -----
with tab_graf:
    st.markdown(f"{ui.punto_live()} <span class='qt-muted'>último dato {ultimo} · "
                f"{html.escape(ticker)} · horizonte {horizonte}</span>", unsafe_allow_html=True)
    try:
        _grafico_analisis(df_ind, ticker, estrategias, params, resultados_hor, inicio_vis)
    except Exception as exc:
        st.warning(f"Gráfico no disponible: {type(exc).__name__}: {exc}")

# ----- Pestaña 2 -----
with tab_desg:
    st.markdown(f"{ui.punto_live()} <span class='qt-muted'>señales de la última barra · "
                f"{ultimo}</span>", unsafe_allow_html=True)
    try:
        _badges_y_mandato(df_ind, estrategias, params, resultados_hor)
    except Exception as exc:
        st.warning(f"Badges o mandato no disponibles: {type(exc).__name__}: {exc}")
    try:
        _heatmap(df_ind, estrategias, resultados_hor)
    except Exception as exc:
        st.warning(f"Mapa de calor no disponible: {type(exc).__name__}: {exc}")
    st.markdown("#### Señales individuales (IND_*)")
    try:
        _tabla_indicadores(df_ind)
    except Exception as exc:
        st.warning(f"Señales individuales no disponibles: {type(exc).__name__}: {exc}")
    st.markdown("#### Recomendación por análisis cuantitativo")
    try:
        _panel_recomendacion(ticker)
    except Exception as exc:
        st.warning(f"Recomendación no disponible: {type(exc).__name__}: {exc}")

# ----- Pestaña 3 -----
with tab_eval:
    sub_oficial, sub_explo = st.tabs(["Resultados oficiales", "Modo exploración"])

    with sub_oficial:
        st.caption("Solo lectura: resultados producidos por scripts/run_caso.py (data/oficial/ o reports/ local).")
        divisa_sel = st.radio("Divisa", ["Todas", "USD", "MXN"], horizontal=True, key="divisa_oficial")
        for p in ("is", "val", "oos"):
            st.markdown(f"#### {p.upper()}")
            try:
                _render_oficial(p, divisa_sel)
            except Exception as exc:
                st.warning(f"Resultado oficial {p.upper()} no disponible: {type(exc).__name__}: {exc}")

    with sub_explo:
        st.warning("Exploración educativa: si miras VAL/OOS y vuelves a ajustar en IS, esos datos dejan de ser "
                   "fuera de muestra. Los resultados oficiales del laboratorio están en 'Resultados oficiales'.")
        st.caption(f"K (sesión): {K} · configuraciones IS probadas en esta sesión. No se registra nada fuera de la sesión.")
        if ss.aviso_descongelo:
            st.info(f"Configuración descongelada: cambiaste parámetros y K sube a {K}. "
                    "Vuelve a congelar para usar VAL y OOS.")
            ss.aviso_descongelo = False
        if ss.congelado is None:
            if st.button("🔒 Congelar configuración", key="btn_congelar", type="primary"):
                ss.congelado = {**cfg, "params": {k: dict(v) for k, v in params.items() if k in estrategias},
                                "K": K, "congelado_en": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")}
        if ss.congelado is None:
            st.caption("Configuración sin congelar: VAL y OOS deshabilitados.")
        else:
            st.success(f"Configuración congelada el {ss.congelado['congelado_en']} con K={ss.congelado['K']}. "
                       "VAL y OOS usan estos parámetros (no editables). Cualquier cambio en la barra lateral "
                       "la descongela y sube K.")

        t_is, t_val, t_oos, t_rob = st.tabs(["IS", "VAL", "OOS", "Robustez"])
        with t_is:
            if error_is:
                st.warning(f"IS no disponible: {error_is}")
            else:
                info = is_ctx["info"]
                if info["fallback"]:
                    st.info(f"La historia no cubre 2010: IS arranca en {info['particiones']['is'][0]}.")
                if info["insuficiente"]:
                    st.warning(f"IS con {info['barras_is']} barras (<252): resultados poco fiables.")
                st.caption(f"Ventana IS desde {is_ctx['inicio'].date()} hasta "
                           f"{config.SPLITS['is'][1]} · warm-up {config.WARMUP_BARS} barras")
                try:
                    _render_metricas_tab(is_ctx["resultados"], ticker, is_ctx["inicio"], f"IS · {ticker}")
                except Exception as exc:
                    st.warning(f"Backtest IS no disponible: {type(exc).__name__}: {exc}")

        with t_val:
            try:
                _render_particion("val", ss.congelado)
            except Exception as exc:
                st.warning(f"VAL no disponible: {type(exc).__name__}: {exc}")
        with t_oos:
            try:
                _render_particion("oos", ss.congelado)
            except Exception as exc:
                st.warning(f"OOS no disponible: {type(exc).__name__}: {exc}")
        with t_rob:
            try:
                _render_robustez(is_ctx, cfg, K)
            except Exception as exc:
                st.warning(f"Robustez no disponible: {type(exc).__name__}: {exc}")

# Estado final de esta pasada (congelar o descongelar cambia el estado dentro del script)
barra_estado.markdown(_html_estado(ticker, K, ultimo), unsafe_allow_html=True)
