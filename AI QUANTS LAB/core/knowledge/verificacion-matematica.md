# Verificación matemática de métricas

Procedencia: fórmulas de librerías = leídas en código (quantstats, empyrical); Lo (2002) eta(q) vía fuente secundaria + comprobación propia; el resto estándar (Bacon, Thorp). Verificar constantes contra papers antes de codificar en duro.
Regla: fijar y declarar convenciones (tipo de retorno, ddof, rf, target, denominador, N).

## 1. Anualización por timeframe (N = periodos por año)
| Datos | N | Nota |
|---|---|---|
| Diario acciones/futuros | 252 | algunos usan 260; 365 sólo si retornos en días naturales; ser consistente |
| Semanal / mensual / trimestral | 52 / 12 / 4 | empyrical: 252/52/12 |
| Cripto 24/7 diario | **365** | NO 252 |
| Intradía acciones 5 min | 78·252 = 19 656 | 78 barras/sesión de 6.5 h |
| Intradía acciones 1 h | ~7·252 = 1 764 | 6.5 h -> 7 barras incl. apertura parcial |
| Cripto 1 h | 24·365 = 8 760 | |
| Cripto 15 min | 96·365 = 35 040 | |
| Futuros EEUU ~23 h | contar barras reales | |
- Mejor práctica: **N = nº de observaciones / años transcurridos (de timestamps)**, redondear; así huecos/festivos/medias sesiones se tratan empíricamente.
- Intradía: el Sharpe con sqrt(19 656) amplifica ruido; calcular P&L diario (resample incl. días con 0) y anualizar con 252/365.
- Retorno anualizado: aritmético = mu·N; geométrico = (prod(1+r))^(N/T) - 1 = CAGR; vol anual = s·sqrt(N); log-retornos: suma exacta, anual = N·mean(log r).
- Sharpe anual = SR_periodo·sqrt(N) sólo si ~IID. PSR/DSR/MinTRL usan SR por periodo, no anualizado.
Calcúlalo con: `quantlab.metrics.periods_per_year_for`.

## 2. Definiciones exactas
- **Sharpe** = mean(r - rf_p)/std(r - rf_p, ddof=1)·sqrt(N); rf_p = rf anual desanualizado por periodo. Aritmético; no mezclar con log-retornos (Sharpe sobre log r queda sesgado ~ s/2 por periodo hacia abajo).
- **Sortino** = (mean(r) - tau)/DD·sqrt(N), con **DD = sqrt( (1/n)·sum_t min(r_t - tau, 0)^2 )** y **n = TODOS los periodos** (full-sample, no sólo los negativos). Error común: dividir por nº de observaciones negativas. quantstats y empyrical coinciden (media/DD·sqrt(N)).
- **CAGR** = (prod(1+r))^(1/años) - 1, años = count/N o días/365.25 de fechas; rf no se aplica. Con tamaño fijo (P&L en dólares sin reinvertir) usar suma, no compuesto.
- **MaxDD**: anteponer valor inicial; DD_t = E_t/max_{s<=t}E_s - 1; MaxDD = min_t DD_t (negativo). Sobre equity mark-to-market (no sólo trades cerrados, o se subestima). DD en dólares = max(pico - E_t). Fijar capital inicial (DD % sin base no tiene sentido).
- **Calmar** = CAGR/|MaxDD| (empyrical: NaN si MaxDD no negativo). MAR = CAGR desde inicio/|MaxDD|; Calmar tradicional = últimos 36 meses (no mezclar periodos).
- **Profit factor** = beneficio bruto/|pérdida bruta| = p·b/(1-p) exacto (p win rate, b = avg_win/avg_loss). quantstats cuenta ceros como wins; 0 si no hay wins ni losses; inf si no hay pérdidas.
- **Expectancy** = p·avg_win - (1-p)·avg_loss = mean(pnl) = neto/T; en R: mean(pnl_i/riesgo_i). Win rate de equilibrio p* = 1/(1+b).
- **Trade** = una posición round-trip, no cada fill (salidas escalonadas).
- **Ulcer** = sqrt(mean(DD_t^2)) con DD en %; quantstats usa divisor n-1 (otras referencias n: difiere factor sqrt((n-1)/n)). UPI/Martin = (CAGR - rf)/Ulcer.
- **Recovery factor** = beneficio neto/|MaxDD en moneda| (o retorno total/|MaxDD %|).
- Omega (empyrical) = sum(r - rf - umbral)^+ / sum(.)^-, umbral anual convertido (1+req)^(1/N) - 1.
- Beneficio neto = suma(pnl) tras comisiones/slippage; etiquetar bruto vs neto.
Calcúlalo con: `quantlab.metrics.sharpe`, `sortino`, `cagr`, `calmar`, `max_drawdown`, `trade_stats`; `python -m quantlab metrics`.

