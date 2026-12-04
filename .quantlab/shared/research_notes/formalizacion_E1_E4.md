# Formalización matemática E1–E4 (verificada con código)

Verificador: qlab-matematico. Datos: yfinance auto_adjust, solo <= 2019-12-31 (historia desde 1999 para calentamiento; sin VAL/OOS). Scripts desechables en el scratchpad de sesión. Nada de P&L de estrategias se calculó: solo conteo de entradas/duraciones para validar la máquina de estados.

Decisiones del usuario aplicadas: E1 SIN +DI>-DI (ablación E1b, no por defecto); E2 con ADX<25.

---
## 1. Discrepancias encontradas (ordenadas por gravedad)

| # | Dónde | Declarado | Real / recalculado | Corrección |
|---|---|---|---|---|
| D1 | `src/backtester.py:85` (y docstring l.70-72, y `tests/test_backtester.py:14-25`) | Contrato: coste = (cost_bps/2)/1e4·abs(dpos); 1 ida y vuelta = 10 bps | Código: `(cost_bps/1e4)*abs(dpos)`. Un round-trip cuesta **20 bps** (recalculado: 20.0 bps; reversión +1→-1→0 = 40 bps, esperado 20). El test existente codifica el error (`-bps/1e4` por pata, suma `-2*bps/1e4`) | `costo = (cost_bps/2/1e4)*pos_ej.diff().abs().fillna(0)`; el test debe esperar `-bps/2e4` por pata y suma `-bps/1e4`. Hasta corregir, TODO resultado neto está penalizado al doble |
| D2 | `src/config.py:46-50` DEFAULT_PARAMS | E2 adx_max=25 (decisión usuario) | E2 `adx_max=20`. Nombres no coinciden con las fichas: E1 `adx_umbral` (ficha `adx_min`) y falta `ventana_cruce=3`; E2 `rsi_buy`/`max_dias` (ficha `rsi_sobreventa`/`max_barras`); E3 `bw_factor` (ficha `tol_squeeze`) y falta `ventana_squeeze=5`; E4 `nivel` y falta `max_barras=20`; E1/E2/E3/E4 deben exponer exactamente las claves de la tabla final de las fichas | Alinear claves y valores a la tabla de fichas (E2 adx_max=25) |
| D3 | `config.WARMUP_BARS=250` vs EMA_200 (`adjust=False`, semilla=primer precio) | 250 barras bastan | Peso residual de la semilla tras 250 barras = (1-2/201)^250 = **8.2%**; <1% requiere 461 barras, <0.1% 691. SPY: EMA_200 con 250 de calentamiento vs historia completa difiere -1.39% al inicio de IS, 95 barras con error >0.5%, EMA50>EMA200 cambia de signo en 3 barras (hasta 2010-09-02). Efecto en la señal E1 (7 tickers probados): 0 a 3 barras de 2516; con 700 de calentamiento 0 diferencias | Para E1 (y SMA/EMA200 en general) usar calentamiento >=700 (se permite: son datos previos a IS) o calcular indicadores sobre toda la historia disponible <=fin de partición y luego recortar. Bajo impacto pero gratis de evitar |
| D4 | docstring `backtester.py:70` ("se ejecuta en t+1") | Ejecución en t+1 | `pos_ej[t]=pos[t-1]` y gana `Close[t-1]→Close[t]`: el fill ocurre **al Close de la barra de la señal** (orden MOC con señal que ya usa ese Close). No es look-ahead de datos, pero es idealización optimista; declararlo en el informe (D4.2) y, si se quiere conservador, sensibilidad con retraso extra | Documentar el supuesto (fill al cierre de t) en README/informe; opcional parámetro `delay` |
| D5 | `metricas` vs `quantlab metrics` | — | Coinciden a 1e-7 en Sharpe, Sortino, CAGR, vol (ver §3). Única diferencia: MaxDD 54.94% (backtester, pico inicial=1) vs 53.72% (toolkit, pico=eq[0]) en una serie con primer retorno -3%. El backtester es el correcto (cuenta la caída inicial). Toolkit devuelve el DD en positivo | Sin cambio; citar el del backtester |

