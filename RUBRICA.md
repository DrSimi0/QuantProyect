# Rúbrica — Proyecto Final Módulo VI (Indicadores técnicos y estrategias de inversión)
Diplomado en Finanzas Bursátiles Cuantitativas con Python. Fuente: `Rúbrica de Evaluación del Proyecto Final (1) (1).pdf` (11 págs).

Evalúa: teoría-matemática, Python modular, despliegue (GitHub Actions + Streamlit) y criterio cuantitativo en backtesting.
Escala 0–100 (= 0.0–10.0). **Aprueba con 70.** Individual o equipo ≤ 4.

## 1. Entregables obligatorios
1. **Reporte técnico PDF**: portada, índice, desarrollo teórico-matemático, arquitectura de software, caso práctico de backtesting interpretado, limitaciones, bibliografía.
2. **Repo público GitHub** (por integrante o colaborativo con commits trazables por autor). Estructura mínima:
   - `.gitignore` (excluye venv y temporales) · `requirements.txt` (versiones explícitas) · `README.md` (uso + arquitectura)
   - `.github/workflows/scanner.yml` (CI/CD activo)
   - `src/`: `indicators.py`, `strategies.py`, `backtester.py`, `scanner.py`
   - `data/`: `latest_market_scan.json`, `signals_log.csv`
3. **App Streamlit Cloud**: URL pública funcional al evaluar, terminal de análisis y backtesting sin errores de runtime.

## 2. Ponderaciones
| Dimensión | Subcriterios | Pts |
|---|---|---|
| D1 Teoría y rigor matemático | 1.1 Cobertura 8 indicadores (10) · 1.2 Fórmulas y parámetros (10) | 20 |
| D2 Arquitectura, código y motor | 2.1 Arquitectura modular (10) · 2.2 Lógica de señales/estrategias (10) | 20 |
| D3 Git, CI/CD y despliegue | 3.1 Git/GitHub/Actions (10) · 3.2 Streamlit Cloud (10) | 20 |
| D4 Backtesting crítico | 4.1 Caso práctico (15) · 4.2 Pensamiento crítico/limitaciones (10) | 25 |
| D5 Calidad documental | 5.1 Estructura/redacción/formato (8) · 5.2 Evidencia visual (7) | 15 |

Niveles: **Excelente** 90–100% · **Competente** 75–89% · **En desarrollo** 60–74% · **Insuficiente** <60%.

## 3. Matriz detallada (se resume el nivel Excelente y lo que baja de nivel)

### D1.1 Cobertura de los 8 indicadores (10)
- **Exc (9–10):** explica con precisión SMA/EMA, Bollinger, Estocástico, OBV, MACD, ADX/DMI, RSI, Parabolic SAR; los clasifica en 4 dimensiones (tendencia, momentum, volatilidad, volumen); detalla limitaciones en mercado en tendencia vs. lateral.
- Comp (7.5–8.5): los 8 correctos, limitaciones generales, poca profundidad en interacción entre familias / cambio de régimen.
- Des (6–7): solo 6–7 indicadores o descripciones de manual sin vincular a la lógica del sistema.
- Insuf (0–5.5): omite ≥2, errores graves (p.ej. "ADX mide dirección", "RSI>70 garantiza reversión"), definiciones copiadas.

### D1.2 Formulación matemática (10)
- **Exc (9–10):** ecuaciones formales de los 8 indicadores **y** de las 4 métricas (Retorno Total, Volatilidad Anualizada, Max Drawdown, Sharpe). Define variables, parámetros por defecto e impacto de modificarlos (ejemplos numéricos o verificación del suavizado Wilder/EMA).
- Comp: fórmulas de la mayoría, errores tipográficos menores.
- Des: fórmulas incompletas/mal formateadas; omite formulación del motor de backtesting.
- Insuf: sin fórmulas o ecuaciones que contradicen el código.

### D2.1 Arquitectura modular (10)
- **Exc (9–10):** explica `src/indicators.py`, `strategies.py`, `backtester.py`, `scanner.py`, `app.py`, `data/`, `requirements.txt`. Detalla **flujo de datos dual** (escáner programado → JSON/CSV vs. descarga interactiva con caché) y tratamiento OHLCV (**periodo de calentamiento/warm-up y gestión de NaN**).
- Comp: omisiones menores (caché de Streamlit, warm-up, separación escáner/backtesting).
- Des: superficial, pega código sin explicar interacción, confunde responsabilidades.
- Insuf: nombra mal módulos o describe funciones inexistentes (p.ej. "el backtester cobra comisiones" si no está programado).

### D2.2 Lógica de señales y estrategias (10)
- **Exc (9–10):** documenta estrategias individuales y **confluencia**; codificación discreta **−1, 0, 1**; diferencia **evento de cruce vs. estado sostenido (`ffill()`)**; uso obligatorio de **`shift(1)`** contra look-ahead bias; **regla exacta del "Mandato Global Sugerido"**.
- Comp: mayoría de reglas + menciona `shift(1)`, sin profundizar en propagación de estados ni jerarquía del mandato.
- Des: incompleto o inconsistente con `src/strategies.py`.
- Insuf: omite `strategies.py` o no entiende cómo se generan posiciones vectoriales.

