# MultiCharts (PowerLanguage)

Procedencia: wiki de MultiCharts devolvió 403; hallazgos vienen de extractos de búsqueda y foros (2014-2020, posiblemente obsoletos, no verificados contra página completa). **(sin verificar)** = conocimiento de entrenamiento. Para sintaxis/compilación consultar las skills `multicharts-powerlanguage:*` (powerlanguage-syntax, multicharts-fundamentals).

## Conceptos clave
- Sin IOG (Intra-Bar Order Generation) la estrategia calcula una vez al cierre de barra y las órdenes "next bar" llenan dentro de la barra siguiente bajo el supuesto de movimiento intrabarra; puede llenar a cualquier precio que cumpla la condición dentro de esa barra.
- Con IOG, el backtest calcula como máximo 4 puntos por barra (Open, High, Low, Close); con **Bar Magnifier** calcula en cada punto donde hay datos finos; en real calcula en cada tick.
- Con IOG "next bar" equivale efectivamente al siguiente tick; IOG es estático por señal y no se cambia al vuelo. Un post de foro dice que IOG se diseñó para órdenes a mercado y que límite ha tenido cierto éxito.
- `MaxBarsBack` aplica a data1 y data2 conjuntamente; no hay cálculo hasta cumplirlo en data2; indicadores tienen Auto-Detect, estrategias no (default 50); Auto-Detect no inspecciona el código para saber cuántas barras necesita.
- Regla de compilación: nombres de señal únicos (ver skill de fundamentos). Slippage/comisión se configuran en Properties de la estrategia, no en código (sin verificar). Portfolio Trader agrega señales por símbolo con ajustes de capital/tamaño (sin verificar).

## Checklist de revisión (bug -> por qué -> fix)
1. Orden "this bar on close" con IOG apagado -> llena al cierre de la barra de señal; el cierre no se conoce hasta que se imprime (look-ahead sutil) -> usar "next bar at market" (default honesto en modo bar-close).
2. Lectura de valores HTF de data2 de una barra aún sin cerrar -> look-ahead -> referenciar la barra data2 anterior (`Close of data2 [1]`) o confirmar por comparación Date/Time (sin verificar).
3. Niveles stop/limit de "next bar" calculados con datos no cerrados -> deben salir de datos cerrados.
4. `MaxBarsBack` menor que la referencia `[N]` más profunda -> cálculo erróneo/errores en las primeras barras -> fijar >= máximo `[N]` (estrategias no tienen Auto-Detect).
5. data2 con MaxBarsBack no satisfecho -> la estrategia no calcula -> verificar warm-up de data2 [foro].
6. Sesiones de data1 y data2 distintas -> huecos y desalineación -> alinear sesiones (sin verificar).
7. Backtest con IOG sin Bar Magnifier asumiendo precisión de tick -> sólo 4 puntos/barra -> activar Bar Magnifier con datos finos o no asumir secuencia intrabarra.
8. Slippage/comisión a cero en Properties -> PF inflado -> configurar costes realistas (ver `leyes-backtesting.md` §6).
9. Señales con mismo nombre -> error de compilación/ambigüedad -> nombres únicos.
10. Portfolio sin tamaño/capital coherente -> métricas agregadas engañosas (sin verificar).

## Backtest vs live
- Backtest sin IOG: llenado bajo supuesto intrabarra, señal al cierre; live con IOG: cálculo por tick -> la lógica "al cierre" y la "por tick" divergen.
- IOG en backtest = 4 puntos por barra; real = cada tick. Misma señal puede disparar distinto salvo Bar Magnifier con datos finos.
- Órdenes límite con IOG: soporte limitado (foro).
- Slippage y latencia reales no modelados salvo configuración explícita.
- Foros pueden estar obsoletos: verificar en versión instalada.

## Fuentes
- https://www.multicharts.com/trading-software/index.php/Intra-Bar_Order_Generation,_Bar_Magnifier_on_Non-Standard_Chart_Types (extracto; fetch 403)
- https://www.multicharts.com/trading-software/index.php/How_Signals_are_Calculated (403)
- https://www.multicharts.com/discussion/viewtopic.php?p=97420 ; https://www.multicharts.com/discussion/viewtopic.php?p=111646&view=show
- https://www.multicharts.com/discussion/viewtopic.php?p=129017&view=show ; https://www.multicharts.com/discussion/viewtopic.php?p=13668
- Sin contenido oficial recuperado sobre Portfolio Trader, slippage/comisión, sesiones ni la sintaxis del atributo `[IntrabarOrderGeneration = true]`.