Sin discrepancias (verificado): causalidad de todas las columnas (truncar en t y recalcular reproduce idéntico, 0 columnas no causales); SAR_Trend; %K/%D; Bandwidth; BW_MIN125; ADX/RSI Wilder (ver abajo).

## 2. Definiciones reales en `indicators.py` vs supuestos de las fichas

- **SAR_Trend** (l.105-154): +1 = alcista (SAR bajo el precio), -1 = bajista. Inicia en +1 con SAR[0]=Low[0], EP[0]=High[0], AF=0.02 (semilla arbitraria; converge: 0 desacuerdos en 2516 barras IS entre arrancar en 1999, 2009-01 o 2009-12). Gira +1→-1 cuando `Low_t < SAR*_t` (penetración intrabarra, usa High/Low de t, causal); entonces SAR_t=EP_{t-1}, EP_t=Low_t, AF=0.02. Gira -1→+1 cuando `High_t > SAR*_t`. Verificado en SPY (2009-2019): en cada giro a -1 el SAR nuevo >= High[t-1] y Close<SAR (100%); en cada giro a +1 el SAR nuevo <= Low[t-1] (100%) y Close>SAR (99.3%); 142 giros a -1 y 142 a +1 en 11 años; tramos: mediana 8 barras, 9.8% duran <=2 barras; 62.5% del tiempo en +1. Coincide con la ficha. Aviso: SAR>=Close en una barra +1 (2017-12-29, barra de giro) — "+1 = SAR bajo el precio" vale por High/Low, no siempre por Close.
- **%K/%D**: `%K = 100(C-LL14)/(HH14-LL14)` con LL/HH sobre Low/High (rolling 14, incluye t); `%D = SMA3(%K)`. Es el **estocástico rápido** (sin suavizar %K). Recalculado: error 1e-14. Rango [0,100]. NaN si HH=LL. Primer %K en barra 13, %D en barra 15. Coincide con la ficha.
- **Bandwidth** = (UB-LB)/MB **como fracción** (no x100), con std **poblacional** (ddof=0, convención Bollinger): Bandwidth = 4·σ/MB; error 2e-16. SPY 2009-2019: mín 0.0095, mediana 0.051, máx 0.290. **BW_MIN125** = mínimo móvil de 125 incluyendo t; primer valor válido en la barra 143 (125+19), no 125. Como la regla E3 es multiplicativa (1.1·min) es invariante a la escala. BW_t<=1.1·BW_MIN125_t cierto en 6.4% de las barras (BW_t==min en 3.0%).
- **ADX/RSI Wilder**: `ewm(alpha=1/n, adjust=False)` sin semilla SMA. Wilder clásico = semilla suma/media de las n primeras barras. Diferencia máxima medida (SPY, serie iniciada 1999 vs implementación clásica): RSI 1.13 pts en barra 30, 0.28 en 60, 0.02 en 100, <1e-5 en 250; ADX 5.27 pts en barra 30, 0.56 en 60, 0.23 en 100, 1e-5 en 250. En IS con >=250 barras de calentamiento: 0 desacuerdos en las condiciones RSI<30, RSI>50, ADX>25, ADX<25 (2516 barras). Conclusión: **equivalente tras 250 barras**; el DI es idéntico en razón (suma vs media se cancela). Sin calentamiento (p. ej. tickers .MX/cripto con historia corta o barras iniciales) el ADX no es fiable hasta ~100-250 barras: la regla "NaN o calentamiento => falsa" debe cubrir ADX hasta la barra 250.
- **OBV** acumulado desde la 1ª barra (la primera dif =0). OBV>OBV_EMA20 es invariante a la constante inicial (traslación) salvo el efecto de la semilla EMA. `OBV_EMA20` existe en `agregar_indicadores`.
- **MACD** 12/26/9: semilla span26 peso residual a 250 barras = 4.4e-9 (sin problema).
- NaN: toda comparación con NaN da False en pandas; usar así (no `fillna(0)` sobre valores).

