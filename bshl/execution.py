"""Execution layer: paper simulator first, live only behind hard gates.

Safety constitution in code:
  - Paper trading is the default and the only bundled venue.
  - Live execution exists solely as an adapter interface. This repo
    ships no live adapter, stores no credentials, and cannot place a
    real order by itself.
  - Any live adapter call requires, in order: dry-run off (explicit),
    a per-order human confirmation token matching the exact order, risk
    limits re-checked, and the kill switch disengaged. Missing any one
    refuses the order.
  - The kill switch is a plain object the operator controls; engaging
    it blocks new orders and cancels are still allowed through adapters
    that support them.
"""

from dataclasses import dataclass, field
import hashlib
import math
from typing import Protocol

__all__ = [
    "Order",
    "Fill",
    "PaperVenue",
    "LiveAdapter",
    "KillSwitch",
    "ExecutionGate",
    "confirmation_token",
]


def _finite(value, name, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive")
    return float(value)


@dataclass(frozen=True)
class Order:
    symbol: str
    side: str               # buy | sell
    quantity: float
    order_type: str = "market"   # market | limit | stop
    limit_price: float | None = None
    leverage: float = 1.0
    reduce_only: bool = False

    def __post_init__(self):
        if not isinstance(self.symbol, str) or not self.symbol.strip():
            raise ValueError("symbol must be a nonempty string")
        if self.side not in ("buy", "sell"):
            raise ValueError("side must be 'buy' or 'sell'")
        _finite(self.quantity, "quantity", positive=True)
        _finite(self.leverage, "leverage", positive=True)
        if self.order_type not in ("market", "limit", "stop"):
            raise ValueError("order_type must be market/limit/stop")
        if self.order_type in ("limit", "stop"):
            _finite(self.limit_price, "limit_price", positive=True)


@dataclass(frozen=True)
class Fill:
    symbol: str
    side: str
    quantity: float
    price: float
    fee: float
    venue: str              # "paper" for the simulator
    simulated: bool = True


@dataclass
class PaperVenue:
    """Deterministic paper venue: fills at the supplied reference price
    adjusted by slippage, charges fees, tracks cash and positions.
    Supports long/short with leverage margin accounting in simplified
    form (margin = notional/leverage reserved from cash)."""
    cash: float
    fee_bps: float = 5.0
    slippage_bps: float = 5.0
    positions: dict = field(default_factory=dict)   # symbol -> signed qty
    fills: list = field(default_factory=list)

    def __post_init__(self):
        _finite(self.cash, "cash", positive=True)
        _finite(self.fee_bps, "fee_bps")
        _finite(self.slippage_bps, "slippage_bps")
        if self.fee_bps < 0 or self.slippage_bps < 0:
            raise ValueError("fee/slippage bps must be nonnegative")

    def submit(self, order: Order, reference_price: float) -> Fill:
        reference_price = _finite(reference_price, "reference_price",
                                  positive=True)
        if order.order_type == "limit":
            if order.side == "buy" and reference_price > order.limit_price:
                raise ValueError("limit buy not fillable at reference price")
            if order.side == "sell" and reference_price < order.limit_price:
                raise ValueError("limit sell not fillable at reference price")
        slip = self.slippage_bps / 10000.0
        price = reference_price * (1 + slip) if order.side == "buy" \
            else reference_price * (1 - slip)
        notional = price * order.quantity
        fee = notional * self.fee_bps / 10000.0
        signed = order.quantity if order.side == "buy" else -order.quantity
        current = self.positions.get(order.symbol, 0.0)
        if order.reduce_only and (current == 0
                                  or (current > 0) == (signed > 0)
                                  or abs(signed) > abs(current)):
            raise ValueError("reduce_only order does not reduce the position")
        margin_needed = notional / order.leverage
        opening = abs(current + signed) > abs(current)
        if opening and margin_needed + fee > self.cash:
            raise ValueError("insufficient paper cash for margin plus fee")
        if opening:
            self.cash -= margin_needed + fee
        else:
            # Closing returns margin proportionally; P&L vs entry is the
            # caller's bookkeeping in this simplified simulator, fee paid.
            self.cash += margin_needed - fee
        self.positions[order.symbol] = current + signed
        if self.positions[order.symbol] == 0:
            del self.positions[order.symbol]
        fill = Fill(order.symbol, order.side, order.quantity, price, fee,
                    venue="paper", simulated=True)
        self.fills.append(fill)
        return fill


class LiveAdapter(Protocol):
    """Interface a real venue adapter must implement outside this repo.
    Credentials are the adapter's own concern, injected by the operator
    at runtime; they must never be committed to this repository."""

    def place_order(self, order: Order) -> Fill: ...
    def cancel_all(self, symbol: str) -> int: ...


@dataclass
class KillSwitch:
    engaged: bool = False
    reason: str = ""

    def engage(self, reason="operator stop"):
        self.engaged = True
        self.reason = reason

    def disengage(self):
        self.engaged = False
        self.reason = ""


def confirmation_token(order: Order) -> str:
    """Token a human must reproduce to confirm this exact order.

    Derived from the order contents, so confirming one order cannot
    authorise a different symbol, side, quantity or leverage. It is an
    anti-fat-finger / anti-agent-drift check, not a cryptographic
    signature; the operator channel itself must be authenticated.
    """
    payload = "|".join([
        order.symbol, order.side, repr(order.quantity), order.order_type,
        repr(order.limit_price), repr(order.leverage),
        str(order.reduce_only)])
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


@dataclass
class ExecutionGate:
    """The only path from a plan to a live adapter.

    Defaults are safe: dry_run=True, kill switch present. ``execute``
    refuses unless every gate passes, and returns a refusal dict rather
    than raising for operator-level blocks so agents can report them.
    """
    adapter: object = None          # LiveAdapter or None
    dry_run: bool = True
    kill_switch: KillSwitch = field(default_factory=KillSwitch)
    max_leverage: float = 5.0
    max_notional: float | None = None

    def execute(self, order: Order, *, human_confirmation: str | None = None,
                reference_price: float | None = None):
        if self.kill_switch.engaged:
            return {"status": "refused",
                    "reason": f"kill switch engaged: {self.kill_switch.reason}"}
        if order.leverage > self.max_leverage:
            return {"status": "refused",
                    "reason": f"leverage {order.leverage:g} exceeds gate cap "
                              f"{self.max_leverage:g}"}
        if self.max_notional is not None and reference_price is not None:
            if order.quantity * reference_price > self.max_notional:
                return {"status": "refused",
                        "reason": "notional exceeds gate cap"}
        if self.dry_run:
            return {"status": "dry_run", "order": order,
                    "confirmation_token": confirmation_token(order),
                    "reason": "dry-run default; nothing sent"}
        if self.adapter is None:
            return {"status": "refused",
                    "reason": "no live adapter configured in this repo"}
        if human_confirmation != confirmation_token(order):
            return {"status": "refused",
                    "reason": "missing or mismatched human confirmation "
                              "for this exact order"}
        fill = self.adapter.place_order(order)
        return {"status": "submitted", "fill": fill}
