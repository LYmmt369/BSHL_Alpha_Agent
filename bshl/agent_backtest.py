"""Walk-forward backtest for agent trade plans, with leverage simulation.

Honesty rules baked in:
  - Signals at bar i use only bars up to i (prefix recomputation), fills
    happen at bar i+1 open adjusted by slippage. No lookahead.
  - Fees and slippage are charged on entry and every exit; funding is
    charged per bar held when a rate is supplied.
  - Leveraged positions check intrabar liquidation against the
    estimated liquidation price before stop/target logic.
  - Metrics ship with sample-size warnings. A backtest on synthetic or
    short data proves mechanics, not edge; the report says so.
"""

from dataclasses import dataclass
import math
import statistics

from .fractal import aggregate_bars, multi_timeframe_setups
from .patience import opportunity_stats
from .risk import RiskLimits, liquidation_price, plan_position, tp_sl_ladder

__all__ = ["AgentBacktestConfig", "run_agent_backtest", "walk_forward",
           "metrics_report"]


@dataclass(frozen=True)
class AgentBacktestConfig:
    equity: float = 100000.0
    leverage: float = 1.0
    fee_bps: float = 5.0
    slippage_bps: float = 5.0
    funding_rate_per_bar: float = 0.0
    large_factor: int = 5            # small bars per large bar
    maintenance_margin_rate: float = 0.005
    max_holding_bars: int = 200
    limits: RiskLimits = RiskLimits()

    def __post_init__(self):
        for name in ("equity", "leverage"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite positive")
        for name in ("fee_bps", "slippage_bps", "funding_rate_per_bar"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
        if self.fee_bps < 0 or self.slippage_bps < 0:
            raise ValueError("fee/slippage bps must be nonnegative")
        if isinstance(self.large_factor, bool) \
                or not isinstance(self.large_factor, int) \
                or self.large_factor < 1:
            raise ValueError("large_factor must be a positive integer")
        if isinstance(self.max_holding_bars, bool) \
                or not isinstance(self.max_holding_bars, int) \
                or self.max_holding_bars < 1:
            raise ValueError("max_holding_bars must be a positive integer")


def _signals(bars, config):
    """Retest-triggered, large-timeframe-aligned setups, prefix-only.

    Yields (decision_index, direction, entry_reference, stop). A setup
    whose 回K is bar i is decided at close of i and filled at i+1 open.
    Each anchor is traded at most once.
    """
    seen = set()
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
            yield i, direction, setup.ignition_level, setup.guard_level


def run_agent_backtest(bars, config=AgentBacktestConfig(), signals=None):
    """Single-position-at-a-time simulation over closed bars.

    ``signals`` optionally supplies precomputed (decision_index,
    direction, entry_reference, stop) tuples (e.g. patience-gated or
    random-baseline entries); the simulator — fills, ladder, costs,
    funding, liquidation — is identical either way. Default None
    computes the published _signals rule."""
    bars = list(bars)
    if len(bars) < 10:
        raise ValueError("need at least 10 bars")
    equity = config.equity
    equity_curve = [equity]
    trades = []
    open_until = -1
    slip = config.slippage_bps / 10000.0
    fee_rate = config.fee_bps / 10000.0

    signal_indices = []
    for decision_index, direction, entry_ref, stop in (
            _signals(bars, config) if signals is None else signals):
        signal_indices.append(decision_index)
        fill_index = decision_index + 1
        if fill_index <= open_until or fill_index >= len(bars):
            continue
        raw_open = bars[fill_index].open
        entry = raw_open * (1 + slip) if direction == "long" \
            else raw_open * (1 - slip)
        # Stop must still be on the correct side after the fill gap.
        if direction == "long" and stop >= entry:
            continue
        if direction == "short" and stop <= entry:
            continue
        plan = plan_position(equity=equity, entry_price=entry,
                             stop_price=stop, direction=direction,
                             leverage=config.leverage, limits=config.limits,
                             maintenance_margin_rate=
                             config.maintenance_margin_rate)
        if plan.blockers or plan.quantity <= 0:
            continue
        try:
            ladder = tp_sl_ladder(entry, stop, direction)
        except ValueError:
            # Stop distance so wide the TP ladder leaves positive
            # prices: untradeable plan, skip like a risk blocker
            # instead of crashing the whole run.
            continue
        liq = liquidation_price(entry, config.leverage, direction,
                                config.maintenance_margin_rate)
        remaining = 1.0
        pnl = -plan.notional * fee_rate          # entry fee
        exit_reason = "max_holding"
        exit_index = min(fill_index + config.max_holding_bars,
                         len(bars) - 1)
        for j in range(fill_index, exit_index + 1):
            bar = bars[j]
            held = j - fill_index
            if held > 0 and config.funding_rate_per_bar:
                pnl -= plan.notional * remaining \
                    * config.funding_rate_per_bar
            # Liquidation checked before stop/target: venue reality.
            if liq > 0 and ((direction == "long" and bar.low <= liq)
                            or (direction == "short" and bar.high >= liq)):
                pnl += _close_pnl(direction, entry, liq, plan.quantity,
                                  remaining, slip, fee_rate)
                remaining = 0.0
                exit_reason, exit_index = "liquidation", j
                break
            stopped = bar.low <= stop if direction == "long" \
                else bar.high >= stop
            if stopped:
                pnl += _close_pnl(direction, entry, stop, plan.quantity,
                                  remaining, slip, fee_rate)
                remaining = 0.0
                exit_reason, exit_index = "stop", j
                break
            for rung in ladder:
                if rung["exit_fraction"] <= 0:
                    continue
                hit = bar.high >= rung["price"] if direction == "long" \
                    else bar.low <= rung["price"]
                if hit:
                    fraction = min(rung["exit_fraction"], remaining)
                    pnl += _close_pnl(direction, entry, rung["price"],
                                      plan.quantity, fraction, slip,
                                      fee_rate)
                    remaining -= fraction
                    rung["exit_fraction"] = 0.0
            if remaining <= 1e-12:
                exit_reason, exit_index = "take_profit_ladder", j
                break
        if remaining > 1e-12:
            close_price = bars[exit_index].close
            pnl += _close_pnl(direction, entry, close_price, plan.quantity,
                              remaining, slip, fee_rate)
        equity += pnl
        equity_curve.append(equity)
        open_until = exit_index
        trades.append({
            "direction": direction, "decision_index": decision_index,
            "entry_index": fill_index, "exit_index": exit_index,
            "entry_price": entry, "stop_price": stop,
            "quantity": plan.quantity, "pnl": pnl,
            "return_on_equity": pnl / (equity - pnl) if equity != pnl else 0.0,
            "exit_reason": exit_reason,
            "liquidation_price": liq if liq > 0 else None})
        if equity <= 0:
            break
    return {"trades": trades, "final_equity": equity,
            "equity_curve": equity_curve,
            "selectivity": opportunity_stats(len(bars), signal_indices),
            "metrics": metrics_report(trades, equity_curve, config)}


def _close_pnl(direction, entry, price, quantity, fraction, slip, fee_rate):
    exit_price = price * (1 - slip) if direction == "long" \
        else price * (1 + slip)
    sign = 1.0 if direction == "long" else -1.0
    gross = sign * (exit_price - entry) * quantity * fraction
    fee = exit_price * quantity * fraction * fee_rate
    return gross - fee


def metrics_report(trades, equity_curve, config=AgentBacktestConfig()):
    """Win rate, expectancy, drawdown, Sharpe — with sample warnings."""
    warnings = []
    count = len(trades)
    if count == 0:
        warnings.append("no trades: metrics are undefined, not zero-edge proof")
    elif count < 30:
        warnings.append(f"only {count} trades: win rate and Sharpe are "
                        "statistically meaningless at this sample size")
    elif count < 100:
        warnings.append(f"{count} trades: treat metrics as exploratory; "
                        "confidence intervals are wide")
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    returns = [t["return_on_equity"] for t in trades]
    peak, max_dd = equity_curve[0], 0.0
    for value in equity_curve:
        peak = max(peak, value)
        if peak > 0:
            max_dd = max(max_dd, (peak - value) / peak)
    sharpe = None
    if len(returns) >= 2 and statistics.pstdev(returns) > 0:
        # Per-trade Sharpe, not annualised: annualising without a known
        # trade frequency would fabricate precision.
        sharpe = statistics.mean(returns) / statistics.pstdev(returns)
    return {
        "trade_count": count,
        "win_rate": len(wins) / count if count else None,
        "expectancy_per_trade": (sum(t["pnl"] for t in trades) / count
                                 if count else None),
        "average_win": (sum(t["pnl"] for t in wins) / len(wins)
                        if wins else None),
        "average_loss": (sum(t["pnl"] for t in losses) / len(losses)
                         if losses else None),
        "max_drawdown_fraction": max_dd,
        "sharpe_per_trade": sharpe,
        "liquidations": sum(1 for t in trades
                            if t["exit_reason"] == "liquidation"),
        "assumptions": {"fee_bps": config.fee_bps,
                        "slippage_bps": config.slippage_bps,
                        "funding_rate_per_bar": config.funding_rate_per_bar,
                        "leverage": config.leverage},
        "warnings": warnings,
        "disclaimer": "Backtest mechanics only. Past/simulated performance "
                      "does not predict future results; synthetic data "
                      "proves nothing about live markets."}


def walk_forward(bars, config=AgentBacktestConfig(), folds=4):
    """Expanding-window walk-forward: fold k tests on segment k while
    signals may use all earlier bars as warm-up history only through the
    prefix rule inside each segment run. Reports per-fold and pooled
    metrics; parameters are fixed (no fitting), so this measures
    stability across regimes, not optimisation skill."""
    bars = list(bars)
    if isinstance(folds, bool) or not isinstance(folds, int) or folds < 2:
        raise ValueError("folds must be an integer >= 2")
    if len(bars) < folds * 20:
        raise ValueError("not enough bars for the requested folds")
    segment = len(bars) // folds
    fold_results = []
    pooled_trades = []
    equity = config.equity
    curve = [equity]
    for fold in range(folds):
        start = fold * segment
        end = len(bars) if fold == folds - 1 else (fold + 1) * segment
        # Warm-up: include prior bars so structure can form, but trades
        # decided before the segment are excluded by index offset below.
        warm = bars[:end]
        result = run_agent_backtest(
            warm, AgentBacktestConfig(
                equity=equity, leverage=config.leverage,
                fee_bps=config.fee_bps, slippage_bps=config.slippage_bps,
                funding_rate_per_bar=config.funding_rate_per_bar,
                large_factor=config.large_factor,
                maintenance_margin_rate=config.maintenance_margin_rate,
                max_holding_bars=config.max_holding_bars,
                limits=config.limits))
        fold_trades = [t for t in result["trades"]
                       if t["decision_index"] >= start]
        fold_pnl = sum(t["pnl"] for t in fold_trades)
        equity += fold_pnl
        curve.append(equity)
        pooled_trades.extend(fold_trades)
        fold_results.append({
            "fold": fold, "start_index": start, "end_index": end,
            "trade_count": len(fold_trades), "pnl": fold_pnl,
            "metrics": metrics_report(fold_trades,
                                      [config.equity, equity], config)})
    return {"folds": fold_results, "final_equity": equity,
            "selectivity": opportunity_stats(
                len(bars), [t["decision_index"] for t in pooled_trades]),
            "metrics": metrics_report(pooled_trades, curve, config),
            "note": "Fixed parameters across folds; stability check, "
                    "not parameter optimisation."}
