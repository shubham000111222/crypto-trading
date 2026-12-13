"""Bounded private Binance spot inventory. Stable observations are not atomic proof."""
from __future__ import annotations

import asyncio
import re
from decimal import localcontext
from typing import Any

from ..core.clock import Clock, iso
from .market_filters import amount
from .order_reconciliation import ReconciliationError, _identifier


def _asset(raw: Any) -> str:
    if not isinstance(raw, str) or not re.fullmatch(r'[A-Z0-9]{1,30}', raw):
        raise ReconciliationError('invalid inventory asset/symbol')
    return raw


def _number(raw: Any) -> str:
    value = amount(raw)
    text = format(value, 'f')
    return (text.rstrip('0').rstrip('.') if '.' in text else text) if value else '0'


def _account(raw: Any) -> tuple[str, dict[str, dict[str, str]]]:
    if not isinstance(raw, dict) or raw.get('accountType') != 'SPOT':
        raise ReconciliationError('private spot account inventory required')
    uid = _identifier(raw.get('uid'))
    rows = raw.get('balances')
    if uid == '0' or not isinstance(rows, list) or not rows or len(rows) > 10000:
        raise ReconciliationError('invalid or oversized account inventory')
    balances = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ReconciliationError('invalid balance row')
        asset = _asset(row.get('asset'))
        if asset in balances:
            raise ReconciliationError('duplicate balance asset')
        free, locked = amount(row.get('free')), amount(row.get('locked'))
        with localcontext() as ctx:
            ctx.prec = 420
            total = free + locked
        balances[asset] = {'free': _number(free), 'locked': _number(locked), 'total': _number(total)}
    return uid, dict(sorted(balances.items()))


def _open_orders(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list) or len(raw) >= 10000:
        raise ReconciliationError('invalid or capped private open-order inventory')
    result = []
    seen: set[tuple[str, str]] = set()
    clients: set[tuple[str, str]] = set()
    for row in raw:
        if not isinstance(row, dict):
            raise ReconciliationError('invalid private open-order row')
        symbol, oid = _asset(row.get('symbol')), _identifier(row.get('orderId'))
        client, side, kind, status = (row.get(key) for key in ('clientOrderId', 'side', 'type', 'status'))
        if (not isinstance(client, str) or not 1 <= len(client) <= 200 or side not in {'BUY', 'SELL'}
                or kind not in {'LIMIT', 'LIMIT_MAKER', 'MARKET', 'STOP_LOSS', 'STOP_LOSS_LIMIT',
                                'TAKE_PROFIT', 'TAKE_PROFIT_LIMIT'}
                or status not in {'NEW', 'PARTIALLY_FILLED', 'PENDING_NEW'}):
            raise ReconciliationError('invalid private open-order identity/type/status')
        if (symbol, oid) in seen or (symbol, client) in clients:
            raise ReconciliationError('duplicate private order/client identity')
        seen.add((symbol, oid))
        clients.add((symbol, client))
        qty, filled, price = (amount(row.get(key)) for key in ('origQty', 'executedQty', 'price'))
        if (qty <= 0 or filled >= qty or status in {'NEW', 'PENDING_NEW'} and filled != 0
                or status == 'PARTIALLY_FILLED' and filled == 0):
            raise ReconciliationError('inconsistent open-order quantity/status')
        if kind in {'LIMIT', 'LIMIT_MAKER', 'STOP_LOSS_LIMIT', 'TAKE_PROFIT_LIMIT'} and price <= 0:
            raise ReconciliationError('missing limit price')
        trigger_raw = row.get('stopPrice')
        trailing = row.get('trailingDelta')
        # Trailing-only venue stops need separate coverage semantics, never invent a fixed trigger.
        if trailing is not None:
            raise ReconciliationError('venue trailing-order inventory is unsupported')
        trigger = amount(trigger_raw) if trigger_raw is not None else amount(0)
        if kind in {'STOP_LOSS', 'STOP_LOSS_LIMIT', 'TAKE_PROFIT', 'TAKE_PROFIT_LIMIT'} and trigger <= 0:
            raise ReconciliationError('missing conditional order trigger')
        with localcontext() as ctx:
            ctx.prec = 420
            remaining = qty - filled
        result.append({'venue_symbol': symbol, 'order_id': oid, 'client_order_id': client,
                       'side': side, 'type': kind, 'status': status, 'qty': _number(qty),
                       'filled_qty': _number(filled), 'remaining_qty': _number(remaining),
                       'price': _number(price), 'stop_price': _number(trigger)})
    return sorted(result, key=lambda item: (item['venue_symbol'], int(item['order_id'])))


async def collect_account_inventory(exchange: Any, *, mode: str, clock: Clock) -> dict[str, Any]:
    """Read account/orders/orders/account, within an overall 45-second deadline."""
    if getattr(exchange, 'id', None) != 'binance' or mode not in {'live', 'testnet'}:
        raise ReconciliationError('Binance spot live/testnet inventory required')
    return await asyncio.wait_for(_collect(exchange, mode=mode, clock=clock), timeout=45)


async def _collect(exchange: Any, *, mode: str, clock: Clock) -> dict[str, Any]:
    async def query(name: str) -> Any:
        method = getattr(exchange, name, None)
        if not callable(method):
            raise ReconciliationError('private inventory endpoint unavailable')
        return await asyncio.wait_for(method({}), timeout=10)

    started = clock.now()
    uid_before, balances_before = _account(await query('private_get_account'))
    orders_before = _open_orders(await query('private_get_openorders'))
    orders_after = _open_orders(await query('private_get_openorders'))
    uid_after, balances_after = _account(await query('private_get_account'))
    ended = clock.now()
    if ended < started:
        raise ReconciliationError('inventory clock moved backwards')
    if uid_before != uid_after:
        raise ReconciliationError('private account changed during inventory collection')
    return {'venue': 'binance', 'mode': mode, 'account_uid': uid_before,
            'started_at': iso(started), 'finished_at': iso(ended),
            'balances': balances_after, 'open_orders': orders_after,
            'balances_stable': balances_before == balances_after,
            'orders_stable': orders_before == orders_after,
            'atomic_snapshot': False, 'account_reconciled': False, 'safe_to_clear_hold': False,
            'scope': 'private current account balances and account-wide spot openOrders endpoint',
            'warning': 'Repeated reads are not atomic or independent completeness proof; history and local comparison still required.'}
