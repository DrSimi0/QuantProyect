# Alpaca (alpaca-py)

Fecha de investigación 2026-12-01. **[doc]** = leído en la página citada; **[bg]** = conocimiento de fondo NO verificado (verificar antes de afirmar) -> tratar como "(sin verificar)".

## Conceptos clave
- `TradingClient(key, secret, paper=True)` obligatorio para paper; keys de cuenta paper; varios ejemplos de docs omiten `paper=True`: ponerlo explícito. `TradingStream` toma el mismo flag [doc]. Base paper `https://paper-api.alpaca.markets`; spec igual que live [doc].
- Trade-updates WS: paper `wss://paper-api.alpaca.markets/stream`, live `wss://api.alpaca.markets/stream`; `auth` antes de `listen` (si no, `unauthorized`); stream paper usa frames binarios; en error el server envía `error` y cierra. Eventos: `new, fill, partial_fill, canceled, expired, rejected` [doc].
- TIF: `day` (tras cierre queda para la siguiente sesión), `gtc` (auto-cancel a los 90 días), `ioc`, `fok`, `opg`/`cls` (subasta; rechazadas si se envían tras 9:28 ET opg / 15:50 ET cls). Cripto sólo `gtc` e `ioc` [doc].
- Extended hours: `extended_hours=true` sólo con órdenes límite `day` o `gtc`; trailing stops no disparan fuera de horario regular [doc].
- Fraccionales: TIF `day` únicamente; market/limit/stop/stop-limit; bracket/OCO/OTO no listados; `notional` en acciones sólo con market; notional no reemplazable (cancelar y reenviar) [doc].
- Bracket: las patas de salida se activan sólo tras llenado total de la entrada; sin extended hours; TIF `day`/`gtc`; cancelar una pata cancela el resto; stop >= $0.01 más allá del precio base [doc].
- Incrementos de precio: <= 2 decimales si precio >= $1.00; <= 4 si < $1.00 [doc].
- Datos: feeds `v2/sip`, `v2/iex`, `v2/delayed_sip`; plan gratuito = sólo IEX en vivo; SIP histórico sin suscripción sólo si `end` tiene >= 15 min [doc]. Ejemplo de docs (un día, un símbolo): volumen IEX 923 134 vs SIP 51 861 083 (~1.8 %).
- WS de datos: 406 límite de conexiones, 402 auth, 409 suscripción insuficiente, 405 límite de símbolos, 407 cliente lento; docs no describen reconexión [doc].
- Protección: wash-trade -> HTTP 403 (bracket/OCO/trailing exentos); posición > 600 % del equity -> sólo cierre [doc].
- PDT: la reforma FINRA 4210 sustituye PDT por margen intradía ($25 000 eliminado, mínimo estándar $2 000); sin fecha efectiva ni estado de implementación en Alpaca en la página [doc].
- Cripto: 24/7, `BTC/USD`, market/limit/stop-limit, `gtc`/`ioc`, tope $200k notional/orden, sin margen ni short; fees en el activo recibido, tier 1 = 15 bps maker / 25 bps taker, publicadas fin de día [doc].

