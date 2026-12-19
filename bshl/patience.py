"""Patience gate: waiting is the default, striking is the exception.

Core principle (owner): after judging the three-segment structure, the
hard part is waiting. Within any given period, most of the time there
is NO qualified trading opportunity. This is not high-frequency
trading, not gambling, and not luck — it is waiting for the rare
high-certainty setup and striking precisely （精准击中高确定性）.

So the default decision of this framework is ``WAIT``. A plan becomes
qualified only when ALL gates pass together:

  1. a confirmed swing structure exists （锚K AnchorK / 验K VerifyK）;
  2. right-side confirmation has printed （验K close beyond 启位
     ignition AND 回K RetestK retest holding, 守位 guard intact);
  3. the setup aligns with the larger-timeframe bias;
  4. scenario probabilities support the setup direction strongly
     enough (supportive scenarios vs the opposing reversal scenario);
  5. risk gates pass (no blockers from sizing / reward-risk / limits).

Gate 0 (v2.5.0) is the timeframe policy: the decision timeframe
must be daily or above (weekly context, daily judgement). Below
daily is AI-quant / market-maker territory — refinement only, never
an independent battlefield — and returns WAIT unless the operator
passes an explicit, recorded override (bshl.timeframe_policy).

Anything less is WAIT, and the output must say exactly which
conditions are missing and what would change the decision — the watch
conditions, with levels. "No trade" is a successful output of this
system, not a failure to find one.
"""

from dataclasses import asdict, dataclass
import math
import statistics

from .timeframe_policy import evaluate_timeframe_policy

__all__ = [
    "QualificationThresholds",
    "evaluate_patience",
    "opportunity_stats",
    "SUPPORTIVE_SCENARIOS",
    "OPPOSING_SCENARIO",
]

# Scenarios that support trading in the structure's direction, and the
# scenario that directly opposes it. "range" is neutral: it argues for
# waiting, never for striking.
SUPPORTIVE_SCENARIOS = ("continuation",
                        "deep_pullback_then_continuation")
OPPOSING_SCENARIO = "reversal"


