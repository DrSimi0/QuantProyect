# Leyes del backtesting válido

Uso: cargar al auditar cualquier backtest. Procedencia: **(convención)** = default de la literatura/práctica, no cifra citada; **(sin verificar)** = nota de fondo no confirmada en fuente primaria.

## 1. Particiones IS / VAL / OOS
Reglas duras:
- [ ] Cronológicas, nunca barajadas. IS < VAL < OOS; OOS = datos más recientes.
- [ ] Sólo IS(+VAL) para ajustar/optimizar/elegir. VAL = selección de modelo/params.
- [ ] OOS **sellado**: no se carga, grafica ni resume hasta congelar la especificación (hash de código, params, log de K).
- [ ] OOS **de un solo uso** por candidato congelado. Reejecutar tras un cambio motivado por OOS convierte OOS en VAL -> hace falta holdout nuevo posterior o paper trading.
- [ ] Un holdout NO cura el multiple testing: sin K reportado el riesgo de sobreajuste no es evaluable (Bailey et al.).
- Proporciones por defecto **(convención, sin fuente citada)**: IS 50-60 %, VAL ~20 %, OOS 20-30 %, contiguas. Preferir walk-forward si hay deriva de régimen.
- Entre segmentos: gap de purga/embargo >= horizonte de etiqueta/holding.

Qué cuenta como "tocar OOS":
1. estadísticas/plots sobre df completo antes del split; 2. scaler/PCA/HMM/umbrales/cuantiles ajustados con todo el dato; 3. elegir universo/instrumento/fecha inicial sabiendo el resultado OOS; 4. barrido cuyo objetivo incluye barras OOS; 5. re-ejecutar tras "pequeño arreglo" motivado por el DD de OOS; 6. selección de features con correlación full-sample; 7. reportar la mejor de varias corridas OOS; 8. split aleatorio en series temporales.

Grep de alarma: `train_test_split(` sin `shuffle=False`; `KFold(shuffle=True)`; `cross_val_score(cv=5)` por defecto sobre features financieras; fechas de corte definidas tras ver la equity; función que devuelve métricas "all" y "oos" dentro del bucle de optimización; OOS Sharpe >> IS Sharpe (sospecha de fuga); OOS reportado sólo para la config ganadora.
Calcúlalo con: `quantlab.splits.Splits`, `slice_partition`, `assert_within` (una fase sólo ve su tramo); `python -m quantlab check`.

## 2. Purga y embargo (López de Prado, AFML cap. 7)
- Purga: eliminar de train toda muestra con etiqueta [t_i, t1_i] que solape el test (t1_i >= inicio test).
- Embargo: buffer tras el fin del test para muestras adyacentes autocorrelacionadas. Inicio ~1 % de T **(sin verificar, AFML)**; subir a >= max horizonte de etiqueta / mayor lookback de feature; estrategia diaria con holding N días: embargo >= N barras **(convención)**.
- En fronteras IS->VAL->OOS: descartar trades abiertos antes de la frontera con salida posterior (o las últimas `horizon` barras del tramo previo).
- Obligatorio cuando las etiquetas abarcan varias barras (triple barrera, retorno forward N-barras, holding multi-barra).
- Alarma: CV con horizonte > 1 barra sin purga; `TimeSeriesSplit(gap=0)` con etiquetas solapadas (grave: train cuya etiqueta alcanza test; leve: features rolling cruzando la frontera).
- Referencias de implementación: `purgedcv` (PyPI), `skfolio` (CPCV), `fynance`.
Calcúlalo con: `quantlab.splits.purged_kfold_indices`, `walk_forward_windows`.

## 3. CPCV y por qué falla el k-fold
- k-fold barajado falla: (1) viola IID (autocorrelación, clustering de vol); (2) etiquetas solapadas filtran entre folds; (3) barajar deja entrenar con datos futuros; (4) un solo camino histórico = una realización, varianza alta.
- CPCV: dividir [0,T) en N grupos contiguos; para cada combinación de k grupos de test, el resto (purgado/embargado) entrena. Nº splits = C(N,k); nº caminos OOS = C(N,k)·k/N. Típico N=6,k=2 -> 15 splits, 5 caminos **(convención)**.
- Resultado: distribución de métricas OOS (no un punto) -> habilita PBO/DSR. Reportar la distribución.
- Si los hiperparámetros se eligieron en los mismos folds, usar CV anidado; la media de CV no es "rendimiento OOS".

