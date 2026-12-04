"""Pruebas de robustez para estrategias (contrato docs/CONTRATO.md, sección src/robustness.py).

Todas las funciones de backtest reutilizan src.backtester.backtest (única fuente del shift(1)).
Sharpe por periodo (NO anualizado): bootstrap_bloques (sharpe por simulación), psr, dsr.
Sharpe anualizado: permutacion, walk_forward y sensibilidad (vienen de backtest).
Las funciones aleatorias son deterministas con `seed`.

Firmas principales:
    bootstrap_bloques(ret, n=1000, bloque=21, seed=42) -> dict
    permutacion(df, posicion, n=500, seed=42, **kw_backtest) -> dict
    walk_forward(df, fn, params, n_folds=5, **kw_backtest) -> dict
    sensibilidad(df, fn, grid, **kw_backtest) -> pd.DataFrame
    psr(ret, sr_bench=0.0) -> float
    dsr(ret, k, var_sr=None) -> float
    dsr_detalle(ret, k, var_sr=None) -> dict  # {'dsr', 'sr_star', 'aproximado'}
    var_sr_desde_trials(path, strategy=None) -> float | None
    veredicto(res) -> tuple[str, list[str]]

Si kw_backtest trae `inicio`, permutacion y walk_forward evalúan solo desde esa fecha: el roll
de la permutación y los folds del walk-forward se aplican solo a la ventana evaluada; el backtest
recibe el df completo para conservar el retorno y el coste de la barra de inicio.
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

from src.backtester import backtest, metricas
from src.config import THRESHOLDS

EULER_GAMMA = 0.5772156649015329
P_VALOR_MAX = 0.05   # umbral de la permutación para considerar la señal significativa
MC_P5_MIN = 0.0      # el percentil 5 del Sharpe Monte Carlo debe ser >= 0


# ==========================================
# Utilidades internas
# ==========================================
def _serie_limpia(ret) -> np.ndarray:
    """Retornos como array float sin NaN."""
    r = np.asarray(pd.Series(ret, dtype=float).dropna().values, dtype=float)
    return r


def _posicion_serie(df, posicion) -> pd.Series:
    """Posición alineada al índice de df, NaN -> 0 (igual que backtest)."""
    if not isinstance(posicion, pd.Series):
        posicion = pd.Series(posicion, index=df.index)
    return posicion.reindex(df.index).astype(float).fillna(0.0)


def _indice_inicio(df, kw: dict) -> int:
    """Posición (entera) de la primera barra de la ventana evaluada (kw['inicio']); 0 si no hay inicio.

    La ventana evaluada es df.index[i0:]. Es el único recorte que se aplica al roll de la
    permutación y a los folds del walk-forward. El backtest recibe el df COMPLETO con `inicio`:
    recortar el df desplazaría el retorno y el coste de la barra de inicio (la primera barra de
    un df recortado tiene posición efectiva 0).
    """
    inicio = kw.get("inicio")
    if inicio is None:
        return 0
    i0 = int(df.index.searchsorted(pd.Timestamp(inicio), side="left"))
    if i0 >= len(df):
        raise ValueError("inicio posterior a la última barra de df")
    return i0


def _sharpe_tramo(ret: pd.Series, idx, ppy: int, rf: float) -> float:
    """Sharpe anualizado de ret restringido a los índices de idx."""
    return metricas(ret.loc[idx], ppy=ppy, rf=rf)["sharpe"]


def _momentos(ret):
    """(sr por periodo, T, asimetría, curtosis no exceso) o None si no hay varianza."""
    r = _serie_limpia(ret)
    T = len(r)
    if T < 3:
        return None
    sd = r.std(ddof=1)
    if not sd > 0:
        return None
    sr = float(r.mean() / sd)
    skew = float(st.skew(r, bias=False))
    kurt = float(st.kurtosis(r, fisher=False, bias=False))  # normal = 3
    return sr, T, skew, kurt


def _num(valor):
    """Número finito o None (NaN, None e infinitos cuentan como ausentes)."""
    try:
        x = float(valor)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _sharpe_matriz(sim: np.ndarray) -> np.ndarray:
    """Sharpe por periodo (fila a fila) de una matriz de retornos."""
    sd = sim.std(axis=1, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        sh = sim.mean(axis=1) / sd
    return np.where(sd > 0, sh, np.nan)


def _resumen_percentiles(valores: np.ndarray) -> dict:
    p5, p50, p95 = np.nanpercentile(valores, [5, 50, 95])
    return {"p5": float(p5), "p50": float(p50), "p95": float(p95)}


# ==========================================
# Bootstrap por bloques circular
# ==========================================
def bootstrap_bloques(ret, n=1000, bloque=21, seed=42) -> dict:
    """Bootstrap por bloques circulares de retornos diarios.

    Cada simulación concatena bloques de longitud `bloque` tomados de posiciones
    aleatorias (con envoltura circular) hasta igualar la longitud original.
    Devuelve arrays por simulación (sharpe por periodo, max_dd, retorno_total),
    percentiles 5/50/95 de cada uno y prob_sharpe_neg (fracción de Sharpe < 0).
    """
    r = _serie_limpia(ret)
    T = len(r)
    if T < 2:
        raise ValueError("bootstrap_bloques necesita al menos 2 retornos")
    b = max(1, min(int(bloque), T))
    n_bloques = math.ceil(T / b)

    rng = np.random.default_rng(seed)
    inicios = rng.integers(0, T, size=(n, n_bloques))
    idx = (inicios[:, :, None] + np.arange(b)) % T          # (n, bloques, b)
    sim = r[idx.reshape(n, -1)[:, :T]]                       # (n, T)

    eq = np.cumprod(1.0 + sim, axis=1)
    pico = np.maximum.accumulate(np.maximum(eq, 1.0), axis=1)
    max_dd = (eq / pico - 1.0).min(axis=1)
    retorno_total = eq[:, -1] - 1.0
    sharpe = _sharpe_matriz(sim)

    validos = np.isfinite(sharpe)
    prob_neg = float((sharpe[validos] < 0).mean()) if validos.any() else math.nan

    return {
        "sharpe": sharpe,
        "max_dd": max_dd,
        "retorno_total": retorno_total,
        "percentiles": {
            "sharpe": _resumen_percentiles(sharpe),
            "max_dd": _resumen_percentiles(max_dd),
            "retorno_total": _resumen_percentiles(retorno_total),
        },
        "prob_sharpe_neg": prob_neg,
        "n": n,
        "bloque": b,
        "seed": seed,
    }


# ==========================================
# Permutación por desplazamientos circulares
# ==========================================
def permutacion(df, posicion, n=500, seed=42, **kw_backtest) -> dict:
    """Test de permutación: desplazamientos circulares aleatorios de la serie de posiciones.

    Conserva la exposición y (salvo en el punto de envoltura) el número de trades.
    Rompe la relación temporal entre señal y precio. Es un test de hipótesis nula
    y NO es una señal operable (no es causal a propósito).
    Con inicio, solo se barajan las posiciones desde inicio (ventana evaluada).
    p_valor = (1 + #{perm >= real}) / (1 + n), con n = permutaciones válidas. Nunca es 0:
    el mínimo posible es 1/(1+n). Sharpe anualizado (de backtest).
    """
    pos = _posicion_serie(df, posicion)
    i0 = _indice_inicio(df, kw_backtest)
    valores = pos.values
    seg = valores[i0:]          # tramo que se rueda: solo la ventana evaluada
    T = len(seg)
    if T < 2:
        raise ValueError("permutacion necesita al menos 2 barras evaluadas")

    sharpe_real = backtest(df, pos, **kw_backtest)["metricas"]["sharpe"]

    rng = np.random.default_rng(seed)
    sharpe_perm = np.empty(n, dtype=float)
    for i in range(n):
        desp = int(rng.integers(1, T))
        permutada = np.concatenate([valores[:i0], np.roll(seg, desp)])
        serie = pd.Series(permutada, index=df.index)
        sharpe_perm[i] = backtest(df, serie, **kw_backtest)["metricas"]["sharpe"]

    validos = np.isfinite(sharpe_perm)
    n_val = int(validos.sum())
    if not math.isfinite(sharpe_real) or n_val == 0:
        p_valor = math.nan
    else:
        p_valor = (1 + int((sharpe_perm[validos] >= sharpe_real).sum())) / (1 + n_val)

    return {
        "sharpe_real": sharpe_real,
        "sharpe_perm": sharpe_perm,
        "p_valor": float(p_valor),
        "n": n_val,
        "seed": seed,
    }


# ==========================================
# Walk-forward anclado (sin optimización)
# ==========================================
def walk_forward(df, fn, params, n_folds=5, **kw_backtest) -> dict:
    """Walk-forward anclado dentro del tramo IS recibido, con parámetros FIJOS.

    El df se divide en n_folds+1 bloques cronológicos. Para el fold i (1..n_folds):
    train = bloques 0..i-1 (todo lo anterior), test = bloque i.
    La señal se calcula una sola vez con fn(df, **params) sobre el df COMPLETO (necesita la
    historia de warm-up; es causal). Si hay `inicio`, los folds se parten solo dentro de la
    ventana evaluada (barras >= inicio). Sharpe anualizado (de backtest).
    wfe = media(sharpe_test) / media(sharpe_train); NaN si la media de train es <= 0 o no es finita.
    """
    if n_folds < 1:
        raise ValueError("n_folds debe ser >= 1")

    ppy = kw_backtest.get("ppy", 252)
    rf = kw_backtest.get("rf", 0.0)
    pos = _posicion_serie(df, fn(df, **params))
    idx_ev = df.index[_indice_inicio(df, kw_backtest):]   # ventana evaluada
    if len(idx_ev) < 2 * (n_folds + 1):
        raise ValueError("df demasiado corto para el número de folds")
    ret = backtest(df, pos, **kw_backtest)["ret"]

    cortes = np.array_split(np.arange(len(idx_ev)), n_folds + 1)
    filas = []
    for i in range(1, n_folds + 1):
        idx_train = idx_ev[: cortes[i][0]]   # todo lo anterior al fold (dentro de la ventana)
        idx_test = idx_ev[cortes[i]]
        filas.append({
            "fold": i,
            "train_ini": idx_train[0],
            "train_fin": idx_train[-1],
            "test_ini": idx_test[0],
            "test_fin": idx_test[-1],
            "n_train": len(idx_train),
            "n_test": len(idx_test),
            "sharpe_train": _sharpe_tramo(ret, idx_train, ppy, rf),
            "sharpe_test": _sharpe_tramo(ret, idx_test, ppy, rf),
        })

    tabla = pd.DataFrame(filas)
    sh_train = float(tabla["sharpe_train"].mean())
    sh_test = float(tabla["sharpe_test"].mean())
    if math.isfinite(sh_train) and sh_train > 0 and math.isfinite(sh_test):
        wfe = sh_test / sh_train
    else:
        wfe = math.nan

    return {
        "tabla": tabla,
        "wfe": wfe,
        "sharpe_train_medio": sh_train,
        "sharpe_test_medio": sh_test,
    }


# ==========================================
# Sensibilidad a 2 parámetros (meseta)
# ==========================================
def _meseta(M: np.ndarray) -> dict:
    """Desviación de los vecinos (8-conectados) respecto a cada celda y al centro de la rejilla.

    Menor desviación = meseta más plana (la estrategia no depende de un punto exacto).
    """
    n1, n2 = M.shape
    desv = np.full(M.shape, np.nan)

    def vecinos(i, j):
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if (di, dj) == (0, 0):
                    continue
                a, b = i + di, j + dj
                if 0 <= a < n1 and 0 <= b < n2 and np.isfinite(M[a, b]):
                    yield M[a, b]

    for i in range(n1):
        for j in range(n2):
            if np.isfinite(M[i, j]):
                vals = [abs(v - M[i, j]) for v in vecinos(i, j)]
                desv[i, j] = float(np.mean(vals)) if vals else np.nan

    ci, cj = n1 // 2, n2 // 2
    centro = M[ci, cj]
    vec_centro = [abs(v - centro) for v in vecinos(ci, cj)]
    dev_centro = float(np.mean(vec_centro)) if (np.isfinite(centro) and vec_centro) else math.nan
    return {
        "sharpe_centro": float(centro),
        "desv_vecinos_centro": dev_centro,
        "desv_media": float(np.nanmean(desv)) if np.isfinite(desv).any() else math.nan,
    }


def sensibilidad(df, fn, grid: dict, **kw_backtest) -> pd.DataFrame:
    """Matriz de Sharpe (anualizado) sobre exactamente 2 parámetros.

    grid = {"param1": [valores...], "param2": [valores...]}.
    Índice = param1, columnas = param2. La medida de meseta se guarda en
    `resultado.attrs["meseta"]` (dict con sharpe_centro, desv_vecinos_centro, desv_media).
    """
    if len(grid) != 2:
        raise ValueError("sensibilidad requiere exactamente 2 parámetros en grid")
    (p1, v1), (p2, v2) = list(grid.items())
    v1, v2 = list(v1), list(v2)

    M = np.full((len(v1), len(v2)), np.nan)
    for i, a in enumerate(v1):
        for j, b in enumerate(v2):
            pos = fn(df, **{p1: a, p2: b})
            M[i, j] = backtest(df, pos, **kw_backtest)["metricas"]["sharpe"]

    out = pd.DataFrame(M, index=pd.Index(v1, name=p1), columns=pd.Index(v2, name=p2))
    out.attrs["meseta"] = _meseta(M)
    return out


# ==========================================
# PSR / DSR (Bailey & López de Prado)
# ==========================================
def psr(ret, sr_bench=0.0) -> float:
    """Probabilistic Sharpe Ratio: P(SR verdadero > sr_bench).

    PSR = Phi( (SR - SR*) * sqrt(T-1) / sqrt(1 - g3*SR + (g4-1)/4 * SR^2) ),
    con SR por periodo (no anualizado), g3 = asimetría, g4 = curtosis (normal = 3).
    """
    m = _momentos(ret)
    if m is None:
        return math.nan
    sr, T, g3, g4 = m
    denom = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr ** 2
    if denom <= 0:
        return math.nan
    z = (sr - sr_bench) * math.sqrt(T - 1) / math.sqrt(denom)
    return float(st.norm.cdf(z))


def dsr_detalle(ret, k: int, var_sr=None) -> dict:
    """Deflated Sharpe Ratio con detalle: {'dsr': float, 'sr_star': float, 'aproximado': bool}.

    SR* = sqrt(V) * [ (1-g) * Phi^-1(1 - 1/k) + g * Phi^-1(1 - 1/(k*e)) ], g = Euler-Mascheroni.
    V = var_sr si se da (varianza entre ensayos del Sharpe por periodo, ver var_sr_desde_trials).
    Si no se da, usa la aproximación de un solo estimador (1 - g3*SR + (g4-1)/4 * SR^2) / (T-1)
    y aproximado=True. Con k = 1, SR* = 0, DSR = PSR y aproximado=False.
    """
    k = int(k)
    if k < 1:
        raise ValueError("k debe ser >= 1")
    m = _momentos(ret)
    if m is None:
        return {"dsr": math.nan, "sr_star": math.nan, "aproximado": k > 1 and var_sr is None}
    sr, T, g3, g4 = m
    if k == 1:
        sr0, aprox = 0.0, False
    else:
        aprox = var_sr is None
        if aprox:
            var_sr = (1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr ** 2) / (T - 1)
        if not (var_sr >= 0):
            return {"dsr": math.nan, "sr_star": math.nan, "aproximado": aprox}
        sr0 = math.sqrt(var_sr) * (
            (1.0 - EULER_GAMMA) * st.norm.ppf(1.0 - 1.0 / k)
            + EULER_GAMMA * st.norm.ppf(1.0 - 1.0 / (k * math.e))
        )
    return {"dsr": psr(ret, sr_bench=sr0), "sr_star": float(sr0), "aproximado": bool(aprox)}


def dsr(ret, k: int, var_sr=None) -> float:
    """Deflated Sharpe Ratio (float). Ver dsr_detalle para la bandera `aproximado`."""
    return dsr_detalle(ret, k, var_sr=var_sr)["dsr"]


def var_sr_desde_trials(path=".quantlab/trials.jsonl", strategy=None, ppy=252):
    """Varianza entre ensayos del Sharpe por periodo, para V del DSR.

    Lee los registros de `path` con partition 'is' (o sin partición), filtra por `strategy`
    si se da y usa metrics.sr_per_period; si falta, metrics.sharpe / sqrt(ppy).
    Devuelve la varianza muestral (ddof=1) si hay >= 2 ensayos con Sharpe, o None en otro caso
    (entonces dsr_detalle usa la aproximación y devuelve aproximado=True).
    """
    p = Path(path)
    if not p.is_file():
        return None
    srs = []
    with open(p, encoding="utf-8") as fh:
        for linea in fh:
            if not linea.strip():
                continue
            t = json.loads(linea)
            if t.get("partition", "is") != "is":
                continue
            if strategy is not None and t.get("strategy") != strategy:
                continue
            met = t.get("metrics") or {}
            sr = _num(met.get("sr_per_period"))
            if sr is None:
                sh = _num(met.get("sharpe"))
                sr = sh / math.sqrt(ppy) if sh is not None else None
            if sr is not None:
                srs.append(sr)
    if len(srs) < 2:
        return None
    return float(np.var(srs, ddof=1))


# ==========================================
# Veredicto
# ==========================================
def _veredicto_base(res: dict, aplica_wfe: bool = True) -> tuple[str, list[str]]:
    """Reglas de robustez sin control de Sharpe (ver veredicto)."""
    min_trades = THRESHOLDS["min_trades"]
    n_trades = _num(res.get("n_trades"))
    if n_trades is None or n_trades < min_trades:
        return "NO_CONCLUYENTE", [f"n_trades={res.get('n_trades')} < min_trades={min_trades}"]

    fallos, ausentes, ok = [], [], []

    dsr_v = _num(res.get("dsr"))
    if dsr_v is None:
        ausentes.append("dsr")
    elif dsr_v < THRESHOLDS["dsr_min"]:
        fallos.append(f"dsr={dsr_v:.3f} < dsr_min={THRESHOLDS['dsr_min']}")
    else:
        ok.append(f"dsr={dsr_v:.3f}")

    if aplica_wfe:   # fuera de IS el walk-forward no aplica: no cuenta ni como fallo ni como ausencia
        wfe_v = _num(res.get("wfe"))
        if wfe_v is None:
            ausentes.append("wfe")
        elif wfe_v < THRESHOLDS["wfe_min"]:
            fallos.append(f"wfe={wfe_v:.3f} < wfe_min={THRESHOLDS['wfe_min']}")
        else:
            ok.append(f"wfe={wfe_v:.3f}")

    p_v = _num(res.get("p_valor"))
    if p_v is None:
        ausentes.append("p_valor")
    elif p_v > P_VALOR_MAX:
        fallos.append(f"p_valor permutación={p_v:.3f} > {P_VALOR_MAX}")
    else:
        ok.append(f"p_valor={p_v:.3f}")

    mc_p5 = _num(res.get("sharpe_mc_p5"))
    if mc_p5 is None:
        ausentes.append("sharpe_mc_p5")
    elif mc_p5 < MC_P5_MIN:
        fallos.append(f"sharpe Monte Carlo p5={mc_p5:.3f} < 0")
    else:
        ok.append(f"sharpe_mc_p5={mc_p5:.3f}")

    if fallos:
        if ausentes:
            fallos.append(f"ausentes (no evaluados): {ausentes}")
        return "FRAGIL", fallos
    if ausentes:
        return "NO_CONCLUYENTE", [f"faltan métricas: {ausentes}"]
    return "ROBUSTA", ok


def veredicto(res: dict, aplica_wfe: bool = True) -> tuple[str, list[str]]:
    """Veredicto de robustez: (veredicto, motivos). veredicto en {ROBUSTA, FRAGIL, NO_CONCLUYENTE}.

    res esperado (claves; None/NaN = dato ausente):
        n_trades, dsr, wfe, p_valor (permutación), sharpe_mc_p5 (bootstrap percentil 5),
        sharpe_anual (opcional, Sharpe anualizado de la estrategia).
    Reglas base (umbrales de src.config.THRESHOLDS):
        - NO_CONCLUYENTE si n_trades < min_trades (prioridad máxima).
        - FRAGIL si dsr < dsr_min, o wfe < wfe_min, o p_valor > 0.05, o sharpe_mc_p5 < 0.
        - NO_CONCLUYENTE si no hay fallos pero falta alguna métrica.
        - ROBUSTA en otro caso.
    aplica_wfe (por defecto True): si es False (VAL/OOS, donde el walk-forward no aplica) el wfe
        se ignora por completo: su ausencia no lleva a NO_CONCLUYENTE y no se evalúa contra wfe_min.
    Reglas de Sharpe anual (solo si sharpe_anual es finito):
        - sharpe_anual > sharpe_impossible: FRAGIL forzado (motivo "posible fuga/lookahead"),
          aunque n_trades sea bajo.
        - sharpe_anual > sharpe_alert: motivo "ALERTA: ..." sin cambiar el veredicto.
    """
    sh = _num(res.get("sharpe_anual"))
    motivos_sh, alertas = [], []
    forzar_fragil = False
    if sh is not None:
        if sh > THRESHOLDS["sharpe_impossible"]:
            forzar_fragil = True
            motivos_sh.append(
                f"posible fuga/lookahead: sharpe anual={sh:.2f} > sharpe_impossible={THRESHOLDS['sharpe_impossible']}"
            )
        if sh > THRESHOLDS["sharpe_alert"]:
            alertas.append(f"ALERTA: sharpe anual={sh:.2f} > sharpe_alert={THRESHOLDS['sharpe_alert']}")

    v, motivos = _veredicto_base(res, aplica_wfe=aplica_wfe)
    if forzar_fragil:
        v = "FRAGIL"
    return v, motivos_sh + motivos + alertas
