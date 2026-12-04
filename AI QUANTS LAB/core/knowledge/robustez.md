# Robustez y confianza estadística

Leyenda: [V] verificado en texto; [K] fórmula estándar del paper escrita de memoria (verificar numéricamente contra mlfinlab/pypbo/TradingCalc `workflow_run_dsr`); [H] heurística de práctica, umbrales configurables (sin fuente primaria).
Notación: SR = Sharpe **por periodo (NO anualizado)**; T = nº observaciones de retorno; g3 = skew; g4 = kurtosis **NO excess** (normal = 3); Phi = CDF normal; Phi^-1 = inversa; gamma = 0.5772156649 (Euler-Mascheroni).
**PSR/DSR/MinTRL usan SR por periodo y T en los mismos periodos; anualizar sólo para mostrar.**

## 1. Walk-Forward (WF)
- Optimiza en ventana IS, opera la siguiente OOS con params congelados, desliza. Sólo la equity OOS concatenada es honesta.
- Anclado: inicio IS fijo, IS crece; OOS longitud fija (estrategias lentas / pocos datos). Rodante: IS de longitud fija (adaptativo a régimen).
- Ventanas [H]: OOS = 15-35 % del IS (Pardo ~10-30 %, sin verificar); IS >= 30 trades por ventana; >= 8-10 pasos; OOS total >= 100 trades; reoptimizar cada longitud OOS; grid grueso (combos << trades IS).
- **WFE** (definiciones distintas entre fuentes; fijar una y reportarla):
  - WFE_ann = retorno anualizado OOS (concatenado) / retorno anualizado IS (media de ventanas IS optimizadas). TradeStation: >= 50 % como regla [V].
  - WFE_SR = SR_OOS / SR_IS (preferida, sin escala). Si IS <= 0: NaN y FAIL.
  - Otras en circulación: media OOS / media IS previa.
- Umbrales [H]: >= 0.50 mínimo; 0.50-0.70 aceptable; > 0.70 bueno; > 1.0 sospechoso (IS anormalmente malo o look-ahead). Ventanas OOS rentables >= 60-70 %. Equity OOS neta de costes > 0. Deriva de parámetros baja (se mantienen en el mismo plateau). Las bandas de blog (Backtrex) NO están confirmadas en Pardo (sin verificar).
- Reportar: WFE (ambos), % ventanas rentables, PF OOS, MaxDD OOS vs IS, deriva de parámetros, equity OOS, nº trades OOS.
- **Matriz multi-periodo**: WF sobre rejilla (IS en {2,3,4,5} años x OOS en {3,6,12} meses); robusto = >= 70 % de celdas con WFE >= 0.5 y ninguna celda domina; veredicto usa mediana y fracción de pasos, nunca el máximo. Reportar min, mediana, IQR.
- Mantener un holdout final intacto tras la última ventana; la rejilla/ventanas de WF son trials (contar en DSR).
Calcúlalo con: `quantlab.walkforward.run_walk_forward`, `wfe`; `python -m quantlab robust`.

