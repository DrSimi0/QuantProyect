# Terminal Quant

Terminal cuantitativa para analizar señales técnicas sobre acciones de EE. UU., acciones mexicanas y Bitcoin. Combina un **escáner diario** (señales E1–E4 y mandato global), un **laboratorio de backtesting** con particiones IS/VAL/OOS y pruebas de robustez, y una **recomendación por análisis cuantitativo** (Top-5 de la cartera V5 sobre el S&P 500). V5 **no es una estrategia**: es una sugerencia de acciones para analizar con E1–E4, no una señal de compra.

> Aviso: el proyecto es educativo y de investigación. Nada de lo aquí mostrado es asesoramiento de inversión. Los resultados históricos no garantizan resultados futuros.

## Captura

[Captura de la app: PENDIENTE]

## Enlace a la app

https://quant-terminal-quant.streamlit.app

## Instalación

Requiere Python 3.11.

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

Las versiones de `requirements.txt` están fijadas (`==`) para reproducir el entorno en local y en Streamlit Cloud.

## Uso

```bash
# Aplicación interactiva
streamlit run app.py

# Escáner diario (E1–E4 y mandato) -> data/latest_market_scan.json y data/signals_log.csv
python src/scanner.py

# Además, recalcula la cartera V5 -> data/v5_holdings.csv y data/v5_hoy.json
python src/scanner.py --v5

# Caso oficial de una partición (exporta a data/oficial/caso_<particion>/)
python scripts/run_caso.py --particion is
```

El escáner también puede ejecutarse como módulo: `python -m src.scanner [--v5]`.

## Arquitectura

```
trading_quant_system/
├── app.py                    Interfaz Streamlit: compone resultados y modo exploración
├── src/
│   ├── config.py             Tickers, particiones, costes, warm-up, umbrales y parámetros por defecto
│   ├── data.py               Descarga (yfinance) y recorte por partición
│   ├── indicators.py         Indicadores técnicos causales (medias, Bollinger, MACD, ADX, RSI, SAR, OBV…)
│   ├── strategies.py         Estrategias E1–E4, señales individuales IND_* y mandato global
│   ├── backtester.py         Motor de backtest (posición, costes, métricas)
│   ├── robustness.py         Bootstrap, permutación, walk-forward, sensibilidad, PSR/DSR y veredicto
│   ├── portfolio_v5.py       Cartera V5 sobre el S&P 500 (construcción, régimen y holdings)
│   ├── scanner.py            Escáner diario y recálculo de V5 (ejecutable por GitHub Actions)
│   └── ui.py                 Tema visual, componentes y gráficos Plotly
├── scripts/
│   └── run_caso.py           Ejecuta los resultados oficiales por partición
├── data/
│   ├── latest_market_scan.json   Último escaneo (lista de objetos por ticker)
│   ├── signals_log.csv           Histórico de señales (append, sin duplicar Activo+Fecha)
│   ├── v5_holdings.csv           Holdings V5 (fecha, ticker, peso, régimen)
│   ├── v5_hoy.json               Cartera V5 de la última sesión
│   └── oficial/caso_<p>/         Resultados oficiales por partición (solo lectura para la app)
├── docs/
│   └── CONTRATO.md           Contrato de interfaces entre módulos (fuente de verdad)
├── tests/                    Pruebas con pytest (sin red donde es posible)
├── assets/ y .streamlit/     Estilos y configuración de la app
└── .github/workflows/
    └── scanner.yml           Escáner programado (lunes a viernes) en GitHub Actions
```

Responsabilidades clave:

