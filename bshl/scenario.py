"""Three-segment structure scenarios: probabilistic, right-side reading.

Core definition (owner, distilled from the author's hands-on trading
experience and lessons learned): from the *current* K-line segment, judge
the probability of a three-segment structure — segment 1 impulse,
segment 2 pullback, segment 3 continuation or failure — then pinpoint
the swing lowest/highest points （锚K AnchorK / 守位 guard / 启位 ignition） to set entry/exit
positions. The larger timeframe supplies segment context; the smaller
timeframe pinpoints extremes.

This is deliberately NOT mechanical, programmatic signal trading and not
rigid formula-fitting: the output is competing scenarios for the probable
future path, each with its evidence, the right-side confirmation trigger
that would upgrade it, and the price action that would invalidate it.
Action is right-side only: wait for structure confirmation （验K (VerifyK) close
beyond 启位 (ignition)， then 回K (RetestK) retest holding) before positioning inside the
confirmed structure. It never claims to predict exact tops or bottoms
(left-side guessing), and backtests are a validation tool for the
reading, not the product.

Probabilities are transparent heuristic model estimates: disclosed prior
weights per phase, adjusted by disclosed evidence weights, normalised to
sum to 1. They are NOT calibrated frequencies and NOT guarantees. Use
``log_prediction`` + ``brier_score`` / ``calibration_summary`` to track
out-of-sample calibration before trusting any number.
"""

from dataclasses import asdict, dataclass
import json
import math
import os

from .fractal import Bar, find_bottom_fractals, find_top_fractals

__all__ = [
    "Segment",
    "StructureState",
    "Scenario",
    "ScenarioAssessment",
    "assess_structure",
    "scenario_probabilities",
    "right_side_triggers",
    "PredictionRecord",
    "log_prediction",
    "brier_score",
    "calibration_summary",
    "SCENARIO_NAMES",
]

SCENARIO_NAMES = ("continuation", "deep_pullback_then_continuation",
                  "reversal", "range")

_GOLDEN = (0.382, 0.5, 0.618, 0.786)


@dataclass(frozen=True)
class Segment:
    number: int            # 1 impulse | 2 pullback | 3 continuation/failure
    role: str
    direction: str         # up | down
    start_index: int
    end_index: int
    start_price: float
    end_price: float
    extreme_price: float   # swing lowest/highest pinpointed in this segment


@dataclass(frozen=True)
class StructureState:
    phase: str             # segment1_impulse | segment2_pullback |
                           # segment3_continuation | segment3_failure |
                           # no_structure
    direction: str         # long | short | none (impulse direction)
    segments: tuple        # tuple[Segment, ...]
    retracement: float | None   # segment2 depth / segment1 length
    anchor_index: int | None    # 锚K (AnchorK) of the governing extreme
    guard_level: float | None   # 守位 (guard)
    ignition_level: float | None  # 启位 (ignition)
    evidence: tuple
    transitions: tuple     # what evidence moves the state next
    inner: dict | None = None  # nested three-segment reading inside
                               # outer segment 2/3 (see assess_structure)


@dataclass(frozen=True)
class Scenario:
    name: str
    probability: float     # heuristic model estimate, sums to 1 across set
    evidence: tuple
    confirm_trigger: str   # right-side trigger that upgrades this scenario
    invalidation: str
    right_side_action: str


@dataclass(frozen=True)
class ScenarioAssessment:
    state: StructureState
    scenarios: tuple       # tuple[Scenario, ...] sorted desc by probability
    leading: str
    meaning: str = ("Heuristic model estimates from disclosed evidence "
                    "weights; not calibrated frequencies, not guarantees. "
                    "Track out-of-sample calibration before relying on them.")

    def to_dict(self):
        return asdict(self)


def _validate_bars(bars):
    bars = list(bars)
    for bar in bars:
        if not isinstance(bar, Bar):
            raise TypeError("bars must be Bar instances")
    if len(bars) < 5:
        raise ValueError("need at least 5 closed bars to read structure")
    return bars


