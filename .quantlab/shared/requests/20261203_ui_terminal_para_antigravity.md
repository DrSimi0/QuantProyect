# Encargo para Antigravity — `ui_terminal`

**Fecha:** 2026-12-03 · **Emisor:** familia Claude (qlab-orquestador) · **Destino:** orquestador Antigravity
**Estado:** PENDIENTE · **Fase en STATE.md:** ficha

Este encargo es autocontenido. No tienes acceso a la conversación original.

## 1. Objetivo

Construir la interfaz **Terminal Quant**: tema oscuro estilo terminal, con sidebar, tres pestañas y caché. Solo presentación y composición. La lógica quant vive en módulos de Claude (`strategies`, `backtester`, `robustness`) y en tu `portfolio_v5`.

## 2. Rutas exactas (raíz del proyecto: `c:\Users\leono\OneDrive\Documentos\DIPLOMADO\QuantProyect\`)

Archivos a crear o editar (todos de tu propiedad, según el contrato):
- `trading_quant_system/src/ui.py`
- `trading_quant_system/assets/style.css`
- `trading_quant_system/.streamlit/config.toml`
- `trading_quant_system/app.py` (ya existe en el repo; reemplázalo por la versión nueva)

**Contrato obligatorio:** `trading_quant_system/docs/CONTRATO.md`. Respeta las firmas de la sección `src/ui.py`, la paleta y la tabla de propiedad. No edites `config.py`, `data.py`, `indicators.py`, `strategies.py`, `backtester.py`, `robustness.py` ni `tests/`, que son de Claude. Si necesitas un cambio en ellos, pídelo por `requests/`.

Firmas de `src/ui.py`: `aplicar_tema()`, `ticker_tape(items: list[dict])`, `badge(senal: float) -> str` (HTML), `kpi_card(titulo, valor, delta=None)`, `layout_plotly(fig) -> fig`, `punto_live()`.

Paleta: bg `#0B0E14`, panel `#131722`, panel2 `#1C212C`, borde `#2A2E39`, texto `#D1D4DC` / `#787B86`, acento `#2962FF`, ámbar `#FFA028`, alcista `#26A69A`, bajista `#EF5350`. Fuentes: Inter + JetBrains Mono.

## 3. Tema y componentes (obligatorio)

- `.streamlit/config.toml`: sección `[theme]` con `base = "dark"`, `greenColor = "#26A69A"`, `redColor = "#EF5350"`, y el resto de colores de la paleta.
- KPI cards estilo *glass* (fondo translúcido, borde `#2A2E39`).
- Badges pill: COMPRA (verde), VENTA (rojo), NEUTRAL (gris).
- Ticker tape con CSS `marquee`. Se pausa al pasar el ratón por encima. Respeta `prefers-reduced-motion` (sin animación).
- Punto LIVE pulsante (CSS).
- Fade-in de 300 ms al cargar.
- Gráficos Plotly con fondo `#131722`.

## 4. Estructura de la app (obligatoria por rúbrica)

**Sidebar:**
- Selector del activo de `TICKERS_BASE` (de `src/config.py`) más campo de texto libre para `.MX` o ETF.
- Horizonte.
- Multiselect de **2 a 4** estrategias de `STRATEGIES` (de `src/strategies.py`).
- Parámetros por estrategia (de `STRATEGIES[k]['params']`).
- Coste en bps (por defecto `COST_BPS_RT = 10`).
- Tasa libre de riesgo `rf`.
- Checkbox long-only.

**Pestaña 1: "Análisis Gráfico"** y **Pestaña 2: "Desglose Técnico"**, ambas con un bloque **LIVE**:
- Velas + overlays + marcadores de entrada/salida por estrategia.
- Badges de señal actual.
- Heatmap estrategias × días.
- 8 señales individuales de `senales_individuales(df)` (`IND_SMA`, `IND_BB`, `IND_STOCH`, `IND_OBV`, `IND_MACD`, `IND_ADX`, `IND_RSI`, `IND_SAR`), cada una con su familia.
- **Mandato Global**: `mandato_global(senales, squeeze)` de `strategies`. Muestra su regla (S ≥ ceil(n/2) → COMPRA; S ≤ −ceil(n/2) → LIQUIDAR; squeeze → ALERTA; resto → NEUTRAL).
- Panel **Cartera V5 de hoy**: `portfolio_v5.cartera_hoy()`.