### D3.1 Git, GitHub, Actions (10)
- **Exc (9–10):** repo limpio; `.gitignore` excluye `venv/`, `__pycache__/`, temporales; `requirements.txt` explícito; README profesional; `scanner.yml` activo con actualizaciones periódicas de `data/latest_market_scan.json` y `data/signals_log.csv` con historial exitoso.
- Comp: funcional, detalles menores (README elemental, commits poco descriptivos).
- Des: incluye venv/`__pycache__`, falta `.gitignore`, o workflow inactivo/con fallos.
- Insuf: repo privado/inaccesible/incompleto o sin trazabilidad por integrante.

### D3.2 Streamlit Cloud (10)
- **Exc (9–10):** operativa; seleccionar activos/horizontes, parámetros en barra lateral, **3 pestañas: Análisis Gráfico, Desglose Técnico, Evaluación y Backtesting**; personalización de activos (**emisoras .MX o ETFs adicionales**) verificada.
- Comp: 3 pestañas con activos base, detalles estéticos menores.
- Des: excepciones al cambiar activos/parámetros o falta despliegue individual de algún integrante.
- Insuf: URL no funciona / crash / sin enlace.

### D4.1 Caso práctico de backtesting (15)
- **Exc (13.5–15):** ≥1 activo (incluido uno agregado por el equipo) y un marco temporal; compara **≥2 estrategias vs. Buy & Hold**; reporta e interpreta las 4 métricas con exactitud, respetando **signos, divisa USD/MXN** y coherencia gráfica.
- Comp (11.5–13): 1 estrategia vs. B&H, 4 métricas, interpretación breve / sin dinámica de mercado.
- Des (9–11): capturas sin análisis numérico en texto, o errores (divisas, signos, métricas no coincidentes).
- Insuf (0–8.5): sin backtesting documentado.

### D4.2 Pensamiento crítico y limitaciones (10)
- **Exc (9–10):** evalúa explícitamente supuestos: **sin costos de transacción** (comisiones, slippage, spreads), **overfitting**, necesidad de **validación out-of-sample**, convención de **252 días en cripto 24/7**, **r_f = 0 en Sharpe**, rentabilidad **relativa vs. absoluta**. Propone mejoras técnicas viables.
- Comp: limitaciones generales sin vincular a simplificaciones concretas del código.
- Des: conclusiones genéricas o contradicciones (p.ej. "agregar backtesting" cuando ya existe).
- Insuf: sin conclusiones o trata señales como garantías.

### D5.1 Estructura y redacción (8)
- **Exc (7.5–8):** portada institucional completa, **índice paginado**, introducción con objetivos cuantitativos, tono académico uniforme (misma persona gramatical, sin parches), ortografía impecable, bibliografía **APA/IEEE**.
- Comp (6–7): detalles de formato, sin índice paginado o bibliografía elemental.
- Des (5–5.5): cambios abruptos de estilo, errores ortográficos, sin citas formales.
- Insuf (0–4.5): desorganizado/incompleto.

### D5.2 Evidencia visual (7)
- **Exc (6.5–7):** capturas propias, limpias y legibles de las **3 pestañas**, **estructura del repo** y **ejecuciones de GitHub Actions**; todas **numeradas, tituladas e interpretadas en el texto**.
- Comp (5.5–6): sin numeración/título o recortes que ocultan métricas.
- Des (4–5): imágenes genéricas de internet o sin referencia textual.
- Insuf (0–3.5): sin evidencia de terminal, repo o CI/CD.

## 4. Penalizaciones (red flags, acumulativas)
| Código | Infracción | Deducción |
|---|---|---|
| RF01 | `venv/`, `env/` o `__pycache__/` subidos al repo | −5 |
| RF02 | Reporte afirma funciones no implementadas (comisiones, slippage, votación…) | −5 |
| RF03 | Streamlit ausente/inaccesible/crash o sin diagnóstico en el reporte | −10 |
| RF04 | Capturas de backtesting sin interpretación cuantitativa de métricas en el texto | Tope 80/100 |
| RF05 | Plagio, copia no citada, o métricas/gráficas que no corresponden al código | Reprobación |

## 5. Checklist previa a la entrega
1. `.gitignore` funcional; sin `venv/`, `env/`, `__pycache__/`.
2. `requirements.txt` con `>=` o `==`, despliega limpio en Streamlit Cloud.
3. `scanner.yml` ejecutado con check verde y actualizó `data/latest_market_scan.json` y `data/signals_log.csv`.
4. URL Streamlit abre en incógnito; 3 pestañas sin errores.
5. PDF con fórmulas formales de los 8 indicadores y las 4 métricas.
6. Reglas de entrada/salida del reporte = lógica exacta de `src/strategies.py`.
7. Caso práctico: ≥2 estrategias vs. Buy & Hold, con divisa USD/MXN y período.
8. Conclusiones: costos, slippage, overfitting, supuestos del Sharpe y días hábiles.
9. Persona gramatical uniforme (tercera/impersonal) y estilo fluido.
10. Portada, índice, enlaces verificados, capturas propias, bibliografía académica.