## 3. Métricas: `backtester.metricas` verificado

Serie sintética N(0.0004, 0.011), n=2000, r[0]=-3%. Recalculo independiente (numpy) vs `metricas` vs `python -m quantlab metrics ... --timeframe 1d`:
retorno_total -0.2031722848 (idéntico); cagr -0.0282111354 (idéntico; toolkit -0.028211); vol_anual 0.1723097664 (toolkit 0.17231); sharpe -0.0799914326 (toolkit -0.079991); sortino -0.1142260952 (toolkit -0.114226). Con rf=3%: Sharpe -0.254096 = independiente = toolkit (rf/ppy por periodo); Sortino -0.359625 igual al toolkit con target=rf/ppy. MaxDD: ver D5. Costes: ver D1. `ppy`: cripto 365 se pasa por `config.ppy()` (el caller debe usarlo; escala Sharpe en sqrt(365/252)=1.2035).

## 4. Pseudocódigo exacto (máquina de estados)

Notación: todas las series se alinean con el índice; `x[t-1]`=shift(1) del indicador (NO de la posición). Toda comparación con NaN = False. `cu(x,y)[t] = x[t]>y[t] and x[t-1]<=y[t-1]`; `cd(x,y)[t] = x[t]<y[t] and x[t-1]>=y[t-1]`. `reciente(ev,k)[t] = ev[t] or ev[t-1] or ... or ev[t-k+1]` (rolling(k).max sobre bool, ventana que incluye t y llega a t-k+1).

Máquina genérica (una por lado; lado largo L, lado corto S espejo). Dos máquinas independientes; `senal = L - S`; long-only = solo L (el comportamiento largo NO depende del corto). Verificado: nunca L=S=1 a la vez (assert en 11 tickers x 4 estrategias, 0 violaciones), porque en la barra de entrada del corto la salida del largo es siempre verdadera.

```
FUNCION maquina(SETUP[], EXIT[], MAX_AGE):      # SETUP, EXIT booleanas por barra, sin estado
  pos=0; age=0; prev=FALSO
  PARA t=0..T-1:
     borde = SETUP[t] Y NO prev ;  prev = SETUP[t]       # prev se actualiza SIEMPRE, haya o no entrada
     salio = FALSO
     SI pos==1:
         age += 1                                         # age=0 en la barra de entrada
         SI EXIT[t] O (MAX_AGE y age>=MAX_AGE): pos=0; salio=VERDADERO
     SI pos==0 Y NO salio Y borde Y NO EXIT[t]:           # salida antes que entrada; EXIT[t] veta la entrada
         pos=1; age=0
     out[t]=pos
```
Reglas de la máquina: (a) la entrada ocurre solo en la transición falso→verdadero de SETUP (borde); (b) un borde mientras ya hay posición se ignora y NO reinicia age; (c) con time-stop N el estado vale 1 en N barras (t_e..t_e+N-1) y 0 en t_e+N; tras backtester.shift(1) se ganan N retornos; (d) tras una salida en t no hay reentrada en t en el mismo lado (sí en el lado opuesto, vía la otra máquina; coste 2x, solo relevante con cortos); (e) arranque: out=0 y NaN=falso hasta que existan los indicadores (>=250 barras de calentamiento, >=700 recomendado para E1).

Definiciones por estrategia (largo; el corto es el espejo indicado):

**E1** (adx_min=25, k=3; sin +DI/-DI)
```
up=cu(MACD_Line,Signal_Line); dn=cd(MACD_Line,Signal_Line)
SETUP_L = (EMA_50>EMA_200) Y (ADX>25) Y (MACD_Line>Signal_Line) Y reciente(up,3)
EXIT_L  = dn  O  (EMA_50<EMA_200);                 MAX_AGE=None
SETUP_S = (EMA_50<EMA_200) Y (ADX>25) Y (MACD_Line<Signal_Line) Y reciente(dn,3)
EXIT_S  = up  O  (EMA_50>EMA_200)
```
SETUP_L, EXIT_L son mutuamente excluyentes (no hace falta veto). Nota: MACD>Signal y reciente(up,3) juntas equivalen a "cruce al alza en t-2..t y sigue arriba". Reversión directa L↔S ocurre cuando EXIT_L y SETUP_S coinciden en t (permitida).
**E1b (ablación)**: añadir `(+DI>-DI)` a SETUP_L y `(+DI<-DI)` a SETUP_S, nada más.