def _swings(bars):
    """Alternating swing extremes [(index, kind, price)], oldest first.

    Consecutive same-kind extremes collapse to the more extreme one, so
    the sequence strictly alternates bottom/top — the skeleton the
    three-segment reading is built on.
    """
    raw = []
    for s in find_bottom_fractals(bars):
        raw.append((s.anchor_index, "bottom", bars[s.anchor_index].low))
    for s in find_top_fractals(bars):
        raw.append((s.anchor_index, "top", bars[s.anchor_index].high))
    raw.sort()
    out = []
    for item in raw:
        if out and out[-1][1] == item[1]:
            prev = out[-1]
            more_extreme = (item[2] < prev[2] if item[1] == "bottom"
                            else item[2] > prev[2])
            if more_extreme:
                out[-1] = item
        else:
            out.append(item)
    return out


def assess_structure(bars, *, large_bias="none", _depth=0):
    """Read the current three-segment state from closed bars.

    The last completed impulse (swing A -> swing B) and the move since B
    define the state: shallow counter-move = still segment 1; orderly
    retracement holding above/below A = segment 2; close beyond B after
    the pullback = segment 3 continuation; break of A = segment 3
    failure (the structure the scenarios were built on is gone).
    ``large_bias`` ('long'/'short'/'none') is segment context from the
    larger timeframe, recorded as evidence, never silently overriding
    the small-timeframe reading.
    """
    if large_bias not in ("long", "short", "none"):
        raise ValueError("large_bias must be 'long', 'short' or 'none'")
    bars = _validate_bars(bars)
    swings = _swings(bars)
    latest = len(bars) - 1
    if len(swings) < 2:
        return StructureState(
            phase="no_structure", direction="none", segments=(),
            retracement=None, anchor_index=None, guard_level=None,
            ignition_level=None,
            evidence=("fewer than two alternating swing extremes; "
                      "no three-segment structure to judge",),
            transitions=("a confirmed 锚K (AnchorK)/验K (VerifyK) pair establishes segment 1",))

    # Governing impulse = largest-amplitude recent swing pair; smaller
    # later swings are segment 2/3 detail inside it, not a new structure.
    pairs = list(zip(swings, swings[1:]))
    (a_idx, a_kind, a_price), (b_idx, b_kind, b_price) = max(
        pairs, key=lambda pair: abs(pair[1][2] - pair[0][2]))
    direction = "long" if a_kind == "bottom" else "short"
    up = direction == "long"
    impulse_len = abs(b_price - a_price)
    # Current counter-move extreme since B (segment 2 candidate).
    since = bars[b_idx:]
    c_price = min(x.low for x in since) if up else max(x.high for x in since)
    c_idx = b_idx + (min(range(len(since)), key=lambda i: since[i].low)
                     if up else
                     max(range(len(since)), key=lambda i: since[i].high))
    retracement = (abs(c_price - b_price) / impulse_len
                   if impulse_len > 0 else None)
    close = bars[latest].close
    broke_origin = close < a_price if up else close > a_price
    beyond_impulse_end = close > b_price if up else close < b_price

    seg1 = Segment(1, "impulse", "up" if up else "down", a_idx, b_idx,
                   a_price, b_price, b_price)
    evidence = [f"segment 1 impulse {a_price:g} -> {b_price:g} "
                f"({'up' if up else 'down'})"]
    if large_bias != "none":
        evidence.append(
            f"larger-timeframe bias {large_bias} "
            f"({'aligned' if large_bias == direction else 'opposing'} "
            "with segment 1)")

    # Governing 锚K (AnchorK): origin extreme of the impulse for long/short context.
    anchor_index = a_idx
    guard = a_price
    ignition = bars[a_idx].high if up else bars[a_idx].low

    if broke_origin:
        phase = "segment3_failure"
        segments = (seg1, Segment(2, "pullback", "down" if up else "up",
                                   b_idx, c_idx, b_price, c_price, c_price),
                    Segment(3, "failure", "down" if up else "up",
                            c_idx, latest, c_price, close, close))
        evidence.append(f"close {close:g} broke segment origin {a_price:g}; "
                        "three-segment continuation structure failed")
        transitions = ("a new opposite 锚K (AnchorK)/验K (VerifyK) pair starts a fresh "
                       "segment 1 in the reversal direction",)
    elif beyond_impulse_end and retracement is not None and retracement >= 0.236:
        phase = "segment3_continuation"
        segments = (seg1, Segment(2, "pullback", "down" if up else "up",
                                   b_idx, c_idx, b_price, c_price, c_price),
                    Segment(3, "continuation", "up" if up else "down",
                            c_idx, latest, c_price, close, close))
        evidence.append(f"pullback retraced {retracement:.1%} then close "
                        f"{close:g} exceeded segment 1 end {b_price:g}; "
                        "segment 3 continuation confirmed on the right side")
        transitions = ("a new pullback that holds above/below the segment 3 "
                       "extreme starts the next three-segment reading",
                       f"close back through {b_price:g} downgrades to range")
    elif retracement is not None and retracement >= 0.236:
        phase = "segment2_pullback"
        segments = (seg1, Segment(2, "pullback", "down" if up else "up",
                                   b_idx, c_idx, b_price, c_price, c_price))
        evidence.append(f"segment 2 pullback retraced {retracement:.1%} of "
                        "segment 1; origin still holding")
        transitions = (f"验K (VerifyK)-style close beyond {b_price:g} upgrades to "
                       "segment 3 continuation",
                       f"close beyond origin {a_price:g} （守位 (guard)） marks "
                       "segment 3 failure / reversal")
    else:
        phase = "segment1_impulse"
        segments = (seg1,)
        evidence.append("counter-move still shallow (<23.6% retracement); "
                        "segment 1 impulse not yet answered by segment 2")
        transitions = ("an orderly retracement >=23.6% opens segment 2; "
                       "chasing here is left-side, wait for the pullback",)

    inner = None
    if _depth == 0 and phase in ("segment2_pullback",
                                 "segment3_continuation",
                                 "segment3_failure") and b_idx >= 1 \
            and len(bars) - (b_idx - 1) >= 8:
        # Nested reading: the outer segment 2/3 move subdivides into its
        # own three segments. Slice from just before the outer impulse
        # end so the inner governing impulse is the segment-2 leg, not
        # the outer segment 1. One level only; deeper nesting is read by
        # switching timeframe, per the method.
        offset = b_idx - 1
        inner_state = assess_structure(bars[offset:], large_bias=direction,
                                       _depth=1)
        inner_amp = (abs(inner_state.segments[0].end_price
                         - inner_state.segments[0].start_price)
                     if inner_state.segments else 0.0)
        if (inner_state.phase != "no_structure"
                and 0 < inner_amp < impulse_len):
            inner = {
                "phase": inner_state.phase,
                "direction": inner_state.direction,
                "relation": ("aligned" if inner_state.direction == direction
                             else "opposing"),
                "retracement": inner_state.retracement,
                "anchor_index": (inner_state.anchor_index + offset
                                 if inner_state.anchor_index is not None
                                 else None),
                "guard_level": inner_state.guard_level,
                "ignition_level": inner_state.ignition_level,
                "segments": [
                    {"number": s.number, "role": s.role,
                     "direction": s.direction,
                     "start_index": s.start_index + offset,
                     "end_index": s.end_index + offset,
                     "start_price": s.start_price,
                     "end_price": s.end_price,
                     "extreme_price": s.extreme_price}
                    for s in inner_state.segments],
                "evidence": list(inner_state.evidence),
                "meaning": ("nested three-segment reading inside outer "
                            f"{phase}; inner direction "
                            f"{inner_state.direction} vs outer {direction}"),
            }
            evidence.append(
                f"nested inner structure: {inner_state.phase} "
                f"({inner['relation']} with outer direction)")

    return StructureState(
        phase=phase, direction=direction, segments=segments,
        retracement=retracement, anchor_index=anchor_index,
        guard_level=guard, ignition_level=ignition,
        evidence=tuple(evidence), transitions=tuple(transitions),
        inner=inner)


