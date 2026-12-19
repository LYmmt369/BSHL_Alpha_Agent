"""Agent layer: market-agnostic OHLCV contract and structured trade plans.

Any AI agent (or human) can drive BSHL through this module:

    bars_large, bars_small = load_ohlcv_csv(...) / load_ohlcv_json(...)
    plan = build_trade_plan(symbol=..., market=..., large_bars=...,
                            small_bars=..., equity=..., leverage=...)

The default decision is WAIT: most of the time there is no qualified
opportunity, and the plan says so with the watch conditions that
would change it. Only when structure, right-side confirmation,
timeframe alignment, scenario conviction and risk gates all pass
together does a plan become actionable — a precise strike at a
high-certainty setup, not high-frequency trading, not gambling.

The output is a *plan*, never an order: direction, entry zone, stop
（守位 guard）, take-profit ladder, invalidation, timeframe alignment, Gann
time-window confluence, and a confidence block that lists its evidence
and what would change it. Confidence is an evidence tally, not a
calibrated probability of profit; this repo has no validated win rate
to calibrate against, and says so in every plan.

Timeframes (v2.5.0): the primary battlefield is daily and above —
weekly bars set structural context, daily bars carry the
three-segment judgement and the patience gate. Intraday bars (4h and
below) are AI-quant / market-maker territory and are demoted to
entry-point refinement only; a plan judged below daily returns WAIT
unless the operator passes an explicit, recorded override
(bshl.timeframe_policy). The retail advantage relied on is patience
and position discipline, not speed — a structural advantage, never
a guarantee; positive expectancy is still unproven.

Markets: the contract is instrument-agnostic (stocks, crypto spot,
futures/perpetual contracts, forex, commodities) because naked-K
structure only needs OHLCV. Market-specific facts (contract multiplier,
tick size, trading calendar, funding) are explicit inputs, never
guessed.
"""

import csv
from dataclasses import asdict, dataclass
import io
import json
import math
from typing import Protocol

from .fractal import Bar, multi_timeframe_setups, wilder_rsi, rsi_zone
from .gann import (cycle_windows_bars, gann_fan, reversal_window_score,
                   square_of_144_position, square_of_nine_angle)
from .risk import RiskLimits, plan_position, tp_sl_ladder
from .patience import QualificationThresholds, evaluate_patience
from .scenario import assess_structure, right_side_triggers, scenario_probabilities
from .instrument import adapt_thresholds, instrument_profile
from .nested import nested_timeframe_stack, timing_window
from .timeframe_policy import evaluate_timeframe_policy

__all__ = [
    "MARKETS",
    "load_ohlcv_csv",
    "load_ohlcv_json",
    "OHLCVAdapter",
    "TradePlan",
    "build_trade_plan",
]

MARKETS = ("stock", "crypto_spot", "crypto_contract", "futures",
           "forex", "commodity")


class OHLCVAdapter(Protocol):
    """Exchange/broker data adapter interface. Implementations live
    outside this repo and must declare provenance; a bundled live
    adapter is intentionally absent (no credentials in the repo)."""

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int) -> list:
        """Return closed bars as dicts with timestamp/open/high/low/
        close/volume keys, oldest first, or raise. Never fabricate."""
        ...


def _bar_from_row(row, index):
    try:
        timestamp = str(row["timestamp"])
        values = [float(row[name]) for name in ("open", "high", "low", "close")]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"row {index}: needs timestamp/open/high/low/close") from exc
    volume = row.get("volume")
    if volume is not None:
        try:
            volume = float(volume)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"row {index}: volume must be numeric") from exc
        if not math.isfinite(volume) or volume < 0:
            raise ValueError(f"row {index}: volume must be finite nonnegative")
    return Bar(timestamp, *values)  # Bar validates OHLC consistency


def _validate_series(bars):
    if len(bars) < 3:
        raise ValueError("need at least 3 closed bars")
    stamps = [bar.timestamp for bar in bars]
    if stamps != sorted(stamps) or len(set(stamps)) != len(stamps):
        raise ValueError("bars must be strictly increasing by timestamp; "
                         "sort and de-duplicate before calling")
    return bars


def load_ohlcv_csv(text):
    """Parse CSV text with header timestamp,open,high,low,close[,volume].

    Returns Bar list (closed bars only — the caller must not
    include the still-forming bar). Raises on malformed or unsorted data
    instead of silently repairing it.
    """
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("CSV needs a header row")
    bars = [_bar_from_row(row, i) for i, row in enumerate(reader)]
    return _validate_series(bars)


