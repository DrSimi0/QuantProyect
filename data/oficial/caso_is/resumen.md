# Caso IS - 2026-12-04 06:49
Modo: real (yfinance)
Tickers evaluados: SPY, QQQ, AAPL, MSFT, NVDA, AMZN, WALMEX.MX, AMXB.MX, GFNORTEO.MX, NAFTRAC.MX, BTC-USD
Excluidos: ninguno
Estrategias: E1, E2, E3, E4 | K (DSR) = 36 | Costes 10 bps RT | Warm-up 750 barras | Sims 1000
var_sr = 0.000579 | Ensayos registrados: 0 | ya registrados (omitidos): 76 | registros totales en trials.jsonl: 76
Nota DSR: K=36 = configuraciones IS evaluadas: suma por estrategia de (1 + puntos de sensibilidad no centrales) [E1=9, E2=9, E3=9, E4=9]. Los tickers no son configuraciones y no cuentan en K. var_sr=0.000579069 via robustness.var_sr_desde_trials (partition is); aproximado=false. El punto central de la rejilla no se registra (es la corrida por defecto).
ADVERTENCIAS:
- FX: el agregado promedia retornos en moneda local (USD y MXN) SIN conversion FX.
- Agregado: solo tickers ppy=252 (cripto fuera, ver por ticker). Calendario = fechas de SPY en la ventana evaluada; pesos 1/N_t entre tickers en evaluacion; ticker sin cotizacion ese dia = retorno 0.
- n_trades del veredicto = trades agrupados entre tickers. WFE = mediana por ticker. PF = profit factor de trades netos (ppy252); n/d = sin perdidas o sin trades.

## Agregado por estrategia (retorno equiponderado, ppy 252)
| Estr | Trades | PF | Sharpe med | %B&H Sh | %B&H MDD | DSR | WFE med | p perm | Sh MC p5 | Sh anual | Veredicto |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1 | 274 | 0.82 | -0.23 | 0 | 60 | 0.000 | 0.69 | 1.000 | -0.74 | -0.25 | FRAGIL |
| E2 | 68 | 1.25 | 0.17 | 20 | 100 | 0.022 | 1.32 | 0.613 | -0.27 | 0.17 | NO_CONCLUYENTE |
| E3 | 146 | 1.38 | -0.04 | 10 | 100 | 0.077 | -0.59 | 0.643 | -0.20 | 0.38 | FRAGIL |
| E4 | 323 | 1.08 | 0.02 | 0 | 70 | 0.015 | 0.26 | 0.996 | -0.30 | 0.13 | FRAGIL |
- E1: dsr=0.000 < dsr_min=0.95; p_valor permutación=1.000 > 0.05; sharpe Monte Carlo p5=-0.735 < 0; FX: mezcla USD y MXN en moneda local, sin conversion
- E2: n_trades=68 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E3: dsr=0.077 < dsr_min=0.95; wfe=-0.593 < wfe_min=0.5; p_valor permutación=0.643 > 0.05; sharpe Monte Carlo p5=-0.202 < 0; FX: mezcla USD y MXN en moneda local, sin conversion
- E4: dsr=0.015 < dsr_min=0.95; wfe=0.259 < wfe_min=0.5; p_valor permutación=0.996 > 0.05; sharpe Monte Carlo p5=-0.301 < 0; FX: mezcla USD y MXN en moneda local, sin conversion

## Estrategia vs B&H, agregado por estrategia (equiponderado, ppy 252)
| Estr | Div | Retorno E | Retorno B&H | Vol E | Vol B&H | Max DD E | Max DD B&H | Sharpe E | Sharpe B&H |
|---|---|---|---|---|---|---|---|---|---|
| E1 | MXN/USD | -8.7 % | 455.0 % | 3.4 % | 15.3 % | -14.1 % | -25.4 % | -0.25 | 1.20 |
| E2 | MXN/USD | 3.5 % | 455.0 % | 2.2 % | 15.3 % | -5.3 % | -25.4 % | 0.17 | 1.20 |
| E3 | MXN/USD | 7.2 % | 455.0 % | 1.9 % | 15.3 % | -4.8 % | -25.4 % | 0.38 | 1.20 |
| E4 | MXN/USD | 4.9 % | 455.0 % | 4.3 % | 15.3 % | -10.2 % | -25.4 % | 0.13 | 1.20 |

