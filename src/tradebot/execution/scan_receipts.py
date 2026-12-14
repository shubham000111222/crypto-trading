"""Content-addressed scan observations, not signed approvals or recovery authority."""
from __future__ import annotations

import hashlib
import json
from decimal import localcontext
from pathlib import Path
from typing import Any

from ..core.store import Store
from .cashflow import reconstruct_movements
from .evidence_registry import _canonical, _identity, _retain_execution_evidence
from .market_filters import amount
from .order_reconciliation import ReconciliationError

_TERMINAL = {'FILLED', 'CANCELED', 'REJECTED', 'EXPIRED', 'EXPIRED_IN_MATCH'}
_FLAGS = ('history_complete', 'atomic_snapshot', 'account_reconciled', 'safe_to_apply', 'safe_to_clear_hold')


def _validate(scan: dict[str, Any]) -> None:
    if (not isinstance(scan, dict) or scan.get('venue') != 'binance' or scan.get('mode') not in {'live', 'testnet'}
            or any(scan.get(key) is not False for key in _FLAGS)):
        raise ReconciliationError('scan cannot assert global completeness or recovery authority')
    uid = _identity(scan.get('account_uid'))
    if uid == '0':
        raise ReconciliationError('positive private scan account UID required')
    symbols, histories, executions = (scan.get(k) for k in ('requested_symbols', 'histories', 'terminal_executions'))
    if (not isinstance(symbols, list) or not 1 <= len(symbols) <= 10
            or any(not isinstance(s, str) or not s for s in symbols) or len(set(symbols)) != len(symbols)
            or not isinstance(histories, dict) or set(histories) != set(symbols)
            or not isinstance(executions, list) or not 1 <= len(executions) <= 100):
        raise ReconciliationError('bounded symbol history and nonempty terminal evidence required')
    opening, closing = scan.get('opening_inventory'), scan.get('closing_inventory')
    for inventory in (opening, closing):
        if (not isinstance(inventory, dict) or inventory.get('account_uid') != uid
                or inventory.get('venue') != 'binance' or inventory.get('mode') != scan['mode']
                or inventory.get('balances_stable') is not True or inventory.get('orders_stable') is not True
                or inventory.get('atomic_snapshot') is not False or inventory.get('account_reconciled') is not False
                or inventory.get('safe_to_clear_hold') is not False
                or not isinstance(inventory.get('balances'), dict) or not inventory['balances']
                or len(inventory['balances']) > 10000 or not isinstance(inventory.get('open_orders'), list)
                or len(inventory['open_orders']) >= 10000):
            raise ReconciliationError('invalid or unstable private inventory receipt')
        for asset, balance in inventory['balances'].items():
            if not isinstance(asset, str) or not asset or not isinstance(balance, dict):
                raise ReconciliationError('invalid inventory balance receipt')
            with localcontext() as ctx:
                ctx.prec = 420
                if amount(balance.get('free')) + amount(balance.get('locked')) != amount(balance.get('total')):
                    raise ReconciliationError('inconsistent inventory balance breakdown')
    assert isinstance(opening, dict) and isinstance(closing, dict)  # validated above
    if opening['balances'] != closing['balances'] or opening['open_orders'] != closing['open_orders']:
        raise ReconciliationError('scan inventories do not match')
    discovered = {}
    active = []
    for symbol, history in histories.items():
        if not isinstance(history, dict) or history.get('account_uid') != uid or not isinstance(history.get('orders'), list):
            raise ReconciliationError('invalid scan discovery receipt')
        query = history.get('query')
        if (not isinstance(query, dict) or query.get('from_order_id') != '0'
                or query.get('complete_under_endpoint_contract') is not True):
            raise ReconciliationError('scan discovery must record start-zero endpoint completion')
        for order in history['orders']:
            if not isinstance(order, dict) or order.get('symbol') != symbol:
                raise ReconciliationError('discovery symbol mismatch')
            if order.get('status') not in _TERMINAL | {'NEW', 'PENDING_NEW', 'PARTIALLY_FILLED', 'PENDING_CANCEL'}:
                raise ReconciliationError('unknown discovered order status in receipt')
            key = (symbol, _identity(order.get('order_id')))
            if key in discovered:
                raise ReconciliationError('duplicate discovered order in scan')
            discovered[key] = order
            if order.get('status') not in _TERMINAL:
                active.append(order)
        if len(discovered) > 1000:
            raise ReconciliationError('scan order budget exceeded')
    seen = set()
    trades = 0
    for execution in executions:
        if (not isinstance(execution, dict) or execution.get('account_uid') != uid
                or execution.get('account_identity_source') != 'binance_private_account'
                or execution.get('mode') != scan['mode']):
            raise ReconciliationError('execution account/mode does not match scan')
        order, rows = _canonical(execution)
        key = (order['symbol'], order['order_id'])
        if key in seen or key not in discovered:
            raise ReconciliationError('terminal execution missing from or duplicated in scan discovery')
        seen.add(key)
        before = discovered[key]
        for field, value in order.items():
            equal = amount(before.get(field)) == amount(value) if field in {'qty', 'filled_qty', 'quote_qty'} else before.get(field) == value
            if not equal:
                raise ReconciliationError('discovered and terminal execution differ')
        trades += len(rows)
    expected = {key for key, row in discovered.items() if row.get('status') in _TERMINAL}
    if seen != expected or trades > 5000:
        raise ReconciliationError('terminal scan coverage missing or trade budget exceeded')
    supplied_active = scan.get('active_orders')
    if not isinstance(supplied_active, list):
        raise ReconciliationError('active order list required')
    active_payloads = sorted(json.dumps(row, sort_keys=True) for row in active)
    supplied_payloads = sorted(json.dumps(row, sort_keys=True) for row in supplied_active)
    if (type(scan.get('order_count')) is not int or scan['order_count'] != len(discovered)
            or type(scan.get('terminal_order_count')) is not int or scan['terminal_order_count'] != len(executions)
            or type(scan.get('trade_count')) is not int or scan['trade_count'] != trades
            or supplied_payloads != active_payloads
            or scan.get('retained_history_movements') != reconstruct_movements(executions)):
        raise ReconciliationError('scan counts, active orders or movements do not match evidence')


