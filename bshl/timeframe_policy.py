"""Timeframe policy: the primary battlefield is daily and above.

Owner positioning (v2.5.0): this framework judges three-segment
structure and waits on the daily timeframe and above — weekly bars
set the structural context, daily bars carry the three-segment
judgement and the patience gate. Intraday timeframes (4h and below)
are the battlefield of AI quant and market makers, where a retail
trader is structurally disadvantaged on speed, data and cost; most
retail participants cannot win that contest, and this project does
not try. Intraday bars are demoted to entry-point refinement only:
they may fine-tune where a daily-qualified plan executes, never
originate a decision on their own.

The retail structural advantage this method relies on is the
opposite of speed: patience, no forced trading, no benchmark to
chase, and position discipline — waiting months for one qualified
setup is allowed. That is a structural advantage, not a promise:
positive expectancy remains unproven (see docs/BACKTEST_REPORT.md),
and larger timeframes are not empty territory either (trend-following
quant operates there too, under different size and drawdown
constraints).

Policy in code: a plan whose decision timeframe is below daily
returns WAIT with the reason stated, unless the operator passes an
explicit override flag — the override is recorded in the output so
the exception is never silent.
"""

import re

__all__ = [
    "PRIMARY_MINUTES",
    "parse_timeframe_minutes",
    "evaluate_timeframe_policy",
    "TIMEFRAME_POLICY_RATIONALE",
]

# One day. Decision timeframes at or above this are primary.
PRIMARY_MINUTES = 24 * 60

_UNIT_MINUTES = {"m": 1, "h": 60, "d": 24 * 60, "w": 7 * 24 * 60,
                 "M": 30 * 24 * 60}
_PATTERN = re.compile(r"^(\d+)\s*([mhdwM])$")

TIMEFRAME_POLICY_RATIONALE = (
    "primary battlefield is daily and above: weekly context, daily "
    "three-segment judgement and patience gate. Intraday (4h and "
    "below) is AI-quant / market-maker territory where retail is "
    "structurally disadvantaged on speed, data and cost; intraday "
    "bars refine entry points only and never originate a decision. "
    "The retail edge relied on here is patience, no forced trading "
    "and position discipline — a structural advantage, not a "
    "guarantee; positive expectancy is still unproven")


def parse_timeframe_minutes(timeframe):
    """Minutes per bar for labels like '15m', '4h', '1d', '1w', '1M'.

    Raises ValueError on anything unrecognised — an unknown timeframe
    must never silently count as primary.
    """
    if not isinstance(timeframe, str):
        raise ValueError("timeframe must be a string like '4h' or '1d'")
    match = _PATTERN.match(timeframe.strip())
    if not match:
        raise ValueError(
            f"unrecognised timeframe {timeframe!r}; use e.g. '15m', "
            "'1h', '4h', '1d', '1w', '1M'")
    count = int(match.group(1))
    if count < 1:
        raise ValueError("timeframe count must be >= 1")
    return count * _UNIT_MINUTES[match.group(2)]


def evaluate_timeframe_policy(decision_timeframe="1d",
                              allow_intraday_override=False):
    """Classify a decision timeframe under the large-timeframe policy.

    Returns a dict: primary (bool), refinement_only (bool),
    override_applied (bool), minutes, and a human-readable reason.
    Below-daily decisions are refinement-only and not primary unless
    ``allow_intraday_override`` is explicitly True, in which case the
    override is flagged in the result.
    """
    if not isinstance(allow_intraday_override, bool):
        raise ValueError("allow_intraday_override must be bool")
    minutes = parse_timeframe_minutes(decision_timeframe)
    primary = minutes >= PRIMARY_MINUTES
    override = bool(not primary and allow_intraday_override)
    if primary:
        reason = (f"decision timeframe {decision_timeframe} is daily "
                  "or above — primary battlefield")
    elif override:
        reason = (f"decision timeframe {decision_timeframe} is below "
                  "daily; explicit operator override applied and "
                  "recorded — intraday remains refinement territory, "
                  "not this framework's battlefield")
    else:
        reason = (f"decision timeframe {decision_timeframe} is below "
                  "daily — refinement only, not an independent "
                  "battlefield; judge structure and wait on daily "
                  "and above, use intraday bars only to refine the "
                  "entry point of a daily-qualified plan")
    return {
        "decision_timeframe": decision_timeframe,
        "minutes_per_bar": minutes,
        "primary": primary,
        "refinement_only": not primary,
        "override_applied": override,
        "allowed": primary or override,
        "reason": reason,
        "rationale": TIMEFRAME_POLICY_RATIONALE,
    }
