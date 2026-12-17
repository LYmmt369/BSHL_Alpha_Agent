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
