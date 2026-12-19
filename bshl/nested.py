"""Nested timeframe stack: timeframes nest like dolls （大小套娃）.

Owner model (v2.5.0): yearly contains quarterly, quarterly contains
monthly, monthly contains weekly, weekly contains daily — the trend
of the larger doll is the environment the smaller doll moves inside.
Finding an opportunity in the current timeframe therefore requires
BOTH readings at once:

  1. current-and-smaller timeframe price behaviour (the structure
     being judged, its 锚K/验K/回K points, volume where available);
  2. the next-larger timeframe's momentum （动势） — whether the
     enclosing trend is pushing with the setup or against it.

Judgement is by switching across timeframes comprehensively, never
by staring at one chart. Roles in the stack:

  yearly > quarterly   top context: regime, direction, momentum
  monthly > weekly     structure context
  daily                decision timeframe: three-segment judgement
                       + patience gate
  4h (intraday)        entry-point refinement only, never a decision

Where history is too short for a level (a young crypto asset has a
handful of yearly bars), the level reports ``insufficient_history``
honestly instead of fabricating a read. Quarterly/yearly/monthly are
context only in validation: too few bars for a meaningful backtest,
and the report says so.

Timing windows differ per setup: some entry/exit windows are short,
some long. ``timing_window`` estimates, from the governing
structure's own scale, how many decision-timeframe bars the setup
remains valid and how quickly confirmation must print before the
reading goes stale. It is a labelled heuristic, not a measured
distribution.
"""

import math

from .fractal import aggregate_bars, wilder_rsi
from .scenario import assess_structure

__all__ = [
    "STACK_LEVELS",
    "MIN_BARS_PER_LEVEL",
    "nested_timeframe_stack",
    "timing_window",
]

# (level name, role, daily bars per bar for calendar markets,
#  daily bars per bar for 5-day-week markets)
STACK_LEVELS = (
    ("yearly", "top_context", 365, 252),
    ("quarterly", "top_context", 91, 63),
    ("monthly", "structure_context", 30, 21),
    ("weekly", "structure_context", 7, 5),
    ("daily", "decision", 1, 1),
)

# Below this many closed bars a level cannot support a structure
# read; report insufficient_history instead of guessing.
MIN_BARS_PER_LEVEL = 24


def _momentum(bars, lookback=10):
    """动势： direction and strength of the enclosing move.

    Percentage change over the lookback, scaled by recent bar range
    so levels are comparable; plus RSI as a secondary reading.
    """
    closes = [b.close for b in bars]
    n = min(lookback, len(closes) - 1)
    if n < 2 or closes[-1 - n] <= 0:
        return {"direction": "none", "change_pct": None,
                "range_units": None, "rsi": None}
    change_pct = (closes[-1] / closes[-1 - n] - 1.0) * 100.0
    ranges = [(b.high - b.low) / b.close * 100.0
              for b in bars[-n:] if b.close > 0]
    mean_range = sum(ranges) / len(ranges) if ranges else None
    range_units = (change_pct / mean_range
                   if mean_range and mean_range > 0 else None)
    direction = ("long" if change_pct > 0 else
                 "short" if change_pct < 0 else "none")
    return {"direction": direction, "change_pct": change_pct,
            "range_units": range_units,
            "rsi": wilder_rsi(closes)[-1] if len(closes) >= 15 else None,
            "lookback_bars": n}


def _level_read(name, role, bars):
    if len(bars) < MIN_BARS_PER_LEVEL:
        return {"level": name, "role": role, "bars": len(bars),
                "status": "insufficient_history",
                "phase": None, "direction": "none",
                "momentum": None,
                "note": (f"only {len(bars)} closed {name} bars "
                         f"(< {MIN_BARS_PER_LEVEL}); no structure "
                         "read is fabricated for this level")}
    state = assess_structure(bars)
    return {"level": name, "role": role, "bars": len(bars),
            "status": "read", "phase": state.phase,
            "direction": state.direction,
            "retracement": state.retracement,
            "momentum": _momentum(bars),
            "evidence": list(state.evidence)}


