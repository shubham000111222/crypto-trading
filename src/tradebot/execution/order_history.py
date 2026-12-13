"""Bounded private Binance spot order discovery; no global completeness authority."""
from __future__ import annotations

import asyncio
from typing import Any

from .market_filters import amount
from .order_reconciliation import ReconciliationError, _identifier


async def discover_orders(exchange: Any, *, symbol: str, from_order_id: str = '0') -> dict[str, Any]:
    """Discover active and terminal orders using inclusive allOrders orderId paging.

    Up to 10000 rows/11 pages, 60s overall/10s per request. Starting at zero means
    earliest available under endpoint contract, not proof of exchange retention.
    """
    return await asyncio.wait_for(_discover(exchange, symbol, from_order_id), timeout=60)


async def _discover(exchange: Any, symbol: str, start: str) -> dict[str, Any]:
    if getattr(exchange, 'id', None) != 'binance':
        raise ReconciliationError('Binance spot order discovery required')
    market = exchange.markets.get(symbol)
    if not isinstance(market, dict) or market.get('spot') is not True:
        raise ReconciliationError('explicit spot symbol metadata required')
    venue_symbol = market.get('id')
    if not isinstance(venue_symbol, str) or not venue_symbol:
        raise ReconciliationError('venue symbol identity required')
    initial = _identifier(start)
    cursor = int(initial)

    async def query(name: str, params: dict[str, Any]) -> Any:
        endpoint = getattr(exchange, name, None)
        if not callable(endpoint):
            raise ReconciliationError('private order discovery endpoint unavailable')
        return await asyncio.wait_for(endpoint(params), timeout=10)

    async def account() -> str:
        raw = await query('private_get_account', {})
        if not isinstance(raw, dict) or raw.get('accountType') != 'SPOT':
            raise ReconciliationError('private SPOT account identity required')
        uid = _identifier(raw.get('uid'))
        if uid == '0':
            raise ReconciliationError('private account UID required')
        return uid

    uid = await account()
    orders: list[dict[str, str]] = []
    pages = 0
    for _ in range(11):
        raw = await query('private_get_allorders', {'symbol': venue_symbol, 'orderId': cursor, 'limit': 1000})
        pages += 1
        if not isinstance(raw, list) or len(raw) > 1000 or len(orders) + len(raw) > 10000:
            raise ReconciliationError('order discovery exceeds row/page response budget')
        previous = cursor - 1
        for item in raw:
            if not isinstance(item, dict) or item.get('symbol') != venue_symbol:
                raise ReconciliationError('order discovery symbol mismatch')
            oid = _identifier(item.get('orderId'))
            if int(oid) < cursor or int(oid) <= previous:
                raise ReconciliationError('order discovery cursor is not strictly increasing')
            previous = int(oid)
            client, side, status = (item.get(key) for key in ('clientOrderId', 'side', 'status'))
            if (not isinstance(client, str) or not 1 <= len(client) <= 200 or side not in {'BUY', 'SELL'}
                    or status not in {'NEW', 'PENDING_NEW', 'PARTIALLY_FILLED', 'PENDING_CANCEL',
                                      'FILLED', 'CANCELED', 'REJECTED', 'EXPIRED', 'EXPIRED_IN_MATCH'}):
                raise ReconciliationError('invalid discovered order identity/status')
            qty, filled, quote = (amount(item.get(key)) for key in ('origQty', 'executedQty', 'cummulativeQuoteQty'))
            # Negative quote totals mean unavailable historical data on Binance: refuse.
            if (qty <= 0 or filled > qty or (filled == 0) != (quote == 0)
                    or status == 'FILLED' and filled != qty
                    or status in {'NEW', 'PENDING_NEW'} and filled != 0
                    or status == 'PARTIALLY_FILLED' and not 0 < filled < qty):
                raise ReconciliationError('inconsistent discovered order totals/status')
            created, updated = item.get('time'), item.get('updateTime')
            if type(created) is not int or type(updated) is not int or not 0 <= created <= updated:
                raise ReconciliationError('invalid discovered order timestamps')
            orders.append({'symbol': symbol, 'order_id': oid, 'client_order_id': client, 'side': side,
                           'status': status, 'qty': str(qty), 'filled_qty': str(filled), 'quote_qty': str(quote),
                           'created_ms': str(created), 'updated_ms': str(updated)})
        if len(raw) < 1000:
            break
        cursor = previous + 1
    else:
        raise ReconciliationError('order discovery exceeds page budget')
    if uid != await account():
        raise ReconciliationError('private account changed during order discovery')
    return {'venue': 'binance', 'symbol': symbol, 'account_uid': uid,
            'account_identity_source': 'binance_private_account', 'orders': orders,
            'query': {'from_order_id': initial, 'pages': pages, 'page_limit': 1000,
                      'complete_under_endpoint_contract': True},
            'history_complete': False, 'atomic_snapshot': False, 'safe_to_apply': False, 'safe_to_clear_hold': False,
            'warning': 'One symbol and available retained order history only; moving orders, other symbols and external activity remain unreconciled.'}