## 3. Kelly
- Discreto: f* = p - q/b (b = avg_win/|avg_loss|, q = 1-p); general f* = p/l - q/g (l pérdida fraccional, g ganancia fraccional); apuesta pareja f* = 2p - 1; puede exceder 1 si la pérdida fraccional es pequeña.
- Continuo (Thorp): f* = (mu - r)/sigma^2 = SR/sigma. Ejemplo: 6 % exceso, 15 % vol -> SR 0.4, Kelly 267 %.
- Crecimiento Gaussiano: g(f*) = SR^2/2 + r. Con fracción c·f*: g = (c - c^2/2)·SR^2 (exceso) -> medio Kelly da 75 % del crecimiento máx con 50 % de volatilidad; c=2 -> crecimiento 0 (derivado, no citado).
- Usar Kelly fraccional 0.25-0.5; usar cota INFERIOR del edge, no el punto. Kelly por trade exige trades IID y stake fijo. No aplicar Kelly con edge optimizado IS sin deflactar (DSR primero). Sin apalancamiento f* debe estar en [0,1].
Calcúlalo con: `quantlab.metrics.kelly_fraction`. Cruce: TradingCalc `workflow_run_kelly_frontier`.

## 4. Ajuste por autocorrelación (Lo 2002, FAJ 58(4):36-52)
- sqrt(q) es válido sólo bajo condiciones especiales. **eta(q) = q / sqrt( q + 2·sum_{k=1}^{q-1} (q-k)·rho_k )**; = sqrt(q) si todos rho_k = 0; rho > 0 lo reduce. SR_anual = eta(q)·SR_periodo.
- Nota: la versión de Benhamou (arXiv 1808.04233) se ve distinta (sqrt(q/(1+2 sum(q-k) rho_k))); probable errata. Usar la forma con q en el numerador.
- Receta: estimar rho_1..rho_q sobre excesos por periodo (q hasta ~N; o limitar a AR(1) con tope de lags tipo Newey-West); calcular la suma numéricamente, no con la forma cerrada AR(1). Retornos multi-día solapados y marcas suavizadas/ilíquidas inflan rho y el sqrt(N) ingenuo queda alto; rho < 0 lo deja bajo.
- Si |rho_1| > 0.1 o la serie está suavizada/solapada, reportar Sharpe Lo-ajustado junto al ingenuo.
Calcúlalo con: `quantlab.stats.sharpe_lo_adjusted`. Cruce: TradingCalc `workflow_run_sharpe_stats`.

## 5. Errores comunes en informes
- **Sharpe por trade** (mean(trade_ret)/std·sqrt(trades/año)) NO es Sharpe temporal: ignora tiempo plano y se infla con el nº de trades. Correcto: serie diaria incl. días planos a 0 (o rf), anualizar con N.
- Quitar días de retorno 0 sube la media y baja la std de forma inconsistente.
- Compuesto vs no compuesto: tamaño fijo en dólares -> suma; reinversión -> geométrico. CAGR compuesto con P&L fijo = error.
- Futuros: P&L en dólares (valor de tick · contratos); retornos = pnl_t/equity_{t-1} con capital inicial declarado; % de precio del contrato no es retorno de estrategia (ignora apalancamiento/margen). Rolls: serie back-adjusted con ajuste consistente (diferencia para dólares, ratio para retornos).
- Retorno sobre nocional con capital parcialmente desplegado subestima riesgo; usar retorno sobre equity total.
- ddof muestral (n-1) vs poblacional; sesgo ~1/(2n) en muestras pequeñas.
- Mezclar media aritmética·N con CAGR geométrico en un mismo ratio (p.ej. "Sharpe" con CAGR en numerador).
- Vol de log vs simple; Calmar de 3 años vs historial completo.
- rf: quantstats resta rf en Sharpe/Sortino pero NO en CAGR/Calmar; su PSR usa len(r) incluyendo NaN mientras otras usan count.
- Barras intradía: nº de barras por día varía (medias sesiones): derivar N empíricamente.
- No son errores matemáticos pero invalidan métricas: look-ahead, adj close en la misma barra, costes omitidos (flag si gross == net).
- PF > 3 o Sharpe > 3 en diario con > 100 trades = bandera de fuga/sobreajuste.