# Disclosed priors per phase (log-weights). Heuristic starting points from
# the author's practice, openly not fitted frequencies.
_PRIORS = {
    "segment1_impulse": {"continuation": 0.9,
                         "deep_pullback_then_continuation": 0.7,
                         "reversal": -0.4, "range": 0.0},
    "segment2_pullback": {"continuation": 0.7,
                          "deep_pullback_then_continuation": 0.6,
                          "reversal": 0.0, "range": 0.1},
    "segment3_continuation": {"continuation": 1.1,
                              "deep_pullback_then_continuation": 0.2,
                              "reversal": -0.7, "range": 0.0},
    "segment3_failure": {"continuation": -0.8,
                         "deep_pullback_then_continuation": -0.3,
                         "reversal": 1.0, "range": 0.3},
    "no_structure": {"continuation": -0.3,
                     "deep_pullback_then_continuation": -0.3,
                     "reversal": -0.3, "range": 1.0},
}


def scenario_probabilities(state, *, large_bias="none", rsi=None,
                           rsi_market="stock", rsi_divergence=False,
                           gann_score=None, volume_ratio=None,
                           guard_intact=True):
    """Competing future-path scenarios with heuristic probabilities.

    Evidence adjustments (all disclosed, additive log-weights):
    timeframe alignment ±0.5; retracement depth vs golden levels
    (shallow favours continuation, 61.8–78.6% favours deep-pullback-
    then-continuation, >100% favours reversal); RSI extreme against the
    impulse +0.3 reversal, divergence +0.4 reversal; Gann reversal-window
    tally scaled to at most ±0.4 toward reversal; volume expansion on
    (auxiliary layers, capped: Gann time-price and Fibonacci
    retracement evidence are attention aids only — neither can be
    100% accurate in theory or reality, neither is ever decisive
    alone, and both are capped below the weight of structure,
    alignment and guard integrity. The core logic is catching
    entry/exit from current market data and waiting; no random
    trading); volume expansion on
    the pullback (ratio >1.2) +0.3 reversal, contraction (<0.8) +0.3
    continuation; broken 守位 (guard) +0.8 reversal. Softmax-normalised to sum
    to 1. These are model estimates to be calibration-tracked, never
    guarantees.
    """
    if not isinstance(state, StructureState):
        raise TypeError("state must be a StructureState")
    if large_bias not in ("long", "short", "none"):
        raise ValueError("large_bias must be 'long', 'short' or 'none'")
    if gann_score is not None and (isinstance(gann_score, bool)
                                   or not isinstance(gann_score, (int, float))
                                   or not math.isfinite(gann_score)
                                   or not 0 <= gann_score <= 100):
        raise ValueError("gann_score must be in [0, 100]")
    if volume_ratio is not None and (isinstance(volume_ratio, bool)
                                     or not isinstance(volume_ratio, (int, float))
                                     or not math.isfinite(volume_ratio)
                                     or volume_ratio < 0):
        raise ValueError("volume_ratio must be finite nonnegative")

    weights = dict(_PRIORS[state.phase])
    notes = {name: [] for name in SCENARIO_NAMES}
    notes["continuation"].append(f"phase prior: {state.phase}")

    if large_bias != "none" and state.direction != "none":
        if large_bias == state.direction:
            weights["continuation"] += 0.5
            weights["deep_pullback_then_continuation"] += 0.3
            weights["reversal"] -= 0.3
            notes["continuation"].append("larger timeframe aligned (+0.5)")
        else:
            weights["continuation"] -= 0.5
            weights["reversal"] += 0.4
            weights["range"] += 0.2
            notes["reversal"].append("larger timeframe opposing (+0.4)")

    r = state.retracement
    if r is not None and state.phase in ("segment2_pullback",
                                         "segment3_continuation",
                                         "segment3_failure"):
        if r < 0.382:
            weights["continuation"] += 0.4
            notes["continuation"].append(
                f"shallow retracement {r:.1%} (<38.2%) (+0.4)")
        elif r < 0.618:
            weights["continuation"] += 0.2
            weights["deep_pullback_then_continuation"] += 0.2
            notes["continuation"].append(
                f"orderly retracement {r:.1%} (38.2–61.8%) (+0.2)")
        elif r <= 0.786:
            weights["deep_pullback_then_continuation"] += 0.5
            weights["continuation"] -= 0.2
            weights["reversal"] += 0.2
            notes["deep_pullback_then_continuation"].append(
                f"deep golden-zone retracement {r:.1%} (61.8–78.6%) (+0.5)")
        elif r <= 1.0:
            weights["reversal"] += 0.5
            weights["deep_pullback_then_continuation"] += 0.1
            notes["reversal"].append(
                f"retracement {r:.1%} beyond 78.6%, structure strained (+0.5)")
        else:
            weights["reversal"] += 0.8
            notes["reversal"].append(
                f"retracement {r:.1%} beyond origin, structure broken (+0.8)")

    if rsi is not None:
        if isinstance(rsi, bool) or not isinstance(rsi, (int, float)) \
                or not math.isfinite(rsi) or not 0 <= rsi <= 100:
            raise ValueError("rsi must be in [0, 100]")
        overbought, oversold = (90.0, 10.0) if rsi_market == "crypto" \
            else (80.0, 20.0)
        against = (state.direction == "long" and rsi >= overbought) or \
                  (state.direction == "short" and rsi <= oversold)
        if against:
            weights["reversal"] += 0.3
            weights["range"] += 0.1
            notes["reversal"].append(
                f"RSI {rsi:.1f} at extreme against impulse (+0.3)")
    if rsi_divergence:
        weights["reversal"] += 0.4
        notes["reversal"].append("RSI divergence against impulse (+0.4)")

    if gann_score is not None:
        shift = (gann_score - 50.0) / 50.0 * 0.4
        weights["reversal"] += shift
        weights["continuation"] -= shift * 0.5
        notes["reversal"].append(
            f"Gann time-window tally {gann_score:g}/100 ({shift:+.2f})")

    if volume_ratio is not None:
        if volume_ratio > 1.2:
            weights["reversal"] += 0.3
            notes["reversal"].append(
                f"pullback volume expanding x{volume_ratio:.2f} (+0.3)")
        elif volume_ratio < 0.8:
            weights["continuation"] += 0.3
            notes["continuation"].append(
                f"pullback volume contracting x{volume_ratio:.2f} (+0.3)")

    if not guard_intact:
        weights["reversal"] += 0.8
        weights["continuation"] -= 0.5
        notes["reversal"].append("守位 (guard) broken (+0.8)")

    peak = max(weights.values())
    raw = {k: math.exp(v - peak) for k, v in weights.items()}
    total = sum(raw.values())
    probs = {k: v / total for k, v in raw.items()}

    guard = state.guard_level
    seg_end = state.segments[0].end_price if state.segments else None
    triggers = {
        "continuation": (
            f"right-side: 验K (VerifyK) close beyond segment 1 end {seg_end:g}, "
            "then 回K (RetestK) retest holding 启位 (ignition)" if seg_end is not None else
            "right-side: confirmed 锚K (AnchorK)/验K (VerifyK) in impulse direction"),
        "deep_pullback_then_continuation": (
            "right-side: pullback reaches 61.8–78.6% zone, prints a "
            "smaller-timeframe 锚K (AnchorK), 验K (VerifyK) closes back beyond its 启位 (ignition)"),
        "reversal": (
            f"right-side: close beyond 守位 (guard) {guard:g} plus opposite "
            "锚K (AnchorK)/验K (VerifyK) confirmation" if guard is not None else
            "right-side: opposite 锚K (AnchorK)/验K (VerifyK) confirmation"),
        "range": "right-side: repeated failure at both segment extremes "
                 "without a confirming close",
    }
    invalidations = {
        "continuation": (f"close beyond 守位 (guard) {guard:g}" if guard is not None
                         else "structure origin breaks"),
        "deep_pullback_then_continuation": (
            f"close beyond 守位 (guard) {guard:g} without recovery"
            if guard is not None else "pullback breaks structure origin"),
        "reversal": "close back beyond segment 1 end in impulse direction",
        "range": "confirming close beyond either range extreme （验K (VerifyK)）",
    }
    actions = {
        "continuation": "position only after confirmation trigger; "
                        "stop at 守位 (guard)， exits at segment extremes",
        "deep_pullback_then_continuation": "wait for the deep zone and "
                        "its own 验K (VerifyK); no catching the fall (left-side)",
        "reversal": "exit/hedge impulse-direction exposure on trigger; "
                    "reverse only after opposite confirmation",
        "range": "stand aside or trade extremes only with confirmation; "
                 "no mid-range entries",
    }
    scenarios = tuple(sorted(
        (Scenario(name=name, probability=probs[name],
                  evidence=tuple(notes[name]) or ("phase prior only",),
                  confirm_trigger=triggers[name],
                  invalidation=invalidations[name],
                  right_side_action=actions[name])
         for name in SCENARIO_NAMES),
        key=lambda s: s.probability, reverse=True))
    return ScenarioAssessment(state=state, scenarios=scenarios,
                              leading=scenarios[0].name)


