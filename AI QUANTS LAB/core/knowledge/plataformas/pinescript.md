# TradingView Pine Script v5/v6

Procedencia: **[doc]** = leído en página citada; **[bg]** = fondo no verificado -> "(sin verificar)". Skills útiles en el entorno: `multicharts-powerlanguage:pinescript-core`, `pinescript-builtins`.

## Conceptos clave
- **Repintado** (causas): barras en tiempo real con HLC fluido (sólo open fijo); valores no confirmados de `request.security` en barras real-time; `lookahead_on` sin offset filtra futuro en histórico; también `varip`, `timenow`, `barstate.isnew`, `calc_on_every_tick=true`, `request.security` en timeframes menores, pivotes pintados en el pasado, dependencia del dataset (p.ej. `ta.ema`) [doc].
- Patrones seguros: `ta.crossover(close, ma) and barstate.isconfirmed`; valores `[1]`; comparar `open` con `ma[1]`; wrapper HTF `request.security(sym, tf, expr[1], lookahead=barmerge.lookahead_on)` (tuplas no aceptadas: usar UDT); `request.security_lower_tf()` para menores [doc].
- `request.security(symbol, timeframe, expression, gaps, lookahead, ignore_invalid_symbol, currency, calc_bars_count)`; default `lookahead_off`. Lookahead on aceptable sólo con offset histórico dentro de la expresión (`hl2[1]`), mismo timeframe que el gráfico, o timeframes intrabarra. `gaps_on` da `na` donde no está confirmado. Máx 40 llamadas `request.*` únicas (64 Ultimate) [doc].
- **Motor de estrategia**: broker emulator con datos del gráfico únicamente. Órdenes en barras históricas llenan tras el cierre de barra; market llena en el siguiente tick. Si open está más cerca de high que de low, camino O-H-L-C; si no, O-L-H-C. Sin gaps dentro de barra; si el precio cruza un nivel en el gap entre barras, fill al open siguiente [doc].
- `use_bar_magnifier=true` (Premium/Ultimate) usa datos de timeframe menor para fills; tope 200 000 barras LTF (barras tempranas pueden carecer de cobertura) [doc].
- Ajustes de ejecución (default false): `calc_on_every_tick`, `calc_on_order_fills`, `calc_on_every_history_tick`, `process_orders_on_close` (default: fill en open siguiente). Por defecto una ejecución por barra cerrada y retraso de un tick en órdenes nuevas. `strategy.close()/close_all()` son market; `immediately` quita el retraso. `strategy.exit()` sin `from_entry` sigue generando salidas para entradas posteriores [doc].
- Costes: sin `commission_*` no hay comisión; slippage default 0 ticks; `margin_long/short` default 100; margin call liquida 4x el cover calculado; margen < 0.2 % irreal. Hasta 9 000 trades retenidos (`strategy.closedtrades.*` -> `na` para los recortados; `closedtrades.first_index`); Deep Backtesting conserva todos pero sólo cambia el rango del reporte. Heikin Ashi/Renko dan resultados irreales [doc].
- Conflicto de fuentes: una extracción mencionó "comisión por defecto 1 %"; otra dice sin comisión si no se especifica. El 1 % parece ser el ejemplo de docs (`commission_value = 1`), no un default. Confirmar antes de afirmar.
- `pyramiding` default 1; `strategy.entry()` revierte posición contraria automáticamente; `strategy.order()` netea e ignora pyramiding [doc]. Comandos `strategy.risk.*` cancelan pendientes y cierran al violarse [doc].
- **v5 -> v6** [doc]: `request.*` dinámicos por defecto (`dynamic_requests=false` restaura v5); bool ya no puede ser `na` (`na()/nz()/fixnan()` rechazan bool; sin cast implícito numérico->bool); `and/or` perezosos (un `ta.*` en el 2º operando puede saltar barras: calcular en scope global); división `const int` da fracciones (5/2 = 2.5); margen default 100 (poner 0 para v5); >9000 órdenes se recortan sin error; `strategy.exit()` usa lo que se alcance primero entre absoluto (`limit/stop`) y relativo (`profit/loss`) (v5: absoluto prevalece); `when` eliminado.

## Checklist de revisión (bug -> por qué -> fix)
1. Falta `//@version=6` o port v5->v6 sin revisar -> comportamiento cambiado -> revisar `when=`, bool/`na`, `and/or` perezosos, división entera, margen, `strategy.exit` mixto.
2. `request.security(..., lookahead=barmerge.lookahead_on)` sin `[1]` dentro de la expresión -> filtra futuro HTF -> `request.security(syminfo.tickerid, "D", close[1], lookahead=barmerge.lookahead_on)`. El `[1]` por fuera de la llamada NO es equivalente; con `lookahead_off` en real-time igualmente repinta (sin verificar).
3. Entrada con `close` vivo + `calc_on_every_tick=true` -> repinta/sobre-opera en real mientras el histórico muestra una vez por barra -> `barstate.isconfirmed` o defaults.
4. `process_orders_on_close=true` -> fill al cierre de la barra de señal (el cierre sólo se conoce al cerrar) -> optimista; exigir justificación. Igual `calc_on_order_fills` y `calc_on_every_history_tick`.
5. Defaults de coste cero -> PF inflado -> fijar `commission_type/commission_value`, `slippage`, `initial_capital`, `default_qty_type/value` explícitos; revisar `margin_long/short`.
6. Stop y target ajustados en la misma barra -> resultado depende del camino O-H-L-C asumido -> `use_bar_magnifier=true` si disponible (tope 200k LTF).
7. Bucle sobre `strategy.closedtrades.*` con > 9000 trades -> `na` en recortados -> usar `first_index`; Deep Backtesting para lista completa.
8. `strategy.order` usado como entrada normal / `pyramiding>1` accidental / mismo ID de entrada modificado en silencio -> usar `entry` para lógica long/short normal.
9. `strategy.exit` sin `from_entry` afecta entradas posteriores; mezclar con `strategy.close` retrasa un tick -> `from_entry` explícito, `immediately=true` si se necesita.
10. Heikin Ashi/Renko en estrategia -> irreal -> velas estándar.
11. `ta.pivothigh/low` operados en la barra pivote (o con `offset` hacia atrás) -> look-ahead (confirman `rightbars` después) -> ordenar en la barra de confirmación [bg].
12. > 40 `request.*` únicos -> falla (64 Ultimate); requests dinámicos v6 pueden enmascarar cambios de símbolo por barra.

## Backtest vs live
- Histórico: una ejecución por barra cerrada, fills por heurística OHLC; real-time: barras fluidas, `request.security` revisable, ejecución por tick si `calc_on_every_tick`.
- Defaults: 0 comisión, 0 slippage, margen 100 -> backtest sin fricción.
- Camino intrabarra asumido (O-H-L-C u O-L-H-C), sin gaps intrabarra; en live la secuencia real puede ser distinta.
- Señales seguras llegan más tarde por diseño (confirmación).
- Límite de 9 000 trades afecta lista/código, no la pestaña de métricas.

## Fuentes
- https://www.tradingview.com/pine-script-docs/concepts/repainting/
- https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/
- https://www.tradingview.com/pine-script-docs/concepts/strategies/
- https://www.tradingview.com/pine-script-docs/migration-guides/to-pine-version-6/
- Huecos: comisión default (conflicto), barras máx por plan, `max_bars_back`, `strategy.cancel`/modificación de órdenes, trailing de `strategy.exit`, `close_entries_rule`, default de lookahead en v6 (docs dicen `lookahead_off`), disponibilidad de Bar Magnifier por plan.
