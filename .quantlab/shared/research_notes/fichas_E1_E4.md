# Fichas de hipótesis E1–E4 (confluencia de indicadores, 1d)

Convenciones: C=Close; cruce_arriba(x,y)_t = x_t>y_t y x_{t-1}<=y_{t-1}; la señal en t usa solo datos <=t (el shift(1) lo aplica el backtester). Columnas según CONTRATO.md. SAR_Trend: +1 = SAR bajo el precio (alcista), -1 = sobre el precio (sin verificar contra indicators.py; el matemático debe confirmar). %K = 100(C-LL14)/(HH14-LL14), %D = SMA3(%K) (sin verificar contra indicators.py). BW = (UB-LB)/MB; BW_MIN125 = mínimo móvil de 125 barras incluyendo t.

## Decisiones transversales
- Familias: tendencia = SMA/EMA, SAR, ADX/DMI (fuerza, NO dirección; la dirección la dan +DI/-DI); momentum = MACD, RSI, Estocástico; volatilidad = Bollinger; volumen = OBV.
- No redundancia: cada estrategia combina roles distintos (régimen / gatillo / confirmación), no el mismo concepto medido dos veces. Bollinger (2001) y ChartSchool advierten no combinar indicadores de la misma familia (p. ej. RSI + Estocástico) y sugieren volatilidad + momentum + volumen. Se medirá el coeficiente phi entre condiciones binarias en IS y una ablación (ver Falsación).
- Cobertura de los 8: E1 = EMA, ADX, MACD · E2 = Bollinger, RSI, ADX · E3 = Bollinger, OBV, SMA20, SAR · E4 = SMA200, Estocástico, SAR. Total: SMA/EMA, BB, Stoch, OBV, MACD, ADX/DMI, RSI, SAR cubiertos.
- Propagación de estado: ffill (evento de entrada=1/-1, evento de salida=0, resto NaN, luego fillna(0)). Prioridad: salida antes que entrada en la misma barra; reentrada solo por transición falso→verdadero de la condición. Los time-stops requieren contar barras desde la entrada (ffill puro no basta; bucle corto).
- Long-only: -1 -> 0 (clip lo hace el backtester). Se recomienda reportar long-only como caso base: en acciones el lado corto tiene deriva en contra y costes de préstamo no modelados.
- Frecuencia: las 4 son de baja frecuencia (estimación a priori, sin verificar: 10–50 trades por activo en 10 años IS). Umbral del proyecto min_trades=100: evaluar con trades AGRUPADOS de toda la canasta (11 tickers); si el agregado <100, el veredicto de robustez es NO_CONCLUYENTE, no ROBUSTA.
- Ensayos: registrar cada ejecución en trials.jsonl; parámetros por defecto fijos de la literatura; solo sensibilidad en IS (2010-2019). Prohibido tocar VAL/OOS.