## 2. Monte Carlo: familias y qué responde cada una
M >= 5 000 (>= 10 000 para percentiles de cola); misma política de sizing que live (fixed fractional vs lotes cambia mucho el DD); incluir costes; registrar seed, M, longitud de bloque.
| Variante | Pregunta | Invariantes / notas |
|---|---|---|
| (a) Reordenar trades (sin reemplazo) | riesgo de camino/DD, NO edge | retorno total y Sharpe del set invariantes; varían MaxDD, tiempo bajo agua, racha perdedora. Reportar percentiles DD 50/75/90/95/99; DD del backtest < p50 = orden afortunado; usar p95/p99 para capital |
| (b) Bootstrap de trades (con reemplazo) | incertidumbre muestral de Sharpe/CAGR/PF/expectancy | IC percentil [2.5, 97.5] (o BCa). FAIL si expectancy p5 <= 0 o P(CAGR<0) > 5-10 % |
| (c) Bootstrap por bloques / estacionario | series autocorrelacionadas | bloque b ≈ T^(1/3) (252 obs -> ~6) o Politis-White (`arch.bootstrap.optimal_block_length`); usar en trades si hay rachas (Ljung-Box/runs p<0.05); estacionario = Politis-Romano 1994 |
| (d) Permutación / entrada aleatoria (Masters/Aronson) | ¿el edge se distingue de la suerte? | ver abajo |
| (e) Ruido en precios | fragilidad | multiplicar OHLC por exp(eps), eps~N(0,(k·sigma_barra)^2), k en {0.05,0.1,0.25}; o desplazar OHLC fracción de ATR; borrar 5-10 % de barras; slippage U(0, 2x). Pasa si mediana Sharpe retiene >= 70 % con k=0.1 y Sharpe p5 > 0 |
| (f) Jitter de parámetros | fragilidad de params | perturbar todos ±10-20 % sin reoptimizar; pasa si >= 80 % de corridas rentables y mediana Sharpe >= 70-75 % del base |
(d) detalle: *Permutación de posiciones* (Masters): barajar/rotar circularmente el vector de posición contra la serie de mercado; p = (1 + #{stat_perm >= stat_obs}) / (1 + M); preserva exposición/sesgo long-short. *Permutación de retornos (bar-shuffle)*: rompe estructura serial y reejecuta la optimización COMPLETA cada vez; compara mejor objetivo real vs distribución de mejores-de-optimización (trata sesgo de selección; M >= 1 000, caro). *Entrada aleatoria*: mismo nº de trades y salidas, fechas de entrada aleatorias; métrica > p95 (p<0.05). Demean/detrend el mercado antes (Aronson). Fuentes primarias (Masters, Aronson) no recuperadas: procedimientos de memoria (sin verificar); multiplicadores k y umbrales 70/80 % son heurística [H].
- Qué reportar: percentiles 5/25/50/75/95 de CAGR, Sharpe, MaxDD, Calmar; P(MaxDD > X) con X = límite del usuario; prob. de ruina (equity < nivel de ruina, p.ej. -50 % o stop-out, en cualquier momento del horizonte); P(pérdida en horizonte); mediana de tiempo de recuperación; IC de Sharpe por bootstrap + SE analítico (PSR) como cruce; expected shortfall de riqueza terminal.
- Stationary bootstrap = esquema de White RC y Hansen SPA [V, Sheppard].
Calcúlalo con: `quantlab.montecarlo.trade_bootstrap`, `block_bootstrap`, `permutation_pvalue`, `sign_flip_test`; `python -m quantlab robust`.

## 3. Sensibilidad de parámetros (plateau vs pico) [H]
- Un robusto vive en meseta ancha; pico aislado = curve-fitting. Evaluar vecinos, no el óptimo.
- Vecindad de p*: todos los vecinos ±1 paso (y ±2) en cada dimensión. Métricas: ratio = mediana vecinos / objetivo(p*); fracción de vecinos con objetivo > 0; fracción que retiene >= 70 %.
- Umbrales: ratio >= 0.80 robusto; 0.60-0.80 límite; < 0.60 frágil (pico); < 0.50 hard-fail. >= 80 % vecinos rentables; peor vecino retiene >= 50 %. ±10-20 % en un parámetro baja Sharpe < 20-30 %.
- Área de plateau: fracción de la rejilla con objetivo >= 80 % del máx; > 10-15 % sugiere estructura. Suavidad: gradiente medio absoluto/Laplaciano; elegir argmax de la superficie suavizada (Gaussiana).
- Heatmaps 2-D de Sharpe/Calmar/PF por pares; enmascarar celdas con < 30 trades; óptimo en el borde de la rejilla = rango estrecho o tendencia.
- Cross-activo/timeframe: mismos params en instrumentos correlacionados positivos en >= 60-70 %.
- El tamaño de la rejilla cuenta en K de DSR/PBO.
Calcúlalo con: `quantlab.sensitivity.plateau_report`, `jitter_degradation`.

## 4. PSR y MinTRL
- SR_hat = (mean(r) - rf)/std(r) por periodo. Varianza asintótica (Mertens 2002) de SR_hat: (1 - g3·SR + (g4-1)/4·SR^2)/(T-1) [K].
- **PSR(SR*) = Phi( (SR_hat - SR*)·sqrt(T-1) / sqrt(1 - g3·SR_hat + ((g4-1)/4)·SR_hat^2) )**. Normal (g3=0,g4=3): denominador sqrt(1 + SR_hat^2/2). SR* = 0 o hurdle por periodo.
- **MinTRL (obs) = 1 + [1 - g3·SR_hat + ((g4-1)/4)·SR_hat^2] · ( Phi^-1(1-alpha) / (SR_hat - SR*) )^2** (alpha=0.05 -> z=1.645). Requiere SR_hat > SR*; si no, infinito. Suficiente iff T >= MinTRL; años = MinTRL / periodos_por_año.
- Umbrales [H]: PSR(0) > 0.95 skill significativo; 0.90-0.95 límite; < 0.90 insuficiente. MinTRL > 1.5x historia disponible -> NO_CONCLUYENTE.
- Si hay autocorrelación: corregir escala (Lo 2002) o IC por block-bootstrap como cruce. PSR no es válido con < 30 trades: usar bootstrap de trades.
- Origen: Bailey & López de Prado, Sharpe Ratio Efficient Frontier (J. Risk 15(2), 2012). Glifos del PDF no recuperables: verificar numéricamente.
Calcúlalo con: `quantlab.stats.psr`, `min_trl`; `python -m quantlab psr`.

## 5. DSR
DSR = PSR evaluado en SR0 = máximo esperado de K Sharpes bajo hipótesis nula (corrige selección + no normalidad + muestra corta).
- **SR0 = sqrt(V[{SR_k}]) · ( (1-gamma)·Phi^-1(1 - 1/N) + gamma·Phi^-1(1 - 1/(N·e)) )** (E[SR_k]=0 bajo nula; si no, sumar E[SR_k]) [V estructura]. V = varianza entre-trials de los SR (unidades por periodo). Sin SR de trials: proxy conservador V ≈ (1 - g3·SR + (g4-1)/4·SR^2)/(T-1) [H].
- **DSR = Phi( (SR_hat - SR0)·sqrt(T-1) / sqrt(1 - g3·SR_hat + ((g4-1)/4)·SR_hat^2) )**; SR_hat, g3, g4, T de la serie del candidato elegido.
- N independiente: N_hat = rho_hat + (1 - rho_hat)·N (Eq. 9 del paper [V]; advierte que rho medio puede estar sobreajustado); o clustering (ONC / distancia sqrt((1-rho)/2)) [K/H]. Reportar N bruto y efectivo.
- Orden de magnitud con V=1: N=10 -> ~1.57; N=100 -> ~2.5; N=1000 -> ~3.2 (aprox., verificar).
- Interpretación [H]: DSR >= 0.95 sobrevive multiple-testing al ~5 %; 0.90-0.95 marginal; < 0.50 indistinguible del mejor de K sorteos. DSR es probabilidad, no Sharpe (algunas libs devuelven SR_hat - SR0: desambiguar). 0.95 es convención.
- Cuenta como trial todo lo que influyó en la elección final (ver `leyes-backtesting.md` §5). Infra-contar es el fallo típico.
- Power: SE(SR anual) ≈ sqrt((1+SR^2/2)/Y); exigir t = SR_anual·sqrt(Y) >> 2 ANTES de deflactar.
Calcúlalo con: `quantlab.stats.expected_max_sr`, `dsr`; `python -m quantlab dsr`. Cruce: TradingCalc `workflow_run_dsr`.

## 6. PBO por CSCV (Bailey, Borwein, López de Prado, Zhu) [V]
Algoritmo:
1. Matriz M de T x N (N trials sincrónicos, **incluir TODAS las configs**, también las malas; si no, PBO subestimado).
2. Partir filas en S bloques disjuntos (S par; recomendado S=16, bloques trimestrales).
3. Todas las combinaciones de S/2 bloques: C(S,S/2) (S=16 -> 12 870; el paper imprime "12,780", error tipográfico).
4. Por combinación c: train J = unión de S/2 bloques en orden original; test = complemento; rendimiento R^c por estrategia en train y ranking; igual en test (R-bar^c); n* = mejor IS; rango OOS relativo omega_c = rank_OOS(n*)/(N+1); logit lambda_c = ln(omega_c/(1-omega_c)).
5. **PBO = P[lambda <= 0] = (1/#C)·sum_c 1{lambda_c <= 0}**.
- Logits altos = consistencia IS/OOS; informationless -> centrado en 0. N >> 10 para logit no discreto; SE de PBO < 0.0045 con S=16 (autores). Ejemplos del paper: 74 % (sobreajuste) vs 0.04 % y 13 %.
- Salidas complementarias [K]: degradación (pendiente OOS vs IS; < 0 o << 1 = degrada), P[R-bar_{n*} < 0], dominancia estocástica.
- Interpretación [H]: < 0.10 bajo; 0.10-0.30 moderado; 0.30-0.50 alto; >= 0.50 selección = azar (rechazar). Veredicto usa PBO < 0.20-0.25 como pass.
- Requisitos: métrica calculable por bloque (Sharpe sí; drawdown depende del orden); timestamps alineados; bloques >= ~30-60 obs.
- Implementación: `itertools.combinations(range(S), S//2)`; precomputar sumas y sumas de cuadrados por bloque para Sharpe vectorizado; ranking con empates promediados. Cruce: `pypbo`, mlfinlab.
Calcúlalo con: `quantlab.stats.pbo_cscv`; `python -m quantlab pbo`.

## 7. Corrección por tests múltiples
- White RC (2000): V_RC = max_k sqrt(T)·dbar_k, d_k,t = r_k,t - r_bench,t; bootstrap estacionario (bloque medio 10-20 diarios), recentrado; p = (1/B)·sum 1{V*_b >= V_RC}; B >= 2 000-10 000.
- Hansen SPA (2005): T_SPA = max(max_k sqrt(T)·dbar_k/omega_k, 0), estudentizado; recentrado con 1{dbar_k >= -sqrt(omega_k^2/T · 2 ln ln T)}; usar p "consistente". (constante de recentrado de memoria; verificar contra paper/`arch` — sin verificar).
- Romano-Wolf StepM: ordenar t_k desc; c_1 = cuantil (1-alpha) de max_k(t*_k - t_k); rechazar t_k > c_1; repetir sobre restantes; controla FWER. Python: `arch.bootstrap.SPA`, `StepM`.
- Holm (step-down): ordenar p_(1)<=...<=p_(m); rechazar H_(i) sii p_(j) <= alpha/(m-j+1) para todo j<=i. Bonferroni: p_k <= alpha/m. BH (FDR): mayor i con p_(i) <= i·alpha/m [K].
- Pass [H]: SPA consistente p<0.05 sobre el universo realmente buscado; con lista de estrategias, Holm/RW p<0.05.
- Degradación OOS: DegRatio = Métrica_OOS/Métrica_IS; >= 0.70 bueno; 0.50-0.70 aceptable; < 0.50 frágil; < 0 fallo; MaxDD_OOS/MaxDD_IS <= 1.5 [H].
- Estabilidad por subperiodos/regímenes [H]: >= 4-5 subperiodos (o años) y regímenes (vol terciles, ADX/pendiente SMA, 200d MA, tipos); % subperiodos con Sharpe>0 >= 70-80 %; peor Sharpe > -0.5; dispersión (std/media) < 1; ningún año > 40-50 % del beneficio; Sharpe móvil 1y > 0 en >= 70 %.
Calcúlalo con: `quantlab.stats.holm`.

## 8. Veredicto compuesto ROBUSTA / FRAGIL / NO_CONCLUYENTE
Sin estándar publicado; síntesis del toolkit [H], calibrar con estrategias nulas (random walk; tasa falsa-ROBUSTA objetivo < 5 %).
- **Paso 0, suficiencia** (fallo -> NO_CONCLUYENTE): trades >= 100 (>= 30 OOS); historia >= max(MinTRL, 3 años o 5 ciclos/regímenes); T por bloque CSCV >= 30; log de trials disponible (si no, DSR/PBO con "N desconocido" y veredicto con tope NO_CONCLUYENTE). También NO_CONCLUYENTE si MinTRL > 1.5x T y PSR en [0.5, 0.95).
- **Paso 1, hard gates** (cualquiera -> FRAGIL): expectancy neta > 0 tras costes; WF OOS concatenado rentable; WFE_SR >= 0.40; DSR < 0.50 o PBO >= 0.50; ratio de vecindad < 0.50 o pico aislado; MC bootstrap expectancy p5 <= 0 o P(ruina) > 5 % al sizing previsto.
- **Paso 2, scorecard** (1 punto c/u): 1) PSR(0) >= 0.95; 2) DSR >= 0.95 (>= 0.90 si N_eff pequeño); 3) PBO < 0.25; 4) WFE >= 0.50 y >= 60-70 % ventanas OOS rentables; 5) matriz WF >= 70 % celdas pasan; 6) vecindad >= 0.80 y >= 80 % vecinos rentables; 7) permutación/entrada aleatoria p < 0.05 (o SPA/RW-Holm); 8) MC: Sharpe p5 > 0, MaxDD p95 dentro del presupuesto, ruido/jitter retiene >= 70 %; 9) subperiodos >= 70 % positivos y ningún año > 50 % del beneficio; 10) degradación OOS >= 0.60-0.70.
- **ROBUSTA** = Paso 0 ok, sin hard fail, score >= 8/10. **FRAGIL** = cualquier hard fail o score <= 5/10. **NO_CONCLUYENTE** = Paso 0 falla, o score 6-7/10 sin hard fail (listar tests ausentes/marginales y qué datos/log resolverían).
- Esquema de salida: {verdict, score, hard_fails[], metrics{psr, dsr, sr0, n_trials_eff, mintrl, pbo, wfe, wf_matrix_pass_frac, neigh_ratio, perm_p, mc_dd_p95, ruin_prob, subperiod_pos_frac, oos_deg}, warnings[]}. Loguear seed, M, bloque, K.
Calcúlalo con: `quantlab.verdict.robustness_verdict`; `python -m quantlab robust`.

## Fuentes
- TradeStation WFO: https://help.tradestation.com/09_01/tswfo/topics/walk-forward_summary_out-of-sample.htm
- https://backtrex.com/en/blog/walk-forward-efficiency-ratio-thresholds ; https://en.wikipedia.org/wiki/Walk_forward_optimization ; Pardo 2008 (https://typeset.io/pdf/the-evaluation-and-optimization-of-trading-strategies-1v4948xmy2.pdf, no recuperable)
- Sheppard AFE: https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/AFE_Week_4_handout.pdf ; https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/AFE_Week_5_markup.pdf ; https://arxiv.org/pdf/2008.02318 ; https://econ-papers.upf.edu/papers/712.pdf (Romano-Wolf)
- PBO: https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf ; DSR: https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf ; https://papers.ssrn.com/abstract=2460551
- Masters (Permutation and Randomization Tests), Aronson (EBTA): no recuperados.
