# Encargo para Antigravity — `scanner_ci_docs`

**Fecha:** 2026-12-03 · **Emisor:** familia Claude (qlab-orquestador) · **Destino:** orquestador Antigravity
**Estado:** EN ESPERA · **Fase en STATE.md:** ficha

Este encargo es autocontenido. No tienes acceso a la conversación original.

## 0. Condición de inicio (obligatoria)

**No empieces hasta que exista en el ledger una línea con `"family":"claude"` y `"task":"motor_listo"`.**
Comprueba el ledger antes de empezar:

```
python -c "from quantlab import ledger; print([r for r in ledger.read_jsonl(__import__('pathlib').Path('.quantlab/shared/ledger.jsonl')) if r.get('task')=='motor_listo'])"
```

Si la lista está vacía, detente y deja constancia en tu informe de que el encargo sigue en espera. Mientras tanto, el encargo `ui_terminal` y el de `v5_port` siguen su curso.

Cuando `motor_listo` exista, usa como fuentes los módulos de Claude que aparecen en su línea (`src/config.py`, `src/data.py`, `src/indicators.py`, `src/strategies.py`, `src/backtester.py`).

## 1. Objetivo

Entregar el **escáner diario** y su automatización:
1. `src/scanner.py`: evalúa E1–E5 y el mandato sobre `TICKERS_BASE`, y escribe los resultados.
2. `.github/workflows/scanner.yml`: ejecución automática en días laborables.
3. `requirements.txt` con versiones fijadas.
4. `README.md` profesional.

## 2. Rutas exactas (raíz del proyecto: `c:\Users\leono\OneDrive\Documentos\DIPLOMADO\QuantProyect\`)

Archivos de tu propiedad (según el contrato), todos bajo `trading_quant_system/`:
- `src/scanner.py` (nuevo)
- `.github/workflows/scanner.yml` (ya existe; reemplázalo por la versión nueva)
- `requirements.txt` (ya existe; reemplázalo)
- `README.md` (ya existe; reemplázalo)

Salidas de datos (en `trading_quant_system/data/`):
- `latest_market_scan.json`: lista de objetos `{Activo, Fecha, Cierre, Divisa, E1, E2, E3, E4, E5, Mandato_Global_Sugerido, Squeeze, RSI_14, ADX}`. Se sobrescribe en cada ejecución.
- `signals_log.csv`: **append** con las mismas columnas. Ya existe; no lo borres.
- `v5_holdings.csv`: `fecha, ticker, peso, regimen`, generado con `portfolio_v5` (lo produce el encargo `v5_port`; si no existe, el escáner lo omite y lo registra en el informe).

**Contrato obligatorio:** `trading_quant_system/docs/CONTRATO.md`. Respeta las firmas y la sección de datos del escáner. No edites archivos de Claude (`config.py`, `data.py`, `indicators.py`, `strategies.py`, `backtester.py`, `robustness.py`, `tests/`).

## 3. Especificación de `src/scanner.py`

- Para cada ticker de `TICKERS_BASE`: descarga con `descargar(ticker, period=...)`, agrega indicadores, calcula `senal_e1..e4` y `E5` (vía `portfolio_v5.posicion_activo`, que devuelve NaN si el ticker no es elegible).
- **Mandato sobre `TICKERS_BASE`**: usa `mandato_global(senales, squeeze)` del contrato. Un ticker sin señal válida recibe "NEUTRAL". Documenta la regla en el README.
- **Warm-up**: no emitas señal donde no haya `WARMUP_BARS` (250) barras, o `WARMUP_V5` (1260) para E5. Escribe `null` en el JSON y en el CSV, nunca 0 ni texto. Los NaN de indicadores también son `null`.
- **Causalidad**: la señal de la fila con fecha t usa solo datos ≤ t. No uses la barra en curso si aún no ha cerrado. Como el escáner corre tras el cierre de NY (22:00 UTC), usa la última barra cerrada.
- `Divisa` = `divisa(ticker)` de `config`.
- Escribe `data/latest_market_scan.json` (sobrescribir) y añade filas a `data/signals_log.csv` (append). Si el CSV ya tiene la misma fecha y ticker, no dupliques filas.
- **Dual de ejecución**: el escáner debe correr igual como `python src/scanner.py` y como módulo (`python -m src.scanner`). Arregla los imports con un bloque que añada la raíz del proyecto a `sys.path` si es necesario. No uses rutas absolutas.
- Comportamiento ante fallos: si un ticker falla la descarga, se registra en el log y se sigue con el resto. El proceso termina con código 0 si al menos un ticker se procesó.

## 4. Workflow `.github/workflows/scanner.yml`

