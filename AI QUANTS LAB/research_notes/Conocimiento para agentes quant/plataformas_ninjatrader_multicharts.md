# Coding pitfalls and correct practices: NinjaTrader 8 (NinjaScript) and MultiCharts (PowerLanguage)

Research limits: only some official pages were fetchable. NT8 help pages readable at static.ninjatrader.com: calculate, managed_approach, onexecutionupdate, multi-time_frame__instruments. The OnStateChange, fill-resolution and ATM pages were 404 or empty. The MultiCharts wiki returned 403 or was unreachable, so MultiCharts findings come from search excerpts and forum threads. Items marked "(training knowledge, unverified)" are NOT sourced; treat them as heuristics.

## NinjaTrader 8: State lifecycle, where to add data series and indicators

### Takeaway
AddDataSeries belongs only in State.Configure with hardcoded arguments. Calculate and the Set* order methods are configured in SetDefaults/Configure. Historical vs Realtime processing differences are the main source of review findings.

### Cited Findings
- AddDataSeries: call only from OnStateChange() in State.Configure, with hardcoded arguments; Instrument, Bars or user-input values may not be reliable at that stage and dynamic loading can fail — [NT8 multi-series](https://static.ninjatrader.com/support/helpGuides/nt8/multi-time_frame__instruments.htm)
- A hosted indicator's own AddDataSeries calls are ignored. The host strategy or indicator must add the same series in its own Configure, otherwise an error is logged — [NT8 multi-series](https://static.ninjatrader.com/support/helpGuides/nt8/multi-time_frame__instruments.htm)
- Calculate may be set only in OnStateChange() during State.SetDefaults or State.Configure. Embedded scripts inherit the parent's Calculate, so set the parent to the highest setting any child needs — [NT8 Calculate](https://static.ninjatrader.com/support/helpGuides/nt8/calculate.htm)
- SetStopLoss, SetProfitTarget, SetTrailStop and SetParabolicStop are documented as called from OnStateChange(). They submit live working exit orders when an entry fills — [NT8 managed approach](https://static.ninjatrader.com/support/helpGuides/nt8/managed_approach.htm)

### Inferences
- Template for review (training knowledge, unverified):
```csharp
protected override void OnStateChange(){
  if(State==State.SetDefaults){ Calculate=Calculate.OnBarClose; EntriesPerDirection=1;
     EntryHandling=EntryHandling.AllEntries; IsExitOnSessionCloseStrategy=true; ExitOnSessionCloseSeconds=30;
     BarsRequiredToTrade=20; /* user inputs here */ }
  else if(State==State.Configure){ AddDataSeries(BarsPeriodType.Minute,15); SetStopLoss("L",CalculationMode.Ticks,20,false); }
  else if(State==State.DataLoaded){ sma=SMA(20); /* instantiate indicators/Series<double> here */ }
  else if(State==State.Realtime){ /* transition: reset flags, reconcile Position/Orders */ }
}
```
- Reviewer flags: AddDataSeries outside Configure or with variable arguments; indicators instantiated in OnBarUpdate or SetDefaults instead of DataLoaded; AddDataSeries inside a hosted indicator; Calculate assigned outside SetDefaults/Configure.
- Heuristics (unverified): do not use Instrument/Bars in SetDefaults; State.Terminated should unsubscribe events and timers; stale order references from historical processing on the Realtime transition.

### Gaps
- The official OnStateChange help page could not be fetched, so the per-state do/don't list is not source-confirmed.

## NinjaTrader 8: Calculate modes, backtest vs realtime, Tick Replay, bar index semantics

### Takeaway
State.Historical runs OnBarUpdate only at bar close regardless of Calculate, unless Tick Replay is on. OnEachTick logic therefore behaves differently in backtest and live.

### Cited Findings
- Calculate modes: OnBarClose (default, once at bar close), OnEachTick (every tick), OnPriceChange (only on price change) — [NT8 Calculate](https://static.ninjatrader.com/support/helpGuides/nt8/calculate.htm)
- OnPriceChange can miss volume updates at the same price; do not use it if the script relies on volume — same source
- Historical data holds only OHLCV and time per bar, not ticks, so Historical runs OnBarUpdate only at bar close even with OnEachTick/OnPriceChange. For intrabar data in backtest use Tick Replay or a multi-time-frame script — same source
- Enable Tick Replay to get the same processing sequence in historical and real-time; it uses more PC resources — [NT8 multi-series](https://static.ninjatrader.com/support/helpGuides/nt8/multi-time_frame__instruments.htm)
- CurrentBars is -1 until every series has processed its first bar. Check every series against BarsRequiredToPlot (indicators) or BarsRequiredToTrade (strategies) at the top of OnBarUpdate() — same source
- Playback connection: OnExecutionUpdate() can fire in the middle of OnBarUpdate(), earlier than live. Sim101 adds a random delay to execution events — [NT8 OnExecutionUpdate](https://static.ninjatrader.com/support/helpGuides/nt8/onexecutionupdate.htm)
- NinjaTrader support (forum): a strategy run real-time (Live, Playback) produces different results than the backtest; volume and slippage do not appear in historical backtests — [NT forum 1122732](https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/1122732-discrepancy-between-backtesting-and-playback) (search-excerpt level)

### Inferences
- Reviewer flags: `if (CurrentBar < N) return;` checked only for the primary series in multi-series code; `Close[0]` treated as final under OnEachTick (it is the live price and repaints); OnEachTick strategies backtested without Tick Replay (effectively OnBarClose).
- Correct pattern (unverified): `if (BarsInProgress != 0) return; if (CurrentBars[0] < BarsRequiredToTrade || CurrentBars[1] < BarsRequiredToTrade) return;` and use `IsFirstTickOfBar` for once-per-bar logic under OnEachTick.

### Gaps
- Official pages for BarsRequiredToTrade and IsFirstTickOfBar were not fetched.

## NinjaTrader 8: Multi-series (BarsInProgress, AddDataSeries) pitfalls

### Takeaway
OnBarUpdate fires per series, order methods bind to the calling series' context, and historical vs real-time ordering and the higher-time-frame view differ.

### Cited Findings
(all from [NT8 multi-series](https://static.ninjatrader.com/support/helpGuides/nt8/multi-time_frame__instruments.htm))
- OnBarUpdate() fires for every Bars object, so check BarsInProgress. Close[0] refers to the calling series. Use Closes[index][0] for others.
- Order methods run in the context of the calling Bars object. For another instrument use the overload taking a BarsInProgress index. Advanced orders without an index go to the series currently updating; on a higher time frame this can delay backtest fills.
- Historical bars are processed by timestamp with the primary first; secondary values are available only after the primary has processed the same timestamp.
- Historical processing order may differ from real-time order. Under OnEachTick/OnPriceChange real time exposes the still-forming higher-time-frame bar, while historical with OnBarClose shows only the last closed bar, so logic can differ after a reload.
- Bars are not considered closed until the first tick of the next bar arrives; at session boundaries this can pull in next-session data.
- With OnBarClose backtests, orders submitted from OnOrderUpdate/OnExecutionUpdate fill against the next bar of the current series before finer series run; submit orders from the most granular series.
- End-of-session exits (TIF Day, IsExitOnSessionCloseStrategy) and Set-method handling should target only the first Bars context for an instrument; other contexts for the same instrument can bypass them.
- In real time with multiple series on one instrument, OnBarUpdate only runs for ticks inside the trading hours of all added series.

### Inferences
- Reviewer flags: missing BarsInProgress guard (logic runs 2-3 times per bar); `Close[0]` from the wrong series; secondary-series levels used without ensuring the bar is closed (historical vs realtime mismatch); orders placed from a coarser series when finer fill granularity is needed.

### Gaps
- No source on AddDataSeries with different session templates/Trading Hours per series.

## NinjaTrader 8: Order handling (Managed vs Unmanaged, signal names, Set* timing, order events)

### Takeaway
Managed approach has internal conflict rules that silently ignore orders; unique signal names are mandatory; stops/targets should be driven from OnExecutionUpdate, handling partial fills.

### Cited Findings
(managed items from [NT8 managed approach](https://static.ninjatrader.com/support/helpGuides/nt8/managed_approach.htm))
- Set methods create OCO-linked stop/target/trail orders; filling one cancels the others.
- "Stop & target submission": ByStrategyPosition (one order resized as fills arrive; commission charged once per order) vs PerEntryExecution (an order per partial fill; commissions can add up).
- EntriesPerDirection is the maximum entries per direction; EntryHandling decides whether the limit applies across all entries or per signal name.
- Entry signal names must be unique or the entry is ignored. An exit with no signal name exits the entire position; exits can target a signal name.
- Internal order handling rules apply per signal name, do not cover market exits (ExitLong/ExitShort), and violations are logged to the Control Center Log (only the first violating order).
- Entries are ignored when: a position is open and a non-market exit or Set order is active in the opposite direction; flat with an active entry limit that would open the opposite direction; two or more reversing entries are submitted together (the second is ignored); signal name not unique.
- Exits are ignored when a position is open and an opposite-direction entry order is active, or when a Set order is active. Set methods are ignored under analogous conflicting conditions.

(events from [NT8 OnExecutionUpdate](https://static.ninjatrader.com/support/helpGuides/nt8/onexecutionupdate.htm))
- Submit stop/target from OnExecutionUpdate() instead of OnOrderUpdate(); OnExecutionUpdate is typically called after OnOrderUpdate and the Position object is already updated.
- Partial fills: track cumulative filled quantity, size exits to the filled quantity, use ChangeOrder() to resize rather than duplicating, compute average entry from fill prices.
- Rithmic and Interactive Brokers: event sequence is not guaranteed with simultaneous fills and execution.Order may be stale during partial fills (identify by execution.Name).

### Inferences
- Snippet (unverified):
```csharp
protected override void OnExecutionUpdate(Execution e,string id,double px,int qty,MarketPosition mp,string oid,DateTime t){
  if(e.Order!=null && e.Order.Name=="L" && e.Order.OrderState==OrderState.Filled){
     ExitLongStopMarket(0,true,e.Order.Filled,px-20*TickSize,"SL","L");
     ExitLongLimit(0,true,e.Order.Filled,px+40*TickSize,"TP","L"); } }
```
- Reviewer flags: reused signal names for scale-in (silently ignored); manual ExitLong while a Set order is active with an opposing entry pending; stops submitted in OnOrderUpdate on Submitted state; unmanaged mode (IsUnmanaged=true) without OCO linking, quantity tracking, or cancelling orphan orders; reading Position immediately after EnterLong in the same OnBarUpdate (not yet updated; unverified). Use TraceOrders=true when debugging (unverified).

### Gaps
- Official Unmanaged-approach, IsExitOnSessionCloseStrategy, Strategy Analyzer optimizer/walk-forward, commission, slippage, session-template and time-zone pages were not fetched; those topics are unsourced here.

## NinjaTrader 8: Historical fill processing, fill resolution, Tick Replay, backtest vs live

### Takeaway
Historical fills are simulated from bar OHLC and the order price; High fill resolution and Tick Replay do not combine as many expect; live fills depend on queue, volume and slippage.

### Cited Findings
- A NinjaTrader staff reply states Tick Replay and High Order Fill Resolution do not work together: fills are still simulated with virtual bars as with Standard; the workaround is adding a 1-tick series and submitting orders to it — [NT forum 1217722](https://forum.ninjatrader.com/forum/ninjatrader-8/add-on-development/1217722-huge-difference-between-backtesting-tick-replay-and-high-order-fill-resolution) (forum, search-excerpt level)
- Historical fill price is based on bar OHLC and the order price; live/Playback fills depend on market data and volume — [NT forum 106295](https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/106295-tick-replay-backtest-and-order-fill) (user summary in excerpt)
- Moderators point to the SampleIntrabarBacktest example for intrabar granular fills — [NT forum 1086975](https://forum.ninjatrader.com/forum/ninjatrader-8/strategy-development/1086975-tick-replay-order-fill-resolution-high-and-intrabar-granular-fill?p=1086994)

### Inferences
- Backtest != live checklist (partly unverified): (1) OnEachTick logic backtested without Tick Replay; (2) zero slippage/commission in Analyzer; (3) limit orders filled on touch with no queue position; (4) stop vs target ambiguity within a bar under Standard resolution; (5) data provider differences and session template/time zone differences; (6) stale state on Historical to Realtime transition; (7) rollover/continuous contracts; (8) optimizer overfitting without walk-forward; (9) multi-series ordering; (10) session-close exit settings.
- Reviewer should require: slippage and commission set in the Strategy Analyzer, intrabar fill resolution (High or a 1-tick series) when same-bar stop/target hits matter, and walk-forward before trusting an optimization.

### Gaps
- Official "Understanding Historical Fill Processing" page (404 at tried URLs) was not retrieved; the exact Standard vs High rules are training knowledge, unverified.

## MultiCharts (PowerLanguage): IOG, order semantics, Bar Magnifier, MaxBarsBack

### Takeaway
Without IOG, MultiCharts calculates once per bar close and next-bar orders fill inside the next bar under an intrabar price-movement assumption. With IOG, backtests calculate at most 4 points per bar unless Bar Magnifier supplies finer data. IOG is a static per-signal setting.

### Cited Findings
- Backtest with IOG is limited to four calculations per bar (Open, High, Low, Close); Bar Magnifier with IOG allows calculation at every point where detailed data exists; in real time the strategy calculates on every tick — [MultiCharts wiki: IOG and Bar Magnifier](https://www.multicharts.com/trading-software/index.php/Intra-Bar_Order_Generation,_Bar_Magnifier_on_Non-Standard_Chart_Types) (search excerpt; direct fetch 403)
- Without IOG, an order can fill at any price satisfying its conditions (per price step) within the next bar, under the intra-bar price movement assumption — same excerpt
- A moderator: with IOG on, "next bar" effectively becomes the next tick; IOG is static for a signal and cannot be changed on the fly — [MultiCharts forum](https://www.multicharts.com/discussion/viewtopic.php?p=97420) (search excerpt)
- A forum post says IOG was designed for market orders and limit orders have had some success with it — [MultiCharts forum](https://www.multicharts.com/discussion/viewtopic.php?p=111646&view=show) (excerpt)
- MaxBarsBack applies to both data1 and data2 (not separately); no calculation until it is satisfied on data2; indicators have Auto-Detect, strategies do not (default 50); Auto-Detect does not inspect the code for the exact bars needed — [MultiCharts forum](https://www.multicharts.com/discussion/viewtopic.php?p=129017&view=show), [thread 13668](https://www.multicharts.com/discussion/viewtopic.php?p=13668) (2018-era excerpts)
- Wiki page on signal calculation: https://www.multicharts.com/trading-software/index.php/How_Signals_are_Calculated (not readable, 403)

### Inferences (partly training knowledge, unverified)
- Reviewer flags: "this bar on close" orders with IOG off (fill at signal-bar close; fine in backtest but the close is unknown until it prints); reading data2 higher-timeframe values of a not-yet-closed bar (look-ahead; reference the previous data2 bar or confirm via Date/Time comparison); "next bar at market" is the honest default in bar-close mode; next-bar stop/limit levels must come from closed data.
- Also: signal-name uniqueness compile rule; MaxBarsBack lower than the deepest `[N]` reference; slippage/commission configured in strategy Properties, not code; Portfolio Trader aggregates per-symbol signals with capital/size settings; session mismatch between data1 and data2 creating gaps.

### Gaps
- No official content retrieved on Portfolio Trader, slippage/commission, session settings, or the `[IntrabarOrderGeneration = true]` attribute syntax. The `multicharts-powerlanguage` skills in the environment (powerlanguage-syntax, multicharts-fundamentals) may cover syntax and compile rules and should be consulted.
- Forum excerpts were not verified against full page text and may be stale (2014-2020).
