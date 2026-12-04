# Contrato de interfaces — Terminal Quant (v1)

Fuente de verdad para Claude y Antigravity. Si algo no encaja, **se pide cambio aquí** (vía `.quantlab/shared/requests/`), no se improvisa.

## Reglas globales
- Python 3.11, pandas/numpy/yfinance/streamlit/plotly/scipy. Sin dependencias nuevas sin acordarlo.
- Índice `DatetimeIndex` diario, tz-naive, ordenado. Columnas OHLCV: `Open, High, Low, Close, Volume`.
- **Causalidad:** toda señal en t usa solo datos ≤ t. El **único** `shift(1)` de posiciones está en `backtester.backtest`.
- Ejecución: la posición decidida al cierre de t gana el retorno Close[t]→Close[t+1] (orden al cierre; idealización a declarar). Señales/posiciones: estado sostenido en {-1, 0, 1} (float), ya propagado con `ffill` y `fillna(0)`. Long-only = `clip(lower=0)`, lo aplica el backtester.
- Particiones (de `.quantlab/project.yaml`): IS 2010-01-01→2019-12-31, VAL 2020-01-01→2022-12-31, OOS 2023-01-01→2025-12-31. Fallback 60/20/20 si la historia del activo no cubre IS.
- Ningún módulo lee o escribe en `data/val/` ni `data/oos/` (rutas selladas). Se descarga al vuelo y se recorta en memoria.
- Docstrings en español; nombres de funciones en español.

## Propiedad de archivos (nadie edita archivos del otro)
| Archivo | Dueño |
|---|---|
| `src/config.py`, `src/data.py`, `src/indicators.py`, `src/strategies.py`, `src/backtester.py`, `src/robustness.py`, `tests/` | Claude |
| `src/portfolio_v5.py`, `src/ui.py`, `assets/style.css`, `.streamlit/config.toml`, `app.py`, `src/scanner.py`, `.github/workflows/scanner.yml`, `README.md`, `requirements.txt` | Antigravity |
| `docs/CONTRATO.md` | Orquestador Claude |

## `src/config.py`
`TICKERS_BASE: list[str]` (US: SPY, QQQ, AAPL, MSFT, NVDA, AMZN; MX: WALMEX.MX, AMXB.MX, GFNORTEO.MX, NAFTRAC.MX; cripto: BTC-USD) ·
`SPLITS: dict[str, tuple[str, str]]` ('is','val','oos') · `COST_BPS_RT = 10` · `WARMUP_BARS = 750` (EMA200 con adjust=False necesita >461 barras para que la semilla pese <1%) · `WARMUP_V5 = 1260` ·
`THRESHOLDS` (copiar de project.yaml) · `def ppy(ticker) -> int` (365 si termina en '-USD', si no 252) · `def divisa(ticker) -> str` ('MXN' si termina en '.MX', si no 'USD') ·
`DEFAULT_PARAMS: dict[str, dict]` por estrategia ('E1'..'E5').

## `src/data.py`
- `descargar(ticker, start=None, end=None, period=None) -> pd.DataFrame`: OHLCV, `auto_adjust=True`, aplana MultiIndex, `dropna` de OHLC. Sin decorador de Streamlit (la caché la pone `app.py`).
- `recortar(df, particion: str, warmup: int) -> tuple[pd.DataFrame, pd.Timestamp]`: devuelve df desde `inicio - warmup barras` hasta `fin`, y la fecha de inicio real de evaluación. Las métricas se calculan solo desde esa fecha.
- `splits_para(df) -> dict`: los SPLITS o el fallback 60/20/20.

## `src/indicators.py`
`agregar_indicadores(df, p: dict | None = None) -> pd.DataFrame` añade (además de las columnas existentes):
`SMA_20, SMA_50, SMA_200, EMA_20, EMA_50, EMA_200, MB_20, UB_20, LB_20, Bandwidth, BW_MIN125, Pct_B, %K, %D, OBV, OBV_EMA20, MACD_Line, Signal_Line, Histograma, +DI, -DI, ADX, RSI_14, SAR, SAR_Trend`.
Wilder (alpha = 1/n) en RSI y ADX. Se reutilizan las funciones existentes `calcular_*`.

