# Scenario-probability calibration

Scenario probabilities are heuristic model estimates from disclosed
evidence weights. They earn trust only by being scored out-of-sample.
This page defines the protocol and publishes the first measurement
as-is.

## Protocol

`scripts/calibration_walkforward.py` walks forward with no lookahead:
at each step, structure and probabilities are read from past bars
only, then the realised outcome over the next horizon is labelled by
first-touch rules against the levels known at forecast time
(continuation / deep-pullback-then-continuation / reversal / range;
see the script header for exact rules). Forecasts are scored with
multi-class Brier score (lower is better). A uniform 25/25/25/25
forecast scores **0.75**; beat that out-of-sample before describing
the probabilities as carrying information.

```shell
.venv/bin/python scripts/fetch_binance_klines.py --symbol BTCUSDT \
    --interval 1d --limit 1500 --out data-cache/BTCUSDT_1d.json
.venv/bin/python scripts/calibration_walkforward.py data-cache/BTCUSDT_1d.json \
    --window 120 --horizon 30 --step 10 --log predictions.jsonl
```

## First measurement (2026-12-17, Binance public data)

| Data | Forecasts | Brier | Uniform |
|---|---|---|---|
| BTCUSDT 1d (window 120, horizon 30, step 10) | 135 | 0.5669 | 0.7500 |
| ETHUSDT 1d | 135 | 0.6537 | 0.7500 |
| BTCUSDT 4h (window 240, horizon 60, step 12) | 225 | 0.5749 | 0.7500 |
| ETHUSDT 4h | 225 | 0.5576 | 0.7500 |

Honest caveats: horizons overlap between steps, so forecasts are not
independent; two correlated crypto assets are a narrow universe; the
priors were set from practice, not fitted to this data, but this is
still one historical regime. Beating uniform here means the
probabilities ranked outcomes better than chance on this sample — it
does **not** prove a trading edge, positive expectancy, or that the
probability levels are calibrated frequencies. The published
real-data backtest remains negative (see
[BACKTEST_REPORT.md](BACKTEST_REPORT.md)).

## Ongoing discipline

Log every live prediction with `log_prediction` before the outcome is
known, score with `brier_score` / `calibration_summary`, publish the
running score, and only then consider adjusting evidence weights —
on a fresh out-of-sample window, never on the window used to tune.