@dataclass(frozen=True)
class QualificationThresholds:
    """How certain is certain enough. Defaults are deliberately strict:
    loosening them trades selectivity for frequency, which is the
    opposite of this method. Probabilities are heuristic model
    estimates (see bshl.scenario), so thresholds gate relative
    conviction, not a promised win rate."""

    min_support_probability: float = 0.60
    min_margin_over_opposing: float = 0.20
    require_right_side: bool = True
    require_alignment: bool = True

    def __post_init__(self):
        for name in ("min_support_probability",
                     "min_margin_over_opposing"):
            value = getattr(self, name)
            if isinstance(value, bool) \
                    or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) \
                    or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be in [0, 1]")
        for name in ("require_right_side", "require_alignment"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be bool")


def _probabilities(scenario):
    """Extract {scenario name: probability} from a scenario block dict
    (as produced by ScenarioAssessment.to_dict) or a plain mapping."""
    if not scenario:
        return {}
    if isinstance(scenario, dict) and "scenarios" in scenario:
        return {s["name"]: float(s["probability"])
                for s in scenario["scenarios"]}
    if isinstance(scenario, dict):
        return {str(k): float(v) for k, v in scenario.items()}
    raise TypeError("scenario must be a scenario block dict or mapping")


def evaluate_patience(*, scenario=None, right_side=None, aligned=False,
                      blockers=(), has_structure=False, direction="none",
                      ignition_level=None, guard_level=None,
                      thresholds=QualificationThresholds(),
                      decision_timeframe="1d",
                      allow_intraday_override=False):
    """Decide WAIT (default) vs qualified strike.

    Returns a dict: decision ("WAIT" | "QUALIFIED"), qualified bool,
    per-gate checks with pass/fail and detail, the supportive/opposing
    probability reading, and watch_conditions — the specific, level-
    bearing conditions that would change a WAIT into a strike.
    """
    probs = _probabilities(scenario)
    support = sum(probs.get(name, 0.0) for name in SUPPORTIVE_SCENARIOS)
    opposing = probs.get(OPPOSING_SCENARIO, 0.0)
    margin = support - opposing
    right_side_ok = bool(right_side
                         and right_side.get("actionable_right_side"))
    blockers = tuple(blockers or ())

    policy = evaluate_timeframe_policy(
        decision_timeframe,
        allow_intraday_override=allow_intraday_override)
    checks = []

    def check(name, passed, detail):
        checks.append({"gate": name, "passed": bool(passed),
                       "detail": detail})
        return bool(passed)

    timeframe_ok = check(
        "timeframe_policy", policy["allowed"], policy["reason"])
    structure_ok = check(
        "structure", has_structure and direction in ("long", "short"),
        "confirmed 锚K (AnchorK)/验K (VerifyK) swing structure present"
        if has_structure else
        "no confirmed swing structure — nothing to judge yet")
    right_ok = check(
        "right_side_confirmation",
        right_side_ok or not thresholds.require_right_side,
        "验K (VerifyK) close beyond 启位 (ignition) and 回K (RetestK) "
        "retest holding, 守位 (guard) intact"
        if right_side_ok else
        "right-side confirmation incomplete — entering now would be "
        "left-side guessing")
    align_ok = check(
        "timeframe_alignment",
        aligned or not thresholds.require_alignment,
        "aligned with larger-timeframe bias" if aligned else
        "against larger-timeframe bias — the larger period decides")
    support_ok = check(
        "scenario_support",
        bool(probs) and support >= thresholds.min_support_probability,
        f"supportive scenario probability {support:.2f} "
        f"(threshold {thresholds.min_support_probability:.2f})")
    margin_ok = check(
        "scenario_margin",
        bool(probs) and margin >= thresholds.min_margin_over_opposing,
        f"support minus reversal {margin:+.2f} "
        f"(threshold {thresholds.min_margin_over_opposing:.2f})")
    risk_ok = check(
        "risk_gates", not blockers,
        "risk gates pass" if not blockers
        else "blocked: " + "; ".join(blockers))

    qualified = all((timeframe_ok, structure_ok, right_ok, align_ok,
                     support_ok, margin_ok, risk_ok))

    watch = []
    if not qualified:
        ignition = (f"{ignition_level:g}" if ignition_level is not None
                    else "启位 (ignition)")
        guard = (f"{guard_level:g}" if guard_level is not None
                 else "守位 (guard)")
        if not timeframe_ok:
            watch.append(
                "below the primary timeframe: re-judge on daily bars "
                "with weekly context and wait there; use intraday "
                "bars only to refine the entry point once a daily "
                "plan qualifies (or pass the explicit intraday "
                "override, which is recorded)")
        if not structure_ok:
            watch.append(
                "wait for a confirmed swing structure: a structure "
                "low/high （锚K AnchorK) whose 验K (VerifyK) closes "
                "beyond its 启位 (ignition); until then there is no "
                "opportunity to evaluate")
        if structure_ok and not right_ok:
            if not (right_side and right_side.get(
                    "verify_close_beyond_ignition")):
                watch.append(
                    f"wait for a 验K (VerifyK) close beyond 启位 "
                    f"(ignition) {ignition}")
            elif not (right_side and right_side.get("retest_holding")):
                watch.append(
                    f"wait for a 回K (RetestK) retest of 启位 "
                    f"(ignition) {ignition} that holds on close")
            if right_side and not right_side.get("guard_intact", True):
                watch.append(
                    f"守位 (guard) {guard} is broken — this structure "
                    "is invalidated; wait for a new structure, do not "
                    "chase this one")
        if not align_ok:
            watch.append(
                "wait for the larger timeframe to agree, or for a "
                "setup in the larger timeframe's direction")
        if not support_ok or not margin_ok:
            watch.append(
                f"wait for scenario conviction to build: supportive "
                f"probability {support:.2f} must reach "
                f"{thresholds.min_support_probability:.2f} with margin "
                f"over reversal {margin:+.2f} reaching "
                f"{thresholds.min_margin_over_opposing:.2f} — structure "
                "evidence, not hope, must move it")
        if not risk_ok:
            watch.append(
                "resolve risk blockers before any strike: "
                + "; ".join(blockers))
        watch.append(
            "meanwhile: no position. Waiting is the position.")

    return {
        "decision": "QUALIFIED" if qualified else "WAIT",
        "qualified": qualified,
        "state": "strike" if qualified else "wait",
        "checks": checks,
        "support_probability": support if probs else None,
        "opposing_probability": opposing if probs else None,
        "margin_over_opposing": margin if probs else None,
        "thresholds": asdict(thresholds),
        "timeframe_policy": policy,
        "watch_conditions": watch,
        "meaning": (
            "high-certainty setup: all gates pass together — precise "
            "strike window" if qualified else
            "no qualified opportunity right now. Most of the time this "
            "is the correct answer; waiting is the discipline, not a "
            "missed trade"),
    }


def opportunity_stats(total_bars, qualified_indices):
    """Selectivity statistics: how rare qualified setups actually are.

    ``qualified_indices`` are bar indices where the patience gate (or
    the backtest signal rule) qualified a setup. Proves selectivity
    with numbers instead of adjectives: frequency per 100 bars, share
    of bars that qualified, and waiting time between setups.
    """
    if isinstance(total_bars, bool) or not isinstance(total_bars, int) \
            or total_bars < 1:
        raise ValueError("total_bars must be a positive integer")
    indices = sorted({int(i) for i in qualified_indices})
    for i in indices:
        if not 0 <= i < total_bars:
            raise ValueError("qualified indices must be within the series")
    gaps = [b - a for a, b in zip(indices, indices[1:])]
    return {
        "total_bars": total_bars,
        "qualified_setups": len(indices),
        "qualified_per_100_bars": len(indices) / total_bars * 100,
        "share_of_bars_qualified": len(indices) / total_bars,
        "mean_wait_bars_between_setups": (
            statistics.mean(gaps) if gaps else None),
        "median_wait_bars_between_setups": (
            statistics.median(gaps) if gaps else None),
        "longest_wait_bars": max(gaps) if gaps else None,
        "bars_before_first_setup": indices[0] if indices else None,
        "meaning": ("selectivity, quantified: qualified setups are "
                    "rare by design; the gaps are waiting time, which "
                    "is where this method spends most of its life"),
    }
