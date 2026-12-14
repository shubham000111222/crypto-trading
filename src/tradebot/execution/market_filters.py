"""Explicit Binance spot market-notional policy; no last-price/trigger inference."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any


class MarketFilterError(ValueError):
    """Cannot establish admission under the supported venue policy."""


def amount(raw: Any) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float, Decimal)):
        raise MarketFilterError("invalid market filter amount")
    try:
        if len(str(raw)) > 100:
            raise MarketFilterError("oversized market filter amount")
        value = Decimal(str(raw))
    except InvalidOperation as exc:
        raise MarketFilterError("invalid market filter amount") from exc
    if not value.is_finite() or value < 0 or abs(value.adjusted()) > 100:
        raise MarketFilterError("invalid market filter amount")
    return value


async def check_market_notional(exchange: Any, symbol: str, qty: Decimal, now_ms: Callable[[], int]) -> dict[str, str]:
    """Check current Binance spot filters using its own average-price endpoint.

    STOP_MARKET is checked at submission, NOT certified for future activation.
    Unsupported venues/missing filters/reference refuse. No durable reservation is made.
    """
    if getattr(exchange, "id", None) != "binance":
        raise MarketFilterError("market notional policy supports Binance spot only")
    market = exchange.markets.get(symbol)
    if not isinstance(market, dict) or market.get("spot") is not True:
        raise MarketFilterError("market notional requires explicit spot metadata")
    filters = (market.get("info") or {}).get("filters")
    if not isinstance(filters, list) or len(filters) > 100:
        raise MarketFilterError("missing market notional filters")
    constraints: list[tuple[Decimal, Decimal | None, int]] = []
    seen: set[str] = set()
    for item in filters:
        if not isinstance(item, dict):
            raise MarketFilterError("malformed market filter")
        kind = item.get("filterType")
        if kind == "MARKET_LOT_SIZE":
            if kind in seen:
                raise MarketFilterError("duplicate market lot filter")
            seen.add(kind)
            low, high, step = (amount(item.get(key)) for key in ("minQty", "maxQty", "stepSize"))
            with localcontext() as context:
                context.prec = 420
                if ((high > 0 and qty > high) or qty < low
                        or (step > 0 and qty % step != 0)):
                    raise MarketFilterError("quantity outside venue market lot bounds")
            continue
        if kind not in ("MIN_NOTIONAL", "NOTIONAL"):
            continue
        if kind in seen:
            raise MarketFilterError("duplicate market notional filter")
        seen.add(kind)
        minutes = item.get("avgPriceMins")
        if type(minutes) is not int or not 1 <= minutes <= 60:
            raise MarketFilterError("unsupported market average-price window")
        lower, upper = Decimal(0), None
        if kind == "MIN_NOTIONAL":
            flag = item.get("applyToMarket")
            if type(flag) is not bool:
                raise MarketFilterError("invalid market filter applicability")
            minimum = amount(item.get("minNotional"))
            lower = minimum if flag else Decimal(0)
        else:
            low_flag, high_flag = item.get("applyMinToMarket"), item.get("applyMaxToMarket")
            if type(low_flag) is not bool or type(high_flag) is not bool:
                raise MarketFilterError("invalid market filter applicability")
            minimum, maximum = amount(item.get("minNotional")), amount(item.get("maxNotional"))
            if maximum < minimum:
                raise MarketFilterError("inverted market notional bounds")
            lower, upper = minimum if low_flag else Decimal(0), maximum if high_flag else None
        constraints.append((lower, upper, minutes))
    if not constraints:
        raise MarketFilterError("missing supported market notional filter")
    endpoint = getattr(exchange, "public_get_avgprice", None)
    venue_symbol = market.get("id")
    if not callable(endpoint) or not isinstance(venue_symbol, str) or not venue_symbol:
        raise MarketFilterError("venue average-price endpoint unavailable")
    raw = await asyncio.wait_for(endpoint({"symbol": venue_symbol}), timeout=10)
    if not isinstance(raw, dict):
        raise MarketFilterError("invalid market average-price response")
    price, close, minutes = amount(raw.get("price")), raw.get("closeTime"), raw.get("mins")
    if (price <= 0 or type(close) is not int or not 0 <= now_ms() - close <= 5000
            or type(minutes) is not int or any(window != minutes for _, _, window in constraints)):
        raise MarketFilterError("stale or mismatched market average-price reference")
    with localcontext() as context:
        context.prec = 420
        notional = qty * price
    if any(notional < lower or upper is not None and notional > upper for lower, upper, _ in constraints):
        raise MarketFilterError("market order outside venue notional bounds")
    return {"reference_price": str(price), "reference_close_ms": str(close),
            "average_minutes": str(minutes), "estimated_notional": str(notional)}