## `src/strategies.py` (se retiran las 27 reglas antiguas)
- `senales_individuales(df) -> pd.DataFrame`: 8 columnas `IND_SMA, IND_BB, IND_STOCH, IND_OBV, IND_MACD, IND_ADX, IND_RSI, IND_SAR`, en {-1, 0, 1}.
- `senal_e1(df, **p)`, `senal_e2`, `senal_e3`, `senal_e4` → `pd.Series` en {-1, 0, 1}, mismo índice.
- `STRATEGIES: dict[str, dict]`, con claves `'E1'..'E5'` y campos `nombre, descripcion, familias: list[str], indicadores: list[str], params: dict, fn`. Para E5, `fn = portfolio_v5.posicion_activo`.
- `mandato_global(senales: dict[str, float], squeeze: bool) -> str`: squeeze → `"ALERTA: VOLATILIDAD"`. Si no, con S = suma y n = len: S ≥ ceil(n/2) → `"COMPRA / MANTENER LARGO"`; S ≤ -ceil(n/2) → `"LIQUIDAR A CASH"`; en otro caso → `"NEUTRAL"`.

## `src/portfolio_v5.py` (port fiel del notebook V5)
- `construir_cartera(fecha_fin, anios=20, top_n=5, ventana=1260, costo=0.001) -> dict`: `nav: pd.Series`, `holdings: pd.DataFrame[fecha, ticker, peso, regimen]`, `trades: pd.DataFrame`, `metricas: dict`.
- `cartera_hoy() -> dict`: `regimen: str`, `top: pd.DataFrame[ticker, score, peso]`.
- `posicion_activo(df, ticker: str, **p) -> pd.Series`: 1 si el ticker está en la cartera V5 en t (lee `data/v5_holdings.csv` si existe; si no, calcula), 0 en otro caso; NaN si el ticker no pertenece al universo → la app muestra "no elegible".
- `robustez_v5(resultado) -> dict`: carteras aleatorias (p-valor) e IC de Spearman.

## `src/backtester.py`
- `backtest(df, posicion, cost_bps=10, rf=0.0, ppy=252, long_only=True, inicio=None) -> dict`:
  `ret` (Series, neto de costes = (cost_bps/2)/1e4 · |Δpos|; `cost_bps` es IDA Y VUELTA como en project.yaml: entrada + salida = cost_bps en total), `equity`, `bh_ret`, `bh_equity`, `trades: DataFrame[entrada, salida, ret]`, `metricas`, `metricas_bh`.
- `metricas(ret, ppy=252, rf=0.0) -> dict`: claves `retorno_total, cagr, vol_anual, sharpe, sortino, max_dd, n_trades, win_rate, exposicion` (fracciones, no %).

## `src/robustness.py`
`bootstrap_bloques(ret, n=1000, bloque=21, seed=42)` · `permutacion(df, posicion, n=500, seed=42)` · `walk_forward(df, fn, params, n_folds=5)` → `wfe` · `sensibilidad(df, fn, grid: dict)` → DataFrame (2 parámetros) · `psr(ret, sr_bench=0)` · `dsr(ret, k)` · `veredicto(res: dict) -> tuple[str, list[str]]` (veredicto en {ROBUSTA, FRAGIL, NO_CONCLUYENTE}, motivos); `res` con claves `n_trades, dsr, wfe, p_valor, sharpe_mc_p5`. Nota: bootstrap y PSR/DSR usan Sharpe por periodo; permutacion y walk_forward usan Sharpe anualizado (de backtest). La UI debe etiquetarlo. Registrar ensayos (K) en `.quantlab/trials.jsonl` lo hace el script orquestador, no la libreria.

## `src/ui.py` (tema según el plan)
`aplicar_tema()` · `ticker_tape(items: list[dict])` · `badge(senal: float) -> str` (HTML) · `kpi_card(titulo, valor, delta=None)` · `layout_plotly(fig) -> fig` · `punto_live()`.
Paleta: bg `#0B0E14`, panel `#131722`, panel2 `#1C212C`, borde `#2A2E39`, texto `#D1D4DC`/`#787B86`, acento `#2962FF`, ámbar `#FFA028`, alcista `#26A69A`, bajista `#EF5350`. Fuentes: Inter + JetBrains Mono.

## Datos del escáner (`data/`)
- `latest_market_scan.json`: lista de objetos `{Activo, Fecha, Cierre, Divisa, E1..E4, E5, Mandato_Global_Sugerido, Squeeze, RSI_14, ADX}`.
- `signals_log.csv`: append, mismas columnas.
- `v5_holdings.csv`: `fecha, ticker, peso, regimen`.

