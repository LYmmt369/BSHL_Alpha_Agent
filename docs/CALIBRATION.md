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

## Non-overlapping measurement (2026-12-18, frozen protocol)

Horizon 30, step 30 (non-overlapping horizons), window 120 daily / 240 4h, six symbols, Binance public data. Brier vs uniform 0.75, with reliability bins (mean forecast vs realised frequency, pooled over the four scenarios).

| Data | Forecasts | Brier | Uniform |
|---|---|---|---|
| BTCUSDT 1d | 109 | 0.5691 | 0.7500 |
| ETHUSDT 1d | 109 | 0.6120 | 0.7500 |
| SOLUSDT 1d | 73 | 0.6411 | 0.7500 |
| BNBUSDT 1d | 106 | 0.6778 | 0.7500 |
| XRPUSDT 1d | 101 | 0.7477 | 0.7500 |
| DOGEUSDT 1d | 86 | 0.6698 | 0.7500 |
| BTCUSDT 4h | 191 | 0.5542 | 0.7500 |
| ETHUSDT 4h | 191 | 0.5714 | 0.7500 |
| SOLUSDT 4h | 191 | 0.5470 | 0.7500 |
| BNBUSDT 4h | 191 | 0.5883 | 0.7500 |
| XRPUSDT 4h | 191 | 0.6184 | 0.7500 |
| DOGEUSDT 4h | 191 | 0.6399 | 0.7500 |

Reliability, pooled over all groups:

| Forecast bin | Count | Mean forecast | Realised frequency |
|---|---|---|---|
| 0.0-0.2 | 3216 | 0.136 | 0.178 |
| 0.2-0.4 | 2764 | 0.283 | 0.165 |
| 0.4-0.6 | 587 | 0.462 | 0.608 |
| 0.6-0.8 | 353 | 0.679 | 0.977 |
| 0.8-1.0 | 0 | n/a | n/a |

Reading: Brier beats uniform in 11 of 12 groups (XRP daily 0.7477 is
effectively uniform). Reliability shows strong ranking but poor level
calibration at the top: forecasts near 0.66 realised ~0.96 of the
time (underconfident), while 0.2-0.4 forecasts realised below their
stated level. The probabilities sort outcomes better than chance on
this sample; their levels are not calibrated frequencies, and this
still does not prove a trading edge — the gated backtest in
[BACKTEST_REPORT.md](BACKTEST_REPORT.md) did not meet its predeclared
positive-expectancy criteria. Symbols are correlated crypto assets;
treat as one market family.

## Large-timeframe measurement (v2.5.0, 2026-12-19)

Non-overlapping forecasts, daily horizon/step 30, weekly 12/12,
11 markets. Brier vs uniform 0.75:

| Group | Forecasts | Brier |
|---|---|---|
| BNBUSDT_1d | 106 | 0.678 |
| BNBUSDT_1w | 26 | 0.684 |
| BTCUSDT_1d | 109 | 0.569 |
| BTCUSDT_1w | 26 | 0.572 |
| DOGEUSDT_1d | 86 | 0.670 |
| DOGEUSDT_1w | 23 | 0.567 |
| ETHUSDT_1d | 109 | 0.612 |
| ETHUSDT_1w | 26 | 0.716 |
| EURUSD_1d | 95 | 0.501 |
| EURUSD_1w | 41 | 0.324 |
| GOLD_1d | 95 | 0.513 |
| GOLD_1w | 41 | 0.718 |
| QQQ_1d | 95 | 0.454 |
| QQQ_1w | 41 | 0.434 |
| SOLUSDT_1d | 73 | 0.641 |
| SOLUSDT_1w | 18 | 0.664 |
| SPY_1d | 95 | 0.458 |
| SPY_1w | 41 | 0.491 |
| WTI_1d | 95 | 0.589 |
| WTI_1w | 41 | 0.660 |
| XRPUSDT_1d | 101 | 0.748 |
| XRPUSDT_1w | 26 | 0.761 |

21 of 22 groups beat uniform (XRP weekly 0.761 does not; XRP daily
0.748 is a near-tie). Ranking carries information across classes;
probability levels remain uncalibrated heuristic estimates.
