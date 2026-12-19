#!/usr/bin/env python3
"""Large-timeframe validation matrix (v2.5.0, 2026-12-19 design).

Primary battlefield is daily and above: weekly context, daily
three-segment judgement and patience gate. The matrix therefore runs
daily + weekly only; intraday (the v2.4.0 4h groups) is demoted to
entry-point refinement and no longer validated as an independent
battlefield. Markets widen beyond crypto to equity index ETFs, forex
and commodities so the slower large-timeframe sample can accumulate.

Frozen-protocol validation matrix (2026-12-18 design, criteria
unchanged).

Runs the patience-gated decision as a trading rule against the
published ungated rule, a random-entry Monte Carlo baseline, and
predeclared ablations (gate on/off, Gann on/off, conviction
thresholds 0.55/0.60/0.65 — all reported, none selected), plus
non-overlapping scenario-probability calibration. Parameters below
were frozen before the run; do not tune them on the results.

Data: Binance public klines (data-api.binance.vision, no API key)
for crypto; Yahoo Finance chart API daily bars (no key) for SPY,
QQQ, EURUSD, gold (GC=F) and WTI crude (CL=F). Cached under
data-cache/ as {name}_1d.json; weekly bars are aggregated from daily
closed bars (7 per week crypto, 5 per week otherwise — trailing
partial week dropped). Stooq was tried first and blocked by a
JavaScript browser check; FRED close-only series lack OHLC and were
not used. Yahoo bars whose settlement close sits outside the
quoted high/low (EURUSD 134, gold 440, WTI 3) had high/low expanded
to include open/close; non-positive/missing bars were dropped.
Closed bars only.
"""

import argparse
import importlib.util
import json
import multiprocessing
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bshl.agent_backtest import AgentBacktestConfig, _signals, \
    run_agent_backtest
from bshl.fractal import Bar, aggregate_bars
from bshl.instrument import INSTRUMENT_CLASSES, instrument_profile
from bshl.scenario import brier_score, calibration_summary
from bshl.validation import (bootstrap_expectancy_ci,
                             candidate_evaluations, group_stats,
                             random_entry_baseline)

# (cache name, market class, daily bars per weekly bar)
MARKETS = [("BTCUSDT", "crypto", 7), ("ETHUSDT", "crypto", 7),
           ("SOLUSDT", "crypto", 7), ("BNBUSDT", "crypto", 7),
           ("XRPUSDT", "crypto", 7), ("DOGEUSDT", "crypto", 7),
           ("SPY", "equity_index", 5), ("QQQ", "equity_index", 5),
           ("EURUSD", "forex", 5), ("GOLD", "commodity", 5),
           ("WTI", "commodity", 5)]
SYMBOLS = [m[0] for m in MARKETS]
FROZEN = {
    "protocol_date": "2026-12-19",
    "positioning": "daily and above primary; weekly context, daily "
                   "judgement; intraday refinement only",
    "markets": [list(m) for m in MARKETS],
    "intervals": {
        "1d": {"large_factor": 5,
               "funding_rate_per_bar_leveraged": 0.0001,
               "calibration_window": 120,
               "calibration_horizon": 30, "calibration_step": 30},
        "1w": {"large_factor": 4,
               "funding_rate_per_bar_leveraged": 0.0007,
               "calibration_window": 104,
               "calibration_horizon": 12, "calibration_step": 12},
    },
    "equity": 100000.0,
    "costs_by_class": {k: {"fee_bps": v["fee_bps"],
                           "slippage_bps": v["slippage_bps"],
                           "liquidity": v["liquidity"]}
                       for k, v in INSTRUMENT_CLASSES.items()
                       if k != "stock"},
    "cost_note": "fee/slippage adapt to instrument-class liquidity "
                 "(bshl.instrument presets, fixed in advance); "
                 "crypto keeps the v2.4.0 10/5 bps for comparability",
    "leverages": [1.0, 3.0],
    "thresholds": [0.55, 0.60, 0.65],
    "min_margin_over_opposing": 0.20,
    "random_baseline_runs": 1000, "random_seed": 20261218,
    "bootstrap_runs": 10000,
    "calibration": "non-overlapping; horizon/step per interval above",
    "criteria": "gated expectancy/trade > 0 AND bootstrap 95% CI "
                "excludes 0 AND expectancy above random-entry 95th "
                "percentile",
}


def load_bars(path):
    with open(path, encoding="utf-8") as handle:
        rows = json.load(handle)
    bars = [Bar(str(r[0]), float(r[1]), float(r[2]), float(r[3]),
                float(r[4])) for r in rows]
    span = [datetime.fromtimestamp(int(rows[0][0]) / 1000, timezone.utc)
            .strftime("%Y-%m-%d"),
            datetime.fromtimestamp(int(rows[-1][0]) / 1000, timezone.utc)
            .strftime("%Y-%m-%d")]
    return bars, span


def config_for(interval, leverage, market_class="crypto"):
    spec = FROZEN["intervals"][interval]
    costs = FROZEN["costs_by_class"][market_class]
    return AgentBacktestConfig(
        equity=FROZEN["equity"], leverage=leverage,
        fee_bps=costs["fee_bps"], slippage_bps=costs["slippage_bps"],
        funding_rate_per_bar=(spec["funding_rate_per_bar_leveraged"]
                              if leverage > 1 else 0.0),
        large_factor=spec["large_factor"])