def retain_scan_receipt(store: Store, scan: dict[str, Any], *, account_scope: str) -> dict[str, Any]:
    """Atomically retain complete observation payload and terminal economic evidence.

    SHA256 addresses exact canonical JSON, not authenticated provenance. Repeated
    identical payloads deduplicate; new observations are separate immutable receipts.
    """
    try:
        payload = json.dumps(scan, sort_keys=True, separators=(',', ':'), allow_nan=False)
        if len(payload.encode('utf-8')) > 8 * 1024 * 1024:
            raise ReconciliationError('scan receipt exceeds byte budget')
        frozen = json.loads(payload)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ReconciliationError('invalid or oversized scan receipt JSON') from exc
    _validate(frozen)
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    with store.transaction() as conn:
        new_orders = 0
        for report in frozen['terminal_executions']:
            result = _retain_execution_evidence(conn, store, report, mode=frozen['mode'], account_scope=account_scope)
            new_orders += int(result['new_order'])
        existing = conn.execute('SELECT venue,mode,account_uid,payload FROM recovery_scan_receipts WHERE digest=?', (digest,)).fetchone()
        if existing is not None and tuple(existing) != ('binance', frozen['mode'], frozen['account_uid'], payload):
            raise ReconciliationError('scan receipt digest/content conflict')
        if existing is None:
            conn.execute('INSERT INTO recovery_scan_receipts VALUES (?,?,?,?,?)',
                         (digest, 'binance', frozen['mode'], frozen['account_uid'], payload))
            store.log_event('recovery_scan_receipt_retained', {'digest': digest, 'mode': frozen['mode'],
                            'account_uid': frozen['account_uid'], 'safe_to_clear_hold': False}, actor='recovery')
    return {'digest': digest, 'new_receipt': existing is None, 'new_orders': new_orders,
            'safe_to_replay': False, 'safe_to_clear_hold': False, 'account_reconciled': False}


