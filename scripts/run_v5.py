"""Cartera V5 "Las 3 mejoras" (src/portfolio_v5.py): caso oficial por partición (is, val, oos).

Uso (desde la raíz del proyecto):
    python scripts/run_v5.py --particion is
    python scripts/run_v5.py --particion is --dry-run --sims 50

Reglas (docs/CONTRATO.md v1.3):
- Fechas de evaluación = config.SPLITS de la partición. Los datos se cortan a fin de partición
  antes de llamar a construir_cartera. La historia previa (1260 sesiones) sirve de ventana.
- Parámetros fijos del notebook (top_n=5, ventana=1260, SMA200, costo 0.001 por lado): sin optimizar.
- Coste: 0.001 por dólar operado y por lado = 20 pb ida y vuelta (decisión del orquestador).
- Ejecución: señal al cierre de t, orden al cierre de t+1 (en portfolio_v5).
- Robustez: carteras aleatorias (p-valor), IC de Spearman, bootstrap por bloques. Con src/robustness:
  PSR, DSR con k=1 (no se probaron variantes) y veredicto con aplica_wfe=False.
- Registro: quantlab.ledger.log_trial en IS (dedupe por config_hash) y en VAL/OOS con las guardias
  de run_caso (desbloqueo del usuario, raíz real, un solo uso por partición).
- Orden: resumen.json -> log_trial -> resto de salidas -> exportación a data/oficial/v5_<p>/.
- --dry-run: datos sintéticos, sin red, sin registro y sin exportar; salida en reports/v5_<p>_dryrun/.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ_REPO = Path(__file__).resolve().parents[1]       # raíz del proyecto (app + reports/ + .quantlab/)
RAIZ_PROYECTO = RAIZ_REPO                             # layout plano: la raíz del repo es la del proyecto
CARPETA_APP = RAIZ_REPO / "data" / "oficial"          # destino de la exportación para la app
for _ruta in (RAIZ_REPO, RAIZ_REPO / "scripts"):
    if str(_ruta) not in sys.path:
        sys.path.insert(0, str(_ruta))

import run_caso  # noqa: E402  (guardias de partición, desbloqueo, JSON y formato reutilizados)
from quantlab import ledger  # noqa: E402
from src import config  # noqa: E402
from src import portfolio_v5 as pv  # noqa: E402
from src.robustness import bootstrap_bloques, dsr_detalle, psr, veredicto  # noqa: E402

ESTRATEGIA = "V5"
PARAMS_FIJOS = {"top_n": pv.TOP_N, "ventana": pv.VENTANA, "costo": pv.COSTO,
                "sma_regimen": pv.SMA_REGIMEN, "anios_historia": pv.ANIOS,
                "universo": "sp500_point_in_time"}
N_BOOT = 1000          # bootstrap por bloques (Sharpe por periodo) y de caminos de capital
BLOQUE = 21
SEMILLA = pv.SEED
K_DSR = 1              # una sola configuración: no se probaron variantes
PPY = 252
SIMS_DEFECTO = 300     # carteras aleatorias
ARCHIVOS = ["resumen.json", "resumen.md", "nav.csv", "holdings.csv", "trades.csv"]
TICKERS_SINTETICOS = [f"SYN{i:02d}" for i in range(1, 16)]
SESGOS = [
    "Pesos del Score, SMA200 y ventana elegidos mirando ~20 anios que incluyen esta particion: "
    "sin validacion fuera de muestra; los resultados estan sobreajustados a ese periodo.",
    "Supervivencia parcial: Yahoo no tiene precios de muchas empresas quebradas o adquiridas.",
    "Universo actual de tickers descargables: miembros point-in-time (fja05680/sp500) que Yahoo "
    "aun devuelve hoy.",
    "Coste 20 pb ida y vuelta (0.001 por lado, fiel al notebook; project.yaml usa 10 pb).",
    "Ejecucion al cierre de t+1 idealizada: sin impacto de mercado ni retrasos.",
    "Volumen filtrado en acciones (no en dolares): favorece acciones de precio bajo.",
    "auto_adjust=True: precios con retorno total; acciones enteras calculadas con precios ajustados.",
    "Sharpe con rf=0 y con rf=^IRX medio (constante del periodo), etiquetados. DSR con k=1.",
]


class RechazoError(Exception):
    """Ejecución rechazada por reglas de partición (no es un fallo de código)."""


# ==========================================
# Guardias VAL/OOS (reutilizan las de run_caso)
# ==========================================
def _verificar_particion_v5(particion: str, raiz: Path) -> None:
    """VAL/OOS: exige desbloqueo del usuario y ningún ensayo previo de esa partición.

    V5 no tiene parámetros que congelar (son fijos), así que no se exige config_congelada.json.
    """
    if particion == "is":
        return
    if not run_caso._hay_desbloqueo(particion, raiz):
        raise RechazoError(f"{particion.upper()} requiere el archivo de desbloqueo "
                           f"UNLOCK_{particion.upper()} (lo crea el usuario).")
    previos = run_caso._ensayos_previos(raiz, particion, {ESTRATEGIA})   # solo ensayos V5 (no E1-E4)
    if previos:
        raise RechazoError(f"{particion.upper()} ya tiene {len(previos)} ensayo(s) de V5 registrados (primero: "
                           f"{previos[0].get('ts')}). Un solo uso por partición de V5.")


# ==========================================
# Datos
# ==========================================
def _datos_sinteticos(fin: pd.Timestamp):
    """Precios (Close/Volume + SPY), IRX y miembros sintéticos. Solo dry-run; sin red."""
    idx = pd.bdate_range("2004-01-01", fin)
    nombres = [*TICKERS_SINTETICOS, "SPY"]
    rng = np.random.default_rng(SEMILLA)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, (len(idx), len(nombres))), axis=0))
    volumen = rng.integers(2_000_000, 10_000_000, size=close.shape).astype(float)
    cols = pd.MultiIndex.from_product([["Close", "Volume"], nombres])
    precios = pd.DataFrame(np.hstack([close, volumen]), index=idx, columns=cols)
    irx = pd.Series(2.0, index=idx)                       # 2 % anual constante
    miembros = {pd.Timestamp("2000-01-03"): set(TICKERS_SINTETICOS)}
    return precios, irx, miembros


def _datos_reales(fin: pd.Timestamp, tiempo_max_s: int):
    """Descarga (red) hasta fin. Los miembros posteriores a fin no se usan y se descartan.

    Devuelve también los diagnósticos de descarga del universo y de ^IRX (lotes, reintentos, fallidos).
    """
    miembros = {k: v for k, v in pv.cargar_miembros().items() if pd.Timestamp(k) <= fin}
    diag_u, diag_i = {}, {}
    precios = pv.descargar_universo(fin, miembros=miembros, diag=diag_u, tiempo_max_s=tiempo_max_s)
    irx = pv.descargar_irx(fin, diag=diag_i, tiempo_max_s=tiempo_max_s)
    return precios, irx, miembros, diag_u, diag_i


def _cortar(precios: pd.DataFrame, irx: pd.Series, ini: pd.Timestamp, fin: pd.Timestamp):
    """Corta a fin de partición y comprueba la historia previa (ventana de 1260 sesiones).

    Antes del recorte se AVISA si la descarga trajo sesiones posteriores a fin (no aborta: se recortan).
    """
    for nombre, serie in (("precios", precios), ("^IRX", irx)):
        n_post = int((serie.index > fin).sum())
        if n_post:
            print(f"AVISO: la descarga de {nombre} trae {n_post} sesiones posteriores a {fin.date()}; "
                  "se recortan antes de calcular.")
    precios = precios.sort_index().loc[:fin]
    irx = irx.sort_index().loc[:fin]
    if precios.empty:
        raise RechazoError("datos vacíos tras cortar a fin de partición")
    historia = int((precios.index < ini).sum())
    if historia < pv.VENTANA:
        raise RechazoError(f"historia previa a {ini.date()} de {historia} sesiones < ventana {pv.VENTANA}")
    if irx.loc[ini:fin].empty:
        raise RechazoError("sin ^IRX en la ventana de evaluación")
    return precios, irx


# ==========================================
# Métricas
# ==========================================
def _metricas(nav: pd.Series, rf_irx_anual: float) -> dict:
    """Métricas de un nivel de capital. Sharpe con rf=0 y con rf constante = ^IRX medio (etiquetados)."""
    r = nav.pct_change().dropna()
    anios = (nav.index[-1] - nav.index[0]).days / 365.25
    cagr = float((nav.iloc[-1] / nav.iloc[0]) ** (1 / anios) - 1)
    dd = nav / nav.cummax() - 1
    media, sd = float(r.mean()), float(r.std())
    vol = sd * math.sqrt(PPY)
    down = math.sqrt(float((np.minimum(r, 0.0) ** 2).mean())) * math.sqrt(PPY)
    max_dd = float(dd.min())
    return {
        "retorno_total": float(nav.iloc[-1] / nav.iloc[0] - 1),
        "cagr": cagr,
        "vol_anual": vol,
        "max_dd": max_dd,
        "sharpe_rf0": media / sd * math.sqrt(PPY),
        "sharpe": media / sd * math.sqrt(PPY),                      # alias: Sharpe con rf=0 (convención de run_caso)
        "sharpe_rf_irx_medio": (media * PPY - rf_irx_anual) / vol,
        "sortino_rf0": media * PPY / down,
        "sortino": media * PPY / down,                              # alias: Sortino con rf=0
        "calmar": cagr / abs(max_dd) if max_dd < 0 else None,
        "sr_per_period": media / sd,
    }


def _pct_efectivo(h: pd.DataFrame, sesiones: pd.DatetimeIndex) -> float:
    """Fracción de sesiones sin posición invertida (régimen bajista o pesos nulos)."""
    inv = (h["peso"] > 0) & (h["regimen"] == "ALCISTA")
    estado = inv.groupby(h["fecha"]).any()
    estado = estado.reindex(estado.index.union(sesiones)).sort_index().ffill()
    estado = estado.reindex(sesiones).fillna(False).astype(bool)
    return float(1 - estado.mean())


def _metricas_v5(res: dict, ini, fin, rf_irx_anual: float) -> dict:
    """Métricas de V5 más actividad (rebalanceos, efectivo, coste) en [ini, fin]."""
    nav = res["nav"]
    m = _metricas(nav, rf_irx_anual)
    h = res["holdings"]
    h = h[(h["fecha"] >= ini) & (h["fecha"] <= fin)]
    t = res["trades"]
    t = t[(t["fecha"] >= ini) & (t["fecha"] <= fin)]
    coste = float(t["monto"].abs().sum() * pv.COSTO)
    pct_efectivo = _pct_efectivo(h, nav.index)
    m.update({
        "n_trades": int(((t["acciones_antes"] == 0) & (t["acciones_despues"] > 0)).sum()),
        "rebalanceos": int(h["fecha"].nunique()),
        "pct_efectivo": pct_efectivo,
        "exposicion": 1.0 - pct_efectivo,        # fracción de sesiones con alguna posición alcista
        # Sin tramos cerrados por operación en una cartera rebalanceada: no se inventa la métrica.
        "win_rate": None,
        "profit_factor": None,
        "divisa": "USD",
        "coste_total_usd": coste,
        "coste_pct_capital": coste / pv.CAPITAL,
    })
    return m


def _metricas_spy(res: dict, rf_irx_anual: float) -> dict:
    """SPY B&H con el mismo esquema que V5 (un solo tramo: mismas convenciones que backtester)."""
    m = _metricas(res["bh_spy"], rf_irx_anual)
    m.update({"n_trades": 1, "exposicion": 1.0, "win_rate": float(m["retorno_total"] > 0),
              "profit_factor": run_caso._profit_factor([m["retorno_total"]]), "divisa": "USD"})
    return m


def _robustez(res: dict, precios: pd.DataFrame, sims: int, r_v5: pd.Series, m_v5: dict) -> dict:
    """Carteras aleatorias, Spearman, bootstrap, PSR y DSR (k=1)."""
    rob = pv.robustez_v5(res, precios, n_azar=sims, n_boot=N_BOOT, seed=SEMILLA, bloque=BLOQUE)
    boot = bootstrap_bloques(r_v5, n=N_BOOT, bloque=BLOQUE, seed=SEMILLA)
    d = dsr_detalle(r_v5, k=K_DSR)
    ic = rob["ic_spearman"]
    aleat = rob["p_valor_aleatorias"]
    return {
        "n_azar": sims, "p_valor_aleatorias": aleat["p_valor"], "percentil_cagr": aleat["percentil"],
        "cagr_azar_mediana": aleat["cagr_azar_mediana"], "cagr_estrategia": aleat["cagr_estrategia"],
        "ic_spearman_medio": ic["medio"], "ic_spearman_t": ic["t"], "ic_spearman_n": ic["n"],
        "bootstrap_n": N_BOOT, "sharpe_mc_p5_anual": boot["percentiles"]["sharpe"]["p5"] * math.sqrt(PPY),
        "prob_sharpe_neg": boot["prob_sharpe_neg"],
        "bootstrap_20a_estrategia": rob["bootstrap"]["estrategia"],
        "bootstrap_20a_spy": rob["bootstrap"]["spy"],
        "prob_estrategia_mayor_spy": rob["bootstrap"]["prob_estrategia_mayor_spy"],
        "psr_rf0": psr(r_v5), "dsr": d["dsr"], "sr_star": d["sr_star"],
        "dsr_aproximado": d["aproximado"], "k_dsr": K_DSR,
        "sharpe_anual_v5": m_v5["sharpe_rf0"],
    }


def _evaluar_veredicto(m_v5: dict, rob: dict):
    res_v = {"n_trades": m_v5["n_trades"], "dsr": rob["dsr"], "wfe": None,
             "p_valor": rob["p_valor_aleatorias"], "sharpe_mc_p5": rob["sharpe_mc_p5_anual"],
             "sharpe_anual": m_v5["sharpe_rf0"]}
    return veredicto(res_v, aplica_wfe=False)


# ==========================================
# Registro y salidas
# ==========================================
def _registrar(metricas_log: dict, particion: str, raiz: Path) -> None:
    ledger.log_trial(strategy=ESTRATEGIA, params=PARAMS_FIJOS, metrics=run_caso._limpio(metricas_log),
                     partition=particion, family="claude", agent="run_v5:corrida", root=raiz,
                     approved_by_user=particion in ("val", "oos"))


def _tabla_csv(res: dict, ini, fin, salida: Path) -> None:
    nav = pd.DataFrame({"V5": res["nav"] / pv.CAPITAL, "SPY": res["bh_spy"] / pv.CAPITAL})
    nav.index.name = "fecha"
    nav.round(6).to_csv(salida / "nav.csv", date_format="%Y-%m-%d")
    h = res["holdings"]
    h = h[(h["fecha"] >= ini) & (h["fecha"] <= fin)]
    h[["fecha", "ticker", "peso", "regimen"]].to_csv(salida / "holdings.csv", index=False, date_format="%Y-%m-%d")
    t = res["trades"]
    t = t[(t["fecha"] >= ini) & (t["fecha"] <= fin)]
    t.to_csv(salida / "trades.csv", index=False, date_format="%Y-%m-%d")


def _linea_descarga(d: dict) -> str:
    """Una línea de diagnóstico de descarga para resumen.md."""
    return (f"Descarga: miembros {d['n_miembros']} | descargados {d['n_descargados']} | "
            f"sin datos confirmados {d['n_sin_datos']} | fallidos {d['n_fallidos']} | "
            f"cobertura total {100 * d['cobertura_total']:.1f} % | "
            f"cobertura efectiva {100 * d['cobertura_efectiva']:.1f} % (minimo {100 * d['umbral']:.0f} %) | "
            f"tiempo {d.get('tiempo_s')} s | desde cache {d['desde_cache']}")


def _abortar_descarga(particion: str, ini, fin, cob: dict, salida: Path, generado: str) -> int:
    """Descarga insuficiente: deja el diagnóstico en resumen.json/md. No registra ni exporta. Devuelve 4."""
    motivos = pv.motivos_descarga_invalida(cob)
    texto = (f"Motivo: {'; '.join(motivos)}. Sin ensayo registrado ni exportación: "
             "repetir la corrida no consume la partición.")
    salida.mkdir(parents=True, exist_ok=True)
    resumen = {"estrategia": ESTRATEGIA, "particion": particion, "estado": "ABORTADO_DESCARGA_INCOMPLETA",
               "generado": generado, "fecha_ini": ini.strftime("%Y-%m-%d"), "fecha_fin": fin.strftime("%Y-%m-%d"),
               "motivos": motivos, "descarga": cob, "ensayos_registrados": 0, "exportado": False}
    (salida / "resumen.json").write_text(json.dumps(run_caso._limpio(resumen), ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    L = [f"# V5 '{particion.upper()}' ABORTADA: descarga insuficiente ({ini.date()} a {fin.date()})",
         f"Generado: {generado} | Estado: ABORTADO | Ensayos registrados: 0 | Exportacion: no",
         texto, _linea_descarga(cob),
         f"Sin datos confirmados ({len(cob['sin_datos'])}, posible sesgo de supervivencia): "
         f"{', '.join(cob['sin_datos'][:50])}",
         f"Fallidos ({len(cob['fallidos'])}): {', '.join(cob['fallidos'][:50])}"]
    (salida / "resumen.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"ABORTADO: descarga insuficiente. {texto} Diagnostico en: {salida}")
    return 4


def _escribir_md(path: Path, cab: dict, m_v5: dict, m_spy: dict, rob: dict, v: str, motivos: list[str]) -> None:
    fmt = run_caso._fmt
    pct = lambda x: "n/d" if x is None else f"{100 * x:.1f} %"  # noqa: E731
    modo = "DRY-RUN (datos SINTETICOS, sin red, sin registro)" if cab["dry_run"] else "real (yfinance)"
    L = [f"# V5 'Las 3 mejoras' - {cab['particion'].upper()} ({cab['fecha_ini']} a {cab['fecha_fin']})",
         f"Generado: {cab['generado']} | Modo: {modo}",
         f"Parametros fijos: top_n=5, ventana=1260, SMA200, coste 0.001 por lado (20 pb ida y vuelta) | "
         f"sims={cab['sims']} | bootstrap={N_BOOT} | K (DSR) = {K_DSR}",
         f"Ensayos registrados: {cab['ensayos_registrados']} | ya registrado (omitido): "
         f"{cab['ensayo_ya_registrado']} | registros totales en trials.jsonl: {cab['registros_trials_total']}",
         _linea_descarga(cab["descarga"]),
         f"Sin datos confirmados ({len(cab['descarga']['sin_datos'])}, deslistadas = sesgo de supervivencia): "
         f"{', '.join(cab['descarga']['sin_datos'][:50]) or 'ninguno'}",
         "", "## V5 vs SPY B&H", "| Metrica | V5 | SPY |", "|---|---|---|",
         f"| Retorno total | {pct(m_v5['retorno_total'])} | {pct(m_spy['retorno_total'])} |",
         f"| CAGR | {pct(m_v5['cagr'])} | {pct(m_spy['cagr'])} |",
         f"| Vol anual | {pct(m_v5['vol_anual'])} | {pct(m_spy['vol_anual'])} |",
         f"| Max DD | {pct(m_v5['max_dd'])} | {pct(m_spy['max_dd'])} |",
         f"| Sharpe (rf=0) | {fmt(m_v5['sharpe_rf0'])} | {fmt(m_spy['sharpe_rf0'])} |",
         f"| Sharpe (rf=^IRX medio {cab['rf_irx_medio']:.2%}) | {fmt(m_v5['sharpe_rf_irx_medio'])} | "
         f"{fmt(m_spy['sharpe_rf_irx_medio'])} |",
         f"| Sortino (rf=0) | {fmt(m_v5['sortino_rf0'])} | {fmt(m_spy['sortino_rf0'])} |",
         f"| Calmar | {fmt(m_v5['calmar'])} | {fmt(m_spy['calmar'])} |",
         f"| N trades (entradas) | {m_v5['n_trades']} | {m_spy['n_trades']} |",
         f"| Win rate | {pct(m_v5['win_rate'])} | {pct(m_spy['win_rate'])} |",
         f"| Exposicion (fraccion invertida) | {pct(m_v5['exposicion'])} | {pct(m_spy['exposicion'])} |",
         f"| Profit factor | {fmt(m_v5['profit_factor'])} | {fmt(m_spy['profit_factor'])} |",
         f"Divisa: {m_v5['divisa']} (sin conversion FX). Win rate y profit factor de V5: n/d (cartera "
         "rebalanceada, sin tramos cerrados por operacion).",
         f"V5: rebalanceos {m_v5['rebalanceos']} | entradas {m_v5['n_trades']} | efectivo "
         f"{pct(m_v5['pct_efectivo'])} del tiempo | coste total {m_v5['coste_total_usd']:,.0f} USD "
         f"({pct(m_v5['coste_pct_capital'])} del capital)",
         "", "## Robustez y veredicto",
         f"- VEREDICTO: {v} | " + "; ".join(motivos),
         f"- p-valor carteras aleatorias (CAGR, n={rob['n_azar']}): {fmt(rob['p_valor_aleatorias'], 3)} | "
         f"percentil CAGR: {fmt(rob['percentil_cagr'], 3)}",
         f"- IC Spearman medio: {fmt(rob['ic_spearman_medio'], 3)} (t={fmt(rob['ic_spearman_t'])}, "
         f"n={rob['ic_spearman_n']})",
         f"- Sharpe rf=0 anual: {fmt(rob['sharpe_anual_v5'])} | Sharpe MC p5 anual (bootstrap {N_BOOT}): "
         f"{fmt(rob['sharpe_mc_p5_anual'])}",
         f"- PSR (rf=0): {fmt(rob['psr_rf0'], 3)} | DSR (k=1, sin variantes): {fmt(rob['dsr'], 3)}",
         f"- Bootstrap 20 anios: P(V5 > SPY) = {fmt(100 * rob['prob_estrategia_mayor_spy'], 0)} %",
         "", "## Sesgos declarados (no eliminados)"]
    L += [f"- {s}" for s in SESGOS]
    L += ["", f"Ficheros: {', '.join(ARCHIVOS[2:])} y resumen.json (detalle)."]
    if len(L) > 60:
        L = L[:59] + ["(resumen recortado a 60 lineas; ver resumen.json)"]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def _exportar(salida: Path, particion: str) -> Path:
    """Copia los resultados oficiales a data/oficial/v5_<p>/ (lo lee la app)."""
    destino = CARPETA_APP / f"v5_{particion}"
    destino.mkdir(parents=True, exist_ok=True)
    for nombre in ARCHIVOS:
        shutil.copy2(salida / nombre, destino / nombre)
    return destino


# ==========================================
# CLI
# ==========================================
def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Cartera V5 'Las 3 mejoras' por partición (IS/VAL/OOS).")
    p.add_argument("--particion", choices=["is", "val", "oos"], default="is")
    p.add_argument("--sims", type=int, default=SIMS_DEFECTO,
                   help="carteras aleatorias (def. 300); el bootstrap usa 1000 fijos")
    p.add_argument("--dry-run", action="store_true", help="datos sintéticos, sin red, sin registro ni exportación")
    p.add_argument("--tiempo-max", type=int, default=pv.TIEMPO_MAX_DESCARGA_S,
                   help=f"segundos máximos por descarga (universo y ^IRX); def. {pv.TIEMPO_MAX_DESCARGA_S}")
    p.add_argument("--raiz", default=None, help="solo tests/dry-run: raíz alternativa del proyecto")
    return p


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    if args.sims < 2:
        print("--sims debe ser >= 2")
        return 2
    particion = args.particion
    es_is = particion == "is"
    if args.raiz and not args.dry_run:
        print("RECHAZADO: --raiz solo se admite con --dry-run (tests).")
        return 2
    raiz = Path(args.raiz) if args.raiz else RAIZ_PROYECTO
    if not es_is and not args.dry_run and raiz.resolve() != RAIZ_PROYECTO.resolve():
        print(f"RECHAZADO: VAL/OOS solo en la raíz real del proyecto ({RAIZ_PROYECTO}).")
        return 2
    try:
        _verificar_particion_v5(particion, raiz)
    except RechazoError as exc:
        print(f"RECHAZADO: {exc}")
        return 2

    ini, fin = pd.Timestamp(config.SPLITS[particion][0]), pd.Timestamp(config.SPLITS[particion][1])
    salida = raiz / "reports" / (f"v5_{particion}_dryrun" if args.dry_run else f"v5_{particion}")
    trials = run_caso._ruta_trials(raiz)
    inicio_t = datetime.now()

    # 1) Cálculo: nada se registra ni se escribe aquí.
    print(f"[v5 {particion}] {ini.date()} -> {fin.date()} (sims={args.sims}) ...", flush=True)
    diag_u, diag_i = {}, {}
    try:
        if args.dry_run:
            precios, irx, miembros = _datos_sinteticos(fin)
        else:
            precios, irx, miembros, diag_u, diag_i = _datos_reales(fin, args.tiempo_max)
    except Exception as exc:  # red, respuesta inesperada de yfinance o de la fuente de miembros
        print(f"ERROR de descarga: {type(exc).__name__}: {exc}. Sin registro ni exportación.")
        return 4

    # Cobertura antes de calcular nada: si la descarga está incompleta, no hay resultado que registrar.
    cob = pv.resumen_cobertura(precios, miembros, pv.inicio_descarga(fin), fin, descarga=diag_u, irx=irx)
    cob["irx_diag"] = {k: diag_i[k] for k in ("n_solicitados", "sin_datos", "fallidos", "tiempo_s") if k in diag_i}
    if not args.dry_run and not pv.descarga_valida(cob):
        return _abortar_descarga(particion, ini, fin, cob, salida, datetime.now().strftime("%Y-%m-%d %H:%M"))

    try:
        precios, irx = _cortar(precios, irx, ini, fin)
        miembros = {k: v for k, v in miembros.items() if pd.Timestamp(k) <= fin}
        res = pv.construir_cartera(ini, fin, top_n=pv.TOP_N, ventana=pv.VENTANA, costo=pv.COSTO,
                                   precios=precios, irx=irx, miembros=miembros)
    except RechazoError as exc:
        print(f"RECHAZADO: {exc}")
        return 2

    rf_irx = float(irx.loc[ini:fin].mean() / 100.0)
    r_v5 = res["nav"].pct_change().dropna()
    m_v5 = _metricas_v5(res, ini, fin, rf_irx)
    m_spy = _metricas_spy(res, rf_irx)
    rob = _robustez(res, precios, args.sims, r_v5, m_v5)
    v, motivos = _evaluar_veredicto(m_v5, rob)

    # 2) Registro pendiente: IS se deduplica por config_hash; VAL/OOS se registran tras resumen.json.
    h = ledger.config_hash(ESTRATEGIA, PARAMS_FIJOS)
    ya_registrado = (not args.dry_run) and es_is and h in run_caso._hashes_registrados(trials, "is")
    nuevo = (not args.dry_run) and not ya_registrado
    metricas_log = {"sr_per_period": m_v5["sr_per_period"], "sharpe": m_v5["sharpe_rf0"],
                    "sharpe_rf_irx_medio": m_v5["sharpe_rf_irx_medio"], "n_trades": m_v5["n_trades"],
                    "cagr": m_v5["cagr"], "max_dd": m_v5["max_dd"], "retorno_total": m_v5["retorno_total"],
                    "dsr": rob["dsr"], "p_valor": rob["p_valor_aleatorias"],
                    "sharpe_mc_p5_anual": rob["sharpe_mc_p5_anual"], "veredicto": v}

    # 3) Salidas: resumen.json primero (en VAL/OOS es lo que se registra a continuación).
    salida.mkdir(parents=True, exist_ok=True)
    cab = {"estrategia": ESTRATEGIA, "particion": particion, "generado": datetime.now().strftime("%Y-%m-%d %H:%M"),
           "dry_run": args.dry_run, "fecha_ini": ini.strftime("%Y-%m-%d"), "fecha_fin": fin.strftime("%Y-%m-%d"),
           "sims": args.sims, "bootstrap_n": N_BOOT, "semilla": SEMILLA, "bloque": BLOQUE,
           "params_fijos": PARAMS_FIJOS, "rf_irx_medio": rf_irx, "k_dsr": K_DSR,
           "nota_k": "K = 1: una sola configuración (parámetros fijos del notebook, sin variantes probadas).",
           "ensayos_registrados": 1 if nuevo else 0, "ensayo_ya_registrado": ya_registrado,
           "registros_trials_total": len(ledger.read_jsonl(trials)),
           "tickers_universo": int(precios["Close"].notna().any().sum() - 1),   # sin SPY
           "sesiones_evaluadas": int(len(res["nav"])), "rebalanceos_senal": len(res["eventos"]),
           "descarga": cob, "sesgos": SESGOS}
    resumen = {**cab, "metricas": {"V5": m_v5, "SPY": m_spy}, "robustez": rob,
               "veredicto": {"veredicto": v, "motivos": motivos, "aplica_wfe": False}}
    (salida / "resumen.json").write_text(
        json.dumps(run_caso._limpio(resumen), ensure_ascii=False, indent=2), encoding="utf-8")

    if nuevo:
        _registrar(metricas_log, particion, raiz)

    _tabla_csv(res, ini, fin, salida)
    _escribir_md(salida / "resumen.md", cab, m_v5, m_spy, rob, v, motivos)

    if not args.dry_run:
        destino = _exportar(salida, particion)
        print(f"Exportado para la app: {destino}")
    print(f"Veredicto {v} | Salidas en: {salida} | tiempo {(datetime.now() - inicio_t).total_seconds():.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
