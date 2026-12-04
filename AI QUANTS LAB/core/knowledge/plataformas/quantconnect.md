# QuantConnect LEAN (Python y C#)

Procedencia: **[doc]** = leído en la página citada; **[bg]** = fondo no verificado -> "(sin verificar)". Páginas de consolidators, Object Store, time zones y optimización devolvieron 404: poco cubiertas. Fecha 2026-12-01.

## Conceptos clave
- LEAN hace stream de datos en orden temporal; no muestra precios más allá del frontier de tiempo. `initialize` primero; en live luego carga holdings y órdenes abiertas. Time slice ~25 pasos: eventos programados, fills de órdenes no-market, splits, margin calls, settlement, dividendos, consolidadores, `on_data`, universe selection, luego Alpha/Portfolio/Risk/Execution. Cada slice hasta 10 min salvo `train` [doc].
- Scheduled events (`self.schedule.on(date_rules..., time_rules..., handler)`) corren ANTES de consolidadores y `on_data`: un `RollingWindow` actualizado ahí aún no tiene la última barra. En backtest corren dentro del bucle principal (evento 2:00 puede correr a 9:31); live, reloj real. Reglas market-relative no funcionan en Cripto/custom data. Pasar el método sin paréntesis. Timeout 10 min. Barra live puede llegar tarde [doc].
- Normalización por defecto en equity US: ajustada por splits y dividendos; modos `Raw, Adjusted, SplitAdjusted, TotalReturn, ScaledRaw` (`SCALED_RAW` sólo en history). Fill-forward on por defecto; extended hours off; resolución default Minute; Hour/Daily sólo TradeBar; margen backtest 2x, cash sin leverage [doc].
- Warm-up: `set_warm_up(100)` (barras), `set_warm_up(100, Resolution.DAILY)`, `set_warm_up(timedelta(7))` (días naturales; sin datos en periodos no-mercado); resolución de warm-up <= la menor de indicadores/consolidadores; no se opera en warm-up; `is_warming_up`, `on_warmup_finished` [doc].
- `set_brokerage_model(BrokerageName.X, AccountType.Y)` en `initialize`; sobrescribe modelos de seguridad. LEAN NO infiere el tipo de cuenta live: sin `AccountType.CASH` no se aplican restricciones de cash. Fill/fee/slippage personalizables [doc].
- Fills por defecto: `DefaultBrokerageModel` para equity/futuros, `ImmediateFillModel` para otras clases (el más idealizado); modelos prebuilt asumen fills completos (parciales sólo con modelo custom). Market orders con datos obsoletos: tick llena con warning; second/minute esperan si el último dato tiene > 1 barra; hour/daily esperan siguiente barra (`SUBMITTED`; `stale_price_time_span`) [doc].
- Universo fundamental: incluye delistados ("libre de survivorship"), excluye ETFs/ADRs/OTC; `has_fundamental_data`; diario por defecto (`universe_settings.schedule`); live ~7-8 AM ET; no llamar `add_equity` en el filtro; ~5 MB RAM por activo; filtrar NaN antes de ordenar; estado en dict por Symbol (no atributos en `Fundamental`) [doc].
- Naming: Python snake_case (`initialize`, `on_data`, `add_equity`), C# PascalCase [bg].

## Checklist de revisión (bug -> por qué -> fix)
1. `initialize` sin fechas/cash/brokerage model/`AccountType`/warm-up/schedules -> backtest idealizado -> `self.set_brokerage_model(BrokerageName.INTERACTIVE_BROKERS_BROKERAGE, AccountType.MARGIN)` y declarar todo.
2. `data[symbol]` sin guarda -> None/KeyError si no hay barra en el slice (fill-forward off, ilíquido, delistado) -> `if not data.contains_key(symbol): return` / `data.bars.get(...)` [bg API]; no operar con `self.securities[s].price` obsoleto.
3. Warm-up ausente o menor que el indicador más largo -> indicador no listo -> `set_warm_up` suficiente, `if self.is_warming_up: return`, comprobar `indicator.is_ready`; warm-up timedelta en fin de semana da menos barras.
4. `history(...)[-1]` usado como "valor previo" -> history que termina ahora ya incluye la última barra, off-by-one (look-ahead leve) -> indexar `[-2]` o pedir hasta la barra anterior.
5. Estado actualizado en `on_data` leído en scheduled event -> un paso atrasado (stale, no futuro) -> ordenar el flujo o actualizar en el evento.
6. Barras diarias operadas intradía -> fills obsoletos (docs lo advierten) -> usar resolución acorde; no emular timing intradía con consolidación DAILY.
7. Alt/fundamental custom sin `end_time` correcto -> fuga de futuro [bg] -> timestamp de disponibilidad real.
8. Precios ajustados para sizing o umbrales absolutos ("price > $10") -> series re-basadas -> usar `Raw` para ejecución y reglas de precio; ajustado para indicadores. Futuros: fijar `data_mapping_mode`/`data_normalization_mode`/`contract_depth_offset` deliberadamente [bg].
9. Cuenta cash no declarada -> sin settlement ni 1x leverage en backtest -> `AccountType.CASH`.
10. Daily con fill asumido al close de la barra -> irreal -> exigir modelos de fee/slippage explícitos.
11. Universe: selección impura o `add_equity` dentro del filtro -> suscripciones duplicadas -> devolver Symbols; filtros dollar-volume/precio + `has_fundamental_data`; `on_securities_changed` liquida removidos y elimina indicadores/consolidadores (práctica estándar [bg]); no hardcodear constituyentes de hoy (survivorship).
12. Consolidadores no registrados/eliminados -> fugas de memoria, datos mezclados -> `self.subscription_manager.add_consolidator`/`self.register_indicator`; removerlos al salir el valor [bg].
13. Husos horarios: asumir UTC/local en schedules o custom data -> `time_rules.at(h,m,s,tz)`; zona del algoritmo default (New York [bg], `set_time_zone`).
14. Object Store `read` sin `contains_key` -> error; rutas/límites difieren backtest vs live [bg].
15. Optimización: parámetros vía `self.get_parameter("name", default)` con conversión de tipo; muchas combinaciones = multiple testing; LEAN no trae walk-forward en el optimizador cloud -> OOS con rangos de fechas separados [bg, re-verificar].
16. Trabajo pesado en `on_data`/eventos -> timeout 10 min/slice -> `train` para ajustar modelos.

## Backtest vs live
- Backtest por defecto idealizado (fills completos, slippage 0, fees por defecto IB [bg]); live: mercado real, partial fills, latencia.
- Scheduled events: backtest en el bucle, live en reloj real; barra live puede llegar tarde (precio de las 10:00 puede ser el de la barra previa).
- Selección de universo live ~7-8 AM ET.
- Live carga holdings/órdenes existentes tras `initialize`; warm-up en live avanza rápido por datos previos.
- Default fee/slippage y regla de precio de fill de market en equity: no confirmados en página [doc huecos].

## Fuentes
- https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/algorithm-engine
- https://www.quantconnect.com/docs/v2/writing-algorithms/scheduled-events
- https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/us-equity/requesting-data
- https://www.quantconnect.com/docs/v2/writing-algorithms/historical-data/warm-up-periods
- https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/brokerages/key-concepts
- https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/key-concepts
- https://www.quantconnect.com/docs/v2/writing-algorithms/universes/equity/fundamental-universes
- Huecos: consolidators, Object Store, time zones, optimization/walk-forward (404); issues de GitHub LEAN no buscadas.
