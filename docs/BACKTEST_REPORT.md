# Real-data backtest report / 真实数据回测报告

> **Not financial advice. Past/simulated performance does not predict
> future results.** This report is published with its negative results
> intact. It demonstrates mechanics and current signal quality; it is
> not evidence of a profitable edge, and no win rate is claimed for
> live trading.

Run date: 2026-12-17. Data: Binance public klines via
`scripts/fetch_binance_klines.py` (data-api.binance.vision, no API
key), closed bars only, cached outside the repo. Reproduce by
refetching; results will drift as new bars arrive.

## Setup (frozen before the run, not tuned afterwards)

- Strategy: `bshl.agent_backtest` — 回K-triggered, larger-timeframe
  aligned multi-timeframe swing-structure setups; prefix-only signals,
  next-bar-open fills; single position at a time.
- Daily bars: large timeframe = 5 daily bars. 4h bars: large
  timeframe = 6×4h (one day).
- Equity 100,000; fees 10 bps and slippage 5 bps per side; leveraged
  runs add funding (daily 0.01%/bar, 4h 0.0033%/bar) and intrabar
  liquidation checks (maintenance margin 0.5%). No liquidations
  occurred in any run.
- Risk sizing and TP/SL ladder are the repo defaults
  (`bshl.risk.RiskLimits`, `tp_sl_ladder`).

## Results

### Daily, 2022-11-09 → 2026-12-16 (1,499 closed bars each)

| Symbol | Leverage | Trades | Win rate | Final equity | Return | Max drawdown | Expectancy/trade |
|---|---|---|---|---|---|---|---|
| BTCUSDT | 1× | 58 | 36.2% | 94,931 | −5.1% | 12.9% | −87 |
| BTCUSDT | 3× | 58 | 36.2% | 94,792 | −5.2% | 15.2% | −90 |
| ETHUSDT | 1× | 71 | 33.8% | 95,891 | −4.1% | 13.1% | −58 |
| ETHUSDT | 3× | 71 | 33.8% | 95,873 | −4.1% | 13.9% | −58 |

Buy-and-hold over the same window: BTC 15,923 → 44,038 (+177%),
ETH 1,103 → 1,360 (+23%). The strategy underperformed holding by a
wide margin on daily bars.

Walk-forward (4 folds, fixed parameters, 1×): BTC fold PnL
+4,632 / −3,047 / −5,429 / −1,755 (final 94,401); ETH
−3,319 / −5,889 / −1,539 / +4,939 (final 94,193). No fold pattern
suggests a stable regime edge.

### 4h, 2025-08-04 → 2026-12-17 (2,999 closed bars each)

| Symbol | Leverage | Trades | Win rate | Final equity | Return | Max drawdown | Expectancy/trade |
|---|---|---|---|---|---|---|---|
| BTCUSDT | 1× | 94 | 35.1% | 98,722 | −1.3% | 7.3% | −14 |
| BTCUSDT | 3× | 94 | 35.1% | 84,799 | −15.2% | 23.4% | −162 |
| ETHUSDT | 1× | 93 | 34.4% | 103,542 | +3.5% | 4.9% | +38 |
| ETHUSDT | 3× | 93 | 34.4% | 89,901 | −10.1% | 15.3% | −109 |

Note the leverage effect on 4h: identical signals, much worse
outcomes at 3× — larger permitted notional plus funding turned a
roughly flat 1× result deeply negative. Leverage amplified a
non-edge; it did not create one.

## Honest reading

- Win rates of 34–36% with the default TP ladder did not cover
  stop-outs plus fees/slippage on BTC daily, ETH daily or BTC 4h;
  only ETH 4h at 1× was positive (+3.5% over ~16 months, 93 trades —
  well inside noise).
- Sample sizes (58–94 trades) are exploratory; confidence intervals
  are wide and these numbers must not be quoted as expected returns.
- What this validates: the harness mechanics (no lookahead, costs,
  liquidation checks, walk-forward) and that risk controls kept
  drawdowns bounded (4.9–23.4%) with zero liquidations. What it does
  not validate: that the current entry rules have positive expectancy.
- Next research steps before any live consideration: parameter
  sensitivity with frozen out-of-sample protocol, entry-filter
  ablation (Gann confluence on/off), more symbols/markets, and
  comparison against random-entry base rates with identical exits.

## Frozen-protocol validation of the patience gate (2026-12-18)