def nested_timeframe_stack(daily_bars, *, calendar_market=True,
                           refinement_bars=None):
    """Read the full doll stack from closed daily bars.

    ``calendar_market`` True for 7-day markets (crypto), False for
    5-day-week markets (equities/forex/commodities) — it only sets
    the aggregation factors. ``refinement_bars`` optionally supplies
    intraday (e.g. 4h) bars, reported as refinement only.

    Returns per-level reads plus cross-level alignment: how many
    readable levels agree with the daily direction, and whether the
    next-larger level's momentum （动势） pushes with or against it.
    Alignment feeds conviction evidence; it does not override the
    patience gate.
    """
    daily_bars = list(daily_bars)
    levels = []
    for name, role, cal_factor, week_factor in STACK_LEVELS:
        factor = cal_factor if calendar_market else week_factor
        bars = daily_bars if factor == 1 else aggregate_bars(
            daily_bars, factor)
        levels.append(_level_read(name, role, bars))
    if refinement_bars:
        read = _level_read("intraday_refinement", "refinement_only",
                           list(refinement_bars))
        read["note"] = ("refinement only: may fine-tune the entry "
                        "point of a daily-qualified plan, never "
                        "originates a decision")
        levels.append(read)

    daily = next(l for l in levels if l["level"] == "daily")
    readable = [l for l in levels
                if l["status"] == "read" and l["level"] != "daily"
                and l["role"] != "refinement_only"]
    agreeing = [l["level"] for l in readable
                if daily["direction"] != "none"
                and l["direction"] == daily["direction"]]
    opposing = [l["level"] for l in readable
                if daily["direction"] != "none"
                and l["direction"] not in ("none", daily["direction"])]
    # Next-larger level above daily that could be read: its 动势.
    larger = None
    for level in reversed(levels):
        if level["level"] in ("weekly", "monthly", "quarterly",
                              "yearly") and level["status"] == "read":
            larger = level
            break
    larger_momentum = larger["momentum"] if larger else None
    momentum_with = bool(
        larger_momentum and daily["direction"] != "none"
        and larger_momentum["direction"] == daily["direction"])
    return {
        "levels": levels,
        "daily_direction": daily["direction"],
        "readable_context_levels": [l["level"] for l in readable],
        "agreeing_levels": agreeing,
        "opposing_levels": opposing,
        "alignment_share": (len(agreeing) / len(readable)
                            if readable and daily["direction"] != "none"
                            else None),
        "next_larger_level": larger["level"] if larger else None,
        "next_larger_momentum": larger_momentum,
        "larger_momentum_with_setup": momentum_with,
        "meaning": ("timeframes nest like dolls （大小套娃）: yearly > "
                    "quarterly > monthly > weekly > daily > intraday "
                    "refinement. An opportunity needs both the "
                    "current/smaller price behaviour and the "
                    "next-larger timeframe's momentum （动势）; judge "
                    "by switching across timeframes. Alignment is "
                    "conviction evidence, not a gate override"),
    }


def timing_window(*, structure_bars, decision_timeframe="1d",
                  scale=1.0):
    """Expected timing window for a setup, from its own scale.

    ``structure_bars`` is the governing structure's duration in
    decision-timeframe bars (e.g. 锚K to latest bar). Some windows
    are short, some long; the estimate scales with the structure
    instead of treating all setups alike. Heuristic, disclosed:
    validity = clamp(round(0.5 x structure_bars), 3, 30) bars;
    confirmation should print within the first half of validity,
    after which the reading is stale and must be re-judged.
    """
    if isinstance(structure_bars, bool) \
            or not isinstance(structure_bars, (int, float)) \
            or not math.isfinite(structure_bars) or structure_bars < 1:
        raise ValueError("structure_bars must be a positive number")
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) \
            or not math.isfinite(scale) or scale <= 0:
        raise ValueError("scale must be a positive number")
    validity = max(3, min(30, round(0.5 * structure_bars * scale)))
    confirm_within = max(1, validity // 2)
    if validity <= 5:
        character = "short window: confirmation must print quickly"
    elif validity <= 12:
        character = "medium window: orderly confirmation expected"
    else:
        character = "long window: slow structure, patience is cheap"
    return {
        "decision_timeframe": decision_timeframe,
        "structure_bars": structure_bars, "scale": scale,
        "validity_bars": validity,
        "confirmation_within_bars": confirm_within,
        "character": character,
        "meaning": ("heuristic timing estimate scaled from the "
                    "structure's own duration, not a measured "
                    "distribution: if confirmation has not printed "
                    f"within {confirm_within} {decision_timeframe} "
                    "bars, or the setup is older than "
                    f"{validity} bars, re-judge the structure "
                    "instead of acting on a stale reading"),
    }