## Checklist de revisión (bug -> por qué -> fix)
1. Mismatch paper/live (keys, `paper=`, `url_override`/`APCA_API_BASE_URL`) -> órdenes reales o 401 -> todo apuntando al mismo entorno; `PAPER = os.environ["ALPACA_PAPER"] == "1"`; keys de env/secret store, nunca hardcoded.
2. TIF/tipo inválidos: fraccional+`gtc`, bracket+extended, extended+market, `opg/cls` tardías, cripto+`day` -> rechazo -> p.ej. `LimitOrderRequest(symbol=s, qty=1, side=OrderSide.BUY, time_in_force=TimeInForce.DAY, limit_price=round(p,2), extended_hours=True)`.
3. Precio sin redondear (> 2 decimales a >= $1) -> rechazo -> `round(p, 2)`.
4. Sin idempotencia -> reintento duplica orden -> `client_order_id=f"{strategy}-{symbol}-{signal_ts}"`; en timeout/5xx consultar por client ID (`get_order_by_client_id`, nombre [bg]) antes de reenviar.
5. Asumir enviado = llenado -> posiciones erróneas -> seguir estado vía `trade_updates` (o polling); manejar `partial_fill/canceled/expired/rejected`; dimensionar salidas con qty llenada; revisar cada `CancelOrderResponse` (cancelar no está garantizado).
6. WS sin reconexión -> pierde eventos -> reconectar con backoff, re-auth, re-subscribe; no abrir 2ª conexión (406); handlers rápidos (407); tras reconectar reconciliar vía REST (`get_orders`, `get_all_positions`) [bg]; `run()` en un solo hilo/loop.
7. Feed por defecto en research vs live -> divergencia (IEX ~2 % del volumen consolidado): filtros de volumen, sizing por liquidez y VWAP no comparables -> fijar `feed=` explícito, mismo feed en research y live; SIP histórico con `end` < 15 min en plan gratis da error.
8. Confiar en P&L de paper -> optimista -> exigir supuestos de slippage/fees en backtests; no validar capacidad con paper.
9. PDT hardcodeado (4 trades/5 días, $25k) -> obsoleto -> leer `account.pattern_day_trader`/`daytrade_count` en vivo [bg nombres de campo] y confirmar estado de implementación.
10. Horario 9:30-16:00 ET hardcodeado -> ignora medias sesiones/festivos/DST -> `get_clock().is_open` y `get_calendar`; cripto sin gate.
11. Cripto: formato `BTC/USD`, clientes de datos cripto separados (`CryptoHistoricalDataClient`, `CryptoDataStream` [bg]); sin short/margen; incluir fees 15-25 bps; con fees en el activo recibido la qty comprada queda ligeramente menor; redondear qty a `min_trade_increment`.
12. Clientes mezclados -> `TradingClient` (órdenes/cuenta) vs `StockHistoricalDataClient`/`StockDataStream` (datos); datos dependen de suscripción, no de paper/live [bg].
13. Sin backoff ante 429 -> límites no documentados en docs Trading/Data (comúnmente citados 200 req/min [bg, sin verificar]) -> backoff + preferir stream a polling.
14. Rechazos 403 por wash trade (órdenes opuestas en un símbolo) -> usar bracket/OCO o cancelar antes.
15. Short: valorado a max(limit, 3 % sobre ask) x qty; porciones sin llenar de buys/shorts abiertos reducen buying power -> no sobreestimar poder de compra [doc].

## Backtest vs live (paper)
- Paper llena sólo si es marketable contra NBBO en tiempo real; no compara tamaño de orden con tamaño NBBO; ~10 % de órdenes elegibles reciben parcial aleatorio. NO modela: impacto, slippage por latencia, posición en cola, mejora de precio, tasas regulatorias, dividendos. Cuentas sólo-paper reciben datos IEX [doc].
- Research con barras SIP y operación live en stream IEX diverge.
- Cripto: fees reales; sin short.

## Fuentes
- https://alpaca.markets/sdks/python/trading.html
- https://docs.alpaca.markets/us/docs/paper-trading.md ; https://docs.alpaca.markets/us/docs/websocket-streaming.md
- https://docs.alpaca.markets/docs/orders-at-alpaca ; https://docs.alpaca.markets/docs/user-protection
- https://docs.alpaca.markets/us/docs/understanding-finras-new-intraday-margin-rule-and-the-end-of-pdt.md
- https://docs.alpaca.markets/docs/real-time-stock-pricing-data ; https://docs.alpaca.markets/docs/market-data-faq ; https://docs.alpaca.markets/docs/streaming-market-data
- https://docs.alpaca.markets/us/docs/crypto-trading.md ; https://docs.alpaca.markets/us/llms.txt
- Huecos: límites REST (sólo página Broker API indexada), reconexión WS, parámetro `adjustment`, nombre exacto de método/código de error de `client_order_id` duplicado.