Predeclared design, frozen before running, no parameter tuning afterwards: the full v2.3 patience gate (confirmed structure, right-side confirmation, timeframe alignment, scenario conviction, risk gates) backtested as a trading rule, everything else identical to the setup above. Six symbols (BTC/ETH/SOL/BNB/XRP/DOGE), daily bars over full Binance history and 5,999 4h bars each. Ablations reported in full: gate on/off, Gann confluence on/off, conviction thresholds 0.55/0.60/0.65. Random-entry Monte Carlo: 1,000 runs per group, identical exits and signal count, stop distances bootstrapped from the gated signals. Judging criteria fixed in advance: gated expectancy/trade > 0 AND bootstrap 95% CI excludes 0 AND expectancy above the random 95th percentile. Reproduce with `scripts/run_validation.py`.


### Daily, gated 0.60, 1x (primary)

| Symbol | Span | Trades | Win rate | Expectancy/trade | 95% CI | PF | Max DD | Return | Random p95 | Above p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| BTCUSDT | 2017-08-17→2026-12-18 | 63 | 30.2% | -101.3 | [-365.6, 175.0] | 0.81 | 10.4% | -6.4% | 140.5 | no |
| ETHUSDT | 2017-08-17→2026-12-18 | 65 | 38.5% | 21.3 | [-271.4, 326.6] | 1.04 | 11.5% | 1.4% | 160.4 | no |
| SOLUSDT | 2020-08-11→2026-12-18 | 23 | 52.2% | 360.0 | [-189.0, 922.3] | 1.75 | 2.3% | 8.3% | 325.5 | yes |
| BNBUSDT | 2017-11-06→2026-12-18 | 53 | 52.8% | 339.0 | [-12.5, 684.5] | 1.79 | 4.3% | 18.0% | 194.4 | yes |
| XRPUSDT | 2018-05-04→2026-12-18 | 48 | 27.1% | -242.8 | [-525.4, 75.9] | 0.62 | 15.0% | -11.7% | 163.2 | no |
| DOGEUSDT | 2019-07-05→2026-12-18 | 18 | 61.1% | 483.6 | [-82.1, 1037.6] | 2.33 | 4.1% | 8.7% | 359.6 | yes |

### 4h, gated 0.60, 1x (primary)

| Symbol | Span | Trades | Win rate | Expectancy/trade | 95% CI | PF | Max DD | Return | Random p95 | Above p95 |
|---|---|---|---|---|---|---|---|---|---|---|
| BTCUSDT | 2024-03-24→2026-12-19 | 105 | 41.9% | 81.3 | [-61.4, 230.7] | 1.28 | 4.8% | 8.5% | -12.8 | yes |
| ETHUSDT | 2024-03-24→2026-12-19 | 85 | 30.6% | -73.2 | [-244.7, 97.8] | 0.81 | 12.8% | -6.2% | 18.9 | no |
| SOLUSDT | 2024-03-24→2026-12-19 | 14 | 14.3% | -608.0 | [-941.2, -182.2] | 0.20 | 8.5% | -8.5% | 208.0 | no |
| BNBUSDT | 2024-03-24→2026-12-19 | 83 | 37.3% | 33.5 | [-123.1, 195.9] | 1.11 | 6.0% | 2.8% | 15.4 | yes |
| XRPUSDT | 2024-03-24→2026-12-19 | 106 | 36.8% | 30.8 | [-152.4, 219.0] | 1.08 | 12.3% | 3.3% | 24.2 | yes |
| DOGEUSDT | 2024-03-24→2026-12-19 | 8 | 25.0% | -160.3 | [-920.9, 745.5] | 0.74 | 3.8% | -1.3% | 475.7 | no |

### Pooled across six symbols, 1x (ablation, all variants)

| Group | Trades | Win rate | Expectancy/trade | 95% CI | PF | Total PnL |
|---|---|---|---|---|---|---|
| 1d_gated_0.55 | 304 | 38.2% | 24.75 | [-110.12, 160.52] | 1.05 | 7524 |
| 1d_gated_0.60 | 270 | 40.0% | 67.78 | [-73.93, 214.47] | 1.13 | 18300 |
| 1d_gated_0.60_nogann | 267 | 39.3% | 51.23 | [-90.75, 194.46] | 1.10 | 13679 |
| 1d_gated_0.65 | 255 | 39.6% | 51.49 | [-94.59, 200.91] | 1.10 | 13131 |
| 1d_ungated | 673 | 35.8% | -22.13 | [-111.18, 65.90] | 0.96 | -14896 |
| 4h_gated_0.55 | 458 | 36.2% | -0.60 | [-78.33, 75.74] | 1.00 | -275 |
| 4h_gated_0.60 | 401 | 35.9% | -3.55 | [-84.80, 80.65] | 0.99 | -1426 |
| 4h_gated_0.60_nogann | 398 | 35.9% | -2.68 | [-84.90, 83.09] | 0.99 | -1066 |
| 4h_gated_0.65 | 393 | 35.1% | -9.39 | [-92.86, 74.55] | 0.97 | -3691 |
| 4h_ungated | 1305 | 32.3% | -64.48 | [-104.17, -24.12] | 0.81 | -84141 |

