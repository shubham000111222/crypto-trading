"""Read-only local lifecycle/protection comparison; never recovery authority."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

from .market_filters import amount
from .order_reconciliation import ReconciliationError, _identifier


def compare_protection(inventory: dict[str, Any], *, path: Path, symbols: dict[str, str], quote: str) -> dict[str, Any]:
    """Compare one local DB snapshot to separately collected private inventory.

    symbols maps unified spot symbol to exact venue symbol (never concatenate/guess).
    Latest cash is only a possibly stale equity snapshot, not durable fill accounting.
    """
    if (not isinstance(inventory, dict) or inventory.get('venue') != 'binance'
            or inventory.get('mode') not in {'live', 'testnet'}
            or not isinstance(inventory.get('balances'), dict) or not isinstance(inventory.get('open_orders'), list)
            or not isinstance(quote, str) or not quote or len(inventory['open_orders']) > 10000
            or not isinstance(symbols, dict) or not symbols):
        raise ReconciliationError('invalid inventory comparison input')
    if (any(not isinstance(k, str) or k.count('/') != 1 or not k.endswith('/' + quote)
            or not isinstance(v, str) or not v for k, v in symbols.items())
            or len(set(symbols.values())) != len(symbols)):
        raise ReconciliationError('ambiguous spot symbol mapping')
    uid = _identifier(inventory.get('account_uid'))
    if uid == '0':
        raise ReconciliationError('private account UID required for comparison')
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA query_only=ON')
            conn.execute('BEGIN')
            # Bound text before reading/decoding potentially corrupt payloads.
            for table in ('positions', 'orders', 'kv'):
                size = conn.execute(f'SELECT COUNT(*), COALESCE(SUM(length(CAST(payload AS BLOB))),0) FROM {table}'
                                    if table != 'kv' else
                                    'SELECT COUNT(*), COALESCE(SUM(length(CAST(value AS BLOB))),0) FROM kv').fetchone()
                if size[0] > 100000 or size[1] > 16 * 1024 * 1024:
                    raise ReconciliationError('local comparison exceeds snapshot budget')
            positions = conn.execute('SELECT * FROM positions WHERE closed_at IS NULL LIMIT 10001').fetchall()
            orders = conn.execute("SELECT * FROM orders WHERE status IN ('NEW','SUBMITTED','PARTIALLY_FILLED') LIMIT 10001").fetchall()
            bindings = {r['key']: r['value'] for r in conn.execute("SELECT key,value FROM kv WHERE key GLOB 'exit_position:*' LIMIT 10001")}
            cash = conn.execute('SELECT cash,ts FROM equity ORDER BY id DESC LIMIT 1').fetchone()
            identities = conn.execute(
                'SELECT account_uid FROM recovery_account_bindings WHERE venue=? AND mode=? LIMIT 10001',
                ('binance', inventory['mode']),
            ).fetchall()
            if len(identities) > 10000:
                raise ReconciliationError('account identity registry exceeds comparison budget')
            marker_prefixes = ('fill_pending:', 'fill_processing:', 'submission_pending:',
                               'cancellation_pending:', 'kill_incident_pending:', 'dust_recovery:')
            marker_counts = {
                prefix.rstrip(':'): conn.execute('SELECT COUNT(*) FROM kv WHERE key GLOB ?', (prefix + '*',)).fetchone()[0]
                for prefix in marker_prefixes
            }
            fault = conn.execute("SELECT value FROM kv WHERE key='execution_observation_fault'").fetchone()
            statuses = conn.execute('SELECT DISTINCT status FROM orders').fetchall()
            if any(r['status'] not in {'NEW', 'SUBMITTED', 'PARTIALLY_FILLED', 'FILLED', 'CANCELED', 'REJECTED', 'EXPIRED'} for r in statuses):
                raise ReconciliationError('unknown local order status; history requires investigation')
            if max(len(positions), len(orders), len(bindings)) > 10000:
                raise ReconciliationError('local comparison exceeds row budget')
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        raise ReconciliationError('cannot read local protection snapshot') from exc
    issues: list[dict[str, Any]] = []

    def issue(kind: str, **details: Any) -> None:
        issues.append({'issue': kind, **details})

    bound_uids = {_identifier(row['account_uid']) for row in identities}
    if uid not in bound_uids:
        issue('private account UID not bound in local recovery registry')
    if bound_uids - {uid}:
        issue('local recovery registry includes other account UIDs')
    for marker, count in marker_counts.items():
        if count:
            issue('unresolved local recovery marker', marker=marker, count=count)
    if fault is not None:
        issue('execution observation fault remains unresolved')
    if inventory.get('balances_stable') is not True or inventory.get('orders_stable') is not True:
        issue('venue inventory changed during collection')
    by_client = {}
    for venue in inventory['open_orders']:
        if not isinstance(venue, dict):
            raise ReconciliationError('invalid venue order inventory')
        client = venue.get('client_order_id')
        if not isinstance(client, str) or not client or client in by_client:
            raise ReconciliationError('ambiguous venue client identity')
        by_client[client] = venue
    local_orders = {row['client_order_id']: row for row in orders}
    for client, venue in by_client.items():
        local = local_orders.get(client)
        if local is None:
            issue('venue order not open locally', client_order_id=client)
        elif (symbols.get(local['symbol']) != venue.get('venue_symbol')
              or local['exchange_order_id'] != venue.get('order_id')
              or local['side'].upper() != venue.get('side')
              or amount(local['qty']) != amount(venue.get('qty'))
              or amount(local['filled_qty']) != amount(venue.get('filled_qty'))):
            issue('local/venue order identity or amounts differ', client_order_id=client)
    for client in local_orders:
        if client not in by_client:
            issue('local open order absent at venue', client_order_id=client)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    used_stops: set[str] = set()
    matched = 0
    for row in positions:
        try:
            pos = json.loads(row['payload'])
            symbol, strategy = row['symbol'], row['strategy']
            if (not isinstance(pos, dict) or pos.get('symbol') != symbol or pos.get('strategy') != strategy
                    or pos.get('opened_at') != row['opened_at'] or symbol not in symbols
                    or not isinstance(strategy, str) or not strategy):
                raise ReconciliationError('invalid local lifecycle payload')
            qty, stop = amount(row['qty']), amount(pos['stop'])
            if qty <= 0 or stop <= 0 or qty != amount(pos['qty']):
                raise ReconciliationError('invalid local position quantity/stop')
            if pos.get('trailing_stop') is not None:
                stop = max(stop, amount(pos['trailing_stop']))
            with localcontext() as ctx:
                ctx.prec = 420
                totals[symbol.split('/')[0]] += qty
            client = pos.get('stop_order_id')
            if not isinstance(client, str) or not client:
                issue('position has no protective binding', position_id=row['id'])
                continue
            if client in used_stops:
                issue('protective order reused across positions', position_id=row['id'], client_order_id=client)
                continue
            used_stops.add(client)
            binding = json.loads(bindings.get('exit_position:' + client, 'null'))
            if (not isinstance(binding, dict) or type(binding.get('position_id')) is not int
                    or binding != {'position_id': row['id'], 'symbol': symbol, 'strategy': strategy}):
                issue('protective lifecycle binding missing or stale', position_id=row['id'], client_order_id=client)
                continue
            venue, local = by_client.get(client), local_orders.get(client)
            if venue is None or local is None:
                issue('bound protective order absent', position_id=row['id'], client_order_id=client)
                continue
            if (local['strategy'] != strategy or local['symbol'] != symbol
                    or local['type'] != 'stop_market' or local['side'] != 'sell'
                    or local['exchange_order_id'] != venue.get('order_id')
                    or venue.get('venue_symbol') != symbols[symbol] or venue.get('side') != 'SELL'
                    or venue.get('type') != 'STOP_LOSS' or amount(venue.get('remaining_qty')) != qty
                    or amount(venue.get('stop_price')) != stop):
                issue('protective coverage/trigger/identity differs', position_id=row['id'], client_order_id=client)
            else:
                matched += 1
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ReconciliationError('invalid local protection payload') from exc
    for client, venue in by_client.items():
        if venue.get('side') == 'SELL' and venue.get('type') in {'STOP_LOSS', 'STOP_LOSS_LIMIT'} and client not in used_stops:
            issue('venue stop has no current position binding', client_order_id=client)
    for asset in sorted(set(totals) | (set(inventory['balances']) - {quote})):
        balance = inventory['balances'].get(asset)
        if not isinstance(balance, dict) or amount(balance.get('total')) != totals.get(asset, Decimal(0)):
            issue('base asset balance differs or unavailable', asset=asset, local_qty=str(totals.get(asset, 0)))
    quote_balance = inventory['balances'].get(quote)
    if cash is None:
        issue('local cash snapshot unavailable')
    elif not isinstance(quote_balance, dict) or amount(quote_balance.get('total')) != amount(cash['cash']):
        issue('quote balance differs from last cash snapshot')
    return {'issues': issues, 'position_count': len(positions), 'matched_protection_count': matched,
            'local_cash_snapshot_at': cash['ts'] if cash else None,
            'recovery_marker_counts': marker_counts, 'account_uid_bound': uid in bound_uids,
            'comparison_verified': False, 'account_reconciled': False, 'safe_to_clear_hold': False,
            'warning': 'Separate snapshots; matching coverage is not execution assurance, current cash proof or complete history.'}
