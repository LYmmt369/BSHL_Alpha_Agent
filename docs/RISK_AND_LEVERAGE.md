# Risk & Leverage / 风控与杠杆合约

> **Not financial advice.** Leverage amplifies losses and can liquidate
> a position before its stop is reached. Every number here is an
> estimate under stated assumptions; the venue's rules govern.

## Sizing (`bshl/risk.py: plan_position`)

Quantity comes from a fixed risk budget: `equity × max_risk_fraction`
(default 1%) divided by stop distance, then capped by margin
(`equity × leverage / entry`) and, for spot, by
`max_position_fraction` (default 25% notional). Breaches are returned
as blockers, not silently resized.

## Liquidation estimate

Isolated margin, flat maintenance-margin rate `mmr` (default 0.5%):

- Long: `entry × (1 − 1/leverage + mmr)`
- Short: `entry × (1 + 1/leverage − mmr)`

Real venues use tiered maintenance margin, mark price, funding and
insurance funds, so the venue's liquidation price differs. A plan is
blocked when the estimated liquidation price sits at or beyond the
stop — the position would be liquidated before the stop can work.
Keep leverage low enough that the stop, not the venue, ends the trade.

## Leverage caps

- Hard cap: `RiskLimits.max_leverage` (default 5).
- Volatility cap: `leverage_cap_by_volatility(atr_pct)` keeps a
  one-ATR adverse move from consuming more than ~10% of margin:
  `min(base_cap, 0.10 / atr_pct)`, floored at 1. Disclosed heuristic.
- Execution gate cap: `ExecutionGate.max_leverage`, enforced again at
  order time so a stale plan cannot exceed current policy.

## Take-profit / stop-loss ladder

`tp_sl_ladder` places targets at R multiples of the stop distance
(default 1R/2R/3R exiting 40%/35%/25%). The ladder is a plan shape,
not a forecast. Stops can gap through; the risk budget is not a loss
cap, especially around news, illiquid hours and contract expiries.

## Costs

`round_trip_cost` charges entry+exit fees and slippage on notional,
plus funding (`funding_rate_per_bar/day × holding time`, perpetuals).
Rates are caller-supplied assumptions and are echoed in the output.
Backtests apply the same model per fill (`bshl/agent_backtest.py`).

## Portfolio heat

`portfolio_heat` sums open risk amounts against
`max_portfolio_heat` (default 6% of equity). Correlated positions
(same sector, same beta) make true heat higher than the sum; treat
the cap as a ceiling, not a target.
