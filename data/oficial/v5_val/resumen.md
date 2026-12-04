# V5 'Las 3 mejoras' - VAL (2020-01-01 a 2022-12-31)
Generado: 2026-12-04 15:26 | Modo: real (yfinance)
Parametros fijos: top_n=5, ventana=1260, SMA200, coste 0.001 por lado (20 pb ida y vuelta) | sims=500 | bootstrap=1000 | K (DSR) = 1
Ensayos registrados: 1 | ya registrado (omitido): False | registros totales en trials.jsonl: 166
Descarga: miembros 1121 | descargados 635 | sin datos confirmados 452 | fallidos 34 | cobertura total 56.6 % | cobertura efectiva 94.9 % (minimo 85 %) | tiempo 2799.9 s | desde cache 0
Sin datos confirmados (452, deslistadas = sesgo de supervivencia): AABA, AAMRQ, ABC, ABI, ABKFQ, ABMD, ABS, ACAS, ACKH, ACS, ADS, AES, AET, AFS-A, AGC, AGN, AHM, AKS, AL, ALTR, ALXN, AMCC, ANDV, ANDW, ANRZQ, ANSS, ANTM, ANV, APC, APCC, APOL, ARC, ARG, ARNC, AS, ASN, AT, ATGE, ATVI, AV, AVB, AVP, AW, AWE, AYE, AZA-A, BAY, BBBY, BBI, BCR

## V5 vs SPY B&H
| Metrica | V5 | SPY |
|---|---|---|
| Retorno total | 17.7 % | 23.5 % |
| CAGR | 5.6 % | 7.3 % |
| Vol anual | 21.4 % | 25.0 % |
| Max DD | -29.8 % | -33.7 % |
| Sharpe (rf=0) | 0.36 | 0.41 |
| Sharpe (rf=^IRX medio 0.79%) | 0.32 | 0.38 |
| Sortino (rf=0) | 0.51 | 0.56 |
| Calmar | 0.19 | 0.22 |
| N trades (entradas) | 31 | 1 |
| Win rate | n/d | 100.0 % |
| Exposicion (fraccion invertida) | 69.0 % | 100.0 % |
| Profit factor | n/d | n/d |
Divisa: USD (sin conversion FX). Win rate y profit factor de V5: n/d (cartera rebalanceada, sin tramos cerrados por operacion).
V5: rebalanceos 17 | entradas 31 | efectivo 31.0 % del tiempo | coste total 1,623 USD (1.6 % del capital)

## Robustez y veredicto
- VEREDICTO: NO_CONCLUYENTE | n_trades=31 < min_trades=100
- p-valor carteras aleatorias (CAGR, n=500): 0.567 | percentil CAGR: 0.434
- IC Spearman medio: -0.029 (t=-0.32, n=12)
- Sharpe rf=0 anual: 0.36 | Sharpe MC p5 anual (bootstrap 1000): -0.49
- PSR (rf=0): 0.734 | DSR (k=1, sin variantes): 0.734
- Bootstrap 20 anios: P(V5 > SPY) = 36 %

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
