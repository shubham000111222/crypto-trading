"""Transactional immutable economic-trade evidence, never applied accounting.

An explicit operator-supplied account scope prevents accidental mode/account mixing;
it is bound to the private endpoint UID, not itself recovery authority.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, localcontext
from typing import Any

from ..core.store import Store
from .market_filters import amount
from .order_reconciliation import ReconciliationError

_ORDER_KEYS = {'order_id', 'symbol', 'client_order_id', 'status', 'side', 'qty', 'filled_qty', 'quote_qty'}
_TRADE_KEYS = {'venue', 'symbol', 'trade_id', 'order_id', 'qty', 'quote_qty', 'price',
               'commission', 'commission_asset', 'time_ms'}


def _identity(raw: Any) -> str:
    if not isinstance(raw, str) or not re.fullmatch(r'[0-9]{1,40}', raw):
        raise ReconciliationError('invalid evidence numeric identity')
    return str(int(raw))


def _number(raw: Any) -> str:
    if not isinstance(raw, str):
        raise ReconciliationError('evidence amounts must be decimal strings')
    value = amount(raw)
    text = format(value, 'f')
    return (text.rstrip('0').rstrip('.') if '.' in text else text) if value else '0'


def _canonical(report: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if (not isinstance(report, dict) or report.get('totals_match') is not True
            or report.get('safe_to_replay') is not False or report.get('safe_to_clear_hold') is not False
            or report.get('account_reconciled') is not False):
        raise ReconciliationError('evidence must not assert replay or account authority')
    raw_order, raw_trades = report.get('order'), report.get('trades')
    if (not isinstance(raw_order, dict) or set(raw_order) != _ORDER_KEYS
            or not isinstance(raw_trades, list) or len(raw_trades) >= 1000):
        raise ReconciliationError('invalid or capped evidence shape')
    order = dict(raw_order)
    symbol = order['symbol']
    if (not isinstance(symbol, str) or not re.fullmatch(r'[A-Z0-9]{1,30}/[A-Z0-9]{1,30}', symbol)
            or not isinstance(order['client_order_id'], str) or not 1 <= len(order['client_order_id']) <= 200
            or order['status'] not in {'FILLED', 'CANCELED', 'EXPIRED', 'EXPIRED_IN_MATCH', 'REJECTED'}
            or order['side'] not in {'BUY', 'SELL'}):
        raise ReconciliationError('invalid terminal order evidence')
    order['order_id'] = _identity(order['order_id'])
    for key in ('qty', 'filled_qty', 'quote_qty'):
        order[key] = _number(order[key])
    qty, filled, quote = (Decimal(order[key]) for key in ('qty', 'filled_qty', 'quote_qty'))
    if (qty <= 0 or filled > qty or (filled == 0) != (quote == 0)
            or order['status'] == 'FILLED' and filled != qty):
        raise ReconciliationError('inconsistent order evidence totals')
    trades = []
    seen: set[str] = set()
    total_qty, total_quote = Decimal(0), Decimal(0)
    for raw in raw_trades:
        if not isinstance(raw, dict) or set(raw) != _TRADE_KEYS:
            raise ReconciliationError('invalid trade evidence shape')
        trade = dict(raw)
        if trade['venue'] != 'binance' or trade['symbol'] != symbol:
            raise ReconciliationError('trade evidence venue/symbol mismatch')
        trade['order_id'] = _identity(trade['order_id'])
        trade['trade_id'] = _identity(trade['trade_id'])
        trade['time_ms'] = _identity(trade['time_ms'])
        if trade['order_id'] != order['order_id'] or trade['trade_id'] in seen:
            raise ReconciliationError('trade order mismatch or duplicate economic identity')
        seen.add(trade['trade_id'])
        for key in ('qty', 'quote_qty', 'price', 'commission'):
            trade[key] = _number(trade[key])
        asset = trade['commission_asset']
        if (any(Decimal(trade[key]) <= 0 for key in ('qty', 'quote_qty', 'price'))
                or not isinstance(asset, str) or not re.fullmatch(r'[A-Z0-9]{1,30}', asset)):
            raise ReconciliationError('invalid execution or commission evidence')
        with localcontext() as ctx:
            ctx.prec = 420
            total_qty += Decimal(trade['qty'])
            total_quote += Decimal(trade['quote_qty'])
        trades.append(trade)
    if total_qty != filled or total_quote != quote:
        raise ReconciliationError('economic trade totals do not match terminal order')
    return order, sorted(trades, key=lambda trade: int(trade['trade_id']))


def retain_execution_evidence(store: Store, report: dict[str, Any], *, mode: str, account_scope: str) -> dict[str, Any]:
    """Atomically retain immutable order/trade evidence plus one audit event.

    Restarts and multiple store connections deduplicate by economic identity. Any
    conflicting order or trade rejects the whole batch, including earlier inserts.
    No positions, fills, risk totals, submission markers or holds are modified.
    """
    if (mode not in {'live', 'testnet'} or not isinstance(account_scope, str)
            or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', account_scope)):
        raise ReconciliationError('explicit nonsecret account scope and live/testnet mode required')
    order, trades = _canonical(report)
    if report.get('account_identity_source') != 'binance_private_account':
        raise ReconciliationError('private account identity source required')
    uid = _identity(report.get('account_uid'))
    if uid == '0':
        raise ReconciliationError('private account UID required')
    # Colon cannot occur in legacy operator scopes; old unbound evidence is not adopted.
    scope = ('binance', mode, 'uid:' + uid, order['symbol'])
    def encode(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(',', ':'))

    payload = encode({'order': order, 'trades': trades})
    result = {'retained_trades': len(trades), 'new_order': False, 'safe_to_replay': False,
              'safe_to_clear_hold': False, 'account_reconciled': False}
    with store.transaction() as conn:
        binding = conn.execute(
            'SELECT account_uid FROM recovery_account_bindings WHERE venue=? AND mode=? AND account_scope=?',
            ('binance', mode, account_scope),
        ).fetchone()
        if binding is not None and binding['account_uid'] != uid:
            raise ReconciliationError('account scope already bound to a different private UID')
        if binding is None:
            conn.execute('INSERT INTO recovery_account_bindings VALUES (?,?,?,?)',
                         ('binance', mode, account_scope, uid))
            store.log_event('recovery_account_bound', {'venue': 'binance', 'mode': mode,
                            'account_scope': account_scope, 'account_uid': uid}, actor='recovery')
        row = conn.execute(
            'SELECT payload FROM recovery_order_evidence WHERE venue=? AND mode=? AND account_scope=? AND symbol=? AND order_id=?',
            (*scope, order['order_id']),
        ).fetchone()
        if row is not None and row['payload'] != payload:
            raise ReconciliationError('conflicting immutable terminal order evidence')
        for trade in trades:
            trade_payload = encode(trade)
            existing = conn.execute(
                'SELECT payload FROM recovery_trade_evidence WHERE venue=? AND mode=? AND account_scope=? AND symbol=? AND trade_id=?',
                (*scope, trade['trade_id']),
            ).fetchone()
            if existing is not None:
                if existing['payload'] != trade_payload:
                    raise ReconciliationError('conflicting economic trade identity')
            elif row is not None:
                raise ReconciliationError('incomplete retained evidence registry')
            else:
                conn.execute('INSERT INTO recovery_trade_evidence VALUES (?,?,?,?,?,?,?)',
                             (*scope, trade['trade_id'], order['order_id'], trade_payload))
        if row is None:
            conn.execute('INSERT INTO recovery_order_evidence VALUES (?,?,?,?,?,?)',
                         (*scope, order['order_id'], payload))
            store.log_event('execution_evidence_retained', {'venue': 'binance', 'mode': mode,
                            'account_scope': account_scope, 'account_uid': uid, 'symbol': order['symbol'],
                            'order_id': order['order_id'], 'trade_count': len(trades),
                            'safe_to_replay': False}, actor='recovery')
            result['new_order'] = True
    return result
