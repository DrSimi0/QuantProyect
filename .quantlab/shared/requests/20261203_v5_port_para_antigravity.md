# Encargo para Antigravity — `v5_port`

**Fecha:** 2026-12-03 · **Emisor:** familia Claude (qlab-orquestador) · **Destino:** orquestador Antigravity
**Estado:** PENDIENTE · **Fase en STATE.md:** ficha → port

Este encargo es autocontenido. No tienes acceso a la conversación original.

## 1. Objetivo

Hacer un **port FIEL** del notebook V5 de estrategia de cartera a Python, en un módulo del proyecto, con las funciones fijadas por el contrato. Además, la ejecución debe escribir las tenencias en CSV.

Antes de programar, escribe la **ficha** de la estrategia (una página máximo): universo, score, régimen, rebalanceo, costes, sesgos declarados.

No optimizar nada. El port debe reproducir la lógica del notebook, no mejorarla.

## 2. Rutas exactas (raíz del proyecto: `c:\Users\leono\OneDrive\Documentos\DIPLOMADO\QuantProyect\`)

- Fuente de verdad de la lógica: `estrategias/Stocks_Auto_Analisis_V5_Las3Mejoras.ipynb`
- Módulo a crear: `trading_quant_system/src/portfolio_v5.py`
- Salida CSV: `trading_quant_system/data/v5_holdings.csv` (columnas: `fecha, ticker, peso, regimen`)
- Configuración del laboratorio: `.quantlab/project.yaml`
- **Contrato obligatorio:** `trading_quant_system/docs/CONTRATO.md`. Respeta las firmas de la sección `src/portfolio_v5.py` y la tabla de propiedad. Solo editas archivos cuyo dueño sea Antigravity. Este módulo es tuyo. No edites `config.py`, `data.py`, `backtester.py`, `strategies.py` ni `robustness.py`, que son de Claude. Si necesitas un cambio en ellos, pídelo por `requests/`.

Firmas que debes implementar (del contrato):
- `construir_cartera(fecha_fin, anios=20, top_n=5, ventana=1260, costo=0.001) -> dict` con claves `nav` (Series), `holdings` (DataFrame: fecha, ticker, peso, regimen), `trades` (DataFrame), `metricas` (dict).
- `cartera_hoy() -> dict` con claves `regimen` (str) y `top` (DataFrame: ticker, score, peso).
- `posicion_activo(df, ticker: str, **p) -> pd.Series`: 1 si el ticker está en la cartera V5 en t (lee `data/v5_holdings.csv` si existe; si no, calcula), 0 si no, **NaN** si el ticker no pertenece al universo.
- `robustez_v5(resultado) -> dict`: p-valor frente a carteras aleatorias e IC de Spearman.

## 3. Especificación de la estrategia (ver también el notebook)

- Universo: S&P 500 **point-in-time** (componentes vigentes en cada fecha, no la lista actual).
- Score = 0.35·Sharpe + 0.25·Rend + 0.25·(1+MaxDD) + 0.15·(1/vol), normalizado min-max, con ventana de 1260 barras.
- Top-5 por score.
- Pesos: Máx. Sharpe con SLSQP, rf = `^IRX`.
- Rebalanceo trimestral.
- Filtro mensual: si SPY > SMA200, cartera de acciones; si no, T-Bills (régimen risk-off).
- Ejecución en t+1 (la señal en t usa solo datos ≤ t).
- Acciones enteras.
- Coste 10 pb (`costo=0.001`).
- Robustez: 500 carteras aleatorias e IC de Spearman.

Si el notebook contradice esta lista, **prevalece el notebook**. Anótalo en el informe.

## 4. Verificación obligatoria (agentes Antigravity)

- **qlab-matematico**: verifica Score, Máx. Sharpe (SLSQP con restricciones correctas), cálculo de Sharpe, MaxDD, vol y métricas. Compara el port con el notebook en la misma partición: diferencia máxima tolerable 1 % en NAV final, o explicarla.
- **qlab-programador**: implementación y pruebas unitarias mínimas (Score con datos sintéticos, régimen, t+1, acciones enteras).

## 5. Sesgos que DEBES declarar en el informe

1. El diseño (ventana, pesos del score, filtro SMA200) se eligió mirando los **mismos 20 años**. Es sobreajuste potencial. No hay partición de validación para ello.
2. Supervivencia parcial de Yahoo: el histórico de precios de tickers retirados del índice puede faltar o estar incompleto.
3. Cualquier otro sesgo que encuentres (look-ahead en la lista de componentes, dividendos, etc.).

## 6. Restricciones del laboratorio (obligatorias)

- **No leer ni escribir `data/val/` ni `data/oos/`** (en la raíz ni dentro de `trading_quant_system/`). Son rutas selladas y el hook las bloquea.
- Particiones: si se llama con `fecha_fin`, respeta `.quantlab/project.yaml`. Para cualquier verificación o prueba en esta fase usa **solo `fecha_fin <= 2019-12-31`** (IS). No evalúes VAL (2020–2022) ni OOS (2023–2025) sin desbloqueo del usuario (`.quantlab/UNLOCK_VAL` / `UNLOCK_OOS`).
- Cálculos con `python -m quantlab ...`. Cada ensayo se registra en `.quantlab/trials.jsonl`.
- No ejecutar nada de `live_runner`, `decrypt`, `--approve-oos` ni `--approve-holdout`.
- No hacer `git push`. No hay órdenes reales.
- **Nadie se aprueba a sí mismo.** No escribas "APROBADO" ni "VALIDADA" en ningún sitio. La revisión la hace la familia Claude.

## 7. Formato de entrega

1. Handoff: `.quantlab/shared/handoffs/<YYYYMMDD_HHMM>_antigravity_<agente>_v5_port.md` con la plantilla de handoff (`C:/Users/leono/OneDrive/Documentos/QUANT TRADING/AI QUANTS LAB/core/templates/handoff.md`). Incluye ficha, comparación con notebook y sesgos.
2. Línea en el ledger:
   ```
   python -c "from quantlab import ledger; ledger.share('antigravity','<agente>','v5_port','<VEREDICTO>','<resumen 1 línea>',['trading_quant_system/src/portfolio_v5.py','trading_quant_system/data/v5_holdings.csv'],{<metricas>},'E5_V5')"
   ```
   Veredicto: `OK` si la verificación cuadra; `REVISAR` si hay diferencias o algo no verificado. Nunca otro valor.
3. Informe de respuesta: **≤ 40 líneas**.

## 8. Criterio de terminado

- `portfolio_v5.py` existe con las 4 funciones del contrato, sin errores de import.
- `data/v5_holdings.csv` generado con `fecha_fin <= 2019-12-31`.
- Comparación port vs notebook documentada (diferencia en NAV final, número de rebalanceos y tenencias).
- Pruebas unitarias mínimas pasan.
- Handoff y línea en el ledger escritos.
- Sesgos 1 a 3 declarados.
- Sin tocar rutas selladas ni archivos de Claude.
