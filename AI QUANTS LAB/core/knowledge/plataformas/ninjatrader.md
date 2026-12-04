# NinjaTrader 8 (NinjaScript)

Procedencia: **[doc]** = leído en página oficial NT8; **(sin verificar)** = conocimiento de entrenamiento/foro. Las páginas OnStateChange, fill-resolution y ATM no se pudieron recuperar (404/vacías).

## Conceptos clave
- **Ciclo de estados**: SetDefaults -> Configure -> DataLoaded -> Historical -> Transition -> Realtime -> Terminated.
- `AddDataSeries` sólo en `State.Configure` con argumentos fijos (hardcoded); Instrument/Bars/inputs no son fiables ahí [doc]. Un indicador hospedado ignora sus propios AddDataSeries: el host debe añadir la misma serie [doc].
- `Calculate` sólo en SetDefaults/Configure; scripts embebidos heredan el del padre (poner el máximo requerido) [doc]. Modos: OnBarClose (default), OnEachTick, OnPriceChange (pierde updates de volumen al mismo precio) [doc].
- **Histórico**: sólo OHLCV por barra, sin ticks -> `OnBarUpdate` corre sólo al cierre de barra aunque sea OnEachTick, salvo Tick Replay o multi-timeframe [doc].
- `CurrentBars[i]` = -1 hasta que cada serie procesa su primera barra; chequear TODAS las series contra `BarsRequiredToTrade` al inicio de OnBarUpdate [doc].
- Multi-serie: `OnBarUpdate` se dispara por cada Bars object -> filtrar `BarsInProgress`; `Close[0]` es de la serie llamante, usar `Closes[i][0]` para otras; órdenes se ejecutan en el contexto del Bars llamante (overload con índice para otro instrumento) [doc]. Históricamente se procesa por timestamp con la primaria primero [doc]. Barras no cerradas hasta el primer tick de la siguiente (en límites de sesión puede traer datos de la siguiente sesión) [doc].
- **Managed**: `SetStopLoss/ProfitTarget/TrailStop` desde OnStateChange, crean órdenes OCO que se envían al llenarse la entrada [doc]. `EntriesPerDirection`, `EntryHandling`. Nombres de señal de entrada únicos o la entrada se ignora; exit sin nombre cierra toda la posición [doc]. Las reglas de manejo interno ignoran órdenes en conflicto y sólo loguean la primera violación en Control Center Log [doc].
- Eventos: enviar stops/targets desde `OnExecutionUpdate` (no OnOrderUpdate), tras OnOrderUpdate y con Position ya actualizada [doc]. Parciales: acumular cantidad llenada, dimensionar salidas a lo llenado, `ChangeOrder()` en vez de duplicar, precio medio desde fills [doc]. Rithmic/IB: orden de eventos no garantizado con fills simultáneos; `execution.Order` puede estar obsoleto en parciales (identificar por `execution.Name`) [doc].