## 6. Checklist de recálculo (11 pasos)
1. Reconstruir equity: E_T = E_0 + sum(pnl_i) (no compuesto) y comparar con el final reportado; bruto - costes = neto.
2. Conteos: W + L + B(breakeven) = T; win rate = W/T.
3. Identidades: avg_win·W - avg_loss·L = neto; PF = bruto+/bruto- = p·b/(1-p); expectancy = neto/T.
4. Serie diaria r_t = (E_t - E_{t-1})/E_{t-1} mark-to-market incl. días planos; Sharpe = mean/std(ddof=1)·sqrt(N) con N desde timestamps; comparar (tolerancia ~1e-6 con mismas convenciones).
5. CAGR = (E_T/E_0)^(1/años) - 1 con años = días/365.25; cruzar con años basados en N.
6. MaxDD por cummax: MaxDD <= 0, |MaxDD| <= 100 % sin apalancar; Calmar = CAGR/|MaxDD|; Recovery = neto/|DD$|.
7. Cotas de sanidad (ver abajo).
8. Autocorrelación: rho_1..rho_k; si |rho_1| > 0.1 o serie suavizada/solapada, reportar Lo-ajustado junto al naive.
9. Deflación: dados K y la distribución de SR de trials, PSR y DSR; reportar DSR; flag si < 0.95.
10. Reproducibilidad: mismo seed/hash de datos; reportar versión de librería y convenciones (ddof, rf, N, target, tipo de retorno).
11. Tolerancias de convención: Sortino quantstats = empyrical; Ulcer n-1 vs n (factor sqrt((n-1)/n)); PF quantstats cuenta ceros como wins; Calmar empyrical usa su annual_return.
Calcúlalo con: `python -m quantlab metrics` (recálculo) y `python -m quantlab check` (identidades/plausibilidad). Cruce independiente: TradingCalc `system_verify`, `workflow_run_sharpe_stats`, `workflow_run_cagr`, `workflow_run_portfolio_tearsheet`, `workflow_run_var_cvar`.

## 7. Cotas de sanidad
- |SR por periodo diario| <= ~0.3 típico (SR anual ~4.8 a 252); SR anual > 3 en no-HFT = sospechoso (heurística de práctica, sin fuente).
- t-stat = SR_periodo·sqrt(T).
- Sortino >= Sharpe salvo fuerte asimetría negativa.
- CAGR geométrico <= aritmético mu·N; diferencia ≈ sigma^2/2 por año.
- Ulcer <= |MaxDD|; signo de MaxDD coherente con retorno total.
- PF > 1 sii beneficio neto bruto-based > 0 sii expectancy > 0.
- Kelly f* de (p,b) en [0,1] sin apalancamiento.

## Fuentes
- empyrical: https://raw.githubusercontent.com/quantopian/empyrical/master/empyrical/stats.py
- quantstats: https://raw.githubusercontent.com/ranaroussi/quantstats/main/quantstats/stats.py
- Lo 2002: https://rpc.cfainstitute.org/research/financial-analysts-journal/2002/the-statistics-of-sharpe-ratios ; https://traders.studentorg.berkeley.edu/papers/The-Statistics-of-Sharpe-Ratios.pdf ; https://metricgate.com/docs/lo-autocorrelation-sharpe/ (secundaria) ; https://arxiv.org/pdf/1808.04233
- Kelly: https://en.wikipedia.org/wiki/Kelly_criterion
- TradingCalc MCP (system_verify, workflow_run_sharpe_stats, _dsr, _cagr, _var_cvar, _portfolio_tearsheet, _kelly_frontier): servidor MCP del entorno.
- Bacon, Sortino & Price: no recuperados (convención Sortino confirmada sólo vía código de librería).
