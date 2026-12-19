"""Instrument profiles: liquidity differs, so parameters adapt.

Owner principle (v2.5.0): different instruments and markets have
different liquidity — a rigid formula applied identically to BTC, an
index ETF, EURUSD and crude oil is a dead formula, and this system
is not one. Structure probability is judged adaptively per
instrument: the method (three segments, right-side confirmation,
patience) is constant, but the disclosed parameters around it —
conviction thresholds, timing windows, fee/slippage assumptions —
adapt to the instrument's liquidity, volatility and history length.

Adaptation rules are stated here, in the open, bounded, and recorded
in every plan/report that uses them. This is not hidden tuning:
rules are fixed before validation, identical for every symbol in a
class, and never fitted per-symbol on results.

Class presets (fee/slippage per side, bps) reflect typical retail
execution cost by liquidity tier:

  equity_index  deep liquidity, tight spreads      fee 2,  slip 2
  forex         deepest market, tightest spreads   fee 1,  slip 1
  commodity     liquid futures, wider sessions     fee 5,  slip 3
  crypto        fragmented venues, wider spreads   fee 10, slip 5
  stock         single-name, varies widely         fee 5,  slip 5

Volatility adaptation: mean daily range (ATR-style, % of close)
above 3% raises the conviction threshold by +0.03 (noisier structure
needs stronger evidence); below 0.8% lowers it by -0.02 (cleaner
structure, but never below 0.55). Timing windows scale inversely:
high-volatility instruments get 0.75x validity bars (windows close
faster), low-volatility 1.25x. History length is reported, and
short-history instruments are flagged: fewer bars, weaker reads,
insufficient-history levels in the nested stack.
"""

import math

__all__ = [
    "INSTRUMENT_CLASSES",
    "instrument_profile",
    "adapt_thresholds",
]

INSTRUMENT_CLASSES = {
    "equity_index": {"fee_bps": 2.0, "slippage_bps": 2.0,
                     "liquidity": "deep"},
    "forex": {"fee_bps": 1.0, "slippage_bps": 1.0,
              "liquidity": "deepest"},
    "commodity": {"fee_bps": 5.0, "slippage_bps": 3.0,
                  "liquidity": "liquid"},
    "crypto": {"fee_bps": 10.0, "slippage_bps": 5.0,
               "liquidity": "fragmented"},
    "stock": {"fee_bps": 5.0, "slippage_bps": 5.0,
              "liquidity": "varies"},
}

HIGH_VOL_RANGE_PCT = 3.0
LOW_VOL_RANGE_PCT = 0.8
SHORT_HISTORY_BARS = 750  # ~3 trading years of daily bars


def instrument_profile(bars, instrument_class="crypto"):
    """Characterise one instrument from its closed daily bars.

    Returns liquidity tier and cost assumptions for the class,
    realised volatility (mean range % and close-to-close stdev %),
    history length, and the bounded parameter adaptations that
    follow from the stated rules.
    """
    if instrument_class not in INSTRUMENT_CLASSES:
        raise ValueError(
            f"instrument_class must be one of "
            f"{sorted(INSTRUMENT_CLASSES)}")
    bars = list(bars)
    if len(bars) < 2:
        raise ValueError("need at least 2 bars to profile")
    preset = INSTRUMENT_CLASSES[instrument_class]
    ranges = [(b.high - b.low) / b.close * 100.0
              for b in bars if b.close > 0]
    mean_range_pct = sum(ranges) / len(ranges) if ranges else None
    returns = [math.log(bars[i].close / bars[i - 1].close)
               for i in range(1, len(bars))
               if bars[i].close > 0 and bars[i - 1].close > 0]
    if len(returns) >= 2:
        mean = sum(returns) / len(returns)
        stdev_pct = math.sqrt(
            sum((r - mean) ** 2 for r in returns)
            / (len(returns) - 1)) * 100.0
    else:
        stdev_pct = None

    if mean_range_pct is not None and mean_range_pct > HIGH_VOL_RANGE_PCT:
        vol_regime, threshold_delta, timing_scale = "high", 0.03, 0.75
    elif mean_range_pct is not None \
            and mean_range_pct < LOW_VOL_RANGE_PCT:
        vol_regime, threshold_delta, timing_scale = "low", -0.02, 1.25
    else:
        vol_regime, threshold_delta, timing_scale = "normal", 0.0, 1.0

    return {
        "instrument_class": instrument_class,
        "liquidity_tier": preset["liquidity"],
        "fee_bps_per_side": preset["fee_bps"],
        "slippage_bps_per_side": preset["slippage_bps"],
        "history_bars": len(bars),
        "short_history": len(bars) < SHORT_HISTORY_BARS,
        "mean_range_pct": mean_range_pct,
        "close_stdev_pct": stdev_pct,
        "volatility_regime": vol_regime,
        "conviction_threshold_delta": threshold_delta,
        "timing_window_scale": timing_scale,
        "adaptation_rules": (
            "class presets set fee/slippage by liquidity tier; mean "
            f"range > {HIGH_VOL_RANGE_PCT}% raises conviction "
            "threshold +0.03 and scales timing windows 0.75x; "
            f"< {LOW_VOL_RANGE_PCT}% lowers threshold -0.02 (floor "
            "0.55) and scales windows 1.25x. Rules fixed in advance, "
            "identical within a class, never fitted per symbol"),
        "meaning": ("not a dead formula: structure judgement adapts "
                    "to this instrument's liquidity, volatility and "
                    "history, with every adaptation disclosed"),
    }


def adapt_thresholds(thresholds, profile):
    """Apply the profile's bounded conviction delta to thresholds.

    Returns (adapted_thresholds, disclosure dict). The floor of 0.55
    and the +0.03 cap keep adaptation from becoming tuning.
    """
    from .patience import QualificationThresholds
    delta = profile["conviction_threshold_delta"]
    adapted_value = max(
        0.55, min(0.75,
                  thresholds.min_support_probability + delta))
    adapted = QualificationThresholds(
        min_support_probability=adapted_value,
        min_margin_over_opposing=thresholds.min_margin_over_opposing,
        require_right_side=thresholds.require_right_side,
        require_alignment=thresholds.require_alignment)
    return adapted, {
        "base_min_support": thresholds.min_support_probability,
        "delta": delta,
        "adapted_min_support": adapted_value,
        "reason": (f"{profile['volatility_regime']} volatility "
                   f"(mean range {profile['mean_range_pct']:.2f}%) "
                   f"in {profile['instrument_class']} class"),
    }