def calibration_module():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "calibration_walkforward.py")
    spec = importlib.util.spec_from_file_location(
        "calibration_walkforward", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_group(job):
    interval, symbol, market_class, week_factor, cache = job
    bars, span = load_bars(os.path.join(cache, f"{symbol}_1d.json"))
    if len(bars) > 3000:
        bars = bars[-3000:]  # cap long histories, disclosed in report
    profile = instrument_profile(bars, market_class)
    if interval == "1w":
        bars = aggregate_bars(bars, week_factor)
    base = config_for(interval, 1.0, market_class)
    evaluations = candidate_evaluations(bars, base)
    variants = {"ungated": [e["signal"] for e in evaluations]}
    for threshold in FROZEN["thresholds"]:
        variants[f"gated_{threshold:.2f}"] = [
            e["signal"] for e in evaluations
            if e["other_gates_pass"]
            and e["support_gann"] >= threshold
            and e["margin_gann"] >= FROZEN["min_margin_over_opposing"]]
    variants["gated_0.60_nogann"] = [
        e["signal"] for e in evaluations
        if e["other_gates_pass"] and e["support_nogann"] >= 0.60
        and e["margin_nogann"] >= FROZEN["min_margin_over_opposing"]]
    group = {"bars": len(bars), "span": span,
             "market_class": market_class,
             "instrument_profile": profile,
             "signal_counts": {k: len(v) for k, v in variants.items()},
             "runs": {}}
    pooled = {}
    for leverage in FROZEN["leverages"]:
        config = config_for(interval, leverage, market_class)
        names = variants if leverage == 1.0 else {
            k: variants[k] for k in ("ungated", "gated_0.60")}
        for name, signals in names.items():
            result = run_agent_backtest(bars, config, signals=signals)
            stats = group_stats(result, config)
            stats.pop("selectivity", None)
            group["runs"][f"{name}_lev{leverage:g}"] = stats
            if leverage == 1.0:
                pnls = [t["pnl"] for t in result["trades"]]
                pooled[f"{interval}_{name}"] = pnls
                pooled[f"{interval}_{market_class}_{name}"] = pnls
    reference = variants["gated_0.60"]
    if reference:
        baseline = random_entry_baseline(
            bars, base, reference, runs=FROZEN["random_baseline_runs"],
            seed=FROZEN["random_seed"])
        baseline.pop("expectancies")
        gated_exp = group["runs"]["gated_0.60_lev1"][
            "expectancy_per_trade"]
        baseline["gated_expectancy"] = gated_exp
        baseline["gated_above_p95"] = bool(
            gated_exp is not None
            and gated_exp > baseline["p95_expectancy"])
        group["random_baseline_vs_gated_0.60"] = baseline
    else:
        group["random_baseline_vs_gated_0.60"] = {
            "note": "no gated signals; baseline undefined, "
                    "criteria cannot pass"}
    calib = calibration_module()
    spec = FROZEN["intervals"][interval]
    records = calib.walk_forward(
        bars, symbol=symbol, window=spec["calibration_window"],
        horizon=spec["calibration_horizon"],
        step=spec["calibration_step"],
        market="crypto" if market_class == "crypto" else "stock")
    calibration = None
    if records:
        summary = calibration_summary(records)
        outcomes = {}
        for record in records:
            outcomes[record.outcome] = outcomes.get(record.outcome, 0) + 1
        calibration = {
            "forecasts": len(records), "brier": brier_score(records),
            "uniform": 0.75, "outcomes": outcomes,
            "reliability_bins": [
                {"bin": list(b["bin"]), "count": b["count"],
                 "mean_forecast": b["mean_forecast"],
                 "realised_frequency": b["realised_frequency"]}
                for b in summary["bins"]]}
    return f"{symbol}_{interval}", group, calibration, pooled


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", default="data-cache")
    parser.add_argument("--out", default="validation-results.json")
    args = parser.parse_args(argv)
    results = {"frozen_parameters": FROZEN, "groups": {},
               "calibration": {}}
    pooled = {}
    partial_path = args.out + ".partial"
    if os.path.exists(partial_path):
        with open(partial_path, encoding="utf-8") as handle:
            saved = json.load(handle)
        results["groups"] = saved.get("groups", {})
        results["calibration"] = saved.get("calibration", {})
        pooled = saved.get("pooled_pnls", {})
        print(f"resuming: {len(results['groups'])} groups done",
              flush=True)
    jobs = [(interval, name, market_class, week_factor, args.cache)
            for interval in ("1d", "1w")
            for name, market_class, week_factor in MARKETS
            if f"{name}_{interval}" not in results["groups"]]
    with multiprocessing.Pool(4) as pool:
        for key, group, calibration, group_pooled in \
                pool.imap_unordered(_run_group, jobs):
            results["groups"][key] = group
            if calibration:
                results["calibration"][key] = calibration
            for name, pnls in group_pooled.items():
                pooled.setdefault(name, []).extend(pnls)
            print(key, group["signal_counts"], flush=True)
            results["pooled_pnls"] = pooled
            with open(partial_path, "w", encoding="utf-8") as handle:
                json.dump(results, handle, ensure_ascii=False)
    results["pooled_lev1"] = {}
    for name, pnls in sorted(pooled.items()):
        ci = bootstrap_expectancy_ci(pnls, runs=FROZEN["bootstrap_runs"])
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p <= 0]
        results["pooled_lev1"][name] = {
            "trades": len(pnls),
            "win_rate": len(wins) / len(pnls) if pnls else None,
            "expectancy_per_trade": ci["mean"],
            "expectancy_ci95": [ci["ci_low"], ci["ci_high"]],
            "ci_excludes_zero": ci["excludes_zero"],
            "profit_factor": (sum(wins) / abs(sum(losses))
                              if losses and sum(losses) else None),
            "total_pnl": sum(pnls)}
    results.pop("pooled_pnls", None)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(results, handle, ensure_ascii=False, indent=1)
    if os.path.exists(partial_path):
        os.remove(partial_path)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
