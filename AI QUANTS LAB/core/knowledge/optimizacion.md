# Optimización sin sobreajuste

Procedencia: **(sin verificar)** = folklore de práctica (Pardo/Chan/Aronson) no confirmado en fuente primaria. Ningún método de búsqueda reduce el sobreajuste; sólo lo hace el diseño del objetivo, la validación y el conteo de K.

## 1. Límites de parámetros y grados de libertad
- Heurística (sin verificar): >= 30 trades independientes por parámetro libre como suelo, preferible 50-100; 2-5 parámetros totales por estrategia; < ~100 trades totales -> NO optimizar, parámetros fijos con motivación económica.
- Cuentan como parámetros efectivos: longitudes de indicador, umbrales, múltiplos de stop/target, filtros horarios, elección de símbolo/timeframe y elección de variante de regla (todos multiplican K).
- Trades = apuestas independientes (posiciones solapadas, escalados y pyramiding = una).
- Power: SE(SR anual) ≈ sqrt((1+SR^2/2)/Y). Y=3, SR=1 -> SE ≈ 0.65; "SR 1.5 en 3 años" está a 1 SE de 0.85. Exigir t = SR_anual·sqrt(Y) claramente > 2 ANTES de deflactar, luego deflactar.
- MinBTL ≈ 2·ln(N)/E[max_N SR]^2 (años, SR anual) (fórmula de memoria, verificar). Autores: 5 años diarios -> máx ~45 variantes; 2 años -> ~7.

## 2. Métodos de búsqueda
- **Grid**: exhaustivo, da superficie completa para plateau; K = producto de tamaños.
- **Random**: mejor cobertura por trial en alta dimensión (Bergstra-Bengio); K = presupuesto.
- **Optuna TPE** (defaults verificados en docs): `n_startup_trials=10` (aleatorio puro), `multivariate` auto en single-objective, `seed=None` (FIJAR seed), `constant_liar=True`. Ajusta una densidad a los mejores y otra al resto y maximiza el cociente. Sample-efficient pero concentra trials alrededor del pico y sesga la visión de la superficie local: usarlo para localizar regiones y luego mapear con grid grueso/random para chequear plateau.
- MedianPruner (Optuna) es para curvas de entrenamiento ML; no usar en backtests salvo resultados por fold incrementales; trials podados cuentan en K.
- TODO trial cuenta en K con cualquier sampler.

## 3. Elección del objetivo
Peor -> mejor: beneficio neto (ignora riesgo, premia pocos trades enormes) < Sharpe crudo (premia bajo nº de trades, ruido) < Calmar/MAR (MaxDD es un estadístico de evento único, muy ruidoso) < compuestos robustos.
Recomendado: objetivo = mediana (o percentil 25) entre folds de walk-forward / bloques bootstrap de [Sharpe o log-crecimiento/(1+Ulcer)], MENOS penalizaciones:
- nº de trades < N_min -> rechazo duro;
- desviación del objetivo en la vecindad de parámetros;
- complejidad: lambda·n_params.
Objetivo suavizado: J_smooth(theta) = mediana de J en theta ± 1 paso de grid en cada dimensión (cubo 3^d). Optimizar J_smooth, no J.
Calcúlalo con: `quantlab.sensitivity.plateau_report`, `jitter_degradation`; métricas en `quantlab.metrics.*`.

## 4. Selección por plateau
1. Calcular J en toda la rejilla. 2. Por celda, J_smooth y dispersión vecinal. 3. Elegir la celda con máx J_smooth sujeta a: >= 80 % de vecinos con J >= 0.8·J_best_smooth y rentabilidad con mismo signo. 4. Desplazar cada parámetro ±20 % y confirmar degradación < ~30 %. Pico con vecinos colapsando -> rechazar.
- Óptimo en el borde de la rejilla = ampliar rango o hay tendencia; no aceptar.

## 5. Walk-forward anidado y re-optimización
- Anidado: lazo externo = WF OOS (nunca tocado); lazo interno = selección de params por CV dentro de la ventana IS (K-fold purgado/embargado o folds rodantes; López de Prado). Embargo >= max holding + lookback de indicadores.
- Ventanas (Pardo, sin verificar): IS:OOS entre 3:1 y 5:1; paso = longitud OOS. WFE = retorno anualizado OOS / IS; umbral práctica > ~50-60 %. Concatenar OOS en UNA equity y calcular todas las métricas titulares sólo sobre ella. (Detalle y umbrales en `robustez.md`.)
- Frecuencia de reoptimización: fijada de antemano según la vida media de régimen; típico cada 3-12 meses en diario; la longitud OOS del WF = periodo de reoptimización. Reoptimizar más a menudo multiplica K y costes por rotación de parámetros.
- CPCV y CSCV/PBO dan distribución OOS; PBO > 0.5 = el ganador IS suele estar bajo la mediana OOS.
Calcúlalo con: `quantlab.walkforward.run_walk_forward`, `quantlab.splits.walk_forward_windows`, `purged_kfold_indices`.