def right_side_triggers(setup, bars):
    """Right-side confirmation state for one 锚K (AnchorK)/验K (VerifyK)/回K (RetestK) setup.

    Actionable only when BOTH have printed: 验K (VerifyK) closed beyond 启位 (ignition) AND
    回K (RetestK) retraced to 启位 (ignition) and held (its close back on the impulse side).
    A setup that is merely pending/confirmed is a watch item — entering
    before confirmation is left-side guessing, which this method refuses.
    """
    bars = _validate_bars(bars)
    verify_done = setup.verify_index is not None
    retest_done = setup.retest_index is not None
    retest_holding = False
    if retest_done:
        bar = bars[setup.retest_index]
        retest_holding = (bar.close >= setup.ignition_level
                          if setup.kind == "bottom"
                          else bar.close <= setup.ignition_level)
    guard_intact = setup.invalidated_index is None \
        and setup.stopped_index is None
    actionable = bool(verify_done and retest_done and retest_holding
                      and guard_intact and not setup.retest_gap_through)
    return {
        "verify_close_beyond_ignition": verify_done,
        "retest_printed": retest_done,
        "retest_holding": retest_holding,
        "guard_intact": guard_intact,
        "gap_through_retest": setup.retest_gap_through,
        "actionable_right_side": actionable,
        "meaning": ("right-side entry window open" if actionable else
                    "watch only: confirmation incomplete, entering now "
                    "would be left-side prediction"),
    }