## 4. Catálogo de sesgos con síntomas en código
Formato: patrón grep -> por qué -> fix.

**Look-ahead / mismo-bar**
- `signal = close > ma; pnl = signal * ret` sin `.shift(1)`; `df['pos']=df['signal']` y luego `ret*pos` -> opera la barra que genera la señal. Fix: `pos.shift(1)`; fill en open[t+1] (close[t] sólo con MOC explícito y señal pre-cierre). Diagnóstico: Sharpe cae mucho con 1 barra extra de lag -> sospechoso.
- `shift(-1)`, `shift(-n)` en features; `bfill`; `interpolate` cruzando huecos; `rolling(..., center=True)`; `savgol_filter`/`filtfilt`/`gaussian_filter` -> usan futuro. Fix: ventanas causales.
- Zigzag/pivot/fractal (`ta.pivothigh`) que confirman tarde pero se pintan en la barra pivote -> operar en la barra de confirmación.
- `.resample()` con etiqueta de inicio y close asignado al inicio (fuga HTF) -> `closed/label='right'` y `shift` una barra HTF; usar sólo barras HTF completas.
- High/low diario usado para decidir antes de conocerse intradía.

**Ajuste con datos completos**
- `StandardScaler().fit(X)` sobre todo X; PCA/MinMax/z-score con media/std full-sample; `df.rank(pct=True)` sobre toda la historia; cuantiles/umbrales; HMM/GMM de régimen; búsqueda de hiperparámetros full-sample. Fix: fit en train (o expanding), transform después.

**Datos revisados / PIT**
- Fundamentales, macro (PIB, payrolls), earnings reexpresados, listas de constituyentes, estimaciones de analistas -> tablas as-of (vintage); usar timestamp de publicación (no fin de periodo) + lag de reporte. Un join PIT puede filtrar si las reexpresiones sobrescriben el histórico.
- Alarma: `merge` por fecha de periodo; serie publicada al día siguiente (p.ej. VIX vs cierre equity) unida por fecha.

**Supervivencia**
- Universo = constituyentes actuales de índice/ETF; sin delistados; sin retorno de delisting (-30 %/-100 % en quiebras). Fix: universo PIT con delistados. El look-ahead de benchmark persiste incluso sin survivorship (arXiv 0810.1922).

**Zona horaria / sesión**
- Mezclar UTC y hora local; barras diarias etiquetadas por cierre vs apertura; DST; FX "cierre diario" 17:00 NY vs 00:00 UTC; medias sesiones; unir venues intradía sin alinear.

**Acciones corporativas**
- Precios sin ajustar -> gaps falsos en splits/dividendos; señal con adj close y fills sin ajustar (o al revés); factores de ajuste full-history OK para retornos pero NO para reglas de precio absoluto (`price > 5`, niveles redondos).

**Futuros**
- Roll por vencimiento vs volumen/OI conocible en tiempo real (roll elegido con hindsight = sesgo); niveles back-adjusted pueden ser negativos; retornos % sobre series Panama (diferencia) son ficticios (ratio-adjusted para retornos, diferencia para dólares); omitir coste de roll/spread calendario; continuo usado para fills cuando sólo opera el front; multiplicador/tick/margen variables.

**Ejecución**
- Límite llenado al tocar el precio; stop llenado al precio exacto en gap (debe ser siguiente open); orden intrabarra high/low desconocido (SL y TP en la misma barra -> asumir stop primero); latencia cero; trading al cierre con señales que necesitan el cierre.

**Selección / snooping**
- Muchas reglas/params/instrumentos y se reporta el mejor; "optimizar todo y luego dividir"; iterar sobre OOS. Ver §5.

**Síntomas estadísticos**
- Sharpe anual > ~3 en estrategia diaria no-HFT; win rate > 80 % sin cola; equity lisa sin drawdown; OOS >= IS; rendimiento que desaparece con 1 barra extra de lag; pico agudo en un parámetro (aguja vs plateau).
Calcúlalo con: `quantlab.verdict.plausibility_flags`; `python -m quantlab check`.

