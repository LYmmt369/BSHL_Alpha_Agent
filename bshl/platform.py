"""Universal platform adapter layer: any venue, no lock-in.

Core BSHL logic never talks to a specific exchange or broker. A venue
is integrated by implementing :class:`PlatformAdapter` (or by filling
in a :class:`GenericRESTSpec` for the common REST shape) and declaring
its :class:`Capabilities`. The same contract covers crypto exchanges
(spot and leveraged contracts), stock brokers, futures brokers and
forex venues; market-specific facts (tick size, contract multiplier,
sessions, funding) are declared data, never guessed by the core.

Two integration routes:

1. **Native adapter** — implement the Protocol directly against the
   venue SDK/API. Credentials are injected by the operator at runtime
   and must never be committed to this repository.
2. **CCXT-style unified mapping** — venues already covered by a
   unified library (e.g. CCXT's ``fetch_ohlcv`` / ``create_order``)
   map onto this contract through :data:`CCXT_METHOD_MAP` and
   :func:`normalize_ccxt_ohlcv`; BSHL itself depends on no such
   library.

Execution safety is unchanged: a platform adapter that can place
orders is only reachable through ``bshl.execution.ExecutionGate``
(dry-run default, kill switch, per-order human confirmation).
Declaring ``can_trade`` in capabilities does not authorise trading.
"""

from dataclasses import dataclass, field
import math
from typing import Protocol

from .agent import MARKETS
from .fractal import Bar

__all__ = [
    "Capabilities",
    "PlatformAdapter",
    "GenericRESTSpec",
    "CCXT_METHOD_MAP",
    "TIMEFRAME_SECONDS",
    "normalize_ccxt_ohlcv",
    "normalize_symbol",
    "validate_capabilities",
]

# Canonical BSHL timeframes -> seconds. Venues map their own labels
# (e.g. Binance "1d", some brokers "D") onto these; unknown labels are
# rejected rather than guessed.
TIMEFRAME_SECONDS = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "12h": 43200,
    "1d": 86400, "1w": 604800,
}

# How a CCXT-style unified client maps onto the BSHL contract. This is
# documentation-as-data for adapter authors; BSHL imports no CCXT.
CCXT_METHOD_MAP = {
    "fetch_ohlcv": "fetch_ohlcv(symbol, timeframe, limit) -> "
                   "normalize_ccxt_ohlcv(rows)",
    "fetch_ticker": "fetch_ticker(symbol) -> {'last': price, ...}",
    "fetch_balance": "fetch_balance() -> {'free': {...}, 'total': {...}}",
    "create_order": "place_order(order) behind ExecutionGate only; "
                    "map side/type/amount/price, reduceOnly via params",
    "cancel_order": "cancel_all(symbol) loops open orders",
    "fetch_positions": "fetch_positions() for contract venues",
    "set_leverage": "operator-side setup; BSHL risk engine caps "
                    "leverage before any order is built",
}


@dataclass(frozen=True)
class Capabilities:
    """What a venue adapter declares about itself. The core reads this
    to decide which plan features are even applicable (e.g. leverage
    sizing only where contracts exist); it never infers capability
    from the venue name."""

    venue: str                      # free-form operator label
    markets: tuple                  # subset of bshl.agent.MARKETS
    timeframes: tuple               # subset of TIMEFRAME_SECONDS keys
    can_trade: bool = False         # order placement implemented
    supports_short: bool = False
    supports_leverage: bool = False
    max_leverage: float = 1.0
    supports_websocket: bool = False
    requires_auth_for_market_data: bool = False
    rate_limit_per_minute: int | None = None
    notes: str = ""

    def __post_init__(self):
        validate_capabilities(self)


def validate_capabilities(capabilities):
    if not isinstance(capabilities.venue, str) \
            or not capabilities.venue.strip():
        raise ValueError("venue must be a nonempty string")
    unknown = set(capabilities.markets) - set(MARKETS)
    if unknown or not capabilities.markets:
        raise ValueError(f"markets must be a nonempty subset of {MARKETS}")
    unknown_tf = set(capabilities.timeframes) - set(TIMEFRAME_SECONDS)
    if unknown_tf or not capabilities.timeframes:
        raise ValueError("timeframes must be a nonempty subset of "
                         f"{tuple(TIMEFRAME_SECONDS)}")
    if isinstance(capabilities.max_leverage, bool) \
            or not isinstance(capabilities.max_leverage, (int, float)) \
            or not math.isfinite(capabilities.max_leverage) \
            or capabilities.max_leverage < 1:
        raise ValueError("max_leverage must be finite and >= 1")
    if capabilities.supports_leverage and capabilities.max_leverage <= 1:
        raise ValueError("supports_leverage requires max_leverage > 1")
    if capabilities.rate_limit_per_minute is not None and (
            isinstance(capabilities.rate_limit_per_minute, bool)
            or not isinstance(capabilities.rate_limit_per_minute, int)
            or capabilities.rate_limit_per_minute <= 0):
        raise ValueError("rate_limit_per_minute must be a positive int")
    return capabilities