---
## Ficha E1: Tendencia confirmada | Veredicto propuesto: PURSUE
Mecanismo: momentum de series de tiempo; subreacción a la información, herding y efecto disposición hacen que las tendencias persistan; los cubridores (hedgers) y los vendedores tardíos transfieren riesgo a los seguidores de tendencia (Moskowitz-Ooi-Pedersen 2012; Hurst-Ooi-Pedersen 2017). Pierde quien vende demasiado pronto o contra la tendencia.
Roles: EMA50/EMA200 = régimen y dirección (tendencia) · ADX>25 = fuerza, no dirección (tendencia, Wilder 1978) · MACD(12,26,9) = gatillo de timing (momentum, Appel).
Reglas (long): régimen_t = EMA_50>EMA_200 y ADX>25. Entrada en t: régimen_t y MACD_Line>Signal_Line en t y cruce_arriba(MACD,Signal) ocurrió en alguna de las últimas k=3 barras (t-2..t). Salida: cruce_abajo(MACD,Signal) en t o EMA_50<EMA_200.
Reglas (-1): EMA_50<EMA_200 y ADX>25 y MACD_Line<Signal_Line y cruce_abajo en últimas 3 barras. Salida del corto: cruce_arriba en t o EMA_50>EMA_200. Reversión directa larga↔corta permitida (coste 2x).
Cambios al borrador: (1) cruce con ventana k=3 en vez de coincidencia exacta el mismo día (con coincidencia exacta casi no habría trades); (2) se elimina +DI>-DI de la entrada: es tercera medida de dirección, casi colineal con EMA50>EMA200 y MACD; +DI/-DI queda en el escáner y en la ablación E1b (decisión del usuario); (3) MACD>Signal como estado evita reentrada espuria tras salida.
Aviso honesto de redundancia: EMA50-200 y MACD derivan de EMAs del mismo precio (MACD = EMA12-EMA26); la separación es de escala temporal (régimen lento vs gatillo rápido). Solo hay 2 familias reales (tendencia, momentum).
Parámetros libres (2): ADX_min 25 (20–30), ventana_cruce k 3 (1–5). Fijos por convención: EMA 50/200, MACD 12/26/9, ADX 14.
Régimen donde falla: mercados laterales (latigazos; ADX rezaga y confirma tarde), reversiones en V (2020), salidas tardías por EMA200.
Evidencia: Brock-Lakonishok-LeBaron 1992 (reglas de medias móviles en DJIA 1897-1986); Sullivan-Timmermann-White 1999 (data-snooping: la ventaja se debilita fuera de muestra); Park & Irwin 2007 (rentabilidad concentrada antes de 1990). Evidencia moderada y decreciente.
Hipótesis falsable: en IS, con 10 bps RT, el Sharpe neto de E1 agrupado > 0 y el max drawdown es menor que el de Buy & Hold, y supera a la regla simple EMA50>EMA200 (ablación) y a entradas aleatorias con igual número y duración (permutación p<0.05).
Métrica de éxito: Sharpe neto, Calmar, max_dd vs B&H; n_trades agrupado >=100. Esperar que B&H gane en retorno total 2010-2019 (mercado alcista); éxito = mejor riesgo/drawdown, no mayor retorno.
Refutación: Sharpe neto agrupado <=0, o ablación (EMA sola o MACD solo) igual o mejor (la confluencia no añade), o p>0.05.

## Ficha E2: Reversión en rango | Veredicto propuesto: PURSUE (condicional a muestra agrupada)
Mecanismo: reversión de corto plazo por sobrerreacción y demanda de liquidez; quien vende forzado o con pánico paga una prima a quien provee liquidez (Jegadeesh 1990; Lehmann 1990; Nagel 2012 "Evaporating Liquidity"). Persiste mientras existan limitadores de arbitraje.
Roles: ADX<umbral = filtro de régimen (tendencia/fuerza) · Close<BB inferior = desviación extrema (volatilidad) · RSI14<30 = sobreventa (momentum).
Reglas (long): setup_t = C<LB_20 y RSI_14<30 y ADX<25. Entrada en t en la transición falso→verdadero de setup (primera barra). Salida: C>=MB_20, o RSI_14>50, o 10 barras desde la entrada (el primero que ocurra). Sin reentrada hasta que setup vuelva a ser falso.
Reglas (-1, espejo): setup_dn_t = C>UB_20 y RSI_14>70 y ADX<25; salida: C<=MB_20, o RSI_14<50, o 10 barras. Recomendado desactivar el corto (long-only).
Cambios al borrador: (1) ADX<25 en vez de 20, a priori: umbral único de Wilder (>25 tendencia), complementario a E1, un solo grado de libertad compartido; 20 queda como sensibilidad (el usuario puede revertirlo); (2) regla de no reentrada; (3) lado corto definido. Aviso de solapamiento: Close<LB y RSI<30 son muy colineales (ambos miden caída reciente); el aporte diferencial real es el filtro ADX.
Parámetros libres (3): RSI_sobreventa 30 (25–35), ADX_max 25 (20–30), max_barras 10 (5–15). Fijos: BB(20,2) Bollinger 2001, RSI14 Wilder.
Régimen donde falla: tendencias fuertes o crash (2008, 2020): "atrapar cuchillos"; además, el ADX suele subir cuando el precio cae a la banda, por lo que la intersección es rara.
Frecuencia: MUY BAJA (estimación sin verificar: ~5–20 trades por activo en 10 años). Evaluar solo agrupado; probable NO_CONCLUYENTE por activo.
Evidencia: Bollinger 2001 (bandas junto a RSI, no como señales aisladas); Wilder 1978 (RSI 14, 30/70 como zonas, no garantía de reversión); Connors-Alvarez (sin verificar).
Hipótesis falsable: retorno medio neto por trade >10 bps (coste) con t>2 agrupado, y mejor que entradas aleatorias en el mismo régimen ADX bajo.
Métrica de éxito: retorno medio neto por trade, win rate, profit factor, Sharpe neto, n_trades agrupado.
Refutación: media neta <=0, o la versión sin RSI (solo banda + ADX) iguala o supera (RSI redundante), o n_agrupado<100 (no concluyente).

