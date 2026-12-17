# Event simulation and its limits

```shell
python -m bshl backtest --csv bshl/assets/breakout.csv --metadata bshl/assets/breakout.metadata.json --train-end 2025-04-30 --test-start 2025-05-01 --output outputs/backtest.json
```

This is a daily US cash, long-only price strategy simulator. It does **not** backtest an Alpha thesis or infer historical fundamentals. The default signal is a close above the previous 20 highs with Wilder ATR14, stop distance 2 ATR and target 2R. These are experimental parameters. Reported results on bundled fixtures are fictional pipeline tests.

ATR follows the Wilder/TA-Lib convention everywhere (structure analysis and this simulator share one implementation and one minimum-history rule): a true range needs the prior close, so bar 0 has none; the seed is the simple mean of the first `period` true ranges, the first ATR is available at bar index `period`, and at least `period + 1` bars are required before an ATR-based signal or a history-sufficient structure can exist.

## Ordering and fills

Session opens, closes and data publication are distinct events. A signal uses only completed bars available by its decision time. It fills at the first session open strictly later than publication. Frozen stop/target levels are not moved using the next close. A gap outside those levels cancels entry. Sizing uses known decision-time volume, a 1% cash risk budget, a 10% cash allocation cap and whole shares. Defaults can be changed through `--config` JSON matching `BacktestConfig` fields.

Standing gap exits act at the next open. If a daily range touches both stop and target, stop wins conservatively. The simulator cannot reconstruct the intraday path. Slippage, half-spread and commission apply on both sides. It does not model market impact, partial fills, fees specific to venues, taxes, leverage, dividends or corporate actions. Use unadjusted prices over a corporate-action-free window.

## Evaluation

The report records parameters, source, trades, costs, equity, drawdown, average realized R and a buy-and-hold baseline using the same cost assumptions. That baseline allocates 100%, unlike the strategy cap; the difference is not matched-exposure alpha. An unfinished or unavailable final price stays unknown; an empty interval has no return claim.

It also records average winning/losing P&L after costs, realized win rate, failed trades, notional turnover/initial cash and wall-clock holding time (including overnight periods). Price position above/below MA20 is a simple diagnostic, not a calibrated market-regime classifier. Fewer than 30 closed trades are labelled insufficient; exceeding that count does not certify a strategy. If the last close was published late, the final position is marked at the known close without inventing a retroactive exit trade.

`train_end` must precede `test_start`. The full, in-sample and out-of-sample windows run with independent cash and fixed parameters, replaying a single signal-decision stream: the signal rule (including a custom callback) is evaluated exactly once per decision bar in a run — bars published inside the full window, in chronological order — rather than once per window, so a stateful callback is not re-exposed to the holdout by the split reporting. Earlier visible history may warm up a window's snapshots, but it is never a decision point for that window: only a signal decided inside a window can fill in it, and pending signals expire at window boundaries. In particular a signal decided in the train period does **not** fill at the first out-of-sample open; the holdout's first possible entry comes from a decision taken at or after `test_start`, filling at a later open. No optimizer or statistical edge certification is implemented. Fix the split and parameters before inspecting holdout results; the software cannot detect manual retuning (including comparing candidate configs on the same holdout). Custom Python callbacks receive immutable visible history but cannot be sandboxed against a future-data closure, and they still see holdout bars once, when those bars' decisions are taken.

`performance_validated` always remains false. Real adoption requires independent, provenance-checked datasets, sample adequacy and sensitivity analysis. A successful unit test verifies mechanics, not profitable trading.

Simulation requires a declared session calendar. Missing declared daily records inside observed history through the report cutoff are rejected, rather than skipping an unknown stop/target session. Removing only future sessions beyond an earlier cutoff cannot change that report. The provider calendar still needs independent verification.
