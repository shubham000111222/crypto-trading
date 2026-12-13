"""Exact economic movements from validated terminal-order evidence, not ledger replay.

Never infer starting balances or convert third-currency commission into quote fees.
The caller must establish history coverage and independently verified opening inventory.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

from .evidence_registry import _canonical, _identity
from .market_filters import amount
from .order_reconciliation import ReconciliationError


def reconstruct_movements(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Deduplicate economic trades across reports and conserve asset-denominated flows.

    Bounded at 10000 input orders and 10000 unique trades. A repeat of an order must
    have identical validated content; a trade cannot migrate between orders. Reports
    must all identify one private account UID. No completeness is inferred.
    """
    if not isinstance(reports, list) or not reports or len(reports) > 10000:
        raise ReconciliationError('nonempty bounded execution history required')
    uid: str | None = None
    mode: str | None = None
    orders: dict[tuple[str, str], Any] = {}
    economic: dict[tuple[str, str], Any] = {}
    deltas: dict[str, Decimal] = defaultdict(Decimal)
    commissions: dict[str, Decimal] = defaultdict(Decimal)
    input_trades = 0
    with localcontext() as ctx:
        ctx.prec = 420
        for report in reports:
            if not isinstance(report, dict) or report.get('account_identity_source') != 'binance_private_account':
                raise ReconciliationError('private account identity required')
            environment = report.get('mode')
            if environment not in {'live', 'testnet'} or mode is not None and environment != mode:
                raise ReconciliationError('explicit consistent live/testnet mode required')
            mode = environment
            account = _identity(report.get('account_uid'))
            if account == '0' or uid is not None and account != uid:
                raise ReconciliationError('execution histories span different or invalid accounts')
            uid = account
            order, trades = _canonical(report)
            input_trades += len(trades)
            if input_trades > 20000:
                raise ReconciliationError('input history exceeds validation budget')
            order_key = (order['symbol'], order['order_id'])
            prior_order = orders.get(order_key)
            canonical_order = (order, trades)
            if prior_order is not None:
                if prior_order != canonical_order:
                    raise ReconciliationError('conflicting order history in cash reconstruction')
                continue
            orders[order_key] = canonical_order
            base, quote = order['symbol'].split('/')
            sign = Decimal(1) if order['side'] == 'BUY' else Decimal(-1)
            for trade in trades:
                key = (trade['symbol'], trade['trade_id'])
                if key in economic:
                    raise ReconciliationError('economic trade identity reused across orders')
                economic[key] = trade
                if len(economic) > 10000:
                    raise ReconciliationError('economic history exceeds trade budget')
                deltas[base] += sign * Decimal(trade['qty'])
                deltas[quote] -= sign * Decimal(trade['quote_qty'])
                asset, fee = trade['commission_asset'], Decimal(trade['commission'])
                deltas[asset] -= fee
                commissions[asset] += fee
    return {'venue': 'binance', 'mode': mode, 'account_uid': uid, 'order_count': len(orders), 'trade_count': len(economic),
            'asset_movements': {asset: str(value) for asset, value in sorted(deltas.items())},
            'commissions': {asset: str(value) for asset, value in sorted(commissions.items())},
            'history_complete': False, 'safe_to_apply': False, 'safe_to_clear_hold': False}


