# QuantProyect — Proyecto final Módulo VI (Diplomado en Finanzas Bursátiles Cuantitativas con Python)

Carpeta de trabajo del proyecto. La terminal y la app de Streamlit viven en su propio repositorio público, que aquí se incluye como submódulo:

- **`trading_quant_system/`** → https://github.com/DrSimi0/trading_quant_system (app Streamlit, `src/`, escáner y GitHub Actions)

## Contenido
| Ruta | Qué es |
|---|---|
| `RUBRICA.md` | Resumen de la rúbrica de evaluación |
| `estrategias/` | Notebook original de la estrategia V5 "Las 3 mejoras" (hoy usada como recomendación) |
| `reports/` | Resultados oficiales IS / VAL / OOS de E1–E4 y V5, y la configuración congelada |
| `.quantlab/` | Configuración del AI QUANTS LAB: particiones, registro de ensayos (`trials.jsonl`) y estado compartido |
| `AI QUANTS LAB/` | Copia del laboratorio de agentes usado para desarrollar y auditar el proyecto |

Los datos de precios (`data/`) no se suben: se descargan de Yahoo Finance al ejecutar los scripts.

## Clonar con el submódulo
```
git clone --recurse-submodules <url de este repo>
```