def load_ohlcv_json(text):
    """Parse JSON: a list of {timestamp,open,high,low,close[,volume]}."""
    try:
        rows = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid JSON") from exc
    if not isinstance(rows, list):
        raise ValueError("JSON must be a list of bar objects")
    bars = [_bar_from_row(row, i) for i, row in enumerate(rows)]
    return _validate_series(bars)


@dataclass(frozen=True)
class TradePlan:
    symbol: str
    market: str
    direction: str               # long | short | none
    status: str                  # actionable_plan | watch | no_setup | blocked
    entry_zone: tuple | None     # (low, high) around 启位 (ignition)
    stop_price: float | None     # 守位 (guard)
    take_profit_ladder: tuple
    invalidation: str
    timeframe_alignment: dict
    gann_confluence: dict
    position: dict | None
    confidence: dict             # evidence tally, not a probability
    blockers: tuple
    decision: str = "WAIT"       # WAIT (default) | QUALIFIED
    patience: dict = None        # patience-gate checks + watch conditions
    scenario: dict = None        # three-segment scenario probabilities
    right_side: dict = None      # confirmation trigger state
    levels: dict = None          # dual-display 锚K/守位/启位 + English
    nested_timeframes: dict = None  # yearly>quarterly>monthly>weekly>daily stack
    timing_window: dict = None   # expected validity/confirmation window
    instrument_profile: dict = None  # liquidity/volatility adaptation
    disclaimer: str = ("Plan only, not an order and not financial advice. "
                       "No win rate is claimed; confidence is an evidence "
                       "tally, not a probability of profit.")

    def to_dict(self):
        return asdict(self)


def _latest_actionable(setups):
    """Most recent confirmed/triggered setup, aligned ones preferred."""
    live = [m for m in setups if m.setup.status in ("confirmed", "triggered")]
    if not live:
        return None
    live.sort(key=lambda m: (m.aligned, m.setup.verify_index))
    return live[-1]


def _scenario_block(small_bars, bias, market, gann_score, volumes=None):
    """Three-segment scenario probabilities for the current segment.

    Heuristic model estimates with disclosed evidence weights; the
    leading scenario never overrides right-side confirmation gates.
    """
    state = assess_structure(small_bars, large_bias=bias)
    rsi = wilder_rsi([b.close for b in small_bars])[-1]
    volume_ratio = None
    if volumes and len(volumes) >= 20:
        recent = sum(volumes[-5:]) / 5
        base = sum(volumes[-20:-5]) / 15
        if base > 0:
            volume_ratio = recent / base
    assessment = scenario_probabilities(
        state, large_bias=bias, rsi=rsi,
        rsi_market="crypto" if market.startswith("crypto") else "stock",
        gann_score=gann_score, volume_ratio=volume_ratio)
    return assessment.to_dict()