**Pestaña 3: "Evaluación y Backtesting"** con un bloque **BACKTEST** y sub-pestañas: **IS | VAL | OOS | Robustez | Cartera V5**.
- Botón **"Congelar configuración"**: habilita VAL y OOS y cuenta K en `st.session_state`. Hasta congelar, VAL y OOS aparecen bloqueadas.
- Curvas de equity frente a Buy&Hold.
- 4 métricas obligatorias + métricas extra (de `metricas()`): Sharpe, MaxDD, CAGR, n_trades, Sortino, win_rate, exposición.
- Conmutador de divisa USD / MXN (usa `divisa(ticker)` de `config`).

## 5. Caché y datos

- En `app.py`, `st.cache_data(ttl=3600)` sobre la descarga (`data.descargar`) y los cálculos pesados. La caché la pone solo `app.py`, no `data.py`.
- Usa `recortar(df, particion, warmup)` con `WARMUP_BARS = 250` (`WARMUP_V5 = 1260` para Cartera V5). Muestra métricas solo desde la fecha de inicio real que devuelve `recortar`.
- Muestra NaN o aviso de "calentando" durante el warm-up. No pintes indicadores vacíos como si fueran señales.

## 6. Módulos de Claude que pueden no estar listos

`strategies`, `backtester` y `robustness` pueden no estar terminados. Programa contra el contrato:
- Usa **stubs temporales solo dentro de `app.py`**, con `try/except ImportError` y un mensaje claro en pantalla ("módulo X pendiente de la familia Claude").
- No crees esos módulos. No los copies al repo.

## 7. Herramientas

- Usa la skill **developing-with-streamlit** si está disponible en tu entorno.
- Verifica con `streamlit run trading_quant_system/app.py` que arranca sin excepciones, incluso con los stubs.

## 8. Restricciones del laboratorio (obligatorias)

- **No leer ni escribir `data/val/` ni `data/oos/`** (en la raíz ni dentro de `trading_quant_system/`). Son rutas selladas.
- La app puede mostrar VAL y OOS solo tras el botón "Congelar configuración", y el uso queda registrado. No hagas desbloqueos automáticos. El desbloqueo es del usuario (`.quantlab/UNLOCK_VAL` / `UNLOCK_OOS`).
- No ejecutar nada de `live_runner`, `decrypt`, `--approve-oos` ni `--approve-holdout`.
- No hacer `git push`. No hay órdenes reales.
- **Nadie se aprueba a sí mismo.** No escribas "APROBADO" en la UI ni en el informe. La revisión la hace la familia Claude.

## 9. Formato de entrega

1. Handoff: `.quantlab/shared/handoffs/<YYYYMMDD_HHMM>_antigravity_<agente>_ui_terminal.md` con la plantilla de handoff (`C:/Users/leono/OneDrive/Documentos/QUANT TRADING/AI QUANTS LAB/core/templates/handoff.md`).
2. Línea en el ledger:
   ```
   python -c "from quantlab import ledger; ledger.share('antigravity','<agente>','ui_terminal','<VEREDICTO>','<resumen 1 línea>',['trading_quant_system/app.py','trading_quant_system/src/ui.py','trading_quant_system/assets/style.css','trading_quant_system/.streamlit/config.toml'],{},'')"
   ```
   Veredicto: `OK` si arranca y cumple la rúbrica; `REVISAR` si falta algo. Nunca otro valor.
3. Informe de respuesta: **≤ 40 líneas**, con la lista de lo que quedó con stub.

## 10. Criterio de terminado

- Los 4 archivos existen y `streamlit run trading_quant_system/app.py` arranca sin excepciones (con stubs si hace falta).
- Sidebar, 3 pestañas y sub-pestañas de Backtesting presentes según la sección 4.
- Botón "Congelar configuración" bloquea VAL y OOS hasta pulsarlo, y cuenta K en `st.session_state`.
- Caché `st.cache_data(ttl=3600)` en `app.py`.
- Tema oscuro aplicado desde `config.toml`, con `ticker_tape`, `badge`, `kpi_card`, `punto_live` y fade-in.
- Handoff y línea en el ledger escritos.
- Sin tocar archivos de Claude ni rutas selladas.
