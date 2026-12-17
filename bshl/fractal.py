"""Low-entry/high-exit swing structure （低进高出结构） rules from the author's practical system.

Faithful, deterministic implementation of the 锚K/验K/回K definitions in
the author's hands-on trading experience and lessons learned. Notation used throughout:

    锚K AnchorK    extreme bar of a swing (identifier ``anchor``)
    验K VerifyK    confirmation bar (identifier ``verify``)
    回K RetestK    retest/pullback bar (identifier ``retest``)
    守位 Guard     stop/invalidation level (identifier ``guard``)
    启位 Ignition  entry/trigger level (identifier ``ignition``)

Structure-low setup (结构低点, long setup)
    锚K = the lowest bar of a swing; 守位 = 锚K.low, 启位 = 锚K.high.
    验K = first later bar whose close is above 启位 (confirmation).
    回K = first bar after 验K that retraces to 启位
          (entry level = 启位, stop = 守位).
Structure-high setup (结构高点, short/exit setup) is the mirror image:
    锚K = the highest bar of a swing; 守位 = 锚K.high, 启位 = 锚K.low.
    验K = first later bar whose close is below 启位.
    回K = first bar after 验K that retraces up to 启位
          (entry level = 启位, stop = 守位).

Multi-timeframe reading (owner definition, 2026-12-17): "一波行情" (one
wave) is read by switching timeframes. This is pure naked-K analysis: the
larger timeframe determines direction and structure, the smaller timeframe
refines 锚K/验K/回K entry and exit points. Single-timeframe local extrema
are only the mechanical 锚K-candidate detector, not the final definition; use
``multi_timeframe_setups`` / ``aggregate_bars`` for the intended reading.

This module only *measures* structure on closed bars supplied by the caller.
It places no orders, forecasts no returns, and a detected setup is not a
recommendation. See references/structure_rules.md for the full
methodology, its limits, and the not-financial-advice disclaimer.
"""

from dataclasses import dataclass
import math

__all__ = [
    "Bar",
    "FractalSetup",
    "find_bottom_fractals",
    "find_top_fractals",
    "wilder_rsi",
    "rsi_zone",
    "staged_plan",
    "STAGED_PLANS",
    "aggregate_bars",
    "large_timeframe_bias",
    "multi_timeframe_setups",
    "MultiTimeframeSetup",
    "hammer_shadow",
    "prior_fractal_levels",
    "retracement_levels",
    "RETRACEMENT_SCHEMES",
    "rsi_divergences",
    "kelly_fraction",
]


