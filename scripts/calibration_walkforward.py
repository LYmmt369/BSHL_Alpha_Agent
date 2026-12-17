#!/usr/bin/env python3
"""Walk-forward calibration of scenario probabilities on public data.

Protocol (honest, no lookahead): at each step t (every ``step`` bars,
after a ``window``-bar lookback), read the three-segment structure from
bars up to t only, record the four scenario probabilities, then label
the realised outcome from the next ``horizon`` bars by first-touch
rules against the structure levels known at t:

- ``reversal``: a close beyond the segment origin （守位 guard) prints
  before any close beyond the segment-1 end;
- ``continuation``: a close beyond the segment-1 end prints first,
  without the pullback first entering the 61.8-78.6% retracement zone;
- ``deep_pullback_then_continuation``: the pullback enters the
  61.8-78.6% zone and a close beyond the segment-1 end still prints
  within the horizon, with no origin break first;
- ``range``: neither level is closed beyond within the horizon.

Scores are multi-class Brier (lower is better). A uniform 25/25/25/25
forecast scores 0.75; the model must beat that out-of-sample before
its probabilities may be described as carrying information. This
script measures calibration only; it is not a trading backtest and
proves no edge.

Input: Binance public klines JSON (list of arrays, as cached by
scripts/fetch_binance_klines.py) or a JSON list of OHLCV objects.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bshl.fractal import Bar
from bshl.patience import QualificationThresholds, opportunity_stats
from bshl.scenario import (
    PredictionRecord, assess_structure, brier_score, calibration_summary,
    log_prediction, scenario_probabilities,
)


def load_bars(path):
    with open(path, encoding="utf-8") as handle:
        rows = json.load(handle)
    bars = []
    for row in rows:
        if isinstance(row, list):  # Binance kline array
            bars.append(Bar(str(row[0]), float(row[1]), float(row[2]),
                            float(row[3]), float(row[4])))
        else:
            bars.append(Bar(str(row["timestamp"]), float(row["open"]),
                            float(row["high"]), float(row["low"]),
                            float(row["close"])))
    return bars


def label_outcome(state, future):
    """First-touch outcome label; levels are those known at forecast time."""
    if state.direction == "none" or not state.segments:
        return "range"
    up = state.direction == "long"
    origin = state.segments[0].start_price
    seg_end = state.segments[0].end_price
    impulse = abs(seg_end - origin)
    if impulse <= 0:
        return "range"
    deep = False
    for bar in future:
        retraced = (abs((bar.low if up else bar.high) - seg_end)
                    / impulse)
        if 0.618 <= retraced <= 0.786:
            deep = True
        broke_origin = bar.close < origin if up else bar.close > origin
        beyond_end = bar.close > seg_end if up else bar.close < seg_end
        if broke_origin:
            return "reversal"
        if beyond_end:
            return ("deep_pullback_then_continuation" if deep
                    else "continuation")
    return "range"


def walk_forward(bars, *, symbol="UNKNOWN", window=120, horizon=30,
                 step=10, market="crypto"):
    """Yield scored PredictionRecords; forecasts use past bars only."""
    records = []
    qualified_at = []
    thresholds = QualificationThresholds()
    for t in range(window, len(bars) - horizon, step):
        past = bars[t - window:t]
        state = assess_structure(past)
        if state.phase == "no_structure":
            continue
        assessment = scenario_probabilities(
            state, rsi_market="crypto" if market.startswith("crypto")
            else "stock")
        probs = {s.name: s.probability for s in assessment.scenarios}
        outcome = label_outcome(state, bars[t:t + horizon])
        support = probs["continuation"] + \
            probs["deep_pullback_then_continuation"]
        if support >= thresholds.min_support_probability and \
                support - probs["reversal"] >= \
                thresholds.min_margin_over_opposing:
            qualified_at.append(t)
        records.append(PredictionRecord(
            timestamp=str(past[-1].timestamp), symbol=symbol,
            phase=state.phase, probabilities=probs, outcome=outcome))
    walk_forward.last_selectivity = opportunity_stats(
        len(bars), qualified_at)
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", help="klines JSON file(s)")
    parser.add_argument("--window", type=int, default=120)
    parser.add_argument("--horizon", type=int, default=30)
    parser.add_argument("--step", type=int, default=10)
    parser.add_argument("--log", default=None,
                        help="optional JSONL path to append predictions")
    args = parser.parse_args(argv)
    all_records = []
    for path in args.files:
        symbol = os.path.basename(path).split("_")[0].split(".")[0]
        bars = load_bars(path)
        records = walk_forward(bars, symbol=symbol, window=args.window,
                               horizon=args.horizon, step=args.step)
        all_records.extend(records)
        if records:
            sel = walk_forward.last_selectivity
            print(f"{path}: bars={len(bars)} forecasts={len(records)} "
                  f"brier={brier_score(records):.4f} "
                  f"(uniform baseline 0.7500) "
                  f"qualified={sel['qualified_setups']} "
                  f"({sel['qualified_per_100_bars']:.2f}/100 bars, "
                  f"median wait "
                  f"{sel['median_wait_bars_between_setups']} bars)")
        else:
            print(f"{path}: bars={len(bars)} forecasts=0")
    if all_records:
        summary = calibration_summary(all_records)
        print(f"TOTAL forecasts={summary['n']} "
              f"brier={summary['brier']:.4f} vs uniform 0.7500")
        outcomes = {}
        for record in all_records:
            outcomes[record.outcome] = outcomes.get(record.outcome, 0) + 1
        print(f"outcomes={outcomes}")
        print(summary["warning"])
        if args.log:
            for record in all_records:
                log_prediction(args.log, record)
            print(f"logged {len(all_records)} predictions to {args.log}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