# --- Calibration tracking -------------------------------------------------
# Probabilities earn trust only by being scored out-of-sample.

@dataclass(frozen=True)
class PredictionRecord:
    timestamp: str
    symbol: str
    phase: str
    probabilities: dict      # scenario name -> probability (sums to 1)
    outcome: str | None = None   # realised scenario name, filled later

    def __post_init__(self):
        if set(self.probabilities) != set(SCENARIO_NAMES):
            raise ValueError("probabilities must cover exactly the "
                             "four scenarios")
        total = sum(self.probabilities.values())
        if not math.isfinite(total) or abs(total - 1.0) > 1e-6:
            raise ValueError("probabilities must sum to 1")
        for value in self.probabilities.values():
            if not 0.0 <= value <= 1.0:
                raise ValueError("probabilities must be in [0, 1]")
        if self.outcome is not None and self.outcome not in SCENARIO_NAMES:
            raise ValueError("outcome must be a scenario name")


def log_prediction(path, record):
    """Append one prediction as JSONL; returns the path written."""
    if not isinstance(record, PredictionRecord):
        raise TypeError("record must be a PredictionRecord")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
    return path


def _scored(records):
    scored = [r for r in records if r.outcome is not None]
    if not scored:
        raise ValueError("no records with realised outcomes to score")
    return scored