def inspect_scan_receipt(path: Path, *, digest: str) -> dict[str, Any]:
    """Verify one bounded read-only snapshot, without opening Store or migrating DB.

    A valid hash proves local content consistency only. Independent provenance,
    freshness, global coverage and recovery approval are deliberately not inferred.
    """
    import re
    import sqlite3

    if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ReconciliationError('invalid scan receipt digest')
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA query_only=ON')
            conn.execute('BEGIN')
            row = conn.execute('SELECT venue,mode,account_uid,length(CAST(payload AS BLOB)) AS bytes FROM recovery_scan_receipts WHERE digest=?', (digest,)).fetchone()
            if row is None or row['bytes'] > 8 * 1024 * 1024:
                raise ReconciliationError('receipt missing or exceeds byte budget')
            payload = conn.execute('SELECT payload FROM recovery_scan_receipts WHERE digest=?', (digest,)).fetchone()['payload']
            if not isinstance(payload, str) or hashlib.sha256(payload.encode('utf-8')).hexdigest() != digest:
                raise ReconciliationError('scan receipt content hash mismatch')
            scan = json.loads(payload)
            _validate(scan)
            if (row['venue'], row['mode'], row['account_uid']) != ('binance', scan['mode'], scan['account_uid']):
                raise ReconciliationError('scan receipt index identity mismatch')
            if payload != json.dumps(scan, sort_keys=True, separators=(',', ':'), allow_nan=False):
                raise ReconciliationError('scan receipt is not canonical JSON')
            binding = conn.execute('SELECT 1 FROM recovery_account_bindings WHERE venue=? AND mode=? AND account_uid=? LIMIT 1',
                                   ('binance', scan['mode'], scan['account_uid'])).fetchone()
            if binding is None:
                raise ReconciliationError('receipt private account binding missing')
            for report in scan['terminal_executions']:
                order, trades = _canonical(report)
                scope = ('binance', scan['mode'], 'uid:' + scan['account_uid'], order['symbol'])
                expected = json.dumps({'order': order, 'trades': trades}, sort_keys=True, separators=(',', ':'))
                stored = conn.execute('SELECT payload FROM recovery_order_evidence WHERE venue=? AND mode=? AND account_scope=? AND symbol=? AND order_id=? AND length(CAST(payload AS BLOB))<=?', (*scope, order['order_id'], 8 * 1024 * 1024)).fetchone()
                if stored is None or stored['payload'] != expected:
                    raise ReconciliationError('receipt terminal order evidence missing or conflicting')
                for trade in trades:
                    indexed = conn.execute('SELECT order_id,payload FROM recovery_trade_evidence WHERE venue=? AND mode=? AND account_scope=? AND symbol=? AND trade_id=? AND length(CAST(payload AS BLOB))<=?', (*scope, trade['trade_id'], 65536)).fetchone()
                    if (indexed is None or indexed['order_id'] != order['order_id']
                            or indexed['payload'] != json.dumps(trade, sort_keys=True, separators=(',', ':'))):
                        raise ReconciliationError('receipt economic trade evidence missing or conflicting')
            return {'digest': digest, 'mode': scan['mode'], 'account_uid': scan['account_uid'],
                    'requested_symbols': scan['requested_symbols'], 'order_count': scan['order_count'],
                    'trade_count': scan['trade_count'], 'local_content_consistent': True,
                    'freshness_verified': False, 'provenance_verified': False, 'account_reconciled': False,
                    'safe_to_replay': False, 'safe_to_clear_hold': False}
        finally:
            conn.close()
    except (sqlite3.Error, OSError, TypeError, KeyError, json.JSONDecodeError, RecursionError) as exc:
        raise ReconciliationError('cannot verify stored scan receipt') from exc