@dataclass(frozen=True)
class Bar:
    """One closed OHLC bar. ``timestamp`` is an opaque caller label."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float

    def __post_init__(self):
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number")
        if self.high < max(self.open, self.close) or self.low > min(self.open, self.close) or self.high < self.low:
            raise ValueError("inconsistent OHLC bar")


@dataclass(frozen=True)
class FractalSetup:
    kind: str  # "bottom" or "top"
    anchor_index: int  # 锚K AnchorK: extreme bar of the swing
    guard_level: float  # 守位 Guard: stop/invalidation level (锚K extreme)
    ignition_level: float  # 启位 Ignition: entry/trigger level (锚K opposite extreme)
    verify_index: int | None  # 验K VerifyK: confirmation bar, None if unconfirmed
    retest_index: int | None  # 回K RetestK: retracement-to-启位 bar after 验K, None if not yet
    invalidated_index: int | None = None  # bar that broke 守位 before 回K
    stopped_index: int | None = None  # bar that broke 守位 after 回K
    retest_gap_through: bool = False  # 回K bar opened beyond 启位 (no fill at 启位)


    @property
    def confirmed(self) -> bool:
        return self.verify_index is not None

    @property
    def triggered(self) -> bool:
        return self.retest_index is not None

    @property
    def status(self) -> str:
        """Lifecycle: pending/confirmed/triggered/invalidated/stopped."""
        if self.stopped_index is not None:
            return "stopped"
        if self.invalidated_index is not None:
            return "invalidated"
        if self.retest_index is not None:
            return "triggered"
        if self.verify_index is not None:
            return "confirmed"
        return "pending"

    @property
    def risk_distance(self) -> float:
        return abs(self.ignition_level - self.guard_level)


def _validate_bars(bars):
    bars = list(bars)
    for bar in bars:
        if not isinstance(bar, Bar):
            raise TypeError("bars must be Bar instances")
    return bars


def _swing_extremes(bars, kind):
    """Indices of strict swing extremes: lower/higher than both neighbours.

    The author's practice defines 锚K (AnchorK) as the extreme bar of
    "一波行情" (one swing). A strict local extreme with at least one bar on
    each side is the smallest deterministic reading; equal extremes do not
    qualify, and the final bar can never be 锚K because nothing after it
    can confirm it.
    """
    out = []
    for i in range(1, len(bars) - 1):
        if kind == "bottom":
            if bars[i].low < bars[i - 1].low and bars[i].low < bars[i + 1].low:
                out.append(i)
        else:
            if bars[i].high > bars[i - 1].high and bars[i].high > bars[i + 1].high:
                out.append(i)
    return out


def _build(bars, kind):
    setups = []
    for anchor in _swing_extremes(bars, kind):
        if kind == "bottom":
            guard_level, ignition_level = bars[anchor].low, bars[anchor].high
        else:
            guard_level, ignition_level = bars[anchor].high, bars[anchor].low
        verify_index = retest_index = invalidated_index = stopped_index = None
        retest_gap_through = False
        for j in range(anchor + 1, len(bars)):
            broke_guard = (bars[j].low < guard_level if kind == "bottom"
                           else bars[j].high > guard_level)
            if broke_guard:
                if retest_index is not None:
                    stopped_index = j
                else:
                    invalidated_index = j
                break
            if retest_index is not None:
                continue
            if kind == "bottom":
                if verify_index is None and bars[j].close > ignition_level:
                    verify_index = j
                elif verify_index is not None and bars[j].low <= ignition_level:
                    retest_index = j
                    retest_gap_through = bars[j].open < ignition_level
            else:
                if verify_index is None and bars[j].close < ignition_level:
                    verify_index = j
                elif verify_index is not None and bars[j].high >= ignition_level:
                    retest_index = j
                    retest_gap_through = bars[j].open > ignition_level
        setups.append(FractalSetup(kind, anchor, guard_level, ignition_level,
                                   verify_index, retest_index,
                                   invalidated_index, stopped_index,
                                   retest_gap_through))
    return setups


def find_bottom_fractals(bars):
    """All structure-low setups, oldest first. Unconfirmed ones included."""
    return _build(_validate_bars(bars), "bottom")


def find_top_fractals(bars):
    """All structure-high setups, oldest first. Unconfirmed ones included."""
    return _build(_validate_bars(bars), "top")


def _rsi_value(avg_gain, avg_loss):
    if avg_loss == 0:
        return 50.0 if avg_gain == 0 else 100.0  # flat series is neutral
    if avg_gain == 0:
        return 0.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def wilder_rsi(closes, period=14):
    """Wilder RSI series; entries before enough history are None."""
    if isinstance(period, bool) or not isinstance(period, int) or period < 1:
        raise ValueError("period must be a positive integer")
    closes = list(closes)
    for value in closes:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("closes must be finite numbers")
    result = [None] * len(closes)
    if len(closes) <= period:
        return result
    gains = losses = 0.0
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    avg_gain, avg_loss = gains / period, losses / period
    result[period] = _rsi_value(avg_gain, avg_loss)
    for i in range(period + 1, len(closes)):
        delta = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(delta, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-delta, 0.0)) / period
        result[i] = _rsi_value(avg_gain, avg_loss)
    return result


def rsi_zone(value, market="stock"):
    """Author's RSI zones: stocks 80/20, crypto 90/10."""
    if market not in ("stock", "crypto"):
        raise ValueError("market must be 'stock' or 'crypto'")
    if value is None:
        return "unknown"
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError("value must be a finite number in [0, 100]")
    if market == "crypto":
        overbought, oversold = 90.0, 10.0
    elif market == "stock":
        overbought, oversold = 80.0, 20.0
    else:
        raise ValueError("market must be 'stock' or 'crypto'")
    if value >= overbought:
        return "overbought"
    if value <= oversold:
        return "oversold"
    return "neutral"


