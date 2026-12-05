"""Caso de estudio: estrategias E1-E4 sobre varios tickers, en una partición (is, val, oos).

Uso (desde la raíz del proyecto):
    python scripts/run_caso.py --particion is
    python scripts/run_caso.py --particion is --dry-run --sims 50 --tickers SPY QQQ

Reglas que aplica (docs/CONTRATO.md v1.1):
- Datos: descargar hasta el fin de la partición + 1 día (nunca posteriores); recortar con
  WARMUP_BARS y assert_dentro. Un ticker que falla (red, vacío, insuficiente) se excluye con motivo.
- Costes: config.COST_BPS_RT (ida y vuelta). Ejecución al cierre de t (la de backtest).
- Exposición = fracción de días evaluados con posición efectiva (señal recortada a long-only y
  desplazada con shift(1)) distinta de 0. Es la misma posición que usa la curva de capital.
- Trades: tramos de posición efectiva != 0 (trades_<ticker>.csv). Profit factor = suma de ganancias /
  |suma de pérdidas| de los trades netos, por estrategia, sobre los tickers ppy=252 del agregado.
- Agregado equiponderado: solo tickers ppy=252 (cripto fuera, se reporta por separado). Calendario =
  fechas de SPY en la ventana evaluada; pesos 1/N_t entre tickers ya en evaluación en t (N_t = nº de
  tickers cuya ventana evaluada contiene t); un ticker sin cotización ese día aporta 0. Sin conversión
  FX (USD y MXN en moneda local). ppy del agregado = 252.
- K del DSR = configuraciones IS evaluadas = sum(1 + puntos de sensibilidad no centrales) por estrategia
  (36 con 4 estrategias y rejilla 3x3). Los tickers no son configuraciones y no cuentan en K.
  registros_trials_total (líneas de trials.jsonl) se reporta aparte: no es K.
- VAL/OOS: solo con el archivo de desbloqueo del usuario, reports/caso_is/config_congelada.json y un
  único uso por partición: si ya hay cualquier ensayo de esa partición en trials.jsonl, rechazo aunque
  la config cambie. Solo se puede ejecutar en la raíz real del proyecto (no con --raiz distinto).
  Orden: calcular todo -> escribir resumen.json (con el sha256 de config_congelada.json) -> registrar
  (log_trial) -> resto de salidas. Si falla antes de resumen.json no se registra nada. Si falla después,
  la partición ya queda marcada como usada (lo seguro). Si en VAL/OOS ningún ticker se evalúa (todos
  excluidos), no se escriben salidas: se registra un ensayo marcador {'abortado': True, 'motivo': ...}
  (la partición queda usada) y se sale con código 3.
- Sensibilidad (solo IS, sobre SPY): grid 3x3 de 2 parámetros por estrategia. El punto central es la
  corrida por defecto y no se registra.
- Registro: quantlab.ledger.log_trial. El tipo de corrida va en `agent`
  ('run_caso:corrida' o 'run_caso:sensibilidad'). El ticker va dentro de `params`. En IS no se
  vuelve a registrar una configuración que ya consta en trials.jsonl (mismo config_hash).
- Exportación (no dry-run): resumen.json, resumen.md, equity_*.csv y trades_*.csv se copian a
  data/oficial/caso_<p>/ (lo lee la app). Se sobrescriben los archivos con el mismo
  nombre; no se borran los de tickers que ya no se evalúan.
- --dry-run: datos sintéticos, sin red, sin registro y sin exportar. Salida por defecto reports/caso_<p>_dryrun.
- --recalcular-sims (solo val|oos, raíz real, sin dry-run): repite el cálculo con otro --sims sin consumir la
  partición. Exige UNLOCK, config_congelada.json y un data/oficial/caso_<p>/resumen.json previo con el mismo
  config_congelada_sha256. Si algún valor puntual (retorno, vol, max DD, Sharpe por ticker/estrategia y agregado;
  n_trades exacto) difiere del previo (tolerancia 0,5 % relativo), aborta con exit 5 sin escribir nada.
  No registra ensayos. Sobrescribe la salida oficial con una nota de recálculo.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import shutil
import sys
import zlib
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ_REPO = Path(__file__).resolve().parents[1]       # raíz del proyecto (app + reports/ + .quantlab/)
RAIZ_PROYECTO = RAIZ_REPO                             # layout plano: la raíz del repo es la del proyecto
CARPETA_APP = RAIZ_REPO / "data" / "oficial"          # destino de la exportación para la app
TOOLKIT = Path("C:/Users/leono/OneDrive/Documentos/QUANT TRADING/AI QUANTS LAB/core/toolkit")
for _ruta in (RAIZ_REPO, TOOLKIT):
    if str(_ruta) not in sys.path:
        sys.path.insert(0, str(_ruta))

from quantlab import ledger  # noqa: E402
from src import config  # noqa: E402
from src.backtester import backtest, metricas  # noqa: E402
from src.data import MIN_BARS_IS, assert_dentro, descargar, recortar  # noqa: E402
from src.robustness import (bootstrap_bloques, dsr_detalle, permutacion, psr,  # noqa: E402
                            sensibilidad, veredicto, var_sr_desde_trials, walk_forward)
from src.strategies import STRATEGIES  # noqa: E402

ESTRATEGIAS = ["E1", "E2", "E3", "E4"]
INICIO_DESCARGA = "2005-01-01"
N_FOLDS = 5
BLOQUE = 21
SEMILLA = 42
SIMS_DEFECTO = 300     # borrador; usar 1000 para el reporte final
PPY_AGREGADO = 252     # el agregado solo mezcla tickers de 252 periodos (excluye cripto)
# Ejes de sensibilidad elegidos por estrategia (2 parámetros de DEFAULT_PARAMS, grid 3x3 con el default al centro).
# E1 no tiene parámetros de EMA: se usan el umbral ADX y la ventana de cruce MACD.
EJES_SENSIBILIDAD = {
    "E1": {"adx_min": [20, 25, 30], "ventana_cruce": [2, 3, 4]},
    "E2": {"rsi_sobreventa": [25, 30, 35], "max_barras": [5, 10, 15]},
    "E3": {"tol_squeeze": [1.0, 1.1, 1.2], "ventana_squeeze": [3, 5, 8]},
    "E4": {"nivel_sobreventa": [15, 20, 25], "max_barras": [10, 20, 30]},
}
K_DEFINICION = ("K = configuraciones IS evaluadas: por estrategia, 1 (corrida por defecto) + puntos no centrales "
                "de la rejilla de sensibilidad; K = suma de estrategias. Los tickers no son configuraciones y no "
                "cuentan en K. registros_trials_total = líneas de .quantlab/trials.jsonl (todas las particiones y "
                "agentes) al escribir resumen.json; es un dato aparte, no K.")


class RechazoError(Exception):
    """Ejecución rechazada por reglas de partición (no es un fallo de código)."""


# ==========================================
# Datos
# ==========================================
def _sintetico(ticker: str, fin: pd.Timestamp) -> pd.DataFrame:
    """OHLCV sintético determinista (solo dry-run). No toca la red ni datos reales."""
    rng = np.random.default_rng(zlib.crc32(ticker.encode()))
    idx = pd.bdate_range(INICIO_DESCARGA, fin)
    n = len(idx)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n)))
    apertura = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.003, n))
    alto = np.maximum(apertura, close) * (1 + np.abs(rng.normal(0, 0.005, n)))
    bajo = np.minimum(apertura, close) * (1 - np.abs(rng.normal(0, 0.005, n)))
    volumen = rng.integers(100_000, 10_000_000, n).astype(float)
    return pd.DataFrame({"Open": apertura, "High": alto, "Low": bajo, "Close": close,
                         "Volume": volumen}, index=idx)


def _obtener(ticker: str, particion: str, dry_run: bool) -> pd.DataFrame:
    """Histórico completo hasta el fin de la partición (sin datos posteriores)."""
    fin = pd.Timestamp(config.SPLITS[particion][1])
    if dry_run:
        return _sintetico(ticker, fin)
    fin_excl = (fin + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    return descargar(ticker, start=INICIO_DESCARGA, end=fin_excl)


def _preparar(df_full: pd.DataFrame, particion: str):
    """(recorte, inicio_evaluacion, motivo). recorte None si la historia no basta."""
    try:
        rec, inicio = recortar(df_full, particion, config.WARMUP_BARS)
    except ValueError as exc:
        return None, None, f"sin datos utilizables: {exc}"
    assert_dentro(rec, particion)
    barras = int((rec.index >= inicio).sum())
    if barras < MIN_BARS_IS:
        return None, None, f"{barras} barras evaluadas < {MIN_BARS_IS}"
    return rec, inicio, ""


def _normalizar_tickers(tickers) -> list[str]:
    """Quita espacios, pasa a mayúsculas (símbolos Yahoo) y elimina duplicados conservando el orden."""
    limpios = [t.strip().upper() for t in tickers if t and t.strip()]
    return list(dict.fromkeys(limpios))


# ==========================================
# Partición VAL/OOS
# ==========================================
def _ruta_trials(raiz: Path) -> Path:
    return raiz / ".quantlab" / "trials.jsonl"


def _ruta_congelada(raiz: Path) -> Path:
    return raiz / "reports" / "caso_is" / "config_congelada.json"


FAMILIA_RUN_CASO = frozenset([*ESTRATEGIAS, "run_caso"])   # incluye el marcador 'run_caso:abortado'


def _ensayos_previos(raiz: Path, particion: str, familia) -> list[dict]:
    """Ensayos de la partición cuya estrategia pertenece a 'familia' (p. ej. V5 o E1-E4).

    Ignora los registros de tipo 'correction'. Así el uso único de una partición se aplica por familia:
    un ensayo de otra estrategia en la misma partición no bloquea.
    """
    return [t for t in ledger.read_jsonl(_ruta_trials(raiz))
            if t.get("partition") == particion and t.get("type") != "correction"
            and t.get("strategy") in familia]


def _hay_desbloqueo(particion: str, raiz: Path) -> bool:
    """True si el usuario ha creado .quantlab/UNLOCK_<PARTICION> (solo lo crea el usuario)."""
    return (raiz / ".quantlab" / f"UNLOCK_{particion.upper()}").is_file()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verificar_particion(particion: str, estrategias: list[str], raiz: Path, recalcular: bool = False) -> dict | None:
    """VAL/OOS: exige desbloqueo, config congelada y ningún ensayo previo de la partición.

    Devuelve los params congelados (None en IS). Un solo uso por partición: cualquier ensayo previo de
    esa partición en trials.jsonl rechaza la corrida, aunque la config congelada haya cambiado.
    Con recalcular=True (--recalcular-sims) ese único candado se omite; el resto se mantiene.
    """
    if particion == "is":
        return None
    if not _hay_desbloqueo(particion, raiz):
        raise RechazoError(f"{particion.upper()} requiere el archivo de desbloqueo UNLOCK_{particion.upper()} (lo crea el usuario).")
    congelada_path = _ruta_congelada(raiz)
    if not congelada_path.is_file():
        raise RechazoError("Falta reports/caso_is/config_congelada.json (lo congela el usuario tras IS).")
    datos = json.loads(congelada_path.read_text(encoding="utf-8"))
    congelada = datos.get("estrategias")
    if not isinstance(congelada, dict):
        raise RechazoError("config_congelada.json no tiene la clave 'estrategias'.")
    faltan = [e for e in estrategias if e not in congelada]
    if faltan:
        raise RechazoError(f"config_congelada.json no define {faltan}.")

    if not recalcular:
        previos = _ensayos_previos(raiz, particion, FAMILIA_RUN_CASO)
        if previos:
            raise RechazoError(f"{particion.upper()} ya tiene {len(previos)} ensayo(s) de E1-E4 registrados (primero: "
                               f"{previos[0].get('ts')}). Un solo uso por partición de la familia, aunque la config cambie.")
    return {e: {**config.DEFAULT_PARAMS[e], **congelada[e]} for e in estrategias}


def _verificar_recalculo(particion: str, raiz: Path) -> dict:
    """--recalcular-sims: exige el resumen oficial previo (data/oficial/caso_<p>/) con el mismo sha256 de
    config_congelada.json. Devuelve ese resumen previo; es la referencia para comparar valores puntuales."""
    previo_path = CARPETA_APP / f"caso_{particion}" / "resumen.json"
    if not previo_path.is_file():
        raise RechazoError(f"No hay resumen oficial previo ({previo_path}); el recálculo solo compara contra uno.")
    previo = json.loads(previo_path.read_text(encoding="utf-8"))
    sha_previo = previo.get("config_congelada_sha256")
    sha_actual = _sha256(_ruta_congelada(raiz))
    if sha_previo != sha_actual:
        raise RechazoError(f"config_congelada_sha256 distinto: previo={sha_previo}, actual={sha_actual}. "
                           "La configuración congelada cambió: eso no es un recálculo.")
    return previo


# ==========================================
# Métricas por ticker×estrategia
# ==========================================
def _avisos_sharpe(sh) -> list[str]:
    if sh is None or not math.isfinite(sh):
        return []
    if sh > config.THRESHOLDS["sharpe_impossible"]:
        return ["FRAGIL: sharpe > 10, posible fuga"]
    if sh > config.THRESHOLDS["sharpe_alert"]:
        return ["ALERTA: sharpe > 3"]
    return []


def _posicion_efectiva(senal: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Posición efectiva en t: señal alineada, recortada a long-only y desplazada 1 barra (como backtest)."""
    pos = pd.Series(senal).reindex(index).astype(float).fillna(0.0).clip(lower=0.0)
    return pos.shift(1).fillna(0.0)


