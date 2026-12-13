"""Authenticated Binance terminal-order evidence collection, not accounting replay.

Uses private endpoints from the configured CCXT connection. Completeness is bounded
by Binance's orderId query contract; capped responses refuse instead of guessing.
No hold is cleared and no ledger is changed by this module.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal, localcontext
from typing import Any

from .market_filters import amount


class ReconciliationError(ValueError):
    """Private order/trade evidence does not reconcile unambiguously."""


def _identifier(raw: Any) -> str:
    if (isinstance(raw, bool) or not isinstance(raw, (str, int)) or not str(raw).isascii()
            or not str(raw).isdigit() or len(str(raw)) > 40):
        raise ReconciliationError("invalid exchange numeric identity")
    return str(int(raw))


async def reconcile_terminal_order(exchange: Any, symbol: str, order_id: str) -> dict[str, Any]:
    """Read terminal order, all its trades (<1000), and terminal order again.

    Trade IDs are economic identities scoped to venue/symbol, not callback UUIDs.
    Validates exact cumulative base/quote totals and commission assets. A matching
    report proves only this bounded order query, not global account reconciliation.
    """
    if getattr(exchange, "id", None) != "binance":
        raise ReconciliationError("only Binance spot reconciliation is supported")
    market = exchange.markets.get(symbol)
    if not isinstance(market, dict) or market.get("spot") is not True:
        raise ReconciliationError("explicit spot metadata required")
    venue_symbol = market.get("id")
    if not isinstance(venue_symbol, str) or not venue_symbol:
        raise ReconciliationError("venue symbol identity required")
    oid = _identifier(order_id)
    params = {"symbol": venue_symbol, "orderId": oid}

    async def query(name: str, arguments: dict[str, Any]) -> Any:
        method = getattr(exchange, name, None)
        if not callable(method):
            raise ReconciliationError("required private endpoint unavailable")
        return await asyncio.wait_for(method(arguments), timeout=10)

    async def account_uid() -> str:
        raw = await query("private_get_account", {})
        if not isinstance(raw, dict) or raw.get("accountType") != "SPOT":
            raise ReconciliationError("private spot account identity unavailable")
        uid = _identifier(raw.get("uid"))
        if uid == "0":
            raise ReconciliationError("private account UID unavailable")
        return uid

    uid_before = await account_uid()

    def order(raw: Any) -> dict[str, Any]:
        if (not isinstance(raw, dict) or raw.get("symbol") != venue_symbol
                or _identifier(raw.get("orderId")) != oid
                or raw.get("status") not in {"FILLED", "CANCELED", "EXPIRED", "EXPIRED_IN_MATCH", "REJECTED"}
                or raw.get("side") not in {"BUY", "SELL"}
                or not isinstance(raw.get("clientOrderId"), str) or not raw["clientOrderId"]):
            raise ReconciliationError("invalid or nonterminal private order evidence")
        qty, filled, quote = amount(raw.get("origQty")), amount(raw.get("executedQty")), amount(raw.get("cummulativeQuoteQty"))
        if qty <= 0 or filled > qty or (filled == 0) != (quote == 0) or raw["status"] == "FILLED" and filled != qty:
            raise ReconciliationError("inconsistent terminal order totals")
        return {"order_id": oid, "symbol": symbol, "client_order_id": raw["clientOrderId"],
                "status": raw["status"], "side": raw["side"], "qty": str(qty),
                "filled_qty": str(filled), "quote_qty": str(quote)}

    before = order(await query("private_get_order", params))
    raw_trades = await query("private_get_mytrades", params | {"limit": 1000})
    if not isinstance(raw_trades, list) or len(raw_trades) >= 1000:
        raise ReconciliationError("trade query incomplete or capped; manual paginated recovery required")
    trades: list[dict[str, str]] = []
    seen: set[str] = set()
    total_qty, total_quote = Decimal(0), Decimal(0)
    for raw in raw_trades:
        if (not isinstance(raw, dict) or raw.get("symbol") != venue_symbol
                or _identifier(raw.get("orderId")) != oid or type(raw.get("isBuyer")) is not bool
                or raw["isBuyer"] != (before["side"] == "BUY")):
            raise ReconciliationError("trade order/symbol/side mismatch")
        tid = _identifier(raw.get("id"))
        if tid in seen:
            raise ReconciliationError("duplicate economic trade identity")
        seen.add(tid)
        qty, quote, price, fee = (amount(raw.get(key)) for key in ("qty", "quoteQty", "price", "commission"))
        asset = raw.get("commissionAsset")
        if (qty <= 0 or quote <= 0 or price <= 0 or not isinstance(asset, str) or not asset
                or type(raw.get("time")) is not int or raw["time"] < 0):
            raise ReconciliationError("invalid trade execution or commission evidence")
        with localcontext() as context:
            context.prec = 420
            total_qty += qty
            total_quote += quote
        trades.append({"venue": "binance", "symbol": symbol, "trade_id": tid, "order_id": oid,
                       "qty": str(qty), "quote_qty": str(quote), "price": str(price),
                       "commission": str(fee), "commission_asset": asset, "time_ms": str(raw["time"])})
    after = order(await query("private_get_order", params))
    if before != after or total_qty != Decimal(after["filled_qty"]) or total_quote != Decimal(after["quote_qty"]):
        raise ReconciliationError("order changed or execution totals do not reconcile")
    uid_after = await account_uid()
    if uid_before != uid_after:
        raise ReconciliationError("private account changed during evidence collection")
    return {"scope": "single terminal Binance spot order", "order": after, "trades": trades,
            "account_uid": uid_before, "account_identity_source": "binance_private_account",
            "totals_match": True, "safe_to_replay": False, "safe_to_clear_hold": False,
            "account_reconciled": False}