# Staged entry/exit weights from the author's practice (分级建仓).
# Aggressive 1234 (entry) / 4321 (exit); conservative 11224 / 11233.
# Each plan sums to 10 parts of the per-asset budget.
STAGED_PLANS = {
    "aggressive_entry": (1, 2, 3, 4),
    "aggressive_exit": (4, 3, 2, 1),
    "conservative_entry_a": (1, 1, 2, 2, 4),
    "conservative_entry_b": (1, 1, 2, 3, 3),
}


def staged_plan(budget, plan="conservative_entry_a"):
    """Split a per-asset budget into staged tranche amounts.

    Pure arithmetic on the author's weights; it does not decide whether
    any tranche should be traded.
    """
    if plan not in STAGED_PLANS:
        raise ValueError(f"unknown plan: {plan}")
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not math.isfinite(budget) or budget < 0:
        raise ValueError("budget must be a finite nonnegative number")
    weights = STAGED_PLANS[plan]
    total = sum(weights)
    return [budget * w / total for w in weights]


# --- Multi-timeframe reading (owner definition) ---------------------------
# Larger timeframe determines direction/structure; smaller timeframe
# refines 锚K/验K/回K entry/exit. Pure naked-K: no indicators decide structure.

def aggregate_bars(bars, factor):
    """Aggregate consecutive closed bars into larger-timeframe bars.

    ``factor`` small bars form one large bar (e.g. 5 daily -> 1 weekly-ish).
    A trailing partial group is dropped: an unfinished large bar must not
    set structure. Timestamp label is the first bar's label.
    """
    if isinstance(factor, bool) or not isinstance(factor, int) or factor < 1:
        raise ValueError("factor must be a positive integer")
    bars = _validate_bars(bars)
    out = []
    for start in range(0, len(bars) - factor + 1, factor):
        group = bars[start:start + factor]
        out.append(Bar(group[0].timestamp, group[0].open,
                       max(b.high for b in group), min(b.low for b in group),
                       group[-1].close))
    return out


def large_timeframe_bias(large_bars):
    """Direction set by the larger timeframe: 'long', 'short' or 'none'.

    The most recent large-timeframe setup that is confirmed/triggered and
    not invalidated/stopped decides. Bottom -> long bias, top -> short.
    """
    candidates = []
    for setup in find_bottom_fractals(large_bars) + find_top_fractals(large_bars):
        if setup.status in ("confirmed", "triggered"):
            candidates.append(setup)
    if not candidates:
        return "none"
    latest = max(candidates, key=lambda s: s.verify_index)
    return "long" if latest.kind == "bottom" else "short"


@dataclass(frozen=True)
class MultiTimeframeSetup:
    bias: str  # large-timeframe direction: long/short/none
    setup: FractalSetup  # small-timeframe 锚K/验K/回K refinement
    aligned: bool  # small setup agrees with large bias


def multi_timeframe_setups(large_bars, small_bars):
    """Small-timeframe 锚K/验K/回K setups tagged against large-timeframe bias.

    Counter-bias setups are returned with ``aligned=False`` rather than
    hidden, so callers must consciously override the large timeframe.
    """
    bias = large_timeframe_bias(large_bars)
    out = []
    for setup in find_bottom_fractals(small_bars):
        out.append(MultiTimeframeSetup(bias, setup, bias == "long"))
    for setup in find_top_fractals(small_bars):
        out.append(MultiTimeframeSetup(bias, setup, bias == "short"))
    return sorted(out, key=lambda m: m.setup.anchor_index)


# --- Other deterministic author's-practice measurements ---------------------

def hammer_shadow(bar):
    """Shadow ratios of one bar; source rule flags shadow >= 50% of range."""
    if not isinstance(bar, Bar):
        raise TypeError("bar must be a Bar instance")
    span = bar.high - bar.low
    if span == 0:
        return {"lower_ratio": 0.0, "upper_ratio": 0.0,
                "lower_hammer": False, "upper_hammer": False}
    lower = (min(bar.open, bar.close) - bar.low) / span
    upper = (bar.high - max(bar.open, bar.close)) / span
    return {"lower_ratio": lower, "upper_ratio": upper,
            "lower_hammer": lower >= 0.5, "upper_hammer": upper >= 0.5}