def compare_movements(reports: list[dict[str, Any]], *, opening: dict[str, str], closing: dict[str, str]) -> dict[str, Any]:
    """Compare explicit opening/closing asset totals without assuming omitted assets=0.

    Opening/closing mappings are caller-supplied data, not authenticated baselines.
    External transfers, conversions and omitted orders appear as unexplained differences.
    """
    if not isinstance(opening, dict) or not isinstance(closing, dict):
        raise ReconciliationError('explicit opening and closing inventory required')
    if len(opening) > 10000 or len(closing) > 10000:
        raise ReconciliationError('inventory exceeds comparison budget')
    if any(not isinstance(asset, str) or not asset or len(asset) > 30 for asset in set(opening) | set(closing)):
        raise ReconciliationError('invalid inventory asset identity')
    # Validate every provided value, even if no execution touched the asset.
    starts = {asset: amount(value) for asset, value in opening.items()}
    ends = {asset: amount(value) for asset, value in closing.items()}
    report = reconstruct_movements(reports)
    movements = report['asset_movements']
    issues = []
    expected = {}
    with localcontext() as ctx:
        ctx.prec = 420
        for asset in sorted(set(starts) | set(ends) | set(movements)):
            if asset not in starts or asset not in ends:
                issues.append({'asset': asset, 'issue': 'opening or closing asset total unavailable'})
                continue
            projected = starts[asset] + Decimal(movements.get(asset, '0'))
            expected[asset] = str(projected)
            if projected < 0:
                issues.append({'asset': asset, 'issue': 'negative projected balance; baseline/history inconsistent'})
            elif projected != ends[asset]:
                issues.append({'asset': asset, 'issue': 'unexplained inventory movement',
                               'difference': str(ends[asset] - projected)})
    return report | {'expected_closing': expected, 'issues': issues, 'comparison_verified': False}


def retained_movements(path: Path, *, mode: str, account_uid: str) -> dict[str, Any]:
    """Read one bounded SQLite snapshot of UID-bound evidence and its trade index.

    Cross-check both representations before reconstructing. Never use legacy unbound
    evidence or infer that retained orders cover the whole account history.
    """
    import json
    import sqlite3

    if mode not in {'live', 'testnet'}:
        raise ReconciliationError('live/testnet mode required')
    uid = _identity(account_uid)
    if uid == '0':
        raise ReconciliationError('positive private account UID required')
    scope = ('binance', mode, 'uid:' + uid)
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA query_only=ON')
            conn.execute('BEGIN')
            bound = conn.execute('SELECT 1 FROM recovery_account_bindings WHERE venue=? AND mode=? AND account_uid=? LIMIT 1',
                                 ('binance', mode, uid)).fetchone()
            if bound is None:
                raise ReconciliationError('private account UID is not bound locally')
            for table in ('recovery_order_evidence', 'recovery_trade_evidence'):
                limit = conn.execute(
                    f'SELECT COUNT(*),COALESCE(SUM(length(CAST(payload AS BLOB))),0) FROM {table} WHERE venue=? AND mode=? AND account_scope=?',
                    scope,
                ).fetchone()
                if limit[0] > 10000 or limit[1] > 16 * 1024 * 1024:
                    raise ReconciliationError('retained cashflow snapshot exceeds budget')
            orders = conn.execute('SELECT symbol,order_id,payload FROM recovery_order_evidence WHERE venue=? AND mode=? AND account_scope=?', scope).fetchall()
            trades = conn.execute('SELECT symbol,trade_id,order_id,payload FROM recovery_trade_evidence WHERE venue=? AND mode=? AND account_scope=?', scope).fetchall()
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        raise ReconciliationError('cannot read retained cashflow snapshot') from exc
    try:
        index = {(r['symbol'], r['trade_id']): (r['order_id'], json.loads(r['payload'])) for r in trades}
        reports = []
        expected_index = {}
        for row in orders:
            payload = json.loads(row['payload'])
            report = {'mode': mode, 'account_uid': uid, 'account_identity_source': 'binance_private_account',
                      'totals_match': True, 'safe_to_replay': False, 'safe_to_clear_hold': False,
                      'account_reconciled': False, 'order': payload['order'], 'trades': payload['trades']}
            order, canonical_trades = _canonical(report)
            if order['symbol'] != row['symbol'] or order['order_id'] != row['order_id']:
                raise ReconciliationError('retained order index identity mismatch')
            for trade in canonical_trades:
                key = (trade['symbol'], trade['trade_id'])
                if key in expected_index:
                    raise ReconciliationError('retained economic trade reused across orders')
                expected_index[key] = (trade['order_id'], trade)
            reports.append(report)
        if index != expected_index:
            raise ReconciliationError('retained order/trade index incomplete or conflicting')
        return reconstruct_movements(reports)
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ReconciliationError('invalid retained execution payload') from exc
