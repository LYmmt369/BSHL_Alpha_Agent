"""Frozen-protocol validation: patience-gated backtest + random baseline.

Implements the predeclared validation design (2026-12-18): the full
v2.3 decision (patience gate: confirmed structure, right-side
confirmation, timeframe alignment, scenario conviction, risk gates)
backtested as a trading rule, compared against a random-entry Monte
Carlo baseline with identical exit rules, with ablation switches.
Parameters are frozen by the caller before running; this module
contains no tuning logic and reports every variant it is asked for.
"""

import math
import random
import statistics

from .agent_backtest import AgentBacktestConfig, _signals, run_agent_backtest
from .fractal import (aggregate_bars, multi_timeframe_setups, wilder_rsi)
from .gann import (cycle_windows_bars, reversal_window_score,
                   square_of_nine_angle)
from .patience import QualificationThresholds, evaluate_patience
from .risk import plan_position, tp_sl_ladder
from .scenario import assess_structure, right_side_triggers, \
    scenario_probabilities

__all__ = ["candidate_evaluations", "gated_signals",
           "run_gated_backtest",
           "random_entry_baseline", "bootstrap_expectancy_ci",
           "group_stats"]


def _gann_score(setup, prefix, decision_index):
    """Same Gann tally build_trade_plan computes without caller scaling:
    bar-count cycle hits + Square-of-Nine angle + confirmed structure
    + timeframe alignment (fan/Square-144 need explicit scaling and
    are therefore absent, exactly as in an unscaled plan)."""
    hits = cycle_windows_bars(setup.anchor_index, decision_index)
    window = reversal_window_score(
        cycle_hits=hits, angle_distance_pct=None,
        square9_angle_deg=square_of_nine_angle(prefix[-1].close,
                                               setup.guard_level),
        fractal_confirmed=True, timeframe_aligned=True, square144=None)
    return window.score


def _risk_blockers(config, direction, entry, stop):
    """Risk-gate blockers as build_trade_plan computes them at 启位."""
    try:
        position = plan_position(
            equity=config.equity, entry_price=entry, stop_price=stop,
            direction=direction, leverage=config.leverage,
            limits=config.limits,
            maintenance_margin_rate=config.maintenance_margin_rate)
    except ValueError as exc:
        # Degenerate levels (e.g. flat bars where 守位 == 启位) are a
        # risk blocker, not a crash.
        return (f"invalid levels: {exc}",)
    blockers = list(position.blockers)
    try:
        ladder = tp_sl_ladder(entry, stop, direction)
    except ValueError:
        return tuple(blockers + ["take-profit ladder non-positive: "
                                 "stop distance too wide"])
    first_rr = ladder[0]["reward_risk"] if ladder else 0
    if first_rr < config.limits.min_reward_risk and len(ladder) < 2:
        blockers.append("reward/risk below configured minimum")
    return tuple(blockers)


def candidate_evaluations(bars, config=AgentBacktestConfig()):
    """One prefix scan evaluating every aligned retest candidate.

    Returns dicts with the signal tuple, whether the non-conviction
    gates (structure, right-side, alignment, risk) pass, and the
    scenario support/margin with and without the Gann tally — so all
    predeclared ablation variants derive from one identical scan.
    """
    bars = list(bars)
    seen = set()
    out = []
    for i in range(2, len(bars) - 1):
        prefix = bars[:i + 1]
        large = aggregate_bars(prefix, config.large_factor)
        if len(large) < 3:
            continue
        for item in multi_timeframe_setups(large, prefix):
            setup = item.setup
            if setup.retest_index != i or not item.aligned:
                continue
            key = (setup.kind, setup.anchor_index)
            if key in seen:
                continue
            seen.add(key)
            direction = "long" if setup.kind == "bottom" else "short"
            state = assess_structure(prefix, large_bias=item.bias)
            rsi = wilder_rsi([b.close for b in prefix])[-1]
            readings = {}
            for label, gann_score in (
                    ("gann", _gann_score(setup, prefix, i)),
                    ("nogann", None)):
                assessment = scenario_probabilities(
                    state, large_bias=item.bias, rsi=rsi,
                    rsi_market="crypto", gann_score=gann_score)
                probs = {s.name: s.probability
                         for s in assessment.scenarios}
                support = (probs["continuation"]
                           + probs["deep_pullback_then_continuation"])
                readings[label] = (support, support - probs["reversal"])
            patience = evaluate_patience(
                scenario={"continuation": 1.0,
                          "deep_pullback_then_continuation": 0.0,
                          "reversal": 0.0, "range": 0.0},
                right_side=right_side_triggers(setup, prefix),
                aligned=item.aligned,
                blockers=_risk_blockers(config, direction,
                                        setup.ignition_level,
                                        setup.guard_level),
                has_structure=True, direction=direction,
                ignition_level=setup.ignition_level,
                guard_level=setup.guard_level,
                thresholds=QualificationThresholds(
                    min_support_probability=0.0,
                    min_margin_over_opposing=0.0))
            out.append({
                "signal": (i, direction, setup.ignition_level,
                           setup.guard_level),
                "other_gates_pass": patience["qualified"],
                "support_gann": readings["gann"][0],
                "margin_gann": readings["gann"][1],
                "support_nogann": readings["nogann"][0],
                "margin_nogann": readings["nogann"][1],
            })
    return out


