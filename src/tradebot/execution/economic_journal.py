"""Transactional shadow economic journal, NOT live accounting/release authority.

Reports remain locally forgeable. No opening balance, coverage, strategy allocation,
position/risk application or authenticated recovery is inferred from these rows.
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path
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


def replay_journal(path: Path | str, *, mode: str, account_uid: str, compare_evidence: bool = False) -> dict[str, Any]:
    """Read-only bounded snapshot; rebuild economics rather than trust saved deltas.

    This is a relative movement projection, never an opening/closing balance proof.
    The digest is reproducible local consistency metadata, not a signature.
    """
    import hashlib

    from .evidence_registry import _identity

    if mode not in {'live', 'testnet'}:
        raise ReconciliationError('explicit live/testnet mode required')
    uid = _identity(account_uid)
    if uid == '0':
        raise ReconciliationError('positive private account UID required')
    try:
        conn = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
    except sqlite3.Error as exc:
        raise ReconciliationError('journal snapshot unavailable') from exc
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        scope = ('binance', mode, uid)
        size = conn.execute('SELECT COUNT(*),COALESCE(SUM(length(CAST(payload AS BLOB)) + '
                            'length(CAST(movements AS BLOB))),0) FROM economic_journal '
                            'WHERE venue=? AND mode=? AND account_uid=?', scope).fetchone()
        if size[0] > 10000 or size[1] > 16 * 1024 * 1024:
            raise ReconciliationError('journal replay exceeds snapshot budget')
        rows = conn.execute('SELECT symbol,trade_id,payload,movements FROM economic_journal '
                            'WHERE venue=? AND mode=? AND account_uid=? ORDER BY symbol,trade_id', scope).fetchall()
        retained: dict[tuple[str, str], dict[str, Any]] = {}
        if compare_evidence:
            evidence_scope = ('binance', mode, 'uid:' + uid)
            for table in ('recovery_order_evidence', 'recovery_trade_evidence'):
                budget = conn.execute(f'SELECT COUNT(*),COALESCE(SUM(length(CAST(payload AS BLOB))),0) '
                                      f'FROM {table} WHERE venue=? AND mode=? AND account_scope=?', evidence_scope).fetchone()
                if budget[0] > 10000 or budget[1] > 16 * 1024 * 1024:
                    raise ReconciliationError('retained evidence comparison exceeds snapshot budget')
            orders = conn.execute('SELECT symbol,order_id,payload FROM recovery_order_evidence '
                                  'WHERE venue=? AND mode=? AND account_scope=?', evidence_scope).fetchall()
            for saved in orders:
                container = json.loads(saved['payload'])
                if not isinstance(container, dict) or set(container) != {'order', 'trades'}:
                    raise ReconciliationError('invalid retained order container')
                order, trades = _canonical(container | {'totals_match': True, 'safe_to_replay': False,
                                                       'safe_to_clear_hold': False, 'account_reconciled': False})
                if order['symbol'] != saved['symbol'] or order['order_id'] != saved['order_id']:
                    raise ReconciliationError('retained order identity mismatch')
                for trade in trades:
                    key = (trade['symbol'], trade['trade_id'])
                    if key in retained or len(retained) >= 10000:
                        raise ReconciliationError('duplicate or oversized retained trade set')
                    retained[key] = {'trade': trade, 'side': order['side'],
                                     'client_order_id': order['client_order_id']}
            indexed = conn.execute('SELECT symbol,trade_id,order_id,payload FROM recovery_trade_evidence '
                                   'WHERE venue=? AND mode=? AND account_scope=?', evidence_scope).fetchall()
            if len(indexed) != len(retained):
                raise ReconciliationError('retained trade index is incomplete')
            for saved in indexed:
                expected_trade = retained.get((saved['symbol'], saved['trade_id']))
                if (expected_trade is None or json.loads(saved['payload']) != expected_trade['trade']
                        or saved['order_id'] != expected_trade['trade']['order_id']):
                    raise ReconciliationError('retained trade index disagrees with order evidence')
            if set(retained) != {(row['symbol'], row['trade_id']) for row in rows}:
                raise ReconciliationError('journal and retained trade sets disagree')
        totals: dict[str, Decimal] = defaultdict(Decimal)
        fees: dict[str, Decimal] = defaultdict(Decimal)
        digest = hashlib.sha256()
        digest.update(json.dumps(scope, separators=(',', ':')).encode())
        with localcontext() as ctx:
            ctx.prec = 420
            for row in rows:
                payload = json.loads(row['payload'])
                if not isinstance(payload, dict) or set(payload) != {'trade', 'side', 'client_order_id'}:
                    raise ReconciliationError('invalid journal payload shape')
                if compare_evidence and retained.get((row['symbol'], row['trade_id'])) != payload:
                    raise ReconciliationError('journal attribution disagrees with retained evidence')
                trade = payload['trade']
                if not isinstance(trade, dict):
                    raise ReconciliationError('invalid journal trade')
                # Reuse canonical evidence validation without inventing complete
                # terminal history: this synthetic container validates ONE trade.
                order = {'order_id': trade.get('order_id'), 'symbol': row['symbol'],
                         'client_order_id': payload['client_order_id'], 'status': 'FILLED',
                         'side': payload['side'], 'qty': trade.get('qty'), 'filled_qty': trade.get('qty'),
                         'quote_qty': trade.get('quote_qty')}
                _, validated = _canonical({'order': order, 'trades': [trade], 'totals_match': True,
                                            'safe_to_replay': False, 'safe_to_clear_hold': False,
                                            'account_reconciled': False})
                if validated[0] != trade or trade['trade_id'] != row['trade_id']:
                    raise ReconciliationError('journal identity or canonical representation mismatch')
                base, quote = row['symbol'].split('/')
                sign = Decimal(1) if payload['side'] == 'BUY' else Decimal(-1)
                movements: dict[str, Decimal] = defaultdict(Decimal)
                movements[base] += sign * Decimal(trade['qty'])
                movements[quote] -= sign * Decimal(trade['quote_qty'])
                movements[trade['commission_asset']] -= Decimal(trade['commission'])
                expected = json.dumps({asset: str(value) for asset, value in sorted(movements.items())}, sort_keys=True)
                if expected != row['movements']:
                    raise ReconciliationError('saved journal movements disagree with trade economics')
                for asset, value in movements.items():
                    totals[asset] += value
                fees[trade['commission_asset']] += Decimal(trade['commission'])
                digest.update(json.dumps([row['symbol'], row['trade_id'], payload, expected],
                                         sort_keys=True, separators=(',', ':')).encode())
        return {'venue': 'binance', 'mode': mode, 'account_uid': uid, 'trade_count': len(rows),
                'asset_movements': {asset: str(value) for asset, value in sorted(totals.items())},
                'commissions': {asset: str(value) for asset, value in sorted(fees.items())},
                'digest': digest.hexdigest(), 'local_consistency_checked': True,
                'retained_evidence_checked': compare_evidence,
                'history_complete': False, 'live_ledger_applied': False, 'safe_to_clear_hold': False}
    except (ValueError, TypeError, KeyError, AttributeError, sqlite3.Error) as exc:
        raise ReconciliationError('journal replay refused invalid or unavailable state') from exc
    finally:
        conn.close()
