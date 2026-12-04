# Caso OOS - 2026-12-04 14:43
Modo: real (yfinance)
Tickers evaluados: SPY, QQQ, AAPL, MSFT, NVDA, AMZN, WALMEX.MX, AMXB.MX, GFNORTEO.MX, NAFTRAC.MX, BTC-USD
Excluidos: ninguno
Estrategias: E1, E2, E3, E4 | K (DSR) = 36 | Costes 10 bps RT | Warm-up 750 barras | Sims 300 (borrador: subir a 1000 para el reporte final)
var_sr = 0.000594 | Ensayos registrados: 44 | ya registrados (omitidos): 0 | registros totales en trials.jsonl: 122
Nota DSR: K=36 = configuraciones IS evaluadas: suma por estrategia de (1 + puntos de sensibilidad no centrales) [E1=9, E2=9, E3=9, E4=9]. Los tickers no son configuraciones y no cuentan en K. En VAL/OOS K es el del diseno IS (no se re-ejecuta la sensibilidad). var_sr=0.000593919 via robustness.var_sr_desde_trials (partition is); aproximado=false. El punto central de la rejilla no se registra (es la corrida por defecto).
ADVERTENCIAS:
- FX: el agregado promedia retornos en moneda local (USD y MXN) SIN conversion FX.
- Agregado: solo tickers ppy=252 (cripto fuera, ver por ticker). Calendario = fechas de SPY en la ventana evaluada; pesos 1/N_t entre tickers en evaluacion; ticker sin cotizacion ese dia = retorno 0.
- n_trades del veredicto = trades agrupados entre tickers. WFE = mediana por ticker. PF = profit factor de trades netos (ppy252); n/d = sin perdidas o sin trades.

## Agregado por estrategia (retorno equiponderado, ppy 252)
| Estr | Trades | PF | Sharpe med | %B&H Sh | %B&H MDD | DSR | WFE med | p perm | Sh MC p5 | Sh anual | Veredicto |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1 | 99 | 0.82 | -0.24 | 10 | 90 | 0.030 | n/d | 1.000 | -1.12 | -0.24 | NO_CONCLUYENTE |
| E2 | 7 | 3.46 | 0.96 | 20 | 100 | 0.359 | n/d | 0.199 | -0.06 | 0.60 | NO_CONCLUYENTE |
| E3 | 49 | 1.30 | -0.24 | 0 | 100 | 0.162 | n/d | 0.927 | -0.80 | 0.28 | NO_CONCLUYENTE |
| E4 | 113 | 1.88 | 0.40 | 10 | 100 | 0.544 | n/d | 0.815 | 0.10 | 0.90 | FRAGIL |
- E1: n_trades=99 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E2: n_trades=7 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E3: n_trades=49 < min_trades=100; FX: mezcla USD y MXN en moneda local, sin conversion
- E4: dsr=0.544 < dsr_min=0.95; p_valor permutación=0.815 > 0.05; FX: mezcla USD y MXN en moneda local, sin conversion

## Estrategia vs B&H, agregado por estrategia (equiponderado, ppy 252)
| Estr | Div | Retorno E | Retorno B&H | Vol E | Vol B&H | Max DD E | Max DD B&H | Sharpe E | Sharpe B&H |
|---|---|---|---|---|---|---|---|---|---|
| E1 | MXN/USD | -2.9 % | 124.2 % | 3.9 % | 16.5 % | -8.6 % | -16.9 % | -0.24 | 1.73 |
| E2 | MXN/USD | 1.9 % | 124.2 % | 1.0 % | 16.5 % | -1.3 % | -16.9 % | 0.60 | 1.73 |
| E3 | MXN/USD | 2.1 % | 124.2 % | 2.7 % | 16.5 % | -2.9 % | -16.9 % | 0.28 | 1.73 |
| E4 | MXN/USD | 14.9 % | 124.2 % | 5.4 % | 16.5 % | -7.1 % | -16.9 % | 0.90 | 1.73 |

## Estrategia vs B&H por ticker (SPY, AAPL, WALMEX.MX)
**SPY (USD)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | -4.5 % | 5.8 % | -13.1 % | -0.24 |
| E2 | 0.0 % | 0.0 % | 0.0 % | n/d |
| E3 | 0.0 % | 2.0 % | -3.0 % | 0.02 |
| E4 | 6.4 % | 6.1 % | -6.6 % | 0.37 |
| B&H | 85.5 % | 15.3 % | -18.8 % | 1.43 |

**AAPL (USD)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | -13.3 % | 10.8 % | -23.2 % | -0.39 |
| E2 | 6.7 % | 2.2 % | -1.0 % | 1.00 |
| E3 | -0.4 % | 4.0 % | -6.5 % | -0.01 |
| E4 | 18.7 % | 8.5 % | -9.2 % | 0.71 |
| B&H | 112.4 % | 25.7 % | -33.4 % | 1.11 |

**WALMEX.MX (MXN)**
| Serie | Retorno total | Vol anual | Max DD | Sharpe |
|---|---|---|---|---|
| E1 | -2.3 % | 1.3 % | -2.3 % | -0.59 |
| E2 | 7.9 % | 4.1 % | -4.1 % | 0.64 |
| E3 | -6.1 % | 3.1 % | -7.6 % | -0.68 |
| E4 | -16.9 % | 5.4 % | -16.9 % | -1.11 |
| B&H | -10.5 % | 25.5 % | -28.5 % | -0.02 |

## Por ticker (Sharpe anual; B&H al final)
| Ticker | Div | E1 | E2 | E3 | E4 | B&H | Avisos |
|---|---|---|---|---|---|---|---|
| SPY | USD | -0.24 | n/d | 0.02 | 0.37 | 1.43 |  |
| QQQ | USD | -0.23 | 0.99 | 0.35 | 1.09 | 1.53 |  |
| AAPL | USD | -0.39 | 1.00 | -0.01 | 0.71 | 1.11 |  |
| MSFT | USD | -1.32 | n/d | -0.42 | -0.07 | 1.16 |  |
| NVDA | USD | 0.78 | n/d | 1.14 | 0.85 | 1.95 |  |
| AMZN | USD | -0.98 | n/d | -0.41 | 0.43 | 1.22 |  |
| WALMEX.MX | MXN | -0.59 | 0.64 | -0.68 | -1.11 | -0.02 |  |
| AMXB.MX | MXN | 0.67 | 0.96 | -0.07 | 0.15 | 0.27 |  |
| GFNORTEO.MX | MXN | -0.23 | -0.26 | -0.55 | -0.22 | 0.66 |  |
| NAFTRAC.MX | MXN | -0.08 | n/d | -0.82 | 1.19 | 0.94 |  |
| BTC-USD | USD | 0.27 | 0.49 | -0.01 | 0.49 | 1.42 | fuera del agregado (ppy 365, reportado aparte) |

Notas: Sharpe anualizado en tablas; DSR/PSR y bootstrap en Sharpe por periodo. Detalle en resumen.json y resumen.csv (filas AGREGADO). Trades por ticker en trades_<ticker>.csv.
B&H agregado: mismo calendario y pesos 1/N_t que la estrategia, un tramo por ticker. Win rate B&H = % de tickers con retorno > 0. PF B&H = n/d si el tramo gana.
