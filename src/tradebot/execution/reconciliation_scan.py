"""Bounded orchestration of private evidence; not global reconciliation authority."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from ..core.clock import Clock
from .account_inventory import collect_account_inventory
from .cashflow import reconstruct_movements
from .order_history import discover_orders
from .order_reconciliation import ReconciliationError, reconcile_terminal_order

_TERMINAL = {'FILLED', 'CANCELED', 'REJECTED', 'EXPIRED', 'EXPIRED_IN_MATCH'}


async def scan_reconciliation(exchange: Any, *, symbols: list[str], mode: str, clock: Clock) -> dict[str, Any]:
    """Collect up to 10 symbols/1000 orders/100 terminal orders/5000 trades in180s.

    Sequential bounded calls avoid unbounded private-request fanout. Nothing is
    persisted, replayed, canceled or cleared, including on partial collection failure.
    """
    if (not isinstance(symbols, list) or not 1 <= len(symbols) <= 10
            or any(not isinstance(symbol, str) or not symbol for symbol in symbols)
            or len(set(symbols)) != len(symbols) or mode not in {'live', 'testnet'}):
        raise ReconciliationError('explicit unique bounded symbols and live/testnet mode required')
    markets = getattr(exchange, 'markets', {})
    venue_ids = []
    for symbol in symbols:
        market = markets.get(symbol)
        if not isinstance(market, dict) or market.get('spot') is not True or not isinstance(market.get('id'), str) or not market['id']:
            raise ReconciliationError('explicit spot metadata required for every scan symbol')
        venue_ids.append(market['id'])
    if len(set(venue_ids)) != len(venue_ids):
        raise ReconciliationError('scan symbols alias the same venue market')
    return await asyncio.wait_for(_scan(exchange, symbols, mode, clock), timeout=180)


async def _scan(exchange: Any, symbols: list[str], mode: str, clock: Clock) -> dict[str, Any]:
    opening = await collect_account_inventory(exchange, mode=mode, clock=clock)
    uid = opening['account_uid']
    if not opening['balances_stable'] or not opening['orders_stable']:
        raise ReconciliationError('opening private inventory is changing')
    histories = {}
    count = 0
    terminal_count = 0
    for symbol in symbols:
        history = await discover_orders(exchange, symbol=symbol)
        if history['account_uid'] != uid:
            raise ReconciliationError('order discovery account differs from scan inventory')
        count += len(history['orders'])
        terminal_count += sum(row['status'] in _TERMINAL for row in history['orders'])
        if count > 1000 or terminal_count > 100:
            raise ReconciliationError('scan order budget exceeded')
        histories[symbol] = history
    executions = []
    trade_count = 0
    active = []
    for symbol, history in histories.items():
        for discovered in history['orders']:
            if discovered['status'] not in _TERMINAL:
                active.append(discovered)
                continue
            execution = await reconcile_terminal_order(exchange, symbol, discovered['order_id'])
            if execution['account_uid'] != uid:
                raise ReconciliationError('terminal execution account differs from scan inventory')
            observed = execution['order']
            fields = ('order_id', 'symbol', 'client_order_id', 'status', 'side', 'qty', 'filled_qty', 'quote_qty')
            # Both collectors preserve venue decimal strings. Compare monetary values
            # numerically so harmless response formatting changes do not invent drift.
            for field in fields:
                before, after = discovered[field], observed[field]
                equal = Decimal(before) == Decimal(after) if field in {'qty', 'filled_qty', 'quote_qty'} else before == after
                if not equal:
                    raise ReconciliationError('terminal execution differs from discovered order')
            trade_count += len(execution['trades'])
            if trade_count > 5000:
                raise ReconciliationError('scan trade budget exceeded')
            execution['mode'] = mode
            executions.append(execution)
    # Re-read discovery, not only balances: fills or canceled orders may leave the
    # same final balance/open-order set after intervening account activity.
    for symbol, history in histories.items():
        fresh = await discover_orders(exchange, symbol=symbol)
        if fresh['account_uid'] != uid or fresh['orders'] != history['orders']:
            raise ReconciliationError('order history changed during scan')
    closing = await collect_account_inventory(exchange, mode=mode, clock=clock)
    if (closing['account_uid'] != uid or not closing['balances_stable'] or not closing['orders_stable']
            or closing['balances'] != opening['balances'] or closing['open_orders'] != opening['open_orders']):
        raise ReconciliationError('private inventory changed during scan')
    return {'venue': 'binance', 'mode': mode, 'account_uid': uid, 'requested_symbols': symbols,
            'opening_inventory': opening, 'closing_inventory': closing,
            'histories': histories, 'terminal_executions': executions, 'active_orders': active,
            'order_count': count, 'terminal_order_count': len(executions), 'trade_count': trade_count,
            'retained_history_movements': reconstruct_movements(executions) if executions else None,
            'history_complete': False, 'atomic_snapshot': False, 'account_reconciled': False,
            'safe_to_apply': False, 'safe_to_clear_hold': False,
            'warning': 'Requested symbols/available retained histories only; transfers, conversions, opening baseline, local accounting and races remain unverified.'}
