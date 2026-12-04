"""Motor de backtest causal (contrato docs/CONTRATO.md).

Única fuente del shift(1) de posiciones: la señal en t se ejecuta en t+1.
"""
import math

import numpy as np
import pandas as pd

CLAVES_METRICAS = ["retorno_total", "cagr", "vol_anual", "sharpe", "sortino",
                   "max_dd", "n_trades", "win_rate", "exposicion"]


def metricas(ret, ppy=252, rf=0.0) -> dict:
    """Métricas de una serie de retornos por periodo (fracciones, no %).

    Sharpe = mean(ret - rf/ppy) / std(ret) * sqrt(ppy).
    Sortino usa la desviación a la baja sqrt(mean(min(exceso, 0)^2)) sobre todas las barras.
    max_dd sobre la curva de capital (pico inicial = 1).
    n_trades, win_rate y exposicion no se pueden deducir solo de ret: backtest() los rellena.
    """
    r = pd.Series(ret, dtype=float).dropna()
    n = len(r)
    m = {k: math.nan for k in CLAVES_METRICAS}
    if n < 2:
        return m

    eq = (1.0 + r).cumprod()
    eq_final = float(eq.iloc[-1])
    m["retorno_total"] = eq_final - 1.0
    m["cagr"] = eq_final ** (ppy / n) - 1.0 if eq_final > 0 else math.nan
    m["vol_anual"] = float(r.std() * math.sqrt(ppy))

    exceso = r - rf / ppy
    sd = exceso.std()
    if sd > 0:
        m["sharpe"] = float(exceso.mean() / sd * math.sqrt(ppy))
    dd_baja = math.sqrt(float(np.mean(np.minimum(exceso.values, 0.0) ** 2)))
    if dd_baja > 0:
        m["sortino"] = float(exceso.mean() / dd_baja * math.sqrt(ppy))

    pico = eq.cummax().clip(lower=1.0)
    m["max_dd"] = float((eq / pico - 1.0).min())
    return m


def _tramos(pos: np.ndarray, ret: np.ndarray, idx: pd.Index) -> pd.DataFrame:
    """Tramos con posición != 0. El retorno del tramo incluye la barra de salida a cash (coste de salida)."""
    registros = []
    n = len(pos)
    i = 0
    while i < n:
        if pos[i] == 0:
            i += 1
            continue
        signo = np.sign(pos[i])
        j = i
        while j < n and pos[j] != 0 and np.sign(pos[j]) == signo:
            j += 1
        fin = j + 1 if (j < n and pos[j] == 0) else j
        ret_tramo = float(np.prod(1.0 + ret[i:fin]) - 1.0)
        registros.append({"entrada": idx[i], "salida": idx[j] if j < n else idx[-1], "ret": ret_tramo})
        i = j
    return pd.DataFrame(registros, columns=["entrada", "salida", "ret"])