### Verdict against the predeclared criteria

**Not proven.** No symbol/interval group satisfies all three criteria:
every gated 0.60 group's bootstrap 95% CI includes 0 (SOL 4h is
significantly negative). Pooled daily gated expectancy is +67.8/trade
(270 trades, CI [-73.9, 214.5]) and pooled 4h is -3.6/trade
(401 trades, CI [-84.8, 80.7]) — both include 0. The gate does
improve on the ungated rule pooled (daily -22.1 → +67.8; 4h -64.5 →
-3.6, the ungated 4h CI excluding 0 on the negative side) and cuts
max drawdown in most groups, and gated expectancy beat the
random-entry 95th percentile in 6 of 12 groups — but improvement
over a negative baseline is not proof of positive expectancy.
Gann on/off and threshold ablations move pooled expectancy only
modestly and inconsistently; no variant is selected as "best".
Leveraged (3x) gated runs remain mixed-to-worse with occasional
liquidations on daily bars. Position unchanged: sell the tool,
framework and support, not return expectations. Next step is signal
improvement and continued out-of-sample calibration logging, not
packaging. All six symbols are correlated crypto assets; this is one
market family and overlapping regimes, not independent evidence.

## Large-timeframe validation (v2.5.0, 2026-12-19)

Positioning change: primary battlefield is daily and above (weekly
context, daily judgement + patience gate); intraday is entry
refinement only and is no longer validated as an independent
battlefield. Matrix: 11 markets x daily/weekly, gated 0.60, 1x,
same frozen criteria as 2026-12-18 (expectancy > 0 AND bootstrap
95% CI excludes 0 AND above random-entry p95). Costs adapt to
instrument-class liquidity (crypto 10/5 bps fee/slippage per side,
equity index 2/2, forex 1/1, commodity 5/3; presets in
`bshl/instrument.py`, fixed in advance). Data: Binance public
klines for crypto (full history); Yahoo Finance daily bars for SPY,
QQQ, EURUSD, gold, WTI, capped at the most recent 3000 daily bars
(~12 trading years; prefix scan cost) — Stooq was blocked by a
JavaScript browser check and FRED close-only series lack OHLC, so
neither was used. Yahoo bars with settlement close outside quoted
high/low had high/low expanded to include open/close (EURUSD 134,
gold 440, WTI 3); non-positive/missing bars dropped. Weekly bars
aggregated from daily (7 crypto, 5 otherwise). Quarterly/yearly/
monthly are context only — too few bars to backtest, stated plainly.
Weekly trade counts are small (3-20 per group); weekly reads are
weak evidence either way.