- **indicators**: calcula todas las columnas del contrato. Wilder (alpha = 1/n) en RSI y ADX. Todo es causal: cada valor en t usa datos ≤ t.
- **strategies**: convierte indicadores en estados sostenidos en {-1, 0, 1}. No aplica costes ni posiciones.
- **backtester**: es el único lugar donde se desplaza la posición una barra (`shift(1)`), y aplica los costes.
- **robustness**: pruebas de si una señal supera el azar, se mantiene fuera de muestra y no depende de un punto aislado de parámetros.
- **portfolio_v5**: construye la cartera trimestral y el filtro de régimen. Su pertenencia al universo es point-in-time.
- **scanner**: genera los datos de `data/` sin depender de la interfaz.
- **data/oficial/**: resultados congelados que la app solo lee. Los genera `scripts/run_caso.py`.

## Flujo de datos dual

1. **Escáner programado (GitHub Actions)**: lunes a viernes a las 22:00 UTC descarga la historia, calcula E1–E4 y escribe `data/*.json` y `data/*.csv`. Los lunes (o manualmente con `v5=true`) recalcula también la cartera V5, que se publica como recomendación en `latest_market_scan.json` (clave `recomendacion_cuant`). El workflow hace commit y push de esos archivos con `[skip ci]`. Son el histórico de señales del laboratorio; la app no lee ese histórico, solo `data/v5_hoy.json` para la Recomendación por análisis cuantitativo.
2. **Descarga interactiva (app)**: el visitante elige ticker y partición. La app descarga con yfinance y cachea con `st.cache_data` (1 hora). Es el modo exploración.

Los resultados oficiales (`data/oficial/`) son otra cosa: se generan con un script reproducible y no se recalculan al abrir la app.

## Warm-up, historia mínima y NaN

- **Warm-up**: `WARMUP_BARS = 750` barras previas a la partición. La EMA-200 con `adjust=False` necesita más de 461 barras para que la semilla pese menos del 1 %. El escáner descarga WARMUP_BARS + 1 año.
- **MIN_BARS = 250**: E1–E4 y los IND_* valen 0 en las primeras 250 barras del df recibido. Por eso los llamadores deben pasar historia con warm-up.
- **Gestión de NaN**: en el backtest, una posición NaN cuenta como 0 (cartera fuera). Un E1–E4 sin valor en la última barra es un error de datos para ese ticker y se registra como `error`.

## Estrategias E1–E4

| Estrategia | Familia | Indicadores | Lógica resumida |
|---|---|---|---|
| E1 | Tendencia | EMA_50, EMA_200, ADX, MACD_Line, Signal_Line | Largo: EMA_50 > EMA_200, ADX > 25, MACD sobre su señal y cruce alcista reciente. Salida: cruce bajista del MACD o EMA_50 < EMA_200. Corto espejo. |
| E2 | Reversión a la media en rango | Bandas de Bollinger (MB/UB/LB_20), RSI_14, ADX | Largo: Close < LB_20, RSI < 30 y ADX < 25. Salida: Close ≥ MB_20 o RSI > 50. Time-stop de 10 barras. |
| E3 | Ruptura tras squeeze | Bandwidth, BW_MIN125, UB_20, OBV, OBV_EMA20, SAR_Trend, SMA_20 | Squeeze reciente, ruptura sobre UB_20 con OBV confirmando y SAR alcista. Salida: Close < SMA_20 o SAR bajista. |
| E4 | Oscilador en contexto | %K, %D, SMA_200, SAR_Trend | Largo: Close > SMA_200 y cruce alcista de %K/%D en zona de sobreventa (< 20). Salida: Close < SMA_200 o giro del SAR. Time-stop de 20 barras. |

V5 no aparece como estrategia: su Top-5 se muestra como **recomendación por análisis cuantitativo** (`data/v5_hoy.json`), para analizar con E1–E4. Ver sección V5.

Los parámetros por defecto están en `src/config.py` (`DEFAULT_PARAMS`), sin optimizar.

**Familias de indicadores**: tendencia (E1), osciladores y reversión (E2, E4) y volatilidad y volumen (E3).

### Mandato Global

`strategies.mandato_global(senales, squeeze)`:

1. Si hay squeeze activo (E3), el resultado es **`ALERTA: VOLATILIDAD`**.
2. Si no, sea S la suma de las señales válidas y n su número. Se toma el umbral `ceil(n / 2)`:
   - S ≥ umbral → **`COMPRA / MANTENER LARGO`**
   - S ≤ −umbral → **`LIQUIDAR A CASH`**
   - En otro caso → **`NEUTRAL`**

El mandato se calcula solo con E1–E4 (n entre 2 y 4 según las estrategias elegidas).

## Metodología: IS / VAL / OOS y robustez

- **Particiones fijas** (`.quantlab/project.yaml`): IS 2010-01-01 → 2019-12-31, VAL 2020-01-01 → 2022-12-31 y OOS 2023-01-01 → 2025-12-31. Si un activo no tiene historia que cubra IS (tolerancia de 7 días), solo se retrasa el inicio de IS.
- **Diseño solo en IS**. VAL y OOS se usan una vez, con desbloqueo explícito del usuario. Nadie reajusta parámetros después de mirar VAL u OOS.
- **Registro de ensayos**: cada corrida se registra en `.quantlab/trials.jsonl` con sus parámetros y su Sharpe por periodo, para corregir el número de pruebas (DSR).
- **Pruebas de robustez** (`src/robustness.py`):
  - Bootstrap por bloques de retornos diarios (distribución del Sharpe).
  - Permutación de posiciones (p-valor frente a desplazamientos aleatorios).
  - Walk-forward anclado dentro de IS con parámetros fijos (eficiencia WFE).
  - Sensibilidad en rejilla de dos parámetros (meseta).
  - PSR y DSR (Sharpe probabilístico y deflactado por número de ensayos).
  - Veredicto final en {ROBUSTA, FRAGIL, NO_CONCLUYENTE}, con motivos.
- Para la cartera V5 se añade `robustez_v5`: carteras aleatorias del mismo tamaño y bootstrap.

## Supuestos y limitaciones

- **Ejecución**: la posición decidida al cierre de t gana el retorno Close[t] → Close[t+1]. Es una idealización: orden al cierre sin impacto de mercado.
- **Costes**: 10 pb de ida y vuelta para E1–E4 (5 pb por lado). Para la cartera V5, 0,001 por dólar y por lado (20 pb de ida y vuelta, igual que el notebook original, más conservador que `project.yaml`).
- **Tipo libre de riesgo**: rf = 0 por defecto en el Sharpe. En V5 se usa ^IRX diario.
- **Periodos por año**: 252 sesiones para acciones y 365 para cripto (BTC-USD).
- **Divisas**: no hay conversión de divisas. Los tickers `.MX` se muestran en MXN y no se compara su rendimiento con USD.
- **Supervivencia**: Yahoo Finance no conserva precios de muchas empresas quebradas o adquiridas. El universo de E1–E4 es la lista actual de `TICKERS_BASE`. V5 usa pertenencia point-in-time al S&P 500, pero los precios siguen teniendo sesgo de supervivencia.
- **Ajuste de precios**: `auto_adjust=True` (precios ajustados por splits y dividendos). Las rentabilidades son de retorno total y los niveles de precio no son los pagados históricamente.
- **Datos**: dependen de la disponibilidad de Yahoo Finance. Un fallo de red se registra por ticker y no detiene el escáner.
- **Sobreajuste en V5**: los pesos del score, la SMA de 200 sesiones y la ventana se eligieron mirando los mismos 20 años. Sus resultados están sobreajustados a ese periodo.

## Créditos y bibliografía

- Indicadores: J. Welles Wilder Jr., *New Concepts in Technical Trading Systems* (1978), para RSI, ADX y SAR parabólico.
- Bandas de Bollinger: John Bollinger, *Bollinger on Bollinger Bands* (2001).
- Sharpe deflactado y probabilístico: D. Bailey y M. López de Prado, "The Deflated Sharpe Ratio" (2014) y "The Probabilistic Sharpe Ratio".
- Pertenencia histórica al S&P 500: repositorio público `fja05680/sp500`.
- Datos de mercado: Yahoo Finance mediante la librería `yfinance`.
- Interfaz: Streamlit y Plotly.

## Otras carpetas del repositorio
| Ruta | Qué es |
|---|---|
| `RUBRICA.md` | Resumen de la rúbrica de evaluación |
| `estrategias/` | Notebook original de la cartera V5 "Las 3 mejoras" |
| `reports/` | Resultados detallados IS / VAL / OOS y la configuración congelada |
| `.quantlab/` | Particiones IS/VAL/OOS, registro de ensayos (`trials.jsonl`) y estado del laboratorio |
| `AI QUANTS LAB/` | Laboratorio de agentes usado para desarrollar y auditar el proyecto |

Los precios (`data/is/`) no se suben: se descargan de Yahoo Finance al ejecutar los scripts.