def brier_score(records):
    """Mean multi-class Brier score (lower is better; 0 is perfect).

    A uniform 25/25/25/25 forecast scores 0.75; beat that out-of-sample
    before claiming the probabilities carry information.
    """
    scored = _scored(records)
    total = 0.0
    for record in scored:
        total += sum((record.probabilities[name]
                      - (1.0 if name == record.outcome else 0.0)) ** 2
                     for name in SCENARIO_NAMES)
    return total / len(scored)


def calibration_summary(records, bins=5):
    """Reliability table: forecast bin vs realised frequency per scenario."""
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("bins must be a positive integer")
    scored = _scored(records)
    table = []
    for b in range(bins):
        low, high = b / bins, (b + 1) / bins
        forecasts = []
        hits = 0
        for record in scored:
            for name in SCENARIO_NAMES:
                p = record.probabilities[name]
                if low <= p < high or (b == bins - 1 and p == 1.0):
                    forecasts.append(p)
                    hits += 1 if name == record.outcome else 0
        table.append({
            "bin": (low, high),
            "count": len(forecasts),
            "mean_forecast": (sum(forecasts) / len(forecasts)
                              if forecasts else None),
            "realised_frequency": (hits / len(forecasts)
                                   if forecasts else None),
        })
    return {"n": len(scored), "brier": brier_score(scored), "bins": table,
            "warning": ("small samples calibrate nothing; collect "
                        "out-of-sample predictions before trusting "
                        "probability levels")}