- Python **3.11**.
- Disparadores: `schedule: cron '0 22 * * 1-5'` y `workflow_dispatch`.
- Pasos: checkout, setup-python 3.11, `pip install -r requirements.txt`, `python src/scanner.py`, y commit automático de `data/` solo si hay cambios.
- Permisos mínimos (`contents: write`). El commit automático **es el entregable de este workflow**. Que el workflow haga commit no contradice la restricción de no hacer `git push` de los agentes; esa restricción se aplica a tu trabajo local.
- El workflow nunca debe leer ni escribir `data/val/` ni `data/oos/`.

## 5. `requirements.txt`

- Versiones fijadas con `==`. Usa las versiones instaladas en tu entorno (`pip show <paquete>`).
- **Incluye `scipy`** (lo necesita `portfolio_v5`).
- Incluye al menos: pandas, numpy, yfinance, streamlit, plotly, scipy.
- No añadas dependencias nuevas sin acordarlo con Claude. Si hace falta alguna, anótalo en el informe.

## 6. `README.md` profesional

Secciones obligatorias:
1. **Qué es**: escáner diario de E1–E5 y Cartera V5 sobre `TICKERS_BASE`.
2. **Uso**: instalación, `python src/scanner.py`, `python -m src.scanner`, `streamlit run app.py`.
3. **Arquitectura**: diagrama de módulos (config, data, indicators, strategies, backtester, robustness, portfolio_v5, scanner, ui, app).
4. **Flujo dual**:
   - Escáner: ejecución programada → `latest_market_scan.json` + `signals_log.csv` + `v5_holdings.csv`.
   - Descarga interactiva: la app descarga al vuelo y cachea con `st.cache_data(ttl=3600)`.
5. **Warm-up y NaN**: explica `WARMUP_BARS` / `WARMUP_V5` y por qué aparecen `null` al inicio.
6. **Mandato global**: la regla exacta de `mandato_global`.
7. **Enlace a la app**: deja el marcador `[URL de la app: PENDIENTE]`. No inventes una URL.
8. **Limitaciones y sesgos**: supervivencia parcial de Yahoo, diseño de V5 sobre los mismos 20 años, datos ajustados.
9. **Particiones**: IS / VAL / OOS de `.quantlab/project.yaml` y que VAL y OOS están bloqueadas.

No incluyas datos personales del usuario en el README.

## 7. Restricciones del laboratorio (obligatorias)

- **No leer ni escribir `data/val/` ni `data/oos/`** (en la raíz ni dentro de `trading_quant_system/`).
- Descargas: solo la ventana necesaria (el escáner es de datos recientes). No uses VAL/OOS como evaluación.
- Cálculos con `python -m quantlab ...` cuando aplique.
- No ejecutar nada de `live_runner`, `decrypt`, `--approve-oos` ni `--approve-holdout`.
- No hay órdenes reales. El escáner solo produce señales, no opera.
- No hacer `git push` desde tu entorno local.
- **Nadie se aprueba a sí mismo.** No escribas "APROBADO" en ningún archivo. La revisión la hace la familia Claude.

## 8. Formato de entrega

1. Handoff: `.quantlab/shared/handoffs/<YYYYMMDD_HHMM>_antigravity_<agente>_scanner_ci_docs.md` con la plantilla de handoff (`C:/Users/leono/OneDrive/Documentos/QUANT TRADING/AI QUANTS LAB/core/templates/handoff.md`).
2. Línea en el ledger:
   ```
   python -c "from quantlab import ledger; ledger.share('antigravity','<agente>','scanner_ci_docs','<VEREDICTO>','<resumen 1 línea>',['trading_quant_system/src/scanner.py','trading_quant_system/.github/workflows/scanner.yml','trading_quant_system/requirements.txt','trading_quant_system/README.md'],{},'')"
   ```
   Veredicto: `OK` si el escáner corre en local en ambas formas y el workflow es válido; `REVISAR` si falta algo.
3. Informe de respuesta: **≤ 40 líneas**.

## 9. Criterio de terminado

- Los 3 archivos nuevos o reemplazados existen (`scanner.py`, `scanner.yml`, `requirements.txt`) y el `README.md` tiene las 9 secciones.
- `python src/scanner.py` y `python -m src.scanner` terminan con código 0 en local, y generan `latest_market_scan.json` y el append de `signals_log.csv`.
- Las filas sin 250 barras (o 1260 para E5) aparecen como `null`.
- El workflow valida (YAML correcto, Python 3.11, cron y `workflow_dispatch`).
- Handoff y línea en el ledger escritos.
- Sin tocar archivos de Claude ni rutas selladas.
