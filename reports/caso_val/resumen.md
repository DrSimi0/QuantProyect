# Caso VAL - 2026-12-04 14:41
Modo: real (yfinance)
Tickers evaluados: SPY, QQQ, AAPL, MSFT, NVDA, AMZN, WALMEX.MX, AMXB.MX, GFNORTEO.MX, NAFTRAC.MX, BTC-USD
Excluidos: ninguno
Estrategias: E1, E2, E3, E4 | K (DSR) = 36 | Costes 10 bps RT | Warm-up 750 barras | Sims 300 (borrador: subir a 1000 para el reporte final)
var_sr = 0.000594 | Ensayos registrados: 44 | ya registrados (omitidos): 0 | registros totales en trials.jsonl: 78
Nota DSR: K=36 = configuraciones IS evaluadas: suma por estrategia de (1 + puntos de sensibilidad no centrales) [E1=9, E2=9, E3=9, E4=9]. Los tickers no son configuraciones y no cuentan en K. En VAL/OOS K es el del diseno IS (no se re-ejecuta la sensibilidad). var_sr=0.000593919 via robustness.var_sr_desde_trials (partition is); aproximado=false. El punto central de la rejilla no se registra (es la corrida por defecto).
ADVERTENCIAS:
- FX: el agregado promedia retornos en moneda local (USD y MXN) SIN conversion FX.
- Agregado: solo tickers ppy=252 (cripto fuera, ver por ticker). Calendario = fechas de SPY en la ventana evaluada; pesos 1/N_t entre tickers en evaluacion; ticker sin cotizacion ese dia = retorno 0.
- n_trades del veredicto = trades agrupados entre tickers. WFE = mediana por ticker. PF = profit factor de trades netos (ppy252); n/d = sin perdidas o sin trades.

## Agregado por estrategia (retorno equiponderado, ppy 252)
| Estr | Trades | PF | Sharpe med | %B&H Sh | %B&H MDD | DSR | WFE med | p perm | Sh MC p5 | Sh anual | Veredicto |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1 | 76 | 2.44 | 0.31 | 40 | 100 | 0.524 | n/d | 0.172 | 0.00 | 0.87 | NO_CONCLUYENTE |
| E2 | 18 | 0.35 | -0.24 | 10 | 100 | 0.011 | n/d | 0.887 | -1.11 | -0.46 | NO_CONCLUYENTE |
| E3 | 39 | 1.79 | 0.15 | 30 | 100 | 0.354 | n/d | 0.291 | -0.07 | 0.62 | NO_CONCLUYENTE |
| E4 | 98 | 1.00 | -0.03 | 20 | 100 | 0.081 | n/d | 0.868 | -0.66 | 0.02 | NO_CONCLUYENTE |
- E1: n_trades=76 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E2: n_trades=18 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E3: n_trades=39 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E4: n_trades=98 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion

## Estrategia vs B&H, agregado por estrategia (equiponderado, ppy 252)
| Estr | Div | Retorno E | Retorno B&H | Vol E | Vol B&H | Max DD E | Max DD B&H | Sharpe E | Sharpe B&H |
|---|---|---|---|---|---|---|---|---|---|
| E1 | MXN/USD | 17.4 % | 57.3 % | 6.4 % | 23.4 % | -4.9 % | -25.7 % | 0.87 | 0.76 |
| E2 | MXN/USD | -4.1 % | 57.3 % | 2.9 % | 23.4 % | -6.1 % | -25.7 % | -0.46 | 0.76 |
| E3 | MXN/USD | 4.2 % | 57.3 % | 2.3 % | 23.4 % | -2.0 % | -25.7 % | 0.62 | 0.76 |
| E4 | MXN/USD | -0.4 % | 57.3 % | 7.8 % | 23.4 % | -11.5 % | -25.7 % | 0.02 | 0.76 |

## Estrategia vs B&H por ticker (SPY, AAPL, WALMEX.MX)
**SPY (USD)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | -3.1 % | 5.4 % | -10.0 % | -0.17 |
| E2 | -5.3 % | 8.5 % | -12.3 % | -0.17 |
| E3 | 3.2 % | 3.6 % | -5.7 % | 0.31 |
| E4 | 12.4 % | 5.7 % | -6.3 % | 0.71 |
| B&H | 24.6 % | 25.0 % | -33.7 % | 0.42 |

**AAPL (USD)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | 96.1 % | 14.7 % | -13.0 % | 1.60 |
| E2 | 0.7 % | 6.7 % | -8.9 % | 0.07 |
| E3 | 23.6 % | 8.5 % | -7.9 % | 0.87 |
| E4 | -21.8 % | 21.4 % | -29.3 % | -0.28 |
| B&H | 80.7 % | 36.9 % | -31.4 % | 0.72 |

**WALMEX.MX (MXN)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | -3.2 % | 1.2 % | -3.2 % | -0.94 |
| E2 | 0.0 % | 0.0 % | 0.0 % | n/d |
| E3 | -8.6 % | 5.1 % | -8.6 % | -0.56 |
| E4 | -5.0 % | 9.9 % | -14.1 % | -0.12 |
| B&H | 37.3 % | 27.6 % | -19.6 % | 0.52 |

## Por ticker (Sharpe anual; B&H al final)
| Ticker | Div | E1 | E2 | E3 | E4 | B&H | Avisos |
|---|---|---|---|---|---|---|---|
| SPY | USD | -0.17 | -0.17 | 0.31 | 0.71 | 0.42 |  |
| QQQ | USD | 0.59 | 0.52 | 0.66 | 0.75 | 0.42 |  |
| AAPL | USD | 1.60 | 0.07 | 0.87 | -0.28 | 0.72 |  |
| MSFT | USD | 0.40 | n/d | 0.38 | -0.02 | 0.60 |  |
| NVDA | USD | 0.22 | -0.01 | -0.17 | 0.28 | 0.82 |  |
| AMZN | USD | 0.94 | -0.60 | -0.02 | -0.03 | 0.11 |  |
| WALMEX.MX | MXN | -0.94 | n/d | -0.56 | -0.12 | 0.52 |  |
| AMXB.MX | MXN | 0.14 | -0.32 | -0.48 | -0.04 | 0.52 |  |
| GFNORTEO.MX | MXN | 0.61 | -0.53 | 0.57 | -0.39 | 0.55 |  |
| NAFTRAC.MX | MXN | -0.95 | -0.39 | 0.00 | -1.25 | 0.35 |  |
| BTC-USD | USD | 1.13 | 0.01 | -0.78 | -0.16 | 0.76 | fuera del agregado (ppy 365, reportado aparte) |

Notas: Sharpe anualizado en tablas; DSR/PSR y bootstrap en Sharpe por periodo. Detalle en resumen.json y resumen.csv (filas AGREGADO). Trades por ticker en trades_<ticker>.csv.
B&H agregado: mismo calendario y pesos 1/N_t que la estrategia, un tramo por ticker. Win rate B&H = % de tickers con retorno > 0. PF B&H = n/d si el tramo gana.