## 6. Log de trials y múltiples tests
- Esquema de fila (append-only, escrito ANTES de ver resultados): trial_id, timestamp, sampler, seed, params, ventana de datos, scores por fold, objetivo, n_trades, hash de serie de retornos por periodo. K = nº de conjuntos de params distintos evaluados alguna vez sobre ese dataset, INCLUYENDO sesiones previas, ideas descartadas, otros indicadores/símbolos/timeframes. Infra-contar K es el error más común.
- Receta DSR: SR0 = sqrt(V[SR_trials])·[(1-gamma)·Phi^-1(1-1/K_eff) + gamma·Phi^-1(1-1/(K_eff·e))]; DSR = Phi((SR_hat - SR0)·sqrt(T-1)/sqrt(1 - g3·SR_hat + ((g4-1)/4)·SR_hat^2)); SR por periodo, g4 NO excess. Aceptar sólo si DSR >= 0.95. Detalle en `robustez.md`.
- Bonferroni/Holm: alpha_adj = alpha/K; con K en cientos casi nada sobrevive (es el punto).
Calcúlalo con: `quantlab.ledger.log_trial`, `trial_count`; `quantlab.stats.dsr`; `python -m quantlab dsr`.

## 7. Reglas de parada
- Pre-registrar K máximo (p.ej. 200-500) [convención/sin verificar].
- Parar cuando el mejor J_smooth no mejora > 1 SE en el último 25-30 % de trials, o al llegar al presupuesto K.
- Reportar K con cada resultado.

## 8. Prohibiciones
- [ ] NUNCA optimizar (ni elegir entre estrategias, ni ajustar umbrales) sobre VAL-final u OOS. VAL sirve para selección de modelo, OOS es sellado y de un solo uso.
- [ ] Segmentos OOS de WF usados para elegir entre estrategias dejan de ser limpios.
- [ ] Si el holdout provoca cualquier cambio, queda quemado: requiere periodo nuevo o paper trading.
- [ ] Sin Kelly/sizing con el edge optimizado IS sin deflactar antes.

## Procedimiento del optimizador
1. Verificar que existe split congelado (IS/VAL/OOS) y que OOS está sellado; trabajar sólo con IS(+VAL).
2. Declarar hipótesis, parámetros (<= 2-5), rangos económicamente motivados y K máximo ANTES de correr; comprobar trades IS >= 30 por parámetro (si < 100 trades totales, parar: parámetros fijos).
3. Fijar objetivo robusto (mediana por folds, penalizaciones por trades/vecindad/complejidad), seed y costes realistas (ver `leyes-backtesting.md` §6).
4. Elegir sampler: grid grueso o random para mapear superficie; TPE opcional para localizar región (seed fija, n_startup >= 10).
5. Loguear CADA trial (`log_trial`) antes de mirar el resultado, incluidos los fallidos y descartados.
6. Calcular J_smooth y seleccionar por plateau (>= 80 % vecinos >= 0.8·mejor; degradación ±20 % < 30 %); rechazar óptimos en el borde o picos aislados.
7. Validar con WF anidado (OOS externo intacto), concatenar OOS, calcular WFE y métricas sólo sobre esa equity.
8. Calcular K bruto/efectivo, PSR, DSR (SR por periodo, g4 no excess) y PBO con TODAS las configs como columnas.
9. Aplicar parada (presupuesto K o sin mejora > 1 SE) y congelar la spec (hash de código + params + log K).
10. Entregar al vigilante/robustez: spec congelada, log de trials, equity OOS WF; nunca tocar OOS final desde el optimizador.

## Fuentes
- Optuna TPESampler: https://optuna.readthedocs.io/en/stable/reference/samplers/generated/optuna.samplers.TPESampler.html
- PBO: https://papers.ssrn.com/abstract=2326253 ; https://escholarship.org/content/qt4w1110bb/qt4w1110bb.pdf (MinBTL, fórmula no extraída)
- DSR: https://papers.ssrn.com/abstract=2460551 ; https://endgame-ml.readthedocs.io/en/latest/_modules/endgame/utils/sharpe.html (secundaria) ; https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio (404 al recuperar; vía resumen)
- QuantStats: https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py
- QuanterLab (walk-forward: ajustar en años pasados, juzgar en años no vistos; afirmación de proveedor): https://quanterlab.com
- TradingCalc `workflow_run_dsr`, `workflow_run_sharpe_stats` (cruce independiente).
- Pardo, Chan: no recuperados.