| Group | Class | Trades | Win | Expectancy | 95% CI | PF | Random p95 | Above p95 |
|---|---|---|---|---|---|---|---|---|
| BNBUSDT_1d | crypto | 53 | 52.8% | +339.0 | [-12.5, +684.5] | 1.79 | +194.4 | yes |
| BTCUSDT_1d | crypto | 63 | 30.2% | -101.3 | [-365.6, +175.0] | 0.81 | +140.5 | no |
| DOGEUSDT_1d | crypto | 18 | 61.1% | +483.6 | [-82.1, +1037.6] | 2.33 | +359.6 | yes |
| ETHUSDT_1d | crypto | 65 | 38.5% | +21.3 | [-271.4, +326.6] | 1.04 | +160.4 | no |
| EURUSD_1d | forex | 52 | 26.9% | -91.0 | [-146.5, -33.7] | 0.37 | +44.8 | no |
| GOLD_1d | commodity | 19 | 47.4% | +200.7 | [-170.2, +593.5] | 1.82 | +180.6 | yes |
| QQQ_1d | equity_index | 18 | 11.1% | -403.3 | [-682.2, -57.6] | 0.26 | +302.5 | no |
| SOLUSDT_1d | crypto | 23 | 52.2% | +360.0 | [-189.0, +922.3] | 1.75 | +325.5 | yes |
| SPY_1d | equity_index | 15 | 40.0% | -78.5 | [-334.4, +195.5] | 0.68 | +190.8 | no |
| WTI_1d | commodity | 38 | 36.8% | +126.4 | [-196.6, +465.0] | 1.32 | +181.5 | no |
| XRPUSDT_1d | crypto | 48 | 27.1% | -242.8 | [-525.4, +75.9] | 0.62 | +163.2 | no |
| BNBUSDT_1w | crypto | 5 | 60.0% | +232.0 | [-660.2, +1124.2] | 1.56 | +711.0 | no |
| BTCUSDT_1w | crypto | 12 | 33.3% | -177.3 | [-792.4, +525.9] | 0.73 | +689.1 | no |
| DOGEUSDT_1w | crypto | 3 | 33.3% | -988.3 | [-3752.9, +1770.6] | 0.37 | +915.0 | no |
| ETHUSDT_1w | crypto | 7 | 42.9% | +436.9 | [-516.2, +1438.2] | 2.20 | +885.3 | no |
| EURUSD_1w | forex | 13 | 38.5% | -62.7 | [-395.4, +273.1] | 0.79 | +173.6 | no |
| GOLD_1w | commodity | 20 | 50.0% | +38.9 | [-387.4, +482.6] | 1.09 | +340.9 | no |
| QQQ_1w | equity_index | 10 | 20.0% | -406.0 | [-984.7, +424.1] | 0.47 | +517.0 | no |
| SOLUSDT_1w | crypto | 6 | 50.0% | +685.8 | [-283.5, +1525.9] | 3.78 | +658.2 | yes |
| SPY_1w | equity_index | 8 | 75.0% | +585.7 | [-76.5, +1168.4] | 3.67 | +404.0 | yes |
| WTI_1w | commodity | 8 | 25.0% | -443.9 | [-867.0, +17.4] | 0.20 | +727.8 | no |
| XRPUSDT_1w | crypto | 9 | 11.1% | -751.5 | [-1553.4, +47.2] | 0.20 | +647.7 | no |

Pooled by instrument class (unlike markets are not pooled into one
headline without this breakout; liquidity differs — forex deepest
and cheapest to trade, crypto fragmented and most expensive):

| Pool | Trades | Expectancy | 95% CI | PF |
|---|---|---|---|---|
| 1d_crypto ungated | 673 | -22.1 | [-110.4, +66.1] | 0.96 |
| 1d_crypto gated_0.60 | 270 | +67.8 | [-74.3, +214.1] | 1.13 |
| 1d_equity_index ungated | 341 | -44.7 | [-108.4, +19.4] | 0.83 |
| 1d_equity_index gated_0.60 | 33 | -255.6 | [-460.5, -19.8] | 0.38 |
| 1d_forex ungated | 136 | -36.6 | [-75.2, +3.4] | 0.67 |
| 1d_forex gated_0.60 | 52 | -91.0 | [-146.5, -33.7] | 0.37 |
| 1d_commodity ungated | 249 | +49.4 | [-63.5, +163.3] | 1.15 |
| 1d_commodity gated_0.60 | 57 | +151.1 | [-99.2, +413.3] | 1.44 |
| 1w_crypto ungated | 109 | -193.7 | [-569.1, +121.6] | 0.74 |
| 1w_crypto gated_0.60 | 42 | -83.9 | [-513.6, +340.9] | 0.87 |
| 1w_equity_index ungated | 63 | -121.2 | [-356.3, +135.8] | 0.75 |
| 1w_equity_index gated_0.60 | 18 | +34.8 | [-486.6, +578.7] | 1.07 |
| 1w_forex ungated | 22 | -33.1 | [-228.4, +167.6] | 0.85 |
| 1w_forex gated_0.60 | 13 | -62.7 | [-395.4, +273.1] | 0.79 |
| 1w_commodity ungated | 47 | +96.3 | [-212.3, +406.0] | 1.23 |
| 1w_commodity gated_0.60 | 28 | -99.0 | [-424.7, +261.5] | 0.79 |

### Verdict

**Positive expectancy is still not proven.** No group satisfies all
three predeclared criteria: every positive-expectancy group's CI
includes 0, and the only CIs excluding 0 (EURUSD daily, QQQ daily)
are significantly negative. Daily gated pooled across classes is
+33.4/trade (412 trades, CI [-69.7, +138.5]); weekly gated is
-64.2 (101 trades, CI includes 0) on small samples. The gate still
improves on the ungated rule in crypto and commodity daily pools,
but equity-index and forex daily gated pools are negative — the
method as-is does not transfer uniformly across instrument classes,
which is exactly why results are broken out by class. Sell the
tool/framework/support, not return expectations. Next step is
signal improvement plus continued out-of-sample records, not
packaging.