## Checklist de revisión (bug -> por qué -> fix)
1. `AddDataSeries` fuera de Configure o con variables -> carga dinámica falla/no fiable -> `State.Configure`, argumentos fijos.
2. Indicadores instanciados en `OnBarUpdate`/SetDefaults -> se recrean o Bars no existe -> instanciar en `State.DataLoaded` (sin verificar).
3. Falta guard `BarsInProgress` -> la lógica corre 2-3 veces por barra -> `if (BarsInProgress != 0) return;`.
4. `if (CurrentBar < N) return;` sólo sobre la primaria en multi-serie -> series secundarias sin datos -> `if (CurrentBars[0] < BarsRequiredToTrade || CurrentBars[1] < BarsRequiredToTrade) return;` (sin verificar).
5. `Close[0]` tratado como final bajo OnEachTick -> es precio vivo, repinta -> usar `IsFirstTickOfBar` para lógica una-vez-por-barra o `Calculate.OnBarClose` (sin verificar).
6. Estrategia OnEachTick backtesteada sin Tick Replay -> en histórico se comporta como OnBarClose -> activar Tick Replay o serie de 1 tick.
7. Nombre de señal reutilizado en scale-in -> entrada ignorada en silencio -> nombres únicos por entrada.
8. `ExitLong` manual mientras hay una orden Set activa + entrada contraria pendiente -> salida ignorada -> cancelar/reordenar o gestionar todo en unmanaged.
9. Stops enviados en `OnOrderUpdate` estado Submitted -> carreras, Position no actualizada -> enviar en `OnExecutionUpdate`.
10. `IsUnmanaged=true` sin OCO ni seguimiento de cantidades ni cancelación de huérfanas -> posiciones/órdenes huérfanas -> gestionar manualmente OCO y cantidades (sin verificar).
11. Leer `Position` justo tras `EnterLong` en el mismo OnBarUpdate -> aún no actualizada (sin verificar) -> reaccionar en OnExecutionUpdate.
12. Órdenes enviadas desde serie gruesa cuando se necesita granularidad fina -> fills de backtest retrasados; con OnBarClose las órdenes desde OnOrderUpdate/OnExecutionUpdate llenan en la siguiente barra de la serie actual antes de que corran series finas -> enviar desde la serie más granular [doc].
13. Salidas de fin de sesión (TIF Day, `IsExitOnSessionCloseStrategy`) sólo cubren el primer contexto Bars de un instrumento; otros contextos las eluden [doc].
Plantilla (sin verificar):
```csharp
protected override void OnStateChange(){
  if(State==State.SetDefaults){ Calculate=Calculate.OnBarClose; EntriesPerDirection=1;
     IsExitOnSessionCloseStrategy=true; ExitOnSessionCloseSeconds=30; BarsRequiredToTrade=20; }
  else if(State==State.Configure){ AddDataSeries(BarsPeriodType.Minute,15); SetStopLoss("L",CalculationMode.Ticks,20,false); }
  else if(State==State.DataLoaded){ sma=SMA(20); }
  else if(State==State.Realtime){ /* reset flags, reconciliar Position/Orders */ }
}
protected override void OnExecutionUpdate(Execution e,string id,double px,int qty,MarketPosition mp,string oid,DateTime t){
  if(e.Order!=null && e.Order.Name=="L" && e.Order.OrderState==OrderState.Filled){
     ExitLongStopMarket(0,true,e.Order.Filled,px-20*TickSize,"SL","L");
     ExitLongLimit(0,true,e.Order.Filled,px+40*TickSize,"TP","L"); } }
```

## Backtest vs live
- Fills históricos simulados desde OHLC de la barra y precio de la orden; live/Playback dependen de datos de mercado, volumen y slippage; volumen y slippage no aparecen en backtest [foro NT 1122732, nivel extracto].
- Tick Replay y High Order Fill Resolution NO se combinan: los fills siguen simulados con barras virtuales como en Standard; workaround: añadir serie de 1 tick y enviar órdenes a ella [foro NT 1217722, extracto]. Ejemplo intrabarra: SampleIntrabarBacktest [foro 1086975].
- Playback: `OnExecutionUpdate` puede dispararse en medio de `OnBarUpdate`, antes que en live; Sim101 añade retardo aleatorio [doc].
- Histórico vs real: con OnEachTick/OnPriceChange en real se ve la barra HTF aún formándose, en histórico OnBarClose sólo la última cerrada -> lógica distinta tras recargar [doc].
- Lista backtest != live (parcialmente sin verificar): OnEachTick sin Tick Replay; slippage/comisión cero en Analyzer; límites llenados al tocar sin cola; ambigüedad stop vs target en la misma barra; diferencias de proveedor/sesión/zona horaria; estado obsoleto en transición Historical->Realtime; rollover/contratos continuos; optimizador sin walk-forward; orden multi-serie; settings de cierre de sesión.
- Exigir: slippage y comisión en Strategy Analyzer, resolución de fill intrabarra (High o serie 1 tick) cuando importen stop/target en la misma barra, y walk-forward antes de confiar en una optimización.
- En real con varias series del mismo instrumento, `OnBarUpdate` sólo corre en ticks dentro del horario de todas las series [doc].
- Debug: `TraceOrders=true` (sin verificar).

## Fuentes
- https://static.ninjatrader.com/support/helpGuides/nt8/multi-time_frame__instruments.htm
- https://static.ninjatrader.com/support/helpGuides/nt8/calculate.htm
- https://static.ninjatrader.com/support/helpGuides/nt8/managed_approach.htm
- https://static.ninjatrader.com/support/helpGuides/nt8/onexecutionupdate.htm
- https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/1122732-discrepancy-between-backtesting-and-playback
- https://forum.ninjatrader.com/forum/ninjatrader-8/add-on-development/1217722-huge-difference-between-backtesting-tick-replay-and-high-order-fill-resolution
- https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/106295-tick-replay-backtest-and-order-fill
- https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/1086975-tick-replay-order-fill-resolution-high-and-intrabar-granular-fill?p=1086994