## Estrategia vs B&H por ticker (SPY, AAPL, WALMEX.MX)
**SPY (USD)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | 1.1 % | 4.6 % | -14.5 % | 0.05 |
| E2 | -15.8 % | 4.9 % | -16.0 % | -0.32 |
| E3 | -3.6 % | 2.1 % | -9.3 % | -0.17 |
| E4 | 39.3 % | 6.1 % | -10.9 % | 0.58 |
| B&H | 252.8 % | 14.7 % | -19.3 % | 0.93 |

**AAPL (USD)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | 31.8 % | 8.1 % | -20.1 % | 0.38 |
| E2 | 11.5 % | 3.3 % | -8.8 % | 0.35 |
| E3 | 78.9 % | 5.4 % | -5.9 % | 1.11 |
| E4 | 16.1 % | 10.7 % | -28.3 % | 0.19 |
| B&H | 1021.1 % | 25.7 % | -43.8 % | 1.07 |

**WALMEX.MX (MXN)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | -33.0 % | 7.2 % | -36.0 % | -0.52 |
| E2 | 0.1 % | 4.1 % | -13.4 % | 0.02 |
| E3 | -6.8 % | 4.2 % | -13.8 % | -0.15 |
| E4 | -4.8 % | 9.8 % | -25.3 % | -0.00 |
| B&H | 155.5 % | 23.6 % | -34.9 % | 0.52 |

## Por ticker (Sharpe anual; B&H al final)
| Ticker | Div | E1 | E2 | E3 | E4 | B&H | Avisos |
|---|---|---|---|---|---|---|---|
| SPY | USD | 0.05 | -0.32 | -0.17 | 0.58 | 0.93 |  |
| QQQ | USD | 0.09 | 0.27 | -0.13 | 0.27 | 1.04 |  |
| AAPL | USD | 0.38 | 0.35 | 1.11 | 0.19 | 1.07 |  |
| MSFT | USD | -0.22 | 0.46 | 0.28 | 0.03 | 0.94 |  |
| NVDA | USD | 0.48 | -0.25 | 0.16 | 0.31 | 0.85 |  |
| AMZN | USD | -0.47 | 0.08 | 0.14 | 0.00 | 1.00 |  |
| WALMEX.MX | MXN | -0.52 | 0.02 | -0.15 | -0.00 | 0.52 |  |
| AMXB.MX | MXN | -0.44 | 0.39 | -0.37 | -0.53 | 0.21 |  |
| GFNORTEO.MX | MXN | -0.58 | -0.29 | -0.08 | -0.00 | 0.49 |  |
| NAFTRAC.MX | MXN | -0.25 | 0.40 | -0.01 | -0.36 | 0.37 |  |
| BTC-USD | USD | 1.68 | 0.18 | 1.34 | 0.84 | 1.37 | fuera del agregado (ppy 365, reportado aparte) |

## Sensibilidad IS (SPY, grid 3x3)
- E1 (adx_min x ventana_cruce): sharpe centro 0.05, desv. vecinos 0.175
- E2 (rsi_sobreventa x max_barras): sharpe centro -0.32, desv. vecinos 0.331
- E3 (tol_squeeze x ventana_squeeze): sharpe centro -0.17, desv. vecinos 0.086
- E4 (nivel_sobreventa x max_barras): sharpe centro 0.58, desv. vecinos 0.099

Notas: Sharpe anualizado en tablas; DSR/PSR y bootstrap en Sharpe por periodo. Detalle en resumen.json y resumen.csv (filas AGREGADO). Trades por ticker en trades_<ticker>.csv.
B&H agregado: mismo calendario y pesos 1/N_t que la estrategia, un tramo por ticker. Win rate B&H = % de tickers con retorno > 0. PF B&H = n/d si el tramo gana.