class PlatformAdapter(Protocol):
    """Universal venue contract. Market-data methods are required;
    trading methods are required only when capabilities.can_trade.

    Implementations must return *closed* bars only, oldest first,
    declare provenance, and raise on failure — never fabricate data
    or silently substitute another symbol/venue.
    """

    capabilities: Capabilities

    def fetch_ohlcv(self, symbol: str, timeframe: str,
                    limit: int) -> list:
        """Return list[fractal.Bar] of closed bars, oldest first."""
        ...

    def fetch_ticker(self, symbol: str) -> dict:
        """Return at least {'symbol':..., 'last': float}."""
        ...

    def place_order(self, order):  # bshl.execution.Order -> Fill
        """Live order placement. Only called via ExecutionGate."""
        ...

    def cancel_all(self, symbol: str) -> int:
        """Cancel open orders for symbol; return count cancelled."""
        ...


@dataclass(frozen=True)
class GenericRESTSpec:
    """Declarative spec for the common REST venue shape.

    An operator-side runner (outside this repo, holding credentials)
    can drive most exchanges/brokers from this description alone:
    endpoint templates with {symbol}/{timeframe}/{limit} placeholders,
    the JSON path to the candle array, and column indices/names for
    timestamp/open/high/low/close/volume. WebSocket streaming, when
    declared, follows the same field mapping on each message; the
    core consumes only closed bars assembled by the runner.
    """

    base_url: str
    klines_path: str                # e.g. "/api/v3/klines"
    symbol_param: str = "symbol"
    timeframe_param: str = "interval"
    limit_param: str = "limit"
    symbol_format: str = "BASEQUOTE"   # or "BASE/QUOTE", "BASE-QUOTE"
    timeframe_labels: dict = field(default_factory=dict)  # canonical->venue
    candle_fields: tuple = ("timestamp", "open", "high", "low",
                            "close", "volume")
    timestamp_unit: str = "ms"      # ms | s | iso
    auth: str = "none"              # none | api_key_header | hmac_signed
    websocket_url: str | None = None

    def __post_init__(self):
        if not self.base_url.startswith(("https://", "http://")):
            raise ValueError("base_url must be http(s)")
        if self.symbol_format not in ("BASEQUOTE", "BASE/QUOTE",
                                      "BASE-QUOTE", "BASE_QUOTE"):
            raise ValueError("unsupported symbol_format")
        if self.timestamp_unit not in ("ms", "s", "iso"):
            raise ValueError("timestamp_unit must be ms, s or iso")
        if self.auth not in ("none", "api_key_header", "hmac_signed"):
            raise ValueError("auth must be none, api_key_header or "
                             "hmac_signed")
        unknown = set(self.timeframe_labels) - set(TIMEFRAME_SECONDS)
        if unknown:
            raise ValueError(f"unknown canonical timeframes: {unknown}")

    def venue_symbol(self, base, quote):
        separator = {"BASEQUOTE": "", "BASE/QUOTE": "/",
                     "BASE-QUOTE": "-", "BASE_QUOTE": "_"}[self.symbol_format]
        return f"{base.upper()}{separator}{quote.upper()}"

    def venue_timeframe(self, canonical):
        if canonical not in TIMEFRAME_SECONDS:
            raise ValueError(f"unknown timeframe {canonical!r}")
        return self.timeframe_labels.get(canonical, canonical)


def normalize_symbol(symbol):
    """Canonical 'BASE/QUOTE' from common venue spellings.

    Accepts BTCUSDT only when the quote is a known stable/fiat suffix;
    ambiguous concatenations raise instead of guessing.
    """
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a nonempty string")
    text = symbol.strip().upper()
    for separator in ("/", "-", "_"):
        if separator in text:
            base, _, quote = text.partition(separator)
            if base and quote:
                return f"{base}/{quote}"
            raise ValueError(f"malformed symbol {symbol!r}")
    for quote in ("USDT", "USDC", "USD", "BTC", "ETH", "EUR", "JPY"):
        if text.endswith(quote) and len(text) > len(quote):
            return f"{text[:-len(quote)]}/{quote}"
    raise ValueError(f"cannot split concatenated symbol {symbol!r}; "
                     "pass BASE/QUOTE explicitly")


def normalize_ccxt_ohlcv(rows):
    """CCXT-style rows [[ts_ms, open, high, low, close, volume], ...]
    (also Binance public klines shape) -> list[fractal.Bar].

    Timestamps become ISO-8601 UTC strings. Rows must be strictly
    increasing; malformed rows raise. The caller must drop the
    still-forming last bar before analysis.
    """
    from datetime import datetime, timezone

    bars = []
    previous = None
    for index, row in enumerate(rows):
        try:
            ts_ms, open_, high, low, close = row[:5]
            ts_ms = int(ts_ms)
            values = [float(v) for v in (open_, high, low, close)]
        except (TypeError, ValueError, IndexError) as exc:
            raise ValueError(f"row {index}: malformed OHLCV row") from exc
        if previous is not None and ts_ms <= previous:
            raise ValueError("rows must be strictly increasing by time")
        previous = ts_ms
        stamp = datetime.fromtimestamp(ts_ms / 1000.0,
                                       tz=timezone.utc).isoformat()
        bars.append(Bar(stamp, *values))
    if len(bars) < 3:
        raise ValueError("need at least 3 closed bars")
    return bars