def prior_fractal_levels(bars, price):
    """Prior fractal 守位 (Guard) levels relative to price.

    Returns 守位 prices of earlier structure-high setups below ``price`` (downtrend
    entry references) and structure-low setups above ``price`` (uptrend exit
    references), nearest first.
    """
    if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price):
        raise ValueError("price must be a finite number")
    below = sorted((s.guard_level for s in find_top_fractals(bars)
                    if s.guard_level < price), reverse=True)
    above = sorted(s.guard_level for s in find_bottom_fractals(bars)
                   if s.guard_level > price)
    return {"top_guard_below": below, "bottom_guard_above": above}


# Retracement reference parameters from the author's practice. Experience
# parameters, NOT backtested by this repository; recorded as labelled data.
RETRACEMENT_SCHEMES = {
    "scheme1_major": {"asset": "BTC/ETH", "levels": ((0.786, "heavy_evaluation"),)},
    "scheme1_small": {"asset": "small coins",
                      "levels": ((0.618, "tranche1_from"), (0.80, "tranche1_to"),
                                 (0.90, "tranche2"), (0.98, "tranche3"))},
    "scheme2_major": {"asset": "BTC/ETH",
                      "levels": ((0.40, "buy_10pct"), (0.60, "buy_30pct"),
                                 (0.80, "buy_40pct"))},
    "scheme2_small": {"asset": "small coins",
                      "levels": ((0.80, "level1"), (0.90, "level2"),
                                 (0.97, "level3"), (0.98, "level4"))},
}


def retracement_levels(high, low, scheme):
    """Price levels for a retracement scheme measured from high to low."""
    if scheme not in RETRACEMENT_SCHEMES:
        raise ValueError(f"unknown scheme: {scheme}")
    for v in (high, low):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("high/low must be finite numbers")
    if high <= low:
        raise ValueError("high must be above low")
    return [(frac, label, high - frac * (high - low))
            for frac, label in RETRACEMENT_SCHEMES[scheme]["levels"]]


def rsi_divergences(bars, period=14):
    """Swing-based RSI divergence observations (author's practice definition).

    Bottom divergence: price makes a lower swing low while RSI at that bar
    is higher than at the previous swing low. Top divergence mirrored.
    Observation only; period 14/Wilder is this repo's disclosed convention,
    the author's method does not define an RSI period.
    """
    bars = _validate_bars(bars)
    rsi = wilder_rsi([b.close for b in bars], period)
    out = []
    lows = [i for i in _swing_extremes(bars, "bottom") if rsi[i] is not None]
    for prev, cur in zip(lows, lows[1:]):
        if bars[cur].low < bars[prev].low and rsi[cur] > rsi[prev]:
            out.append({"kind": "bottom", "prev_index": prev, "index": cur,
                        "prev_rsi": rsi[prev], "rsi": rsi[cur]})
    highs = [i for i in _swing_extremes(bars, "top") if rsi[i] is not None]
    for prev, cur in zip(highs, highs[1:]):
        if bars[cur].high > bars[prev].high and rsi[cur] < rsi[prev]:
            out.append({"kind": "top", "prev_index": prev, "index": cur,
                        "prev_rsi": rsi[prev], "rsi": rsi[cur]})
    return sorted(out, key=lambda d: d["index"])


def kelly_fraction(win_probability, win_loss_ratio):
    """Kelly f* = p - (1-p)/b. Inputs are the caller's; nothing is assumed.

    Note p=0.5, b=1 gives f*=0: no edge, no bet. This refutes any reading
    of the author's Kelly discussion as a profit guarantee.
    """
    for v in (win_probability, win_loss_ratio):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError("inputs must be finite numbers")
    if not 0 <= win_probability <= 1:
        raise ValueError("win_probability must be in [0, 1]")
    if win_loss_ratio <= 0:
        raise ValueError("win_loss_ratio must be positive")
    return win_probability - (1 - win_probability) / win_loss_ratio