## 5. Conteo de trials K
- Todo lo evaluado es un trial: puntos de grid, variantes de indicador/entrada/salida, filtros añadidos tras mirar resultados, activos, timeframes, configs de WFA, ideas descartadas, tweaks manuales, corridas fallidas. Grid 10x10 = 100 trials, no 1.
- Log append-only `trials.jsonl`, escrito ANTES de ver resultados: trial_id, timestamp, hash de código/commit, rango de datos, instrumento(s), timeframe, dict de params, features, seed, valor objetivo, métricas IS/VAL, hash de serie de retornos (guardar retornos para PBO/DSR), flag `reported`. Nunca borrar filas.
- K efectivo (clustering por correlación de retornos) sólo como cota inferior documentada; reportar K bruto y efectivo.
- Alarma: sin log; "sólo corrimos la mejor config"; optimizador con `n_trials>1` pero K=1; mejor de varios instrumentos sin contarlos; Sharpe sin T, skew, kurtosis.
- Heurística de los autores (Bailey et al.): 5 años de datos diarios -> máx ~45 variantes; 2 años -> máx ~7. MinBTL ≈ 2·ln(N)/E[max SR]^2 (SR anual, años) **(fórmula de segunda mano, sin verificar)**.
- Harvey-Liu: haircut no lineal (Sharpes marginales muy penalizados); la regla plana "50 %" es incorrecta. Harvey-Liu-Zhu: factores nuevos requieren t > 3.0 (no 2.0). Decaimiento OOS de anomalías ~50 %/década **(sin verificar, vía resumen)**.
Calcúlalo con: `quantlab.ledger.log_trial`, `trial_count`, `share`; `python -m quantlab dsr`.

## 6. Fricciones por defecto (no hay estándar; puntos de partida, convención)
- Principio: sobreestimar costes; si sobrevive a peores supuestos, mejor. Modelo habitual: medio spread por lado (spread 5 bps -> 2.5 bps/fill).
- Acciones/ETF líquidos EEUU: comisión de broker (>= $0.005/acc o 0.5-1 bp) + 1-2 bps medio-spread + 1-3 bps slippage por lado; small caps 5-20 bps/lado.
- Futuros índice (ES/NQ): 1 tick slippage/lado + $1-2.5/contrato/lado; otros 1-2 ticks; añadir coste de roll.
- FX majors: spread 0.5-1.5 pips + 0.2-0.5 pip slippage; swap/rollover si se mantiene.
- Crypto spot/perp: taker 4-10 bps, spread/slippage 2-10 bps en majors, funding en perps.
- Short: borrow 0.3-1 % anual (easy), 5 %+ (hard); dividendos adeudados; no shortear no-borrowable.
- Impacto raíz cuadrada: coste ≈ eta·sigma·sqrt(vol/ADV) (25 % participación, vol 2 %, eta 0.5 -> ~50 bps); slippage fijo sólo para tamaño pequeño; sobre ~5 % ADV usar modelo de impacto (heurística de la guía). Slippage extra en mercados rápidos; sustituir por fills medidos si hay paper/live.
- [ ] Stress: re-ejecutar con 2x costes: PF > 1 y Sharpe > 0. Edge por trade >= 3x coste round-trip.
- Alarma: coste cero por defecto; sólo comisión; fills a mid; sin coste en stop-outs; slippage constante ignorando vol/volumen; turnover y capacidad no reportados; órdenes a mercado al cierre en ilíquidos; gross == net.

## 7. Tamaños mínimos de muestra (convención salvo lo marcado)
- Trades independientes (posiciones solapadas/pyramiding = una apuesta): IS >= 100 (suelo ~30 para una media; preferible 200-300+); OOS >= 30-50. >= 10-20 trades por parámetro libre.
- Años/regímenes: >= 5-10 años cubriendo bull, bear/crash y lateral/alta vol (p.ej. 2008, 2020, 2022); intradía: varios cientos de días. OOS >= 1 régimen distinto si es posible; OOS diario >= ~6 meses.
- t-stat de la media diaria/trade: >= 3 si K grande; >= 2 más chequeo DSR si K pequeño.
- MinTRL (independiente de N): longitud para que el SR observado difiera de 0 con confianza 1-alpha (ver `robustez.md`).
- Alarma: < 30 trades; un trade > 30 % del beneficio total; beneficio concentrado en un año/régimen; params >= trades/10.

