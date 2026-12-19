#!/usr/bin/env python3
"""Frozen-protocol validation matrix (2026-12-18 design).

Runs the patience-gated decision as a trading rule against the
published ungated rule, a random-entry Monte Carlo baseline, and
predeclared ablations (gate on/off, Gann on/off, conviction
thresholds 0.55/0.60/0.65 — all reported, none selected), plus
non-overlapping scenario-probability calibration. Parameters below
were frozen before the run; do not tune them on the results.

Data: Binance public klines cached by scripts/fetch_binance_klines.py
(data-api.binance.vision, no API key), closed bars only.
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
from bshl.fractal import Bar
from bshl.scenario import brier_score, calibration_summary
from bshl.validation import (bootstrap_expectancy_ci,
                             candidate_evaluations, group_stats,
                             random_entry_baseline)

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
           "DOGEUSDT"]
FROZEN = {
    "protocol_date": "2026-12-18",
    "symbols": SYMBOLS,
    "intervals": {
        "1d": {"large_factor": 5, "funding_rate_per_bar_leveraged": 0.0001,
               "calibration_window": 120},
        "4h": {"large_factor": 6,
               "funding_rate_per_bar_leveraged": 0.000033,
               "calibration_window": 240},
    },
    "equity": 100000.0, "fee_bps": 10.0, "slippage_bps": 5.0,
    "leverages": [1.0, 3.0],
    "thresholds": [0.55, 0.60, 0.65],
    "min_margin_over_opposing": 0.20,
    "random_baseline_runs": 1000, "random_seed": 20261218,
    "bootstrap_runs": 10000,
    "calibration": {"horizon": 30, "step": 30},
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


def config_for(interval, leverage):
    spec = FROZEN["intervals"][interval]
    return AgentBacktestConfig(
        equity=FROZEN["equity"], leverage=leverage,
        fee_bps=FROZEN["fee_bps"], slippage_bps=FROZEN["slippage_bps"],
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
    interval, symbol, cache = job
    bars, span = load_bars(os.path.join(cache, f"{symbol}_{interval}.json"))
    base = config_for(interval, 1.0)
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
             "signal_counts": {k: len(v) for k, v in variants.items()},
             "runs": {}}
    pooled = {}
    for leverage in FROZEN["leverages"]:
        config = config_for(interval, leverage)
        names = variants if leverage == 1.0 else {
            k: variants[k] for k in ("ungated", "gated_0.60")}
        for name, signals in names.items():
            result = run_agent_backtest(bars, config, signals=signals)
            stats = group_stats(result, config)
            stats.pop("selectivity", None)
            group["runs"][f"{name}_lev{leverage:g}"] = stats
            if leverage == 1.0:
                pooled[f"{interval}_{name}"] = [
                    t["pnl"] for t in result["trades"]]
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
    records = calib.walk_forward(
        bars, symbol=symbol,
        window=FROZEN["intervals"][interval]["calibration_window"],
        horizon=FROZEN["calibration"]["horizon"],
        step=FROZEN["calibration"]["step"])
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
    jobs = [(interval, symbol, args.cache)
            for interval in ("1d", "4h") for symbol in SYMBOLS]
    with multiprocessing.Pool(4) as pool:
        for key, group, calibration, group_pooled in \
                pool.imap_unordered(_run_group, jobs):
            results["groups"][key] = group
            if calibration:
                results["calibration"][key] = calibration
            for name, pnls in group_pooled.items():
                pooled.setdefault(name, []).extend(pnls)
            print(key, group["signal_counts"], flush=True)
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
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(results, handle, ensure_ascii=False, indent=1)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
