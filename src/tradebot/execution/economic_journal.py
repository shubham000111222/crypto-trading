"""Transactional shadow economic journal, NOT live accounting/release authority.

Reports remain locally forgeable. No opening balance, coverage, strategy allocation,
position/risk application or authenticated recovery is inferred from these rows.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from decimal import Decimal, localcontext
from typing import Any

from ..core.store import Store
from .cashflow import reconstruct_movements
from .evidence_registry import _canonical
from .order_reconciliation import ReconciliationError


def journal_executions(store: Store, reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Atomically retain validated trade economics; exact retries have no effect.

    Identity includes environment, UID, symbol and venue trade ID, not callback UUID.
    Conflicting economics/order attribution refuse the entire transaction.
    """
    with store.transaction() as conn:
        return _journal_executions(conn, reports)


def _journal_executions(conn: sqlite3.Connection, reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Caller owns transaction, allowing atomic evidence and journal retention."""
    summary = reconstruct_movements(reports)  # Bounds, identity and batch conflicts.
    scope = ('binance', summary['mode'], summary['account_uid'])
    pending = {}
    with localcontext() as ctx:
        ctx.prec = 420
        for report in reports:
            order, trades = _canonical(report)
            base, quote = order['symbol'].split('/')
            sign = Decimal(1) if order['side'] == 'BUY' else Decimal(-1)
            for trade in trades:
                movements: dict[str, Decimal] = defaultdict(Decimal)
                movements[base] += sign * Decimal(trade['qty'])
                movements[quote] -= sign * Decimal(trade['quote_qty'])
                movements[trade['commission_asset']] -= Decimal(trade['commission'])
                payload = json.dumps({'trade': trade, 'side': order['side'],
                                      'client_order_id': order['client_order_id']}, sort_keys=True, separators=(',', ':'))
                delta = json.dumps({asset: str(value) for asset, value in sorted(movements.items())}, sort_keys=True)
                pending[(trade['symbol'], trade['trade_id'])] = (payload, delta)
    added = 0
    for (symbol, tid), (payload, delta) in pending.items():
        key = (*scope, symbol, tid)
        prior = conn.execute('SELECT payload,movements FROM economic_journal WHERE '
                             'venue=? AND mode=? AND account_uid=? AND symbol=? AND trade_id=?', key).fetchone()
        if prior is not None:
            if prior['payload'] != payload or prior['movements'] != delta:
                raise ReconciliationError('economic identity conflicts with durable journal')
            continue
        conn.execute('INSERT INTO economic_journal VALUES (?,?,?,?,?,?,?)', (*key, payload, delta))
        added += 1
    return {'new_trades': added, 'duplicate_trades': len(pending) - added,
            'live_ledger_applied': False, 'safe_to_clear_hold': False, 'history_complete': False}