def backtest(df, posicion, cost_bps=10, rf=0.0, ppy=252, long_only=True, inicio=None) -> dict:
    """Backtest causal con costes.

    - Orden al cierre (idealización a declarar): la posición decidida al cierre de t gana
      Close[t]->Close[t+1]. Implementación: pos_ej = posicion.shift(1) y
      ret[t] = pos_ej[t] * (Close[t]/Close[t-1] - 1), es decir, pos[t-1] gana el retorno t-1 -> t.
    - Coste: (cost_bps/2)/1e4 * |Δpos_ej| en cada barra de cambio. Cada pata (entrada o salida)
      cuesta cost_bps/2; el round-trip cuesta cost_bps en total (cost_bps es ida y vuelta).
    - inicio (ventana de evaluación): métricas y tramos usan solo las barras >= inicio.
      Si hay posición abierta en inicio y viene heredada de antes (sin cambio en esa barra),
      se cobra una pata de entrada en inicio, como si se abriera ahí, porque la entrada real
      queda fuera de la ventana. Si la posición cambia en inicio, el coste ya lo cubre Δpos.
    - Equity y bh_equity se rebasan a 1.0 en la barra anterior a inicio (base de la ventana) y
      valen 1.0 antes de ella. En inicio valen 1 + ret[inicio], porque las métricas incluyen
      el retorno de esa barra; así retorno_total == equity[-1] - 1.
    - ret es la serie completa (incluye barras previas a inicio); las métricas usan ret >= inicio.
    """
    close = df["Close"].astype(float)
    if not isinstance(posicion, pd.Series):
        posicion = pd.Series(posicion, index=df.index)
    pos = posicion.reindex(df.index).astype(float).fillna(0.0)
    if long_only:
        pos = pos.clip(lower=0.0)

    pos_ej = pos.shift(1).fillna(0.0)  # posición efectiva en t (única shift(1) de posiciones)
    ret_mercado = close.pct_change().fillna(0.0)
    costo = (cost_bps / 2 / 1e4) * pos_ej.diff().abs().fillna(0.0)  # cada pata = mitad del ida y vuelta
    ret = pos_ej * ret_mercado - costo

    if inicio is not None:
        mask = np.asarray(ret.index >= pd.Timestamp(inicio))
    else:
        mask = np.ones(len(ret), dtype=bool)

    # Entrada en inicio para posiciones heredadas (ver docstring)
    if mask.any():
        i0 = int(np.argmax(mask))
        if inicio is not None and i0 > 0 and pos_ej.iloc[i0] != 0 and pos_ej.iloc[i0] == pos_ej.iloc[i0 - 1]:
            ret.iloc[i0] = ret.iloc[i0] - (cost_bps / 2 / 1e4) * abs(pos_ej.iloc[i0])

    # Equity con base 1.0 en la ventana (ver docstring)
    eq = np.ones(len(ret))
    eq[mask] = np.cumprod(1.0 + ret.values[mask])
    equity = pd.Series(eq, index=ret.index)
    beq = np.ones(len(ret))
    beq[mask] = np.cumprod(1.0 + ret_mercado.values[mask])
    bh_equity = pd.Series(beq, index=ret.index)

    ret_ev = ret[mask]
    bh_ev = ret_mercado[mask]
    pos_ev = pos_ej[mask]

    trades = _tramos(pos_ev.values, ret_ev.values, ret_ev.index)

    m = metricas(ret_ev, ppy, rf)
    m["n_trades"] = int(len(trades))
    m["win_rate"] = float((trades["ret"] > 0).mean()) if len(trades) else math.nan
    m["exposicion"] = float((pos_ev != 0).mean()) if len(pos_ev) else math.nan

    mb = metricas(bh_ev, ppy, rf)
    mb["n_trades"] = 1
    mb["win_rate"] = float(mb["retorno_total"] > 0) if not math.isnan(mb["retorno_total"]) else math.nan
    mb["exposicion"] = 1.0

    return {
        "ret": ret,
        "equity": equity,
        "bh_ret": ret_mercado,
        "bh_equity": bh_equity,
        "trades": trades,
        "metricas": m,
        "metricas_bh": mb,
    }


# ==========================================
# Wrappers de compatibilidad (app.py)
# ==========================================
def calcular_rendimientos(df, col_precio='Close', columnas_posicion=None):
    """Compatibilidad: añade Retorno_Mercado, Ret_* y Cum_* sin costes ni long-only.

    El shift(1) se delega en backtest().
    """
    if columnas_posicion is None:
        columnas_posicion = []

    df['Retorno_Mercado'] = df[col_precio].pct_change()
    columnas_retornos = ['Retorno_Mercado']
    tmp = pd.DataFrame({'Close': df[col_precio]}, index=df.index)

    for col_pos in columnas_posicion:
        nombre_ret = col_pos.replace('Pos_', 'Ret_')
        res = backtest(tmp, df[col_pos], cost_bps=0, long_only=False)
        df[nombre_ret] = res['ret']
        columnas_retornos.append(nombre_ret)

    for col in columnas_retornos:
        df[f'Cum_{col}'] = (1 + df[col].fillna(0)).cumprod()

    return df, columnas_retornos


def calcular_metricas(df, columnas_retornos, nombres_estrategias):
    """Compatibilidad: tabla de métricas en % con el formato antiguo de app.py."""
    resultados = []
    nombres_completos = ['Buy & Hold (Mercado)'] + nombres_estrategias

    for nombre, col in zip(nombres_completos, columnas_retornos):
        retorno_total = (df[f'Cum_{col}'].iloc[-1] - 1) * 100
        std_dev = df[col].std()
        volatilidad_anual = std_dev * np.sqrt(252) * 100
        sharpe = (df[col].mean() / std_dev) * np.sqrt(252) if std_dev > 0 else 0

        cum_ret = df[f'Cum_{col}']
        rolling_max = cum_ret.cummax()
        drawdown = (cum_ret - rolling_max) / rolling_max
        max_drawdown = drawdown.min() * 100

        resultados.append({
            'Estrategia': nombre + " (Long-Only)",
            'Retorno Total (%)': round(retorno_total, 2),
            'Volatilidad Anual (%)': round(volatilidad_anual, 2),
            'Max Drawdown (%)': round(max_drawdown, 2),
            'Sharpe Ratio': round(sharpe, 2)
        })

    return pd.DataFrame(resultados)