## Cambios v1.1 (tras revisión de código, 2026-12-03)
- `config.MIN_BARS = 250`: E1–E4 e `IND_*` valen 0 en las primeras 250 barras del df recibido → los llamadores (app, escáner) deben pasar historia con warm-up (`WARMUP_BARS = 750`).
- Particiones: fechas fijas SIEMPRE (IS ≤ 2019-12-31, VAL 2020–2022, OOS 2023–2025). Si el activo no cubre IS (tolerancia 7 días), solo se retrasa el inicio de IS. Sin 60/20/20.
  - `data.splits_para_detalle(df) -> {particiones, fallback, insuficiente, barras_is}`; `data.assert_dentro(df, particion)`.
- `robustness.dsr_detalle(ret, k, var_sr=None) -> {dsr, sr_star, aproximado}`; `robustness.var_sr_desde_trials(path='.quantlab/trials.jsonl', strategy=None, ppy=252)`.
- `robustness.veredicto` acepta `sharpe_anual` opcional: > 3 añade un motivo "ALERTA:"; > 10 fuerza FRAGIL ("posible fuga/lookahead").
- Permutación: p = (1+c)/(1+n).
- `backtest`: la posición heredada del warm-up paga coste de entrada en `inicio`; `equity`/`bh_equity` valen 1.0 en la barra previa a `inicio`.
- `IND_ADX`: +1 si ADX>25 y +DI>−DI; −1 si ADX>25 y −DI>+DI; 0 si ADX≤25 (ADX = fuerza, DMI = dirección).

## Cambios v1.2 (2026-12-04)
- Encargos de Antigravity reasignados a Claude (ver `.quantlab/shared/requests/20261204_reasignacion_para_antigravity.md`). **Todos los archivos pasan a ser de dueño Claude**; Antigravity queda como revisor cruzado.
- App: separación **Resultados oficiales** (solo lectura, desde `data/oficial/caso_<p>/` dentro del repo, producidos por `scripts/run_caso.py`) vs **Modo exploración** (el visitante corre IS libremente; en VAL/OOS los parámetros quedan bloqueados en lo congelado en IS, la app muestra K de la sesión y advierte que mirar OOS y reajustar invalida el resultado).
- Configuración congelada por el usuario: `reports/caso_is/config_congelada.json` = DEFAULT_PARAMS (sin optimizar).

## Cambios v1.3 — portfolio_v5 (firmas reales, 2026-12-04)
- `construir_cartera(fecha_ini, fecha_fin, top_n=5, ventana=1260, costo=0.001, precios=None, irx=None, miembros=None) -> dict(nav, holdings, trades, metricas, bh_spy, metricas_bh, eventos, senales, rf_dia)`. Evalúa en [fecha_ini, fecha_fin] y no usa datos > fecha_fin.
- `precios`: DataFrame MultiIndex (Close|Volume, ticker) que incluye SPY. `irx`: Series en % (^IRX).
- `cartera_hoy(precios=None, irx=None, miembros=None, ventana, top_n) -> dict(fecha, regimen, regimen_hoy, top)`.
- `posicion_activo(df, ticker, ruta=...)`; `robustez_v5(resultado, precios, n_azar=500, n_boot=2000, seed=42, bloque=21)`; `escribir_holdings(holdings, path)`; `descargar_universo(fecha_fin)`, `descargar_irx(fecha_fin)`, `cargar_miembros()`.
- Decisiones del orquestador:
  - Pertenencia point-in-time = repo fja05680/sp500 (como el notebook).
  - Coste V5 = 0.001 por lado (20 pb ida y vuelta, fiel al notebook y más conservador que project.yaml; se declara).
  - Resultados oficiales de V5: uno por partición (IS = construir_cartera('2010-01-01','2019-12-31')).
  - `data/v5_holdings.csv`, que el escáner genera hasta hoy, sirve solo para el análisis LIVE y el modo exploración; los agentes del laboratorio no calculan métricas VAL/OOS a partir de él.
## Cambios v1.4 — V5 deja de ser estrategia (recomendación)
V5 (`src/portfolio_v5.py`) ya no es la estrategia E5: es una **recomendación por análisis cuantitativo** (Top-5 de `data/v5_hoy.json`) para analizar con E1–E4, no una señal de compra. `strategies.STRATEGIES` contiene solo E1–E4 y `mandato_global` opera con E1–E4. El escáner no emite `E5` y `signals_log.csv`/`latest_market_scan.json` usan el nuevo esquema: `latest_market_scan.json` pasa a `{"escaneo": [...], "recomendacion_cuant": {tickers, pesos, fecha, regimen} | null}`. `config.DEFAULT_PARAMS["E5"]` se conserva porque lo usa el motor V5.