## Checklist del vigilante
1. Cronología IS < VAL < OOS sin barajar; gaps/purga >= horizonte de etiqueta; embargo aplicado.
2. OOS sellado y evaluado una vez por spec congelada; el log de trials no muestra cambios informados por OOS.
3. Toda señal desplazada >= 1 barra; fills en siguiente open (o conservador); test de sensibilidad al lag pasa.
4. Grep limpio: sin `center=True`, `shift(-n)`, `bfill`, filtros no causales, ajuste full-sample; scalers/modelos fit sólo en train.
5. Datos PIT: constituyentes, fundamentales con timestamp de publicación, macro vintage, delistados incluidos.
6. Acciones corporativas y rolls con reglas conocibles en tiempo real; sin mal uso ratio/diferencia.
7. Zonas horarias/sesiones alineadas; barras HTF sólo completas.
8. K logueado (bruto y efectivo); DSR/PBO calculados; Sharpe con T, skew, kurtosis; t >= 3 para claims de descubrimiento.
9. Costes incluidos (comisión+spread+slippage+impacto+financiación/borrow); sobrevive a 2x costes.
10. Muestra suficiente (trades/años/regímenes); sin dependencia de un trade o año; plateau, no aguja.
11. Preferir distribución CPCV/walk-forward a un solo camino.
12. Sanidad: Sharpe > 3 diario, OOS > IS o equity perfectamente lisa => tratar como fuga hasta demostrar lo contrario.

## Fuentes
- https://dev.to/quantscrips/5-backtesting-mistakes-that-cost-traders-thousands-4icg (secundaria)
- https://phys.org/news/2014-04-pseudo-mathematics-financial-charlatanism.pdf ; https://papers.ssrn.com/abstract=2326253 (PBO)
- https://papers.ssrn.com/abstract=2460551 (DSR) ; https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF (Harvey-Liu) ; https://arxiv.org/pdf/2105.01380
- https://nber.org/papers/w20592 ; https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:1:p:5-68. (Harvey-Liu-Zhu)
- https://en.wikipedia.org/wiki/Purged_cross-validation ; https://www.interactivebrokers.com/campus/ibkr-quant-news/cross-validation-in-finance-purging-embargoing-combination/ ; https://arxiv.org/pdf/2407.17645
- https://pypi.org/project/purgedcv/0.0.4/ ; https://fynance.readthedocs.io/en/latest/generated/fynance.data.combinatorial_purged_cv.html
- https://dev.to/tradevodata/your-backtest-saw-the-future-lookahead-bias-in-fundamental-data-measured-across-313562-rows-4cba ; https://dev.to/pickuma/why-your-backtest-is-lying-to-you-data-biases-that-ruin-equity-research-22hd ; https://dev.to/tradevodata/survivorship-bias-vs-lookahead-bias-the-two-silent-backtest-killers-pmm ; https://wid-blog.github.io/en/posts/daily/investment/backtest-pitfalls-case-study/ ; https://arxiv.org/pdf/0810.1922 ; https://dev.to/matthieu_david_9bfe2b8e4f/your-backtest-is-lying-to-you-6-ways-future-data-leaks-in-5d9m
- https://escholarship.org/content/qt95t7k79q/qt95t7k79q.pdf (MinBTL)
- Costes: https://dev.to/27sphere/realistic-backtesting-how-to-properly-account-for-slippage-and-fees-2mji ; https://rustybt.readthedocs.io/en/latest/api/order-management/transaction-costs/slippage/ ; https://tessl.io/registry/skills/github/HKUDS/Vibe-Trading/execution-model ; https://www.luxalgo.com/library/concept/execution-cost-modeling/
- Fondo sin verificar: AFML, Pardo, Aronson, Chan; docs QuantConnect.