def _exposicion(pos_efectiva: pd.Series, inicio) -> float:
    """Fracción de días evaluados (>= inicio) con posición efectiva != 0."""
    ev = pos_efectiva[pos_efectiva.index >= inicio]
    return float((ev != 0).mean()) if len(ev) else math.nan


def _marcar_abierto(trades: pd.DataFrame, pos_efectiva: pd.Series, inicio) -> pd.DataFrame:
    """Añade 'abierto' = True si el último trade sigue con posición al final de la ventana."""
    tr = trades.copy()
    tr["abierto"] = False
    ev = pos_efectiva[pos_efectiva.index >= inicio]
    if len(tr) and len(ev) and ev.iloc[-1] != 0:
        tr.loc[tr.index[-1], "abierto"] = True
    return tr


def _profit_factor(rets) -> float | None:
    """Suma de ganancias / |suma de pérdidas| de retornos de trade. None sin trades o sin pérdidas."""
    r = pd.Series(rets, dtype=float).dropna()
    perdidas = -r[r < 0].sum()
    if r.empty or perdidas == 0:
        return None
    return float(r[r > 0].sum() / perdidas)


def _evaluar(rec, inicio, ppy, estr, params, sims, es_is) -> dict:
    """Backtest, bootstrap, permutación, PSR y (solo IS) walk-forward de una estrategia en un ticker.

    El DSR se calcula después, cuando se conocen K y var_sr (ver main).
    """
    fn = STRATEGIES[estr]["fn"]
    senal = fn(rec, **params)
    kw = dict(cost_bps=config.COST_BPS_RT, ppy=ppy, long_only=True, inicio=inicio)
    res = backtest(rec, senal, **kw)
    m, mb = res["metricas"], res["metricas_bh"]
    ret_ev = res["ret"][res["ret"].index >= inicio]
    pe = _posicion_efectiva(senal, rec.index)
    boot = bootstrap_bloques(ret_ev, n=sims, bloque=BLOQUE, seed=SEMILLA)
    perm = permutacion(rec, senal, n=max(1, sims // 2), seed=SEMILLA, **kw)
    wfe = walk_forward(rec, fn, params, n_folds=N_FOLDS, **kw)["wfe"] if es_is else None
    sh, sh_bh = m["sharpe"], mb["sharpe"]
    fila = {
        "estrategia": estr,
        "n_trades": m["n_trades"],
        "sharpe": sh, "sharpe_bh": sh_bh,
        "cagr": m["cagr"], "cagr_bh": mb["cagr"],
        "max_dd": m["max_dd"], "max_dd_bh": mb["max_dd"],
        "retorno_total": m["retorno_total"], "retorno_bh": mb["retorno_total"],
        "vol_anual": m["vol_anual"], "vol_bh": mb["vol_anual"],
        "sortino": m["sortino"], "sortino_bh": mb["sortino"],
        "n_trades_bh": mb["n_trades"], "win_rate_bh": mb["win_rate"], "exposicion_bh": mb["exposicion"],
        "profit_factor": _profit_factor(res["trades"]["ret"]),
        "profit_factor_bh": _profit_factor([mb["retorno_total"]]),   # B&H = un solo tramo
        "win_rate": m["win_rate"], "exposicion": _exposicion(pe, inicio),
        "psr": psr(ret_ev),
        "sharpe_mc_p5_anual": boot["percentiles"]["sharpe"]["p5"] * math.sqrt(ppy),
        "prob_sharpe_neg": boot["prob_sharpe_neg"],
        "p_valor_perm": perm["p_valor"],
        "wfe": wfe,
        "supera_bh_sharpe": bool(sh > sh_bh),
        "supera_bh_mdd": bool(m["max_dd"] > mb["max_dd"]),
        "avisos": _avisos_sharpe(sh),
    }
    trades = _marcar_abierto(res["trades"], pe, inicio)
    return {"fila": fila, "res": res, "ret_ev": ret_ev, "senal": senal, "trades": trades,
            "metricas_log": _metricas_log(ret_ev, m)}


def _metricas_log(ret_ev: pd.Series, m: dict) -> dict:
    """Métricas que se registran en trials.jsonl (sr_per_period = Sharpe por periodo, sin anualizar)."""
    r = ret_ev.dropna()
    sd = r.std(ddof=1)
    return {"sr_per_period": float(r.mean() / sd) if sd > 0 else None,
            "sharpe": m["sharpe"], "n_trades": m["n_trades"], "cagr": m["cagr"], "max_dd": m["max_dd"]}


def _entrada_ticker(t, estr, rec, inicio, out, params_e, particion) -> dict:
    """Resultado de una estrategia en un ticker, con su registro pendiente (aún sin log_trial)."""
    ppy, div = config.ppy(t), config.divisa(t)
    i0 = int(rec.index.searchsorted(inicio))
    fila = {"ticker": t, "estrategia": estr, "divisa": div, "ppy": ppy, "en_agregado": ppy == PPY_AGREGADO,
            "particion": particion, "inicio_eval": inicio, "barras_eval": int((rec.index >= inicio).sum()),
            **out["fila"]}
    return {
        "ticker": t, "estrategia": estr, "ppy": ppy, "fila": fila, "ret_ev": out["ret_ev"],
        "equity": out["res"]["equity"], "bh": out["res"]["bh_equity"], "rec": rec, "inicio": inicio,
        "trades": out["trades"],
        "bh_ret_ev": out["res"]["bh_ret"][out["res"]["bh_ret"].index >= inicio],
        "datos": {"ticker": t, "rec": rec, "inicio": inicio, "senal": out["senal"], "i0": i0, "ppy": ppy},
        "pendiente": _pendiente(estr, {**params_e, "ticker": t}, out["metricas_log"], particion, "run_caso:corrida"),
    }


# ==========================================
# Registro de ensayos
# ==========================================
def _pendiente(estr: str, params: dict, metrica: dict, particion: str, agent: str) -> dict:
    return {"strategy": estr, "params": params, "metrics": metrica, "partition": particion, "agent": agent}


def _hashes_registrados(path: Path, particion: str) -> set[str]:
    return {t.get("config_hash") for t in ledger.read_jsonl(path) if t.get("partition") == particion}


def _filtrar_nuevos(pendientes: list[dict], ya: set[str]) -> tuple[list[dict], int]:
    """Quita las configuraciones cuyo config_hash ya consta (en ledger o repetidas en la corrida)."""
    nuevos, vistos, omitidos = [], set(ya), 0
    for p in pendientes:
        h = ledger.config_hash(p["strategy"], p["params"])
        if h in vistos:
            omitidos += 1
            continue
        vistos.add(h)
        nuevos.append(p)
    return nuevos, omitidos


def _registrar(pendientes: list[dict], particion: str, raiz: Path) -> int:
    """Llama a log_trial para cada pendiente. Devuelve el número registrado."""
    for p in pendientes:
        ledger.log_trial(strategy=p["strategy"], params=p["params"], metrics=_limpio(p["metrics"]),
                         partition=particion, family="claude", agent=p["agent"], root=raiz,
                         approved_by_user=particion in ("val", "oos"))
    return len(pendientes)


# ==========================================
# Agregado por estrategia (solo ppy=252, calendario SPY)
# ==========================================
def _serie_agregada(rets: dict[str, pd.Series], calendario: pd.DatetimeIndex) -> pd.Series:
    """Retorno equiponderado con pesos 1/N_t sobre el calendario base.

    N_t cuenta solo los tickers cuya ventana evaluada (primera a última barra) contiene t. Un ticker
    sin cotización en un día de su ventana aporta 0 pero sí cuenta en N_t.
    Retornos en fechas fuera del calendario (p. ej. días hábiles MX con US cerrado): se componen
    ((1+r) multiplicativo) con los de su intervalo y se asignan a la siguiente fecha del calendario,
    para no perder el retorno total del ticker. Un retorno posterior a la última fecha del calendario
    no tiene fecha a la que asignarse y se descarta.
    """
    cal = pd.DatetimeIndex(calendario)
    n = len(cal)
    posiciones = np.arange(n)
    ret = np.zeros((n, len(rets)))
    act = np.zeros((n, len(rets)))
    for j, r in enumerate(rets.values()):
        r = r.dropna()
        if r.empty:
            continue
        # ventana: calendario entre la primera y la última barra (la última fecha fuera de cal cuenta
        # hasta la siguiente fecha de cal)
        lo = cal.searchsorted(r.index.min(), side="left")
        hi = min(cal.searchsorted(r.index.max(), side="left"), n - 1)
        act[:, j] = (posiciones >= lo) & (posiciones <= hi)
        # cierre de cada retorno en el calendario: su propia fecha o la siguiente; antes de cal[0] -> cal[0]
        pos = cal.searchsorted(r.index, side="left")
        dentro = pos < n
        comp = pd.Series(1.0 + r.values[dentro]).groupby(pos[dentro]).prod() - 1.0
        ret[comp.index.values, j] = comp.values
    n_t = act.sum(axis=1)
    suma = ret.sum(axis=1)
    media = np.where(n_t > 0, suma / np.maximum(n_t, 1.0), np.nan)
    return pd.Series(media, index=cal).dropna()


def _permutacion_eq(datos: list[dict], cal: pd.DatetimeIndex, n: int, sharpe_real: float) -> float | None:
    """p-valor de la permutación del retorno equiponderado.

    Cada permutación aplica a cada ticker un único desplazamiento circular aleatorio de sus posiciones
    dentro de su ventana (como src.robustness.permutacion); el estadístico es el Sharpe del agregado.
    """
    if not math.isfinite(sharpe_real):
        return None
    rng = np.random.default_rng(SEMILLA)
    nulos = []
    for _ in range(n):
        rets = {}
        for d in datos:
            pos = d["senal"].reindex(d["rec"].index).fillna(0.0).values
            i0 = d["i0"]
            seg = pos[i0:]
            desp = int(rng.integers(1, len(seg)))
            perm = np.concatenate([pos[:i0], np.roll(seg, desp)])
            res = backtest(d["rec"], pd.Series(perm, index=d["rec"].index), cost_bps=config.COST_BPS_RT,
                           ppy=d["ppy"], long_only=True, inicio=d["inicio"])
            rets[d["ticker"]] = res["ret"][res["ret"].index >= d["inicio"]]
        nulos.append(metricas(_serie_agregada(rets, cal), PPY_AGREGADO)["sharpe"])
    nulos = np.asarray(nulos, dtype=float)
    validos = np.isfinite(nulos)
    if validos.sum() == 0:
        return None
    return (1 + int((nulos[validos] >= sharpe_real).sum())) / (1 + int(validos.sum()))


def _agregar(estr: str, entradas: list[dict], cal: pd.DatetimeIndex, k_dsr: int, var_sr, sims: int,
             aplica_wfe: bool = True) -> dict:
    """Agregado de una estrategia sobre los tickers ppy=252 evaluados."""
    agg = [x for x in entradas if x["ppy"] == PPY_AGREGADO]
    fuera = [x["ticker"] for x in entradas if x["ppy"] != PPY_AGREGADO]
    r_eq = _serie_agregada({x["ticker"]: x["ret_ev"] for x in agg}, cal)
    sh_eq = metricas(r_eq, PPY_AGREGADO)["sharpe"]
    dd_eq = dsr_detalle(r_eq, k=k_dsr, var_sr=var_sr)
    boot = bootstrap_bloques(r_eq, n=sims, bloque=BLOQUE, seed=SEMILLA)
    p5_anual = boot["percentiles"]["sharpe"]["p5"] * math.sqrt(PPY_AGREGADO)
    p_eq = _permutacion_eq([x["datos"] for x in agg], cal, max(1, sims // 2), sh_eq)

    filas = [x["fila"] for x in agg]
    wfes = [f["wfe"] for f in filas if f["wfe"] is not None and math.isfinite(f["wfe"])]
    wfe_med = float(np.median(wfes)) if wfes else None
    n_trades = int(sum(f["n_trades"] for f in filas))
    tr_agg = pd.concat([x["trades"][["ret"]] for x in agg], ignore_index=True) if agg else pd.DataFrame({"ret": []})
    pf = _profit_factor(tr_agg["ret"])
    res_v = {"n_trades": n_trades, "dsr": dd_eq["dsr"], "wfe": wfe_med, "p_valor": p_eq,
             "sharpe_mc_p5": p5_anual, "sharpe_anual": sh_eq}
    v, motivos = veredicto(res_v, aplica_wfe=aplica_wfe)

    shs = [f["sharpe"] for f in filas if math.isfinite(f["sharpe"])]
    divisas = sorted({f["divisa"] for f in filas})
    avisos = _avisos_sharpe(sh_eq)
    if len(divisas) > 1:
        avisos.append("FX: mezcla USD y MXN en moneda local, sin conversion")

    # Mismas métricas que por ticker, sobre el agregado equiponderado (estrategia y B&H).
    m_eq = metricas(r_eq, PPY_AGREGADO)
    r_bh_eq = _serie_agregada({x["ticker"]: x["bh_ret_ev"] for x in agg}, cal)
    m_bh_eq = metricas(r_bh_eq, PPY_AGREGADO)
    ret_tot_bh = {x["ticker"]: float(np.prod(1.0 + x["bh_ret_ev"].values) - 1.0) for x in agg}
    tr_win = tr_agg["ret"].dropna()
    exposiciones = [f["exposicion"] for f in filas if f["exposicion"] is not None and math.isfinite(f["exposicion"])]
    return {
        "estrategia": estr,
        "tickers": len(filas),
        "tickers_agregado": [x["ticker"] for x in agg],
        "excluidos_agregado": fuera,
        "n_trades": n_trades,
        "profit_factor": pf,
        "retorno_total": m_eq["retorno_total"], "retorno_bh": m_bh_eq["retorno_total"],
        "cagr": m_eq["cagr"], "cagr_bh": m_bh_eq["cagr"],
        "vol_anual": m_eq["vol_anual"], "vol_bh": m_bh_eq["vol_anual"],
        "max_dd": m_eq["max_dd"], "max_dd_bh": m_bh_eq["max_dd"],
        "sharpe": m_eq["sharpe"], "sharpe_bh": m_bh_eq["sharpe"],
        "sortino": m_eq["sortino"], "sortino_bh": m_bh_eq["sortino"],
        "n_trades_bh": len(agg),
        "win_rate": float((tr_win > 0).mean()) if len(tr_win) else None,
        "win_rate_bh": float(np.mean([v > 0 for v in ret_tot_bh.values()])) if ret_tot_bh else None,
        "exposicion": float(np.mean(exposiciones)) if exposiciones else None,
        "exposicion_bh": 1.0,
        "profit_factor_bh": _profit_factor(list(ret_tot_bh.values())),
        "trades_pf": int(len(tr_agg)),
        "sharpe_mediana": float(np.median(shs)) if shs else None,
        "pct_bate_bh_sharpe": 100.0 * float(np.mean([f["supera_bh_sharpe"] for f in filas])),
        "pct_bate_bh_mdd": 100.0 * float(np.mean([f["supera_bh_mdd"] for f in filas])),
        "dsr_equiponderado": dd_eq["dsr"],
        "sr_star": dd_eq["sr_star"],
        "dsr_aprox": dd_eq["aproximado"],
        "k_dsr": k_dsr,
        "var_sr": var_sr,
        "wfe_mediano": wfe_med,
        "p_valor_perm_equiponderado": p_eq,
        "sharpe_mc_p5_anual": p5_anual,
        "sharpe_anual_equiponderado": sh_eq,
        "ppy_agregado": PPY_AGREGADO,
        "divisas": divisas,
        "mezcla_divisas": len(divisas) > 1,
        "veredicto": v,
        "motivos": motivos,
        "avisos": avisos,
    }


# ==========================================
# Sensibilidad (solo IS, SPY)
# ==========================================
def _no_centrales(estr: str) -> int:
    """Puntos de la rejilla distintos del central (la corrida por defecto)."""
    g = EJES_SENSIBILIDAD[estr]
    p1, p2 = list(g)
    return len(g[p1]) * len(g[p2]) - 1


def _sensibilidad_puntos(estr: str, rec: pd.DataFrame, inicio) -> dict:
    """Grid 3x3 de 2 parámetros sobre SPY (sin registrar). Devuelve 'pendientes' de los puntos no centrales."""
    grid = EJES_SENSIBILIDAD[estr]
    p1, p2 = list(grid)
    c1, c2 = len(grid[p1]) // 2, len(grid[p2]) // 2
    fn = STRATEGIES[estr]["fn"]
    kw = dict(cost_bps=config.COST_BPS_RT, ppy=config.ppy("SPY"), long_only=True, inicio=inicio)
    matriz = sensibilidad(rec, fn, grid, **kw)
    puntos, pendientes = [], []
    for a, b in itertools.product(grid[p1], grid[p2]):
        params = {**config.DEFAULT_PARAMS[estr], p1: a, p2: b}
        res = backtest(rec, fn(rec, **params), **kw)
        ret_ev = res["ret"][res["ret"].index >= inicio]
        central = a == grid[p1][c1] and b == grid[p2][c2]
        if not central:   # el central es la corrida por defecto: ya consta como 'run_caso:corrida'
            pendientes.append(_pendiente(estr, {**params, "ticker": "SPY"}, _metricas_log(ret_ev, res["metricas"]),
                                         "is", "run_caso:sensibilidad"))
        puntos.append({p1: a, p2: b, "central": central,
                       "sharpe": res["metricas"]["sharpe"], "n_trades": res["metricas"]["n_trades"]})
    return {"ejes": [p1, p2], "puntos": puntos, "meseta": dict(matriz.attrs["meseta"]),
            "n_no_centrales": _no_centrales(estr), "pendientes": pendientes}


def _correr_sensibilidad(estrategias, df_cache, particion, dry_run, avisos):
    """Sensibilidad por estrategia. Si falta SPY o falla una estrategia, se omite con aviso."""
    sens, pendientes = {}, []
    try:
        spy_full = df_cache.get("SPY")
        if spy_full is None:
            spy_full = _obtener("SPY", particion, dry_run)
        rec_spy, inicio_spy, motivo = _preparar(spy_full, particion)
        if rec_spy is None:
            raise ValueError(motivo)
    except Exception as exc:  # la sensibilidad no aborta la corrida
        avisos.append(f"Sensibilidad omitida (SPY): {type(exc).__name__}: {exc}")
        return sens, pendientes
    for e in estrategias:
        try:
            out = _sensibilidad_puntos(e, rec_spy, inicio_spy)
        except Exception as exc:
            avisos.append(f"Sensibilidad de {e} omitida: {type(exc).__name__}: {exc}")
            continue
        pendientes.extend(out.pop("pendientes"))
        sens[e] = out
    return sens, pendientes


# ==========================================
# Salidas
# ==========================================
def _limpio(obj):
    """Convierte numpy/NaN/Timestamp a tipos JSON (NaN e infinitos pasan a null)."""
    if isinstance(obj, dict):
        return {str(k): _limpio(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_limpio(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return float(obj) if math.isfinite(obj) else None
    if isinstance(obj, pd.Timestamp):
        return obj.strftime("%Y-%m-%d")
    return obj


def _fmt(x, dec=2) -> str:
    return "n/d" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x:.{dec}f}"


def _pct(x) -> str:
    """Fracción -> porcentaje con 1 decimal; n/d si no es finita."""
    return "n/d" if x is None or not math.isfinite(x) else f"{100 * x:.1f} %"


def _nota_dsr(k: int, estrategias: list[str], sens: dict, es_is: bool, var_sr) -> str:
    """Declara K, cómo se obtuvo y si var_sr es aproximado."""
    partes = []
    for e in estrategias:
        n = 1 + (_no_centrales(e) if (not es_is or e in sens) else 0)
        partes.append(f"{e}={n}")
    base = f"K={k} = configuraciones IS evaluadas: suma por estrategia de (1 + puntos de sensibilidad no centrales) [{', '.join(partes)}]."
    base += " Los tickers no son configuraciones y no cuentan en K."
    if not es_is:
        base += " En VAL/OOS K es el del diseno IS (no se re-ejecuta la sensibilidad)."
    if var_sr is None:
        var = ("var_sr=None (menos de 2 ensayos IS con Sharpe): SR* con aproximacion de un solo estimador, "
               "aproximado=true.")
    else:
        var = f"var_sr={var_sr:.6g} via robustness.var_sr_desde_trials (partition is); aproximado=false."
    return f"{base} {var} El punto central de la rejilla no se registra (es la corrida por defecto)."


def _escribir_md(path: Path, cab: dict, agregados: dict, filas: list[dict], sens: dict,
                 excluidos: list[dict], avisos: list[str]) -> None:
    L = [f"# Caso {cab['particion'].upper()} - {cab['generado']}"]
    L.append(f"Modo: {'DRY-RUN (datos SINTETICOS, sin red, sin registro)' if cab['dry_run'] else 'real (yfinance)'}")
    L.append(f"Tickers evaluados: {', '.join(cab['tickers_evaluados']) or 'ninguno'}")
    exc = "; ".join(f"{x['ticker']}: {x['motivo']}" for x in excluidos)
    L.append(f"Excluidos: {exc or 'ninguno'}")
    L.append(f"Estrategias: {', '.join(cab['estrategias'])} | K (DSR) = {cab['k_dsr']} | "
             f"Costes {cab['costes_bps_rt']} bps RT | Warm-up {cab['warmup_bars']} barras | Sims {cab['sims']}"
             + ("" if cab["sims"] >= 1000 else " (borrador: subir a 1000 para el reporte final)"))
    var = "n/d (aproximado)" if cab["var_sr"] is None else f"{cab['var_sr']:.3g}"
    L.append(f"var_sr = {var} | Ensayos registrados: {cab['ensayos_registrados']} | "
             f"ya registrados (omitidos): {cab['ensayos_ya_registrados']} | "
             f"registros totales en trials.jsonl: {cab['registros_trials_total']}")
    L.append(f"Nota DSR: {cab['nota_dsr']}")
    if cab.get("recalculo"):
        L.append(f"Recálculo: {cab['recalculo']['nota']}")
    L.append("ADVERTENCIAS:")
    L.append("- FX: el agregado promedia retornos en moneda local (USD y MXN) SIN conversion FX.")
    L.append("- Agregado: solo tickers ppy=252 (cripto fuera, ver por ticker). Calendario = fechas de SPY en la "
             "ventana evaluada; pesos 1/N_t entre tickers en evaluacion; ticker sin cotizacion ese dia = retorno 0.")
    L.append("- n_trades del veredicto = trades agrupados entre tickers. WFE = mediana por ticker. "
             "PF = profit factor de trades netos (ppy252); n/d = sin perdidas o sin trades.")
    L.extend(f"- AVISO: {a}" for a in avisos)
    L.append("")
    L.append("## Agregado por estrategia (retorno equiponderado, ppy 252)")
    L.append("| Estr | Trades | PF | Sharpe med | %B&H Sh | %B&H MDD | DSR | WFE med | p perm | Sh MC p5 | Sh anual | Veredicto |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for e, a in agregados.items():
        L.append(f"| {e} | {a['n_trades']} | {_fmt(a['profit_factor'])} | {_fmt(a['sharpe_mediana'])} "
                 f"| {_fmt(a['pct_bate_bh_sharpe'], 0)} | {_fmt(a['pct_bate_bh_mdd'], 0)} "
                 f"| {_fmt(a['dsr_equiponderado'], 3)} | {_fmt(a['wfe_mediano'])} "
                 f"| {_fmt(a['p_valor_perm_equiponderado'], 3)} | {_fmt(a['sharpe_mc_p5_anual'])} "
                 f"| {_fmt(a['sharpe_anual_equiponderado'])} | {a['veredicto']} |")
    for e, a in agregados.items():
        L.append(f"- {e}: " + "; ".join(a["motivos"] + a["avisos"]))
    por_t = {}
    for f in filas:
        por_t.setdefault(f["ticker"], {})[f["estrategia"]] = f
    L.append("")
    L.append("## Estrategia vs B&H, agregado por estrategia (equiponderado, ppy 252)")
    L.append("| Estr | Div | Retorno E | Retorno B&H | Vol E | Vol B&H | Max DD E | Max DD B&H | Sharpe E | Sharpe B&H |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for e, a in agregados.items():
        L.append(f"| {e} | {'/'.join(a['divisas'])} | {_pct(a['retorno_total'])} | {_pct(a['retorno_bh'])} "
                 f"| {_pct(a['vol_anual'])} | {_pct(a['vol_bh'])} | {_pct(a['max_dd'])} | {_pct(a['max_dd_bh'])} "
                 f"| {_fmt(a['sharpe'])} | {_fmt(a['sharpe_bh'])} |")
    if not agregados:
        L.append("Sin agregado: ninguna estrategia tiene tickers ppy 252 evaluados.")
    L.append("")
    L.append("## Estrategia vs B&H por ticker (SPY, AAPL, WALMEX.MX)")
    for t in TICKERS_MD:
        if t not in por_t:
            motivo = next((x["motivo"] for x in excluidos if x["ticker"] == t), "no solicitado en esta corrida")
            L.append(f"- {t}: no evaluado ({motivo})")
            continue
        d = por_t[t]
        f0 = next(iter(d.values()))
        L.append(f"**{t} ({f0['divisa']})**")
        L.append("| Serie | Retorno total | Vol anual | Max DD | Sharpe |")
        L.append("|---|---|---|---|---|")
        for e in cab["estrategias"]:
            if e in d:
                f = d[e]
                L.append(f"| {e} | {_pct(f['retorno_total'])} | {_pct(f['vol_anual'])} | {_pct(f['max_dd'])} "
                         f"| {_fmt(f['sharpe'])} |")
        L.append(f"| B&H | {_pct(f0['retorno_bh'])} | {_pct(f0['vol_bh'])} | {_pct(f0['max_dd_bh'])} "
                 f"| {_fmt(f0['sharpe_bh'])} |")
        L.append("")
    L.append("## Por ticker (Sharpe anual; B&H al final)")
    L.append("| Ticker | Div | " + " | ".join(cab["estrategias"]) + " | B&H | Avisos |")
    L.append("|---|---|" + "---|" * len(cab["estrategias"]) + "---|---|")
    for t, d in por_t.items():
        celdas = [_fmt(d[e]["sharpe"]) if e in d else "n/d" for e in cab["estrategias"]]
        f0 = next(iter(d.values()))
        av = sorted({a for f in d.values() for a in f["avisos"]})
        if not f0["en_agregado"]:
            av.append("fuera del agregado (ppy 365, reportado aparte)")
        L.append(f"| {t} | {f0['divisa']} | " + " | ".join(celdas) + f" | {_fmt(f0['sharpe_bh'])} | {'; '.join(av)} |")
    L.append("")
    if sens:
        L.append("## Sensibilidad IS (SPY, grid 3x3)")
        for e, s in sens.items():
            mes = s["meseta"]
            L.append(f"- {e} ({s['ejes'][0]} x {s['ejes'][1]}): sharpe centro {_fmt(mes['sharpe_centro'])}, "
                     f"desv. vecinos {_fmt(mes['desv_vecinos_centro'], 3)}")
        L.append("")
    L.append("Notas: Sharpe anualizado en tablas; DSR/PSR y bootstrap en Sharpe por periodo. Detalle en resumen.json "
             "y resumen.csv (filas AGREGADO). Trades por ticker en trades_<ticker>.csv.")
    L.append("B&H agregado: mismo calendario y pesos 1/N_t que la estrategia, un tramo por ticker. "
             "Win rate B&H = % de tickers con retorno > 0. PF B&H = n/d si el tramo gana.")
    if len(L) > 120:
        L = L[:119] + ["(resumen recortado a 120 lineas; ver resumen.json)"]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def _escribir_equity(salida: Path, ticker: str, eq: dict, rec: pd.DataFrame, inicio) -> None:
    """Equity de cada estrategia y B&H, base 1 en la barra previa a inicio (ver backtest)."""
    i0 = int(rec.index.searchsorted(inicio))
    tab = pd.DataFrame({**eq, "BuyHold": eq["_bh"]}, index=rec.index).drop(columns=["_bh"])
    tab = tab.iloc[max(i0 - 1, 0):]
    tab.index.name = "fecha"
    tab.round(6).to_csv(salida / f"equity_{ticker}.csv", date_format="%Y-%m-%d")


COLUMNAS_TRADES = ["estrategia", "ticker", "entrada", "salida", "ret", "abierto"]
# Métricas de cada fila (ticker×estrategia y AGREGADO), estrategia y B&H (sufijo _bh)
CLAVES_TABLA_METRICAS = ["retorno_total", "retorno_bh", "vol_anual", "vol_bh", "max_dd", "max_dd_bh",
                         "sharpe", "sharpe_bh", "cagr", "cagr_bh", "sortino", "sortino_bh",
                         "n_trades", "n_trades_bh", "win_rate", "win_rate_bh", "exposicion", "exposicion_bh",
                         "profit_factor", "profit_factor_bh"]
TICKERS_MD = ["SPY", "AAPL", "WALMEX.MX"]    # tablas estrategia vs B&H en resumen.md


def _escribir_trades(salida: Path, ticker: str, ents: list[dict]) -> None:
    """Trades (tramos con posición efectiva != 0) de cada estrategia en un ticker. ret neto de costes."""
    partes = []
    for x in ents:
        tr = x["trades"].copy()
        tr.insert(0, "ticker", ticker)
        tr.insert(0, "estrategia", x["estrategia"])
        partes.append(tr)
    tab = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=COLUMNAS_TRADES)
    tab = tab.reindex(columns=COLUMNAS_TRADES)
    tab["ret"] = tab["ret"].astype(float).round(6)
    tab.to_csv(salida / f"trades_{ticker}.csv", index=False, date_format="%Y-%m-%d")


def _exportar_app(salida: Path, particion: str) -> Path:
    """Copia los resultados oficiales a data/oficial/caso_<p>/ (sobrescribe los del mismo nombre)."""
    destino = CARPETA_APP / f"caso_{particion}"
    destino.mkdir(parents=True, exist_ok=True)
    if destino.resolve() == salida.resolve():
        return destino
    nombres = ["resumen.json", "resumen.csv", "resumen.md", *sorted(p.name for p in salida.glob("equity_*.csv")),
               *sorted(p.name for p in salida.glob("trades_*.csv"))]
    for nombre in nombres:
        shutil.copy2(salida / nombre, destino / nombre)
    return destino


# ==========================================
# Recálculo de simulaciones (--recalcular-sims)
# ==========================================
CLAVES_PUNTUALES = ["retorno_total", "vol_anual", "max_dd", "sharpe", "n_trades"]
TOL_REL_PUNTUAL = 0.005     # 0,5 % relativo (precios de Yahoo pueden revisarse)
TOL_N_TRADES = 1e-6         # n_trades: exacto


def _difiere(clave: str, previo, nuevo) -> str | None:
    """Descripción de la diferencia de un valor puntual, o None si está dentro de tolerancia.
    Con valor previo 0 la tolerancia relativa no existe: se usa 0,5 % absoluto."""
    if previo is None or nuevo is None:
        return None if previo is None and nuevo is None else f"{clave}: previo={previo} nuevo={nuevo}"
    if clave == "n_trades":
        ok = abs(nuevo - previo) <= TOL_N_TRADES
    elif previo == 0:
        ok = abs(nuevo - previo) <= TOL_REL_PUNTUAL
    else:
        ok = abs(nuevo - previo) <= TOL_REL_PUNTUAL * abs(previo)
    return None if ok else f"{clave}: previo={previo} nuevo={nuevo}"


def _diferencias_puntuales(previo: dict, nuevo: dict) -> tuple[list[str], int]:
    """Compara filas (ticker x estrategia) y agregado por estrategia. Devuelve (diferencias, nº comparados)."""
    diffs, n = [], 0
    f_prev = {(f["ticker"], f["estrategia"]): f for f in previo.get("filas", [])}
    f_nuev = {(f["ticker"], f["estrategia"]): f for f in nuevo.get("filas", [])}
    for k in sorted(set(f_prev) | set(f_nuev)):
        if k not in f_prev or k not in f_nuev:
            diffs.append(f"{k[0]} {k[1]}: fila solo en {'nuevo' if k not in f_prev else 'previo'}")
            continue
        for c in CLAVES_PUNTUALES:
            n += 1
            d = _difiere(c, f_prev[k].get(c), f_nuev[k].get(c))
            if d:
                diffs.append(f"{k[0]} {k[1]} {d}")
    a_prev, a_nuev = previo.get("agregado") or {}, nuevo.get("agregado") or {}
    for e in sorted(set(a_prev) | set(a_nuev)):
        if e not in a_prev or e not in a_nuev:
            diffs.append(f"AGREGADO {e}: solo en {'nuevo' if e not in a_prev else 'previo'}")
            continue
        for c in CLAVES_PUNTUALES:
            n += 1
            d = _difiere(c, a_prev[e].get(c), a_nuev[e].get(c))
            if d:
                diffs.append(f"AGREGADO {e} {d}")
    return diffs, n


def _nota_recalculo(previo: dict, sims: int, sha: str, n_cmp: int) -> dict:
    prev_sims = previo.get("sims")
    texto = (f"Recálculo de simulaciones ({prev_sims} → {sims}) con la misma configuración congelada "
             f"(sha256 {sha}); no es un ensayo nuevo; valores puntuales verificados idénticos "
             f"(n_trades exacto; resto con tolerancia 0,5 % relativo; {n_cmp} valores comparados).")
    return {"sims_previas": prev_sims, "sims": sims, "config_congelada_sha256": sha,
            "valores_comparados": n_cmp, "nota": texto}


# ==========================================
# CLI
# ==========================================
def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Caso de estudio E1-E4 por partición (IS/VAL/OOS).")
    p.add_argument("--particion", choices=["is", "val", "oos"], default="is")
    p.add_argument("--tickers", nargs="+", default=None,
                   help="def. config.TICKERS_BASE; los duplicados se eliminan")
    p.add_argument("--estrategias", nargs="+", choices=ESTRATEGIAS, default=ESTRATEGIAS,
                   help="E5 no entra: no está en la formalización")
    p.add_argument("--sims", type=int, default=SIMS_DEFECTO,
                   help="simulaciones bootstrap (permutaciones = sims//2). 300 borrador; 1000 para el reporte final")
    p.add_argument("--salida", default=None,
                   help="def. <raiz>/reports/caso_<particion>/ (dry-run: caso_<particion>_dryrun/)")
    p.add_argument("--dry-run", action="store_true", help="datos sintéticos, sin red, sin registro ni exportación")
    p.add_argument("--raiz", default=None,
                   help="raíz del proyecto (def. QuantProyect/). VAL/OOS sin --dry-run exigen la raíz real")
    p.add_argument("--recalcular-sims", action="store_true",
                   help="solo val|oos: recalcula con --sims sin ensayo nuevo (no aplica el uso único). Exige "
                        "resumen oficial previo con el mismo config_congelada_sha256 y valores puntuales iguales")
    return p


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    if args.sims < 2:
        print("--sims debe ser >= 2")
        return 2
    particion = args.particion
    es_is = particion == "is"
    raiz = Path(args.raiz) if args.raiz else Path(RAIZ_PROYECTO)
    if not es_is and not args.dry_run and raiz.resolve() != Path(RAIZ_PROYECTO).resolve():
        print(f"RECHAZADO: VAL/OOS solo en la raíz real del proyecto ({RAIZ_PROYECTO}); --raiz indica {raiz}.")
        return 2
    tickers = _normalizar_tickers(args.tickers or config.TICKERS_BASE)
    estrategias = list(args.estrategias)
    if args.salida:
        salida = Path(args.salida)
    elif args.dry_run:
        salida = raiz / "reports" / f"caso_{particion}_dryrun"
    else:
        salida = raiz / "reports" / f"caso_{particion}"
    trials = _ruta_trials(raiz)

    if args.recalcular_sims and (es_is or args.dry_run):
        print("RECHAZADO: --recalcular-sims solo con --particion val|oos y sin --dry-run.")
        return 2
    try:
        congelados = _verificar_particion(particion, estrategias, raiz, recalcular=args.recalcular_sims)
        previo = _verificar_recalculo(particion, raiz) if args.recalcular_sims else None
    except RechazoError as exc:
        print(f"RECHAZADO: {exc}")
        return 2
    params = {e: (congelados[e] if congelados else dict(config.DEFAULT_PARAMS[e])) for e in estrategias}

    # 1) Cálculo: nada se registra ni se escribe aquí. Cada ticker es transaccional.
    bloques = {e: [] for e in estrategias}
    excluidos, avisos, df_cache = [], [], {}
    for t in tickers:
        print(f"[{particion}] {t} ...", flush=True)
        try:
            df_full = _obtener(t, particion, args.dry_run)
            df_cache[t] = df_full
            rec, inicio, motivo = _preparar(df_full, particion)
            if rec is None:
                excluidos.append({"ticker": t, "motivo": motivo})
                print(f"  excluido: {motivo}", flush=True)
                continue
            calc = []
            for e in estrategias:
                out = _evaluar(rec, inicio, config.ppy(t), e, params[e], args.sims, es_is)
                calc.append(_entrada_ticker(t, e, rec, inicio, out, params[e], particion))
        except Exception as exc:  # red, datos vacíos o cálculo fallido: se excluye, no aborta
            excluidos.append({"ticker": t, "motivo": f"{type(exc).__name__}: {exc}"})
            print(f"  excluido: {type(exc).__name__}: {exc}", flush=True)
            continue
        for e, ent in zip(estrategias, calc):
            bloques[e].append(ent)
        print(f"  ok: {len(estrategias)} estrategias", flush=True)

    ev_tickers = list(dict.fromkeys(x["ticker"] for x in bloques[estrategias[0]]))
    if not ev_tickers and not es_is and not args.dry_run:
        # Los datos ya se descargaron: la partición queda usada con un ensayo marcador. Sin salidas.
        motivo = "ningun ticker evaluable: " + "; ".join(f"{x['ticker']}: {x['motivo']}" for x in excluidos)
        if args.recalcular_sims:
            # Recálculo: no consume la partición ni registra nada
            print(f"ABORTADO: recálculo sin tickers evaluables ({motivo}). No se escriben salidas ni registros.")
            return 3
        marcador = _pendiente("run_caso", {"abortado": True, "tickers": tickers, "estrategias": estrategias},
                              {"abortado": True, "motivo": motivo}, particion, "run_caso:abortado")
        _registrar([marcador], particion, raiz)
        print(f"ABORTADO: {particion.upper()} sin tickers evaluables ({motivo}). "
              f"No se escriben salidas; la partición queda marcada como usada (ensayo abortado registrado).")
        return 3
    cal = next((x["ret_ev"].index for x in bloques[estrategias[0]] if x["ticker"] == "SPY"), None)

    sens, pend_sens = {}, []
    if es_is:
        sens, pend_sens = _correr_sensibilidad(estrategias, df_cache, particion, args.dry_run, avisos)

    # 2) Registro pendiente.
    #    IS: se registra antes de calcular DSR (var_sr incluye esta corrida).
    #    VAL/OOS: se registra justo después de escribir resumen.json (paso 3), antes de cualquier otra salida.
    pendientes = [x["pendiente"] for e in estrategias for x in bloques[e]] + pend_sens
    ya = _hashes_registrados(trials, "is") if es_is else set()
    nuevos, ya_omitidos = _filtrar_nuevos(pendientes, ya)
    registra_val = (not es_is) and (not args.dry_run) and not args.recalcular_sims
    ensayos = 0
    if es_is and not args.dry_run:
        ensayos = _registrar(nuevos, particion, raiz)

    var_sr = var_sr_desde_trials(trials)
    k_dsr = sum(1 + (_no_centrales(e) if (not es_is or e in sens) else 0) for e in estrategias)
    todas = [x for e in estrategias for x in bloques[e]]
    for x in todas:
        dd = dsr_detalle(x["ret_ev"], k=k_dsr, var_sr=var_sr)
        x["fila"].update({"dsr": dd["dsr"], "sr_star": dd["sr_star"], "dsr_aprox": dd["aproximado"]})

    agregados = {}
    if cal is None:
        avisos.append("Agregado no calculado: SPY (calendario base) no evaluado.")
    else:
        for e in estrategias:
            if any(x["ppy"] == PPY_AGREGADO for x in bloques[e]):
                agregados[e] = _agregar(e, bloques[e], cal, k_dsr, var_sr, args.sims, aplica_wfe=es_is)
    filas = [x["fila"] for x in todas]

    # 3) Escritura de salidas (resumen.json primero: en VAL/OOS es lo que se registra a continuación)
    generado = datetime.now().strftime("%Y-%m-%d %H:%M")
    if registra_val:
        ensayos = len(nuevos)   # se registran justo después de resumen.json
    cab = {"particion": particion, "generado": generado, "dry_run": args.dry_run,
           "tickers_solicitados": tickers, "tickers_evaluados": ev_tickers,
           "estrategias": estrategias, "k_dsr": k_dsr, "var_sr": var_sr,
           "var_sr_aproximado": var_sr is None,
           "k_definicion": K_DEFINICION,
           "registros_trials_total": len(ledger.read_jsonl(trials)),
           "config_congelada_sha256": None if es_is else _sha256(_ruta_congelada(raiz)),
           "nota_dsr": _nota_dsr(k_dsr, estrategias, sens, es_is, var_sr),
           "costes_bps_rt": config.COST_BPS_RT, "warmup_bars": config.WARMUP_BARS, "sims": args.sims,
           "ensayos_registrados": ensayos, "ensayos_ya_registrados": ya_omitidos,
           "metodo_agregado": {
               "ppy": PPY_AGREGADO, "excluidos_por_ppy": "cripto (ppy 365): ver filas por ticker",
               "calendario": "fechas de SPY dentro de la ventana evaluada",
               "fuera_de_calendario": "retornos en fechas no SPY: compuestos y asignados a la siguiente fecha SPY",
               "pesos": "1/N_t entre tickers en evaluacion en t (N_t = tickers cuya ventana evaluada contiene t)",
               "sin_cotizacion": "retorno 0 de ese ticker ese dia (dentro de su ventana)",
               "profit_factor": "suma(ret>0) / |suma(ret<0)| sobre trades netos de coste de los tickers ppy252; "
                                "n/d si no hay trades o no hay perdidas",
               "exposicion": "fraccion de dias evaluados con posicion efectiva (senal long-only con shift(1)) != 0",
               "fx": "sin conversion: USD y MXN en moneda local"}}

    resumen = {**cab, "parametros": params, "excluidos": excluidos, "avisos": avisos,
               "filas": filas, "agregado": agregados, "sensibilidad": sens}
    if previo is not None:
        # Recálculo: si algún valor puntual difiere del resumen oficial previo, no se escribe nada (exit 5)
        diffs, n_cmp = _diferencias_puntuales(previo, _limpio(resumen))
        if diffs:
            print(f"RECHAZADO (exit 5): {len(diffs)} valor(es) puntual(es) difieren del resumen previo. "
                  "No se sobrescribe nada.")
            for d in diffs:
                print(f"  - {d}")
            return 5
        cab["recalculo"] = _nota_recalculo(previo, args.sims, cab["config_congelada_sha256"], n_cmp)
        resumen["recalculo"] = cab["recalculo"]
        print(f"Recálculo: {n_cmp} valores puntuales verificados frente a {previo.get('sims')} sims previas.")
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "resumen.json").write_text(json.dumps(_limpio(resumen), ensure_ascii=False, indent=2), encoding="utf-8")

    # Registro VAL/OOS: tras resumen.json y antes del resto de salidas
    if registra_val:
        _registrar(nuevos, particion, raiz)

    tabla = []
    for f in filas:
        fila = {k_: v for k_, v in f.items() if k_ != "inicio_eval"}
        fila["avisos"] = "; ".join(f["avisos"])
        fila["inicio_eval"] = f["inicio_eval"].strftime("%Y-%m-%d")
        tabla.append(fila)
    # Filas AGREGADO (una por estrategia): mismas métricas que las filas por ticker, con la divisa del agregado
    for e, a in agregados.items():
        tabla.append({"ticker": "AGREGADO", "estrategia": e, "divisa": "/".join(a["divisas"]),
                      "ppy": PPY_AGREGADO, "en_agregado": True, "particion": particion,
                      **{c: a[c] for c in CLAVES_TABLA_METRICAS}, "avisos": "; ".join(a["avisos"])})
    pd.DataFrame(tabla).to_csv(salida / "resumen.csv", index=False, encoding="utf-8")

    for t in ev_tickers:
        ents = [x for e in estrategias for x in bloques[e] if x["ticker"] == t]
        eq = {x["estrategia"]: x["equity"] for x in ents}
        eq["_bh"] = ents[0]["bh"]
        _escribir_equity(salida, t, eq, ents[0]["rec"], ents[0]["inicio"])
        _escribir_trades(salida, t, ents)

    if es_is:
        propuesta = {"origen": "is", "generado": generado,
                     "nota": "PROPUESTA: congelar lo decide el usuario (copiar a config_congelada.json). "
                             "Parametros = DEFAULT_PARAMS, sin optimizar.",
                     "estrategias": {e: params[e] for e in estrategias},
                     "veredicto_agregado": {e: agregados[e]["veredicto"] for e in agregados}}
        (salida / "config_congelada_propuesta.json").write_text(
            json.dumps(_limpio(propuesta), ensure_ascii=False, indent=2), encoding="utf-8")

    _escribir_md(salida / "resumen.md", cab, agregados, filas, sens, excluidos, avisos)

    if not args.dry_run:
        destino = _exportar_app(salida, particion)
        print(f"Exportado para la app: {destino}")
    print(f"Salidas en: {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
