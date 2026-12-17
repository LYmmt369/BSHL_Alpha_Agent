"""Risk engine: sizing, leverage, liquidation estimates, TP/SL ladders.

Arithmetic with disclosed assumptions, for spot and leveraged contracts.
Nothing here decides a trade should happen; it sizes a plan a human or
agent has already chosen and refuses plans that breach hard caps.

Assumptions that must travel with every output:
  - Liquidation prices are *estimates* for isolated margin with a flat
    maintenance-margin rate. Real venues use tiered maintenance margin,
    mark price, funding and insurance funds; the venue's number governs.
  - Stops can gap through; risk per trade is a budget, not a loss cap.
  - Fees, funding and slippage are caller-supplied rates, applied
    explicitly, never assumed zero silently in cost estimates.
"""

from dataclasses import dataclass
import math

__all__ = [
    "RiskLimits",
    "PositionPlan",
    "plan_position",
    "liquidation_price",
    "leverage_cap_by_volatility",
    "tp_sl_ladder",
    "portfolio_heat",
    "round_trip_cost",
]


def _finite(value, name, *, positive=False, nonnegative=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive")
    if nonnegative and value < 0:
        raise ValueError(f"{name} must be nonnegative")
    return float(value)


@dataclass(frozen=True)
class RiskLimits:
    """Hard caps. Defaults are conservative starting points, not advice."""
    max_risk_fraction: float = 0.01        # equity risked per trade
    max_leverage: float = 5.0              # contract leverage ceiling
    max_portfolio_heat: float = 0.06       # sum of open risk / equity
    max_position_fraction: float = 0.25    # notional / equity, spot
    min_reward_risk: float = 1.5           # first target must clear this

    def __post_init__(self):
        for name in ("max_risk_fraction", "max_portfolio_heat",
                     "max_position_fraction"):
            value = _finite(getattr(self, name), name, positive=True)
            if value > 1:
                raise ValueError(f"{name} must not exceed 1")
        _finite(self.max_leverage, "max_leverage", positive=True)
        _finite(self.min_reward_risk, "min_reward_risk", positive=True)


def liquidation_price(entry_price, leverage, direction="long",
                      maintenance_margin_rate=0.005):
    """Estimated isolated-margin liquidation price.

    Long:  entry * (1 - 1/leverage + mmr)
    Short: entry * (1 + 1/leverage - mmr)
    Flat maintenance-margin approximation; see module docstring. At
    leverage 1 (spot-like) a long cannot be liquidated above zero and
    this returns a non-positive value, which callers must read as
    "no liquidation level", not as a price.
    """
    entry_price = _finite(entry_price, "entry_price", positive=True)
    leverage = _finite(leverage, "leverage", positive=True)
    mmr = _finite(maintenance_margin_rate, "maintenance_margin_rate",
                  nonnegative=True)
    if mmr >= 1:
        raise ValueError("maintenance_margin_rate must be below 1")
    if direction not in ("long", "short"):
        raise ValueError("direction must be 'long' or 'short'")
    if direction == "long":
        return entry_price * (1.0 - 1.0 / leverage + mmr)
    return entry_price * (1.0 + 1.0 / leverage - mmr)


def leverage_cap_by_volatility(atr_pct, base_cap=5.0):
    """Volatility-scaled leverage ceiling.

    ``atr_pct`` is ATR as a fraction of price (e.g. 0.02 = 2% daily ATR).
    The cap keeps a one-ATR adverse move from consuming more than about
    10% of margin: cap = min(base_cap, 0.10 / atr_pct), floored at 1.
    A disclosed heuristic, not a fitted rule.
    """
    atr_pct = _finite(atr_pct, "atr_pct", positive=True)
    base_cap = _finite(base_cap, "base_cap", positive=True)
    return max(1.0, min(base_cap, 0.10 / atr_pct))


@dataclass(frozen=True)
class PositionPlan:
    direction: str
    entry_price: float
    stop_price: float
    quantity: float            # units of the asset
    notional: float            # quantity * entry_price
    margin_required: float     # notional / leverage (spot: notional)
    leverage: float
    risk_amount: float         # equity lost if stop fills exactly
    risk_fraction: float       # risk_amount / equity
    liquidation_price: float | None  # None when no liquidation level
    blockers: tuple            # hard-cap breaches; nonempty = do not trade
    assumptions: tuple


def plan_position(*, equity, entry_price, stop_price, direction="long",
                  leverage=1.0, limits=RiskLimits(), atr_pct=None,
                  maintenance_margin_rate=0.005, contract_multiplier=1.0):
    """Size a position from a fixed risk budget and stop distance.

    Quantity = (equity * max_risk_fraction) / |entry - stop|, then capped
    by margin (equity * leverage / entry) and, for spot, by
    max_position_fraction. Breaches are returned as blockers rather than
    silently resized away, except the caps above which define the size.
    ``contract_multiplier`` converts quantity to contracts for futures
    (quantity is reported in asset units; notional uses the multiplier).
    """
    equity = _finite(equity, "equity", positive=True)
    entry_price = _finite(entry_price, "entry_price", positive=True)
    stop_price = _finite(stop_price, "stop_price", positive=True)
    leverage = _finite(leverage, "leverage", positive=True)
    contract_multiplier = _finite(contract_multiplier, "contract_multiplier",
                                  positive=True)
    if direction not in ("long", "short"):
        raise ValueError("direction must be 'long' or 'short'")
    if direction == "long" and not stop_price < entry_price:
        raise ValueError("long stop must be below entry")
    if direction == "short" and not stop_price > entry_price:
        raise ValueError("short stop must be above entry")
    if not isinstance(limits, RiskLimits):
        raise ValueError("limits must be RiskLimits")

    blockers = []
    effective_cap = limits.max_leverage
    if atr_pct is not None:
        effective_cap = min(effective_cap,
                            leverage_cap_by_volatility(atr_pct,
                                                       limits.max_leverage))
    if leverage > effective_cap:
        blockers.append(
            f"leverage {leverage:g} exceeds cap {effective_cap:g}"
            + (" (volatility-scaled)" if atr_pct is not None else ""))

    stop_distance = abs(entry_price - stop_price)
    risk_budget = equity * limits.max_risk_fraction
    quantity = risk_budget / stop_distance
    # Margin cap: notional may not exceed equity * leverage.
    max_quantity_by_margin = equity * leverage / (entry_price
                                                  * contract_multiplier)
    if quantity > max_quantity_by_margin:
        quantity = max_quantity_by_margin
    if leverage == 1.0:
        max_quantity_spot = equity * limits.max_position_fraction / entry_price
        if quantity > max_quantity_spot:
            quantity = max_quantity_spot

    notional = quantity * entry_price * contract_multiplier
    margin_required = notional / leverage
    risk_amount = quantity * stop_distance * contract_multiplier
    liq = liquidation_price(entry_price, leverage, direction,
                            maintenance_margin_rate)
    # Unleveraged long has no liquidation level; the formula's residual
    # maintenance-margin term is not a price anyone can be liquidated at.
    liquidation = liq if liq > 0 and not (leverage == 1.0
                                          and direction == "long") else None
    if liquidation is not None:
        # Stop must trigger before liquidation, with room to spare.
        if direction == "long" and liquidation >= stop_price:
            blockers.append("liquidation price is at/above stop: "
                            "position would be liquidated before the stop")
        if direction == "short" and liquidation <= stop_price:
            blockers.append("liquidation price is at/below stop: "
                            "position would be liquidated before the stop")

    return PositionPlan(
        direction=direction, entry_price=entry_price, stop_price=stop_price,
        quantity=quantity, notional=notional, margin_required=margin_required,
        leverage=leverage, risk_amount=risk_amount,
        risk_fraction=risk_amount / equity, liquidation_price=liquidation,
        blockers=tuple(blockers),
        assumptions=(
            "isolated margin, flat maintenance-margin rate; venue liquidation rules govern",
            "stop fill at stop price is assumed for sizing; gaps can exceed the risk budget",
            "fees, funding and slippage excluded from sizing; see round_trip_cost",
        ))


def tp_sl_ladder(entry_price, stop_price, direction="long",
                 reward_risk_steps=(1.0, 2.0, 3.0),
                 exit_fractions=(0.4, 0.35, 0.25)):
    """Take-profit ladder at R multiples of the stop distance.

    Returns [{level, price, reward_risk, exit_fraction}, ...]. Fractions
    must sum to 1. The ladder is a plan shape, not a forecast that any
    level will be reached.
    """
    entry_price = _finite(entry_price, "entry_price", positive=True)
    stop_price = _finite(stop_price, "stop_price", positive=True)
    if direction not in ("long", "short"):
        raise ValueError("direction must be 'long' or 'short'")
    if direction == "long" and not stop_price < entry_price:
        raise ValueError("long stop must be below entry")
    if direction == "short" and not stop_price > entry_price:
        raise ValueError("short stop must be above entry")
    if len(reward_risk_steps) != len(exit_fractions) or not reward_risk_steps:
        raise ValueError("reward_risk_steps and exit_fractions must align")
    fractions = [_finite(f, "exit_fraction", positive=True)
                 for f in exit_fractions]
    if abs(sum(fractions) - 1.0) > 1e-9:
        raise ValueError("exit_fractions must sum to 1")
    sign = 1.0 if direction == "long" else -1.0
    distance = abs(entry_price - stop_price)
    ladder = []
    for index, (rr, fraction) in enumerate(zip(reward_risk_steps, fractions), 1):
        rr = _finite(rr, "reward_risk", positive=True)
        price = entry_price + sign * rr * distance
        if price <= 0:
            raise ValueError("take-profit level would be non-positive")
        ladder.append({"level": index, "price": price, "reward_risk": rr,
                       "exit_fraction": fraction})
    return ladder


def portfolio_heat(open_risk_amounts, equity, limits=RiskLimits()):
    """Sum of open risk as a fraction of equity, against the heat cap."""
    equity = _finite(equity, "equity", positive=True)
    amounts = [_finite(a, "open_risk_amount", nonnegative=True)
               for a in open_risk_amounts]
    heat = sum(amounts) / equity
    return {"heat": heat, "cap": limits.max_portfolio_heat,
            "within_cap": heat <= limits.max_portfolio_heat,
            "open_positions": len(amounts)}


def round_trip_cost(notional, *, fee_bps=5.0, slippage_bps=5.0,
                    funding_rate_per_day=0.0, holding_days=0.0,
                    leverage=1.0):
    """Estimated round-trip cost: entry+exit fees/slippage plus funding.

    Funding is charged on notional (perpetual contracts); sign follows
    the caller's rate (positive = cost to this position). All rates are
    caller-supplied assumptions and are echoed back.
    """
    notional = _finite(notional, "notional", positive=True)
    fee_bps = _finite(fee_bps, "fee_bps", nonnegative=True)
    slippage_bps = _finite(slippage_bps, "slippage_bps", nonnegative=True)
    funding_rate_per_day = _finite(funding_rate_per_day,
                                   "funding_rate_per_day")
    holding_days = _finite(holding_days, "holding_days", nonnegative=True)
    leverage = _finite(leverage, "leverage", positive=True)
    trade_cost = notional * 2.0 * (fee_bps + slippage_bps) / 10000.0
    funding_cost = notional * funding_rate_per_day * holding_days
    total = trade_cost + funding_cost
    return {"trade_cost": trade_cost, "funding_cost": funding_cost,
            "total_cost": total,
            "cost_fraction_of_margin": total / (notional / leverage),
            "assumptions": {"fee_bps": fee_bps, "slippage_bps": slippage_bps,
                            "funding_rate_per_day": funding_rate_per_day,
                            "holding_days": holding_days}}
