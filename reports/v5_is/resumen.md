# V5 'Las 3 mejoras' - IS (2010-01-01 a 2019-12-31)
Generado: 2026-12-04 08:47 | Modo: real (yfinance)
Parametros fijos: top_n=5, ventana=1260, SMA200, coste 0.001 por lado (20 pb ida y vuelta) | sims=500 | bootstrap=1000 | K (DSR) = 1
Ensayos registrados: 0 | ya registrado (omitido): True | registros totales en trials.jsonl: 77
Descarga: miembros 1083 | descargados 565 | sin datos confirmados 492 | fallidos 26 | cobertura total 52.2 % | cobertura efectiva 95.6 % (minimo 85 %) | tiempo 2779.1 s | desde cache 566
Sin datos confirmados (492, deslistadas = sesgo de supervivencia): AABA, AAMRQ, ABC, ABI, ABKFQ, ABMD, ABS, ABX, ACAS, ACKH, ACS, ADCT, ADS, AES, AET, AFS-A, AGC, AGN, AHM, AKS, AL, ALTR, ALXN, AMCC, ANDV, ANDW, ANRZQ, ANSS, ANTM, ANV, APC, APCC, APOL, ARC, ARG, ARNC, AS, ASN, ASO, AT, ATGE, ATVI, AV, AVB, AVP, AW, AWE, AYE, AZA-A, BAY

## V5 vs SPY B&H
| Metrica | V5 | SPY |
|---|---|---|
| Retorno total | 150.5 % | 246.9 % |
| CAGR | 9.6 % | 13.3 % |
| Vol anual | 15.8 % | 14.7 % |
| Max DD | -25.2 % | -19.3 % |
| Sharpe (rf=0) | 0.66 | 0.92 |
| Sharpe (rf=^IRX medio 0.55%) | 0.63 | 0.88 |
| Sortino (rf=0) | 0.94 | 1.29 |
| Calmar | 0.38 | 0.69 |
| N trades (entradas) | 85 | 1 |
| Win rate | n/d | 100.0 % |
| Exposicion (fraccion invertida) | 85.9 % | 100.0 % |
| Profit factor | n/d | n/d |
Divisa: USD (sin conversion FX). Win rate y profit factor de V5: n/d (cartera rebalanceada, sin tramos cerrados por operacion).
V5: rebalanceos 48 | entradas 85 | efectivo 14.1 % del tiempo | coste total 7,140 USD (7.1 % del capital)

## Robustez y veredicto
- VEREDICTO: NO_CONCLUYENTE | n_trades=85 < min_trades=100
- p-valor carteras aleatorias (CAGR, n=500): 0.265 | percentil CAGR: 0.736
- IC Spearman medio: 0.029 (t=0.82, n=40)
- Sharpe rf=0 anual: 0.66 | Sharpe MC p5 anual (bootstrap 1000): 0.18
- PSR (rf=0): 0.981 | DSR (k=1, sin variantes): 0.981
- Bootstrap 20 anios: P(V5 > SPY) = 15 %

## Sesgos declarados (no eliminados)
- Pesos del Score, SMA200 y ventana elegidos mirando ~20 anios que incluyen esta particion: sin validacion fuera de muestra; los resultados estan sobreajustados a ese periodo.
- Supervivencia parcial: Yahoo no tiene precios de muchas empresas quebradas o adquiridas.
- Universo actual de tickers descargables: miembros point-in-time (fja05680/sp500) que Yahoo aun devuelve hoy.
- Coste 20 pb ida y vuelta (0.001 por lado, fiel al notebook; project.yaml usa 10 pb).
- Ejecucion al cierre de t+1 idealizada: sin impacto de mercado ni retrasos.
- Volumen filtrado en acciones (no en dolares): favorece acciones de precio bajo.
- auto_adjust=True: precios con retorno total; acciones enteras calculadas con precios ajustados.
- Sharpe con rf=0 y con rf=^IRX medio (constante del periodo), etiquetados. DSR con k=1.

Ficheros: nav.csv, holdings.csv, trades.csv y resumen.json (detalle).