**E2** (rsi_sobreventa=30, rsi_sobrecompra=70, adx_max=25, max_barras=10)
```
SETUP_L = (Close<LB_20) Y (RSI_14<30) Y (ADX<25)
EXIT_L  = (Close>=MB_20) O (RSI_14>50);            MAX_AGE=10
SETUP_S = (Close>UB_20) Y (RSI_14>70) Y (ADX<25)
EXIT_S  = (Close<=MB_20) O (RSI_14<50);            MAX_AGE=10
```
Si SETUP sigue verdadero tras un time-stop NO hay reentrada (prev verdadero) hasta que SETUP pase por falso.

**E3** (tol_squeeze=1.1, ventana_squeeze=5)
```
sq = Bandwidth <= 1.1*BW_MIN125                   # NaN => falso; BW_MIN125 incluye t
rec = reciente(sq,5)                              # t-4..t
SETUP_L = rec Y (Close>UB_20) Y (OBV>OBV_EMA20) Y (SAR_Trend==+1)
EXIT_L  = (Close<SMA_20) O (SAR_Trend==-1);        MAX_AGE=None
SETUP_S = rec Y (Close<LB_20) Y (OBV<OBV_EMA20) Y (SAR_Trend==-1)
EXIT_S  = (Close>SMA_20) O (SAR_Trend==+1)
```
SETUP y EXIT excluyentes (UB>SMA20, SAR_Trend=+1): sin trades de 1 barra por coincidencia.

**E4** (nivel_sobreventa=20, nivel_sobrecompra=80, max_barras=20)
```
K1=%K[t-1]; D1=%D[t-1]
giro_baj[t] = (SAR_Trend[t-1]==+1) Y (SAR_Trend[t]==-1);   giro_alc[t] = (SAR_Trend[t-1]==-1) Y (SAR_Trend[t]==+1)
SETUP_L = (Close>SMA_200) Y cu(%K,%D) Y (K1<20) Y (D1<20)
EXIT_L  = (Close<SMA_200) O giro_baj;              MAX_AGE=20
SETUP_S = (Close<SMA_200) Y cd(%K,%D) Y (K1>80) Y (D1>80)
EXIT_S  = (Close>SMA_200) O giro_alc;              MAX_AGE=20
```
SETUP es un evento de un día (cu y cd son excluyentes en barras consecutivas), por eso borde=SETUP. La salida SAR solo actúa si el SAR volvió a ser alcista tras la entrada (es un evento +1→-1). Caso único de conflicto: giro_baj coincide con SETUP_L en el mismo t → EXIT_L vetaría la entrada (regla "salida antes que entrada"); ocurrió 2 veces en 338 entradas (11 tickers IS).

Implementación: bucle sobre arrays numpy (T~2500-5000, trivial); estado final en {-1,0,1} float ya propagado, sin ffill ni shift(1) en strategies.py. Referencia desechable validada (scratchpad `ref.py`): causalidad por truncamiento (SPY, AAPL, NVDA, BTC; cortes en 4 fechas; 0 fallos), estado en {-1,0,1}, max duración E2=10, E4=20.

### Conteo de entradas largas, IS 2010-2019 (solo recuento, sin retornos)
| | E1 | E2 | E3 | E4 |
|---|---|---|---|---|
| Total 11 tickers | 300 | **76** | 153 | 338 |
| Rango por ticker | 14-39 | 3-18 | 7-18 | 16-37 |
| Duración media (barras) | 10.7 | 8.4 | 9.6 | 13.2 |
| Entradas cortas (11 tickers) | 89 | 160 | 98 | 180 |