## Ficha E3: Squeeze + volumen | Veredicto propuesto: PARK (implementar por cobertura y rúbrica; no presentar como ventaja demostrada)
Mecanismo: agrupamiento de volatilidad (Mandelbrot 1963; Engle 1982): baja volatilidad precede alta volatilidad. La dirección es desconocida, de ahí el filtro de ruptura + volumen (relación precio-volumen: Karpoff 1987; Blume-Easley-O'Hara 1994; OBV: Granville 1963). Pierde quien vendió volatilidad barata o fue por reversión contra la ruptura. Mecanismo plausible pero evidencia de rentabilidad neta débil (sin verificar).
Roles: Bandwidth cerca del mínimo de 6 meses = compresión (volatilidad) · C>UB = ruptura de precio · OBV>EMA20(OBV) = confirmación de volumen (volumen) · SAR/SMA20 = salida (tendencia).
Reglas (long): squeeze_t = BW_t <= 1.1*BW_MIN125_t; squeeze_reciente_t = algún squeeze en t-4..t. Entrada: squeeze_reciente y C>UB_20 y OBV>OBV_EMA20 y SAR_Trend=+1, transición falso→verdadero. Salida: C<SMA_20 o SAR_Trend=-1.
Reglas (-1, espejo): squeeze_reciente y C<LB_20 y OBV<OBV_EMA20 y SAR_Trend=-1; salida: C>SMA_20 o SAR_Trend=+1.
Cambios al borrador: (1) SAR_Trend=+1 exigido en la entrada; sin él, la entrada y la salida SAR podrían coincidir y producir trades de 1 barra con coste; (2) -1 definido en espejo; (3) BW_MIN125 incluye t (coherente con CONTRATO). Nota: OBV es acumulado y depende de la escala del volumen, por eso se compara con su propia EMA20; en la práctica OBV correlaciona con la tendencia del precio.
Parámetros libres (2): tolerancia 1.1 (1.0–1.25), ventana_squeeze 5 (3–10). Fijos: BB(20,2), lookback 125 (seis meses, Bollinger), OBV_EMA 20, SAR(0.02, 0.2) Wilder.
Régimen donde falla: rupturas falsas (bull traps) en lateral; compresiones largas que se resuelven a la baja; ETFs con volumen poco informativo.
Frecuencia: BAJA (~5–25 trades por activo en 10 años, sin verificar). Evaluar agrupado.
Evidencia: Bollinger 2001 (squeeze, Bandwidth); Granville 1963 (OBV). No hay evidencia académica directa sobre esta combinación (sin verificar).
Hipótesis falsable: retorno medio neto por trade >10 bps y mayor que el de rupturas sin squeeze (placebo) y sin filtro OBV (ablación).
Métrica de éxito: retorno medio neto por trade, profit factor, max_dd, n_trades agrupado.
Refutación: ruptura sin squeeze o sin OBV iguala o supera, o media neta <=0, o n<100 agrupado.

## Ficha E4: Pullback en tendencia | Veredicto propuesto: PURSUE (condicional; mejor mecanismo del conjunto)
Mecanismo: filtro de tendencia de largo plazo (Faber 2007, SMA ~10 meses) más reversión de corto plazo: en tendencia alcista, las caídas breves por ventas impacientes tienden a revertirse (reversión de corto + momentum intermedio, Jegadeesh-Titman 1993). Pierde el vendedor impaciente en el retroceso.
Roles: C>SMA200 = régimen (tendencia) · Estocástico(14,3) cruce con %K y %D <20 = gatillo de timing en sobreventa (momentum, Lane) · SAR = salida (tendencia/stop).
Reglas (long): entrada en t: C>SMA_200 y cruce_arriba(%K,%D) en t y %K_{t-1}<20 y %D_{t-1}<20 (ambos en zona antes del cruce; evita la ambigüedad de "ambos <20" el mismo día del cruce). Salida: C<SMA_200, o giro bajista del SAR (SAR_Trend_{t-1}=+1 y SAR_Trend_t=-1), o 20 barras desde la entrada.
Reglas (-1, espejo): C<SMA_200 y cruce_abajo(%K,%D) y %K_{t-1}>80 y %D_{t-1}>80. Salida: C>SMA_200, o giro alcista del SAR, o 20 barras. Recomendado long-only.
Cambios al borrador (corrección lógica): la salida "SAR por encima del precio" contradice la entrada: tras un retroceso con estocástico <20 el SAR casi siempre ya está sobre el precio y se saldría de inmediato. Se usa el EVENTO de giro bajista +1→-1 (solo activo si el SAR volvió a ser alcista tras la entrada) y un time-stop de seguridad de 20 barras por si el SAR nunca gira.
Parámetros libres (2): nivel_sobreventa 20 (15–25; sobrecompra=100-nivel), max_barras 20 (10–40). Fijos: Estocástico(14,3), SMA200, SAR(0.02, 0.2).
Régimen donde falla: giros a mercado bajista (SMA200 rezaga: 2022), retrocesos que son inicio de caída; en lateral el precio oscila alrededor de SMA200 y genera cruces.
Frecuencia: BAJA (~10–40 trades por activo en 10 años, sin verificar). Evaluar agrupado.
Evidencia: Faber 2007 (SSRN 962461); Lane (estocástico, sin verificar fuente primaria); BLL 1992, STW 1999, Park & Irwin 2007 como cautela.
Hipótesis falsable: retorno medio neto por trade >10 bps, mejor que comprar cualquier día con C>SMA200 (placebo de régimen) y que el estocástico solo en tendencia.
Métrica de éxito: retorno medio neto por trade, Sharpe neto, exposición baja con max_dd menor que B&H, n_trades agrupado.
Refutación: no supera a "C>SMA200 siempre largo" en Sharpe o drawdown ajustado por exposición, o p>0.05 vs entradas aleatorias, o n<100 agrupado.

---
## Falsación común, riesgos y sesgos
- Placebos: (a) entradas aleatorias con igual n y distribución de duración (robustness.permutacion); (b) ablación por componente (¿la confluencia supera al mejor componente solo?); (c) señal invertida.
- Alertas: Sharpe >3 sospechoso; Sharpe >10 imposible; DSR>=0.95 con K = número de ensayos registrados.
- Sesgos: supervivencia (SPY, AAPL, MSFT, NVDA, AMZN fueron ganadores 2010-2019; favorece largos); data-snooping (4 estrategias x umbrales; Sullivan et al. 1999); look-ahead (SAR y ADX son recursivos; usar solo datos <=t); precios ajustados (auto_adjust); tickers .MX con historia corta (fallback 60/20/20) y divisa MXN; costes 10 bps RT sin préstamo de corto; la rúbrica D4.2 exige discutir costes, overfitting, validación OOS, r_f=0.
- Solapamiento: E1 y E3 son largos en rupturas/tendencia (señales correlacionadas); E2 corto y E3 largo pueden contradecirse el mismo día sobre la banda superior (ilustra la dependencia de régimen; lo resuelve el mandato global, no la estrategia).
- STATE.md vacío: sin solapamiento con estrategias rechazadas.

## Tabla final de reglas (para programar)
| Estr. | Parámetros por defecto (clave=valor) | Entrada +1 | Salida de +1 | Entrada -1 | Salida de -1 | Libres |
|---|---|---|---|---|---|---|
| E1 | adx_min=25, ventana_cruce=3 | EMA_50>EMA_200 & ADX>25 & MACD_Line>Signal_Line & cruce_arriba MACD en últimas 3 barras | cruce_abajo MACD o EMA_50<EMA_200 | EMA_50<EMA_200 & ADX>25 & MACD_Line<Signal_Line & cruce_abajo en últimas 3 | cruce_arriba MACD o EMA_50>EMA_200 | 2 |
| E2 | rsi_sobreventa=30 (rsi_sobrecompra=70), adx_max=25, max_barras=10 | transición a (C<LB_20 & RSI_14<30 & ADX<25) | C>=MB_20 o RSI_14>50 o 10 barras | transición a (C>UB_20 & RSI_14>70 & ADX<25) | C<=MB_20 o RSI_14<50 o 10 barras | 3 |
| E3 | tol_squeeze=1.1, ventana_squeeze=5 | squeeze en t-4..t (Bandwidth<=1.1*BW_MIN125) & C>UB_20 & OBV>OBV_EMA20 & SAR_Trend=+1 | C<SMA_20 o SAR_Trend=-1 | squeeze reciente & C<LB_20 & OBV<OBV_EMA20 & SAR_Trend=-1 | C>SMA_20 o SAR_Trend=+1 | 2 |
| E4 | nivel_sobreventa=20 (sobrecompra=80), max_barras=20 | C>SMA_200 & cruce_arriba(%K,%D) en t & %K,%D en t-1 <20 | C<SMA_200 o giro SAR +1→-1 o 20 barras | C<SMA_200 & cruce_abajo(%K,%D) en t & %K,%D en t-1 >80 | C>SMA_200 o giro SAR -1→+1 o 20 barras | 2 |

Comunes: salida antes que entrada; reentrada solo por transición falso→verdadero; NaN de indicadores => condición falsa (calentamiento 250 barras); estado final en {-1,0,1} con ffill y fillna(0); sin shift(1) en strategies.py.

## Fuentes (URL; las marcadas (sv) no se verificaron en esta sesión)
- Brock, Lakonishok, LeBaron 1992, J. Finance 47(5): https://doi.org/10.1111/j.1540-6261.1992.tb04681.x (sv)
- Sullivan, Timmermann, White 1999, J. Finance 54(5): https://doi.org/10.1111/0022-1082.00162 (sv)
- Park & Irwin 2007, J. Econ. Surveys 21(4): https://doi.org/10.1111/j.1467-6419.2007.00519.x (sv)
- Moskowitz, Ooi, Pedersen 2012, J. Financial Economics: https://doi.org/10.1016/j.jfineco.2011.11.003 (sv)
- Hurst, Ooi, Pedersen 2017, "A Century of Evidence on Trend-Following": SSRN 2993026 (sv)
- Faber 2007, "A Quantitative Approach to Tactical Asset Allocation": https://papers.ssrn.com/abstract=962461 (sv)
- Jegadeesh 1990 (J. Finance 45); Lehmann 1990 (QJE 105); Nagel 2012 (RFS 25); Jegadeesh-Titman 1993 (J. Finance 48); Blume-Easley-O'Hara 1994 (J. Finance 49); Karpoff 1987 (JFQA 22) (sv, sin URL)
- Wilder 1978, New Concepts in Technical Trading Systems (RSI, ADX/DMI, SAR); Bollinger 2001, Bollinger on Bollinger Bands; Appel (MACD); Lane (estocástico); Granville 1963 (OBV) (libros, sv)
- StockCharts ChartSchool, Bollinger Bands/BandWidth: https://chartschool.stockcharts.com/ (sv)
