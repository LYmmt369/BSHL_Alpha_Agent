# Daily snapshot adapter contract

`MarketDataAdapter.snapshot(symbol, as_of) -> Dataset` is the provider boundary in [adapters.py](../bshl/adapters.py). `CSVSnapshotAdapter` is implemented. `validated_snapshot` checks requested identity, provenance, explicit mock opt-in and point-in-time visibility. A provider failure propagates; there is no mock fallback.

No authenticated network adapter is bundled. The legacy Yahoo/AlphaVantage/SEC/Crypto/news classes are placeholders. A name or Protocol does not establish a working API.

## Adding a provider

Implement a returned immutable Dataset under [the CSV/domain contract](DATA_CONTRACT.md). Supply exchange, timezone, source, adjustment, retrieval, availability, completed bars and declared sessions. Live API calls need explicit credentials, bounded timeout/retry and rate-limit/auth handling. Never log keys or silently change the symbol/mode. Do not infer an exchange calendar from weekdays.

Submit frozen, licensed fixtures for valid data and failures: identity mismatch, missing/provisional bars, stale snapshot, invalid OHLCV, timeout, permission denial, rate limit and delayed publication. Unit tests must run without credentials or internet. An authenticated live verification, with its date and scope, is a separate acceptance step.

New execution markets require their own currency, lot size, session, suspension/price-limit, cost and corporate-action semantics. Extending human research instructions does not extend the executable market profile.


## Universal platform support (`bshl/platform.py`)

No venue is hard-coded anywhere in the core. Any trading platform —
crypto exchange (spot or leveraged contracts), stock broker, futures
broker, forex venue — integrates through one contract:

- `Capabilities`: the adapter declares venue label, markets,
  timeframes, short/leverage support and caps, websocket support,
  auth requirement and rate limit. The core reads declarations; it
  never infers capability from a venue name.
- `PlatformAdapter` protocol: `fetch_ohlcv` (closed bars only, oldest
  first), `fetch_ticker`, and — only when `can_trade` is declared —
  `place_order` / `cancel_all`, reachable solely through
  `ExecutionGate` (dry-run default, kill switch, per-order human
  confirmation). Declaring `can_trade` authorises nothing by itself.
- `GenericRESTSpec`: declarative description of the common REST shape
  (base URL, klines path, parameter names, symbol format, timeframe
  labels, candle fields, timestamp unit, auth style, optional
  websocket URL) so an operator-side runner holding credentials can
  drive most venues without new core code.
- CCXT-style unified mapping: `CCXT_METHOD_MAP` documents how a
  CCXT-like client's `fetch_ohlcv`/`create_order`/... map onto this
  contract; `normalize_ccxt_ohlcv` converts its row format (also the
  Binance public-klines shape) into `fractal.Bar` lists. BSHL depends
  on no unified library.
- `normalize_symbol` canonicalises `BTCUSDT` / `eth-usd` / `SOL/USDT`
  to `BASE/QUOTE`, refusing ambiguous concatenations.

Free public data for backtests: `scripts/fetch_binance_klines.py`
downloads Binance public klines (no API key) into an operator-chosen
cache; the repo ships no market data. See
[BACKTEST_REPORT.md](BACKTEST_REPORT.md) for a worked real-data run
and its honest (negative) results.