Implicaciones: E2 largo agrupado 76 < min_trades=100 → NO_CONCLUYENTE confirmado (con corto 236). E1 dura solo ~11 barras de media (salida por cruce MACD frecuente): rotación alta, el coste (ver D1, corregir a 10 bps RT) pesa más que en la narrativa de "tendencia". Rangos por ticker de E2 (3-18), E3 (7-18), E4 (16-37) consistentes con las estimaciones a priori de las fichas. Los .MX/BTC tienen menos historia IS (BTC desde 2014-09; fallback 60/20/20 aplicaría).

## 5. Fórmulas (LaTeX), parámetros por defecto

Notación: $C_t,H_t,L_t,V_t$ cierre, máximo, mínimo, volumen; $\mathbb{1}[\cdot]$ indicadora.

**1. SMA y EMA** ($n\in\{20,50,200\}$):
$$\mathrm{SMA}_n(t)=\frac1n\sum_{i=0}^{n-1}C_{t-i},\qquad \mathrm{EMA}_n(t)=\alpha C_t+(1-\alpha)\,\mathrm{EMA}_n(t-1),\ \ \alpha=\frac{2}{n+1},\ \ \mathrm{EMA}_n(0)=C_0.$$

**2. Bandas de Bollinger** ($n=20,\ k=2$, desviación poblacional):
$$\mathrm{MB}_t=\mathrm{SMA}_{20}(t),\quad \sigma_t=\sqrt{\tfrac1{20}\sum_{i=0}^{19}(C_{t-i}-\mathrm{MB}_t)^2},\quad \mathrm{UB}_t=\mathrm{MB}_t+2\sigma_t,\quad \mathrm{LB}_t=\mathrm{MB}_t-2\sigma_t,$$
$$\mathrm{BW}_t=\frac{\mathrm{UB}_t-\mathrm{LB}_t}{\mathrm{MB}_t}=\frac{4\sigma_t}{\mathrm{MB}_t}\ (\text{fracción}),\quad \mathrm{BW\_MIN125}_t=\min_{0\le i\le124}\mathrm{BW}_{t-i},\quad \%B_t=\frac{C_t-\mathrm{LB}_t}{\mathrm{UB}_t-\mathrm{LB}_t}.$$

**3. Estocástico rápido** ($k=14,\ d=3$):
$$\%K_t=100\,\frac{C_t-\min_{0\le i\le13}L_{t-i}}{\max_{0\le i\le13}H_{t-i}-\min_{0\le i\le13}L_{t-i}},\qquad \%D_t=\frac13\sum_{i=0}^{2}\%K_{t-i}.$$

**4. OBV** (y su EMA de 20):
$$\mathrm{OBV}_t=\sum_{s=1}^{t}\operatorname{sgn}(C_s-C_{s-1})\,V_s,\qquad \mathrm{OBV\_EMA20}_t=\tfrac{2}{21}\mathrm{OBV}_t+\tfrac{19}{21}\mathrm{OBV\_EMA20}_{t-1}.$$

**5. MACD** (12,26,9):
$$\mathrm{MACD}_t=\mathrm{EMA}_{12}(t)-\mathrm{EMA}_{26}(t),\quad \mathrm{Signal}_t=\mathrm{EMA}_9(\mathrm{MACD})_t,\quad \mathrm{Hist}_t=\mathrm{MACD}_t-\mathrm{Signal}_t.$$

**6. ADX/DMI** (Wilder, $n=14$, $\alpha=1/n$; $\mathrm{W}_t(X)=(1-\alpha)\mathrm{W}_{t-1}(X)+\alpha X_t$, semilla $X_0$):
$$\mathrm{TR}_t=\max(H_t-L_t,\ |H_t-C_{t-1}|,\ |L_t-C_{t-1}|),$$
$$u_t=H_t-H_{t-1},\ d_t=L_{t-1}-L_t,\quad +\mathrm{DM}_t=u_t\,\mathbb{1}[u_t>d_t,\ u_t>0],\quad -\mathrm{DM}_t=d_t\,\mathbb{1}[d_t>u_t,\ d_t>0],$$
$$\pm\mathrm{DI}_t=100\,\frac{\mathrm{W}_t(\pm\mathrm{DM})}{\mathrm{W}_t(\mathrm{TR})},\quad \mathrm{DX}_t=100\,\frac{|{+}\mathrm{DI}_t-(-\mathrm{DI}_t)|}{{+}\mathrm{DI}_t+(-\mathrm{DI}_t)},\quad \mathrm{ADX}_t=\mathrm{W}_t(\mathrm{DX}).$$
(Wilder clásico usa semilla = suma/media de las 14 primeras barras; la diferencia es $O((1-1/14)^t)$, <1e-5 tras 250 barras.)

