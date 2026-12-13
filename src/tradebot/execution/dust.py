"""Explicit residual-exposure planning. Never write off or buy more to clear dust."""
from __future__ import annotations

from decimal import Decimal

from ..core.models import MarketRules
from ..core.money import round_qty


def plan_dust(qty: Decimal, rules: MarketRules, reference_price: Decimal | None = None) -> dict[str, str | bool]:
    """Split a proposed exit into a representable chunk and a retained residual.

    A plan is not an order or a balance-ownership assertion. Unknown notional means
    no executable chunk is authorized. Venue-specific filters must still run.
    """
    values = (qty, rules.lot_step, rules.min_qty, rules.max_qty)
    if (any(not isinstance(v, Decimal) or not v.is_finite() or v <= 0 for v in values)
            or rules.max_qty < rules.min_qty or not isinstance(rules.min_notional, Decimal)
            or not rules.min_notional.is_finite() or rules.min_notional < 0):
        raise ValueError("invalid dust planning quantity/rules")
    if reference_price is not None and (not isinstance(reference_price, Decimal)
                                       or not reference_price.is_finite() or reference_price <= 0):
        raise ValueError("invalid dust reference price")
    chunk = round_qty(min(qty, rules.max_qty), rules.lot_step)
    reason = "representable chunk; independent reconciliation required before execution"
    if reference_price is None:
        chunk, reason = Decimal(0), "reference unavailable; retain full exposure"
    elif chunk < rules.min_qty or chunk * reference_price < rules.min_notional:
        chunk, reason = Decimal(0), "below quantity/notional minimum; retain full exposure"
    residual = qty - chunk
    return {"requested_qty": str(qty), "proposed_chunk": str(chunk), "retained_qty": str(residual),
            "reason": reason, "safe_to_execute": False, "safe_to_write_off": False,
            "action": "reconcile venue balance/orders/trades; never auto-top-up or erase residual"}