def build_trade_plan(*, symbol, market, large_bars, small_bars, equity,
                     leverage=1.0, limits=RiskLimits(), atr_pct=None,
                     maintenance_margin_rate=0.005, contract_multiplier=1.0,
                     gann_price_per_bar=None, gann_square144_price_per_unit=None,
                     entry_zone_fraction=0.002,
                     thresholds=QualificationThresholds(),
                     decision_timeframe="1d", context_timeframe="1w",
                     allow_intraday_override=False,
                     calendar_market=True, instrument_class=None):
    """Build one structured plan from multi-timeframe naked-K structure.

    Weekly context (``large_bars``, ``context_timeframe``) sets
    direction; daily decision bars (``small_bars``,
    ``decision_timeframe``, default "1d") carry the judgement, and
    their 锚K (AnchorK)/验K (VerifyK)/回K (RetestK) refine
    entry （启位 (ignition)） and stop （守位 guard）. Gann confluence is measured from the
    small-timeframe 锚K (AnchorK): bar-count cycles to the latest bar, fan-line
    proximity (only when the caller supplies scaling), Square-of-Nine
    angle from 锚K (AnchorK) extreme to latest close. Risk sizing and blockers
    come from bshl.risk. A plan with blockers is returned as blocked,
    never quietly resized into compliance.
    """
    if market not in MARKETS:
        raise ValueError(f"market must be one of {MARKETS}")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a nonempty string")
    if isinstance(entry_zone_fraction, bool) \
            or not isinstance(entry_zone_fraction, (int, float)) \
            or not math.isfinite(entry_zone_fraction) \
            or not 0 <= entry_zone_fraction < 0.1:
        raise ValueError("entry_zone_fraction must be in [0, 0.1)")

    if instrument_class is None:
        instrument_class = {
            "crypto_spot": "crypto", "crypto_contract": "crypto",
            "stock": "stock", "forex": "forex",
            "commodity": "commodity", "futures": "commodity",
        }[market]
    profile = instrument_profile(small_bars, instrument_class)
    if thresholds == QualificationThresholds():
        thresholds, adaptation = adapt_thresholds(thresholds, profile)
    else:
        # Explicit caller thresholds are respected as given;
        # adaptation never silently rewrites an explicit choice.
        adaptation = {"base_min_support":
                      thresholds.min_support_probability,
                      "delta": 0.0,
                      "adapted_min_support":
                      thresholds.min_support_probability,
                      "reason": "explicit caller thresholds respected"}
    profile["threshold_adaptation"] = adaptation
    setups = multi_timeframe_setups(large_bars, small_bars)
    bias = setups[0].bias if setups else "none"
    chosen = _latest_actionable(setups)
    policy = evaluate_timeframe_policy(
        decision_timeframe,
        allow_intraday_override=allow_intraday_override)
    alignment = {"large_timeframe_bias": bias,
                 "context_timeframe": context_timeframe,
                 "decision_timeframe": decision_timeframe,
                 "timeframe_policy": policy,
                 "aligned": bool(chosen and chosen.aligned),
                 "counter_bias_override_required": bool(chosen
                                                        and not chosen.aligned)}
    if chosen is None:
        return TradePlan(
            symbol=symbol, market=market, direction="none",
            status="no_setup", entry_zone=None, stop_price=None,
            take_profit_ladder=(),
            invalidation="no confirmed swing structure on either timeframe",
            timeframe_alignment=alignment, gann_confluence={},
            position=None,
            confidence={"score": 0, "evidence": [],
                        "meaning": "evidence tally, not a probability"},
            blockers=("no confirmed 锚K (AnchorK)/验K (VerifyK) structure",),
            decision="WAIT",
            patience=evaluate_patience(
                scenario=_scenario_block(small_bars, bias, market, None),
                right_side=None, aligned=False,
                blockers=("no confirmed structure",),
                has_structure=False, direction="none",
                thresholds=thresholds,
                decision_timeframe=decision_timeframe,
                allow_intraday_override=allow_intraday_override),
            scenario=_scenario_block(small_bars, bias, market, None),
            right_side=None,
            levels={"anchor": None, "guard": None, "ignition": None,
                    "labels": "锚K AnchorK / 守位 guard / 启位 ignition"},
            nested_timeframes=nested_timeframe_stack(
                small_bars, calendar_market=calendar_market),
            timing_window=None, instrument_profile=profile)

    setup = chosen.setup
    direction = "long" if setup.kind == "bottom" else "short"
    entry = setup.ignition_level
    stop = setup.guard_level
    zone = (entry * (1 - entry_zone_fraction),
            entry * (1 + entry_zone_fraction))
    ladder = tuple(tp_sl_ladder(entry, stop, direction))

    # Gann confluence from the 锚K (AnchorK).
    latest_index = len(small_bars) - 1
    latest_close = small_bars[-1].close
    hits = cycle_windows_bars(setup.anchor_index, latest_index)
    angle_distance_pct = None
    if gann_price_per_bar is not None:
        fan = gann_fan(setup.guard_level, latest_index - setup.anchor_index,
                       gann_price_per_bar,
                       "up" if direction == "long" else "down")
        if fan:
            angle_distance_pct = min(
                abs(latest_close - level) / latest_close * 100
                for level in fan.values())
    # Square of 144 needs explicit price-per-unit scaling; fall back to
    # the fan scaling (1 unit = 1 bar step) only when the caller gave
    # one, and disclose which was used.
    square144 = None
    square144_scaling = None
    unit = gann_square144_price_per_unit
    if unit is not None:
        square144_scaling = "explicit gann_square144_price_per_unit"
    elif gann_price_per_bar is not None:
        unit = gann_price_per_bar
        square144_scaling = "derived from gann_price_per_bar (1 unit = 1 bar)"
    if unit is not None:
        square144 = square_of_144_position(
            setup.guard_level, unit, latest_close,
            latest_index - setup.anchor_index,
            direction="up" if direction == "long" else "down")
    window = reversal_window_score(
        cycle_hits=hits, angle_distance_pct=angle_distance_pct,
        square9_angle_deg=square_of_nine_angle(latest_close,
                                               setup.guard_level),
        fractal_confirmed=True, timeframe_aligned=chosen.aligned,
        square144=square144)
    gann = {"score": window.score, "label": window.label,
            "evidence": list(window.evidence),
            "cycle_hits": hits,
            "square144": square144,
            "square144_scaling": square144_scaling,
            "meaning": "confluence tally, not a reversal probability"}

    position = plan_position(
        equity=equity, entry_price=entry, stop_price=stop,
        direction=direction, leverage=leverage, limits=limits,
        atr_pct=atr_pct, maintenance_margin_rate=maintenance_margin_rate,
        contract_multiplier=contract_multiplier)
    blockers = list(position.blockers)
    if not chosen.aligned:
        blockers.append("setup runs against larger-timeframe bias; "
                        "explicit human override required")
    first_rr = ladder[0]["reward_risk"] if ladder else 0
    if first_rr < limits.min_reward_risk and len(ladder) < 2:
        blockers.append("reward/risk below configured minimum")

    # Evidence tally: structure, alignment, RSI zone, Gann confluence.
    evidence = [f"{setup.kind} structure {setup.status} "
                f"(锚K (AnchorK) bar {setup.anchor_index}, 验K (VerifyK) bar {setup.verify_index})"]
    score = 30
    if setup.status == "triggered":
        score += 15
        evidence.append("回K (RetestK) retest of 启位 (ignition) already printed")
    if chosen.aligned:
        score += 20
        evidence.append("aligned with larger-timeframe bias")
    rsi = wilder_rsi([b.close for b in small_bars])[-1]
    zone_name = rsi_zone(rsi, "crypto" if market.startswith("crypto")
                         else "stock")
    if (direction == "long" and zone_name == "oversold") or \
            (direction == "short" and zone_name == "overbought"):
        score += 10
        evidence.append(f"RSI {rsi:.1f} in {zone_name} zone")
    elif zone_name != "unknown":
        evidence.append(f"RSI {rsi:.1f} neutral/opposing zone ({zone_name})")
    score += round(window.score * 0.25)
    evidence.append(f"Gann confluence {window.label} ({window.score:g}/100)")

    nested = nested_timeframe_stack(
        small_bars, calendar_market=calendar_market)
    if nested["alignment_share"] is not None:
        score += round(10 * nested["alignment_share"])
        evidence.append(
            "nested stack （大小套娃） alignment "
            f"{len(nested['agreeing_levels'])}/"
            f"{len(nested['readable_context_levels'])} context levels "
            f"agree; next-larger ({nested['next_larger_level']}) "
            "momentum （动势） "
            + ("with" if nested["larger_momentum_with_setup"]
               else "against/neutral to") + " the setup")
    window_estimate = timing_window(
        structure_bars=max(1, latest_index - setup.anchor_index + 1),
        decision_timeframe=decision_timeframe,
        scale=profile["timing_window_scale"])
    triggers = right_side_triggers(setup, small_bars)
    scenario = _scenario_block(small_bars, bias, market, window.score)
    patience = evaluate_patience(
        scenario=scenario, right_side=triggers,
        aligned=chosen.aligned, blockers=tuple(blockers),
        has_structure=True, direction=direction,
        ignition_level=entry, guard_level=stop, thresholds=thresholds,
        decision_timeframe=decision_timeframe,
        allow_intraday_override=allow_intraday_override)
    # WAIT is the default outcome of this method. actionable_plan is
    # reserved for the rare setup where every patience gate passes
    # together; anything less is watch/blocked with watch conditions.
    status = "blocked" if blockers else (
        "actionable_plan" if patience["qualified"] else "watch")
    return TradePlan(
        symbol=symbol, market=market, direction=direction, status=status,
        entry_zone=zone, stop_price=stop, take_profit_ladder=ladder,
        invalidation=(f"close beyond 守位 (guard) {stop:g} invalidates the "
                      f"{setup.kind} swing structure"),
        timeframe_alignment=alignment, gann_confluence=gann,
        position=asdict(position),
        confidence={"score": min(100, score), "evidence": evidence,
                    "meaning": "evidence tally, not a probability; "
                               "no validated win rate exists for this setup"},
        blockers=tuple(blockers),
        decision=patience["decision"], patience=patience,
        scenario=scenario,
        right_side=triggers,
        levels={"anchor_index": setup.anchor_index,
                "anchor": "锚K (AnchorK)",
                "guard": stop, "guard_label": "守位 (guard)",
                "ignition": entry, "ignition_label": "启位 (ignition)",
                "verify_index": setup.verify_index,
                "verify_label": "验K (VerifyK)",
                "retest_index": setup.retest_index,
                "retest_label": "回K (RetestK)"},
        nested_timeframes=nested, timing_window=window_estimate,
        instrument_profile=profile)