**7. RSI** (Wilder, $n=14$):
$$g_t=\max(C_t-C_{t-1},0),\ \ \ell_t=\max(C_{t-1}-C_t,0),\quad \mathrm{RS}_t=\frac{\mathrm{W}_t(g)}{\mathrm{W}_t(\ell)},\quad \mathrm{RSI}_t=100-\frac{100}{1+\mathrm{RS}_t}.$$

**8. Parabolic SAR** ($\mathrm{AF}_0=0.02$ paso, $\mathrm{AF}_{\max}=0.20$; $s_t\in\{+1,-1\}$ = SAR_Trend; init $s_0=+1,\ \mathrm{SAR}_0=L_0,\ \mathrm{EP}_0=H_0$):
$$\mathrm{SAR}^*_t=\mathrm{SAR}_{t-1}+\mathrm{AF}_{t-1}(\mathrm{EP}_{t-1}-\mathrm{SAR}_{t-1});\quad \text{si }s_{t-1}=+1:\ \mathrm{SAR}^*_t\leftarrow\min(\mathrm{SAR}^*_t,L_{t-1},L_{t-2});\ \text{si }s_{t-1}=-1:\ \mathrm{SAR}^*_t\leftarrow\max(\mathrm{SAR}^*_t,H_{t-1},H_{t-2}).$$
Si $s_{t-1}=+1$: si $L_t<\mathrm{SAR}^*_t$ entonces $s_t=-1,\ \mathrm{SAR}_t=\mathrm{EP}_{t-1},\ \mathrm{EP}_t=L_t,\ \mathrm{AF}_t=0.02$; si no, $s_t=+1$, $\mathrm{SAR}_t=\mathrm{SAR}^*_t$ y, si $H_t>\mathrm{EP}_{t-1}$: $\mathrm{EP}_t=H_t,\ \mathrm{AF}_t=\min(0.2,\mathrm{AF}_{t-1}+0.02)$, si no se mantienen. Caso $s_{t-1}=-1$ simétrico (giro si $H_t>\mathrm{SAR}^*_t$).

**Métricas** ($r_t$ retorno simple por barra neto de costes, $N$ barras, $P$ = ppy: 252, cripto 365, $r_f$ anual, $e_t=r_t-r_f/P$):
$$E_t=\prod_{i\le t}(1+r_i),\quad \text{Retorno total}=E_N-1,\quad \mathrm{CAGR}=E_N^{P/N}-1,$$
$$\sigma_{anual}=\sqrt{P}\,s(r),\ \ s^2=\tfrac1{N-1}\sum(r_t-\bar r)^2,\qquad \mathrm{Sharpe}=\sqrt P\,\frac{\bar e}{s(e)},$$
$$\mathrm{Sortino}=\sqrt P\,\frac{\bar e}{\sqrt{\tfrac1N\sum_{t=1}^{N}\min(e_t,0)^2}},\qquad \mathrm{MaxDD}=\min_t\frac{E_t}{\max(1,\max_{i\le t}E_i)}-1.$$
Costes (contrato): $r_t=\pi_{t-1}\,\rho_t-\dfrac{\text{cost\_bps}/2}{10^4}\,|\pi_{t-1}-\pi_{t-2}|$, con $\pi$ posición (señal en $t-1$ ya clipeada), $\rho_t$ retorno de mercado, cost_bps=10 ida y vuelta.
Supuestos: retornos iid en la anualización; si hay autocorrelación reportar `sharpe_lo_adjusted`.