def _qualified(evaluation, thresholds, use_gann):
    suffix = "gann" if use_gann else "nogann"
    return bool(evaluation["other_gates_pass"]
                and evaluation[f"support_{suffix}"]
                >= thresholds.min_support_probability
                and evaluation[f"margin_{suffix}"]
                >= thresholds.min_margin_over_opposing)


def gated_signals(bars, config=AgentBacktestConfig(),
                  thresholds=QualificationThresholds(), use_gann=True):
    """_signals filtered through the full patience gate, prefix-only.

    Yields the same (decision_index, direction, entry_reference, stop)
    tuples as bshl.agent_backtest._signals, keeping only setups where
    evaluate_patience returns QUALIFIED at the decision bar's close.
    """
    for evaluation in candidate_evaluations(bars, config):
        if _qualified(evaluation, thresholds, use_gann):
            yield evaluation["signal"]


def run_gated_backtest(bars, config=AgentBacktestConfig(),
                       thresholds=QualificationThresholds(),
                       use_gann=True):
    """Identical simulator to the published backtest; gated signals."""
    signals = list(gated_signals(bars, config, thresholds, use_gann))
    return run_agent_backtest(bars, config, signals=signals)


def random_entry_baseline(bars, config, reference_signals, runs=1000,
                          seed=20261218):
    """Monte Carlo random entries, identical exits and trade count.

    Each run samples len(reference_signals) decision bars uniformly
    without replacement, a coin-flip direction, and a stop distance
    bootstrapped from the reference signals' relative stop distances,
    then runs the identical simulator (single position, next-bar-open
    fills, TP/SL ladder, fees/slippage/funding/liquidation). Returns
    the expectancy-per-trade distribution summary. Runs whose sampled
    signals produce zero executed trades contribute expectancy 0 and
    are counted in ``zero_trade_runs``.
    """
    bars = list(bars)
    reference = list(reference_signals)
    if not reference:
        raise ValueError("reference_signals must be nonempty")
    if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
        raise ValueError("runs must be a positive integer")
    rel_distances = [abs(entry - stop) / entry
                     for _, _, entry, stop in reference]
    rng = random.Random(seed)
    eligible = list(range(2, len(bars) - 1))
    count = min(len(reference), len(eligible))
    expectancies = []
    zero_trade_runs = 0
    for _ in range(runs):
        signals = []
        for index in sorted(rng.sample(eligible, count)):
            direction = "long" if rng.random() < 0.5 else "short"
            reference_price = bars[index].close
            distance = rng.choice(rel_distances) * reference_price
            stop = reference_price - distance if direction == "long" \
                else reference_price + distance
            signals.append((index, direction, reference_price, stop))
        result = run_agent_backtest(bars, config, signals=signals)
        trades = result["trades"]
        if trades:
            expectancies.append(
                sum(t["pnl"] for t in trades) / len(trades))
        else:
            zero_trade_runs += 1
            expectancies.append(0.0)
    ordered = sorted(expectancies)
    def percentile(p):
        rank = min(len(ordered) - 1,
                   max(0, math.ceil(p / 100 * len(ordered)) - 1))
        return ordered[rank]
    return {
        "runs": runs, "seed": seed,
        "reference_signal_count": len(reference),
        "zero_trade_runs": zero_trade_runs,
        "mean_expectancy": statistics.mean(expectancies),
        "median_expectancy": statistics.median(expectancies),
        "p5_expectancy": percentile(5),
        "p95_expectancy": percentile(95),
        "share_positive": sum(1 for e in expectancies if e > 0) / runs,
        "expectancies": expectancies,
    }


def bootstrap_expectancy_ci(pnls, runs=10000, seed=20261218):
    """Percentile bootstrap 95% CI for mean PnL per trade."""
    values = [float(p) for p in pnls]
    if not values:
        return {"n": 0, "mean": None, "ci_low": None, "ci_high": None,
                "excludes_zero": False}
    rng = random.Random(seed)
    means = sorted(
        statistics.mean(rng.choices(values, k=len(values)))
        for _ in range(runs))
    low = means[int(0.025 * runs)]
    high = means[min(runs - 1, int(0.975 * runs))]
    return {"n": len(values), "mean": statistics.mean(values),
            "ci_low": low, "ci_high": high,
            "excludes_zero": low > 0 or high < 0}


def group_stats(result, config):
    """Predeclared per-group statistics from a backtest result."""
    trades = result["trades"]
    pnls = [t["pnl"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    ci = bootstrap_expectancy_ci(pnls)
    return {
        "trades": len(trades),
        "win_rate": len(wins) / len(trades) if trades else None,
        "expectancy_per_trade": ci["mean"],
        "expectancy_ci95": [ci["ci_low"], ci["ci_high"]],
        "ci_excludes_zero": ci["excludes_zero"],
        "profit_factor": (sum(wins) / abs(sum(losses))
                          if losses and sum(losses) != 0 else None),
        "max_drawdown_fraction":
            result["metrics"]["max_drawdown_fraction"],
        "final_equity": result["final_equity"],
        "return_fraction": result["final_equity"] / config.equity - 1,
        "liquidations": result["metrics"]["liquidations"],
        "selectivity": result["selectivity"],
    }
