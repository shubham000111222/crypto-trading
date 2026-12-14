"""Immutable local entry-plan context; never automatic replay or venue authority."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

from ..core.models import Fill, OrderRequest
from ..core.store import Store
from ..portfolio.ledger import EntryPlan


def _encode(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _validate(payload: Any, cid: str) -> None:
    if (not isinstance(payload, dict) or set(payload) != {'version', 'mode', 'request', 'plan'}
            or type(payload['version']) is not int or payload['version'] != 1
            or payload['mode'] not in ('paper', 'testnet', 'live')):
        raise ValueError('invalid entry-plan envelope')
    req, plan = payload['request'], payload['plan']
    if (not isinstance(req, dict) or set(req) != {'client_order_id', 'symbol', 'strategy', 'signal_id',
            'side', 'type', 'qty', 'price', 'stop_price', 'time_in_force', 'reduce_only'}
            or not isinstance(plan, dict) or set(plan) != {'symbol', 'strategy', 'stop', 'target', 'signal_id',
                                                         'atr', 'bars_held'}):
        raise ValueError('invalid entry-plan context shape')
    if (req['client_order_id'] != cid or req['side'] != 'buy' or req['reduce_only'] is not False
            or req['type'] not in ('market', 'limit', 'stop_market', 'stop_limit')
            or req['time_in_force'] not in ('GTC', 'IOC', 'FOK')
            or any(not isinstance(req[key], str) or not req[key] or len(req[key]) > 200
                   for key in ('client_order_id', 'symbol', 'strategy'))
            or not isinstance(req['signal_id'], str) or len(req['signal_id']) > 200
            or plan['symbol'] != req['symbol'] or plan['strategy'] != req['strategy']
            or plan['signal_id'] not in ('', req['signal_id'])
            or type(plan['bars_held']) is not int or plan['bars_held'] < 0):
        raise ValueError('entry-plan identity or intent mismatch')
    def number(raw: Any, *, zero: bool = False) -> Decimal:
        if not isinstance(raw, str) or len(raw) > 100:
            raise ValueError('invalid entry-plan monetary value')
        value = Decimal(raw)
        if not value.is_finite() or (value < 0 if zero else value <= 0) or abs(value.adjusted()) > 100:
            raise ValueError('invalid entry-plan monetary value')
        return value
    number(req['qty'])
    for field in ('price', 'stop_price'):
        if req[field] is not None:
            number(req[field])
    if req['type'] in ('limit', 'stop_limit') and req['price'] is None:
        raise ValueError('limit entry requires explicit price')
    if number(plan['stop']) >= number(plan['target']):
        raise ValueError('invalid entry-plan stop/target')
    number(plan['atr'], zero=True)


def retain_entry_plan(store: Store, request: OrderRequest, plan: EntryPlan, *, mode: str) -> str:
    if not isinstance(plan, EntryPlan):
        raise ValueError('typed entry plan required')
    details = asdict(plan)
    for field in ('stop', 'target', 'atr'):
        details[field] = str(details[field])
    payload = {'version': 1, 'mode': mode, 'plan': details, 'request': {
        'client_order_id': request.client_order_id, 'symbol': request.symbol, 'strategy': request.strategy,
        'signal_id': request.signal_id, 'side': request.side.value, 'type': request.type.value,
        'qty': str(request.qty), 'price': str(request.price) if request.price is not None else None,
        'stop_price': str(request.stop_price) if request.stop_price is not None else None,
        'time_in_force': request.time_in_force.value, 'reduce_only': request.reduce_only}}
    _validate(payload, request.client_order_id)
    text = _encode(payload)
    if len(text.encode()) > 65536:
        raise ValueError('entry-plan context exceeds budget')
    digest = hashlib.sha256(text.encode()).hexdigest()
    with store.transaction() as conn:
        # Write first: serialize cooperating connections before inspecting the
        # winner, rather than upgrading competing deferred read transactions.
        conn.execute('INSERT INTO entry_plan_intents VALUES (?,?,?) ON CONFLICT(client_order_id) DO NOTHING',
                     (request.client_order_id, digest, text))
        size = conn.execute('SELECT length(CAST(payload AS BLOB)), length(CAST(digest AS BLOB)) '
                            'FROM entry_plan_intents WHERE client_order_id=?',
                            (request.client_order_id,)).fetchone()
        if size is None or size[0] is None or size[1] != 64 or size[0] > 65536:
            raise ValueError('entry-plan existing context missing or oversized')
        prior = conn.execute('SELECT digest,payload FROM entry_plan_intents WHERE client_order_id=?',
                             (request.client_order_id,)).fetchone()
        if prior is None or prior['digest'] != digest or prior['payload'] != text:
            raise ValueError('entry-plan immutable context conflict')
    return digest


def read_entry_plan(path: Path, client_order_id: str) -> dict[str, Any]:
    """Read one bounded context without migrating, adopting, or releasing anything."""
    if not isinstance(client_order_id, str) or not 1 <= len(client_order_id) <= 200:
        raise ValueError('explicit client order identity required')
    conn = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
    try:
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        size = conn.execute('SELECT length(CAST(payload AS BLOB)), length(CAST(digest AS BLOB)) FROM entry_plan_intents WHERE client_order_id=?',
                            (client_order_id,)).fetchone()
        if size is None or size[0] is None or size[0] > 65536 or size[1] != 64:
            raise ValueError('entry-plan context missing, oversized or invalid digest length')
        digest, text = conn.execute('SELECT digest,payload FROM entry_plan_intents WHERE client_order_id=?',
                                   (client_order_id,)).fetchone()
        payload = json.loads(text)
        _validate(payload, client_order_id)
        if _encode(payload) != text or hashlib.sha256(text.encode()).hexdigest() != digest:
            raise ValueError('entry-plan context digest mismatch')
        return {'digest': digest, 'context': payload, 'safe_to_replay': False, 'safe_to_clear_hold': False}
    finally:
        conn.close()


def require_retained_plan(store: Store, client_order_id: str, plan: Any, digest: str) -> None:
    """Check the live plan against its submission binding, without adopting it."""
    with store.transaction() as conn:
        size = conn.execute('SELECT length(CAST(payload AS BLOB)), length(CAST(digest AS BLOB)) '
                            'FROM entry_plan_intents WHERE client_order_id=?', (client_order_id,)).fetchone()
        if size is None or size[0] is None or size[0] > 65536 or size[1] != 64:
            raise ValueError('retained entry-plan binding missing or invalid')
        row = conn.execute('SELECT digest,payload FROM entry_plan_intents WHERE client_order_id=?',
                           (client_order_id,)).fetchone()
        text = row['payload']
        payload = json.loads(text)
        _validate(payload, client_order_id)
        if (row['digest'] != digest or hashlib.sha256(text.encode()).hexdigest() != digest
                or _encode(payload) != text):
            raise ValueError('retained entry-plan binding changed')
        if not isinstance(plan, EntryPlan):
            raise ValueError('live entry-plan missing or invalid')
        details = asdict(plan)
        for field in ('stop', 'target', 'atr'):
            details[field] = str(details[field])
        if details != payload['plan']:
            raise ValueError('live entry-plan differs from retained submission context')


def require_entry_fill_request(store: Store, fill: Fill, digest: str) -> None:
    """Match a callback and cumulative local accounting to its retained request."""
    with store.transaction() as conn:
        size = conn.execute('SELECT length(CAST(payload AS BLOB)), length(CAST(digest AS BLOB)) '
                            'FROM entry_plan_intents WHERE client_order_id=?', (fill.order_id,)).fetchone()
        if size is None or size[0] is None or size[0] > 65536 or size[1] != 64:
            raise ValueError('entry fill request binding missing or invalid')
        row = conn.execute('SELECT digest,payload FROM entry_plan_intents WHERE client_order_id=?',
                           (fill.order_id,)).fetchone()
        text = row['payload']
        context = json.loads(text)
        _validate(context, fill.order_id)
        if (row['digest'] != digest or hashlib.sha256(text.encode()).hexdigest() != digest
                or _encode(context) != text):
            raise ValueError('entry fill request binding changed')
        request = context['request']
        if ((fill.symbol, fill.strategy, fill.side.value) !=
                (request['symbol'], request['strategy'], request['side'])
                or not isinstance(fill.qty, Decimal) or not fill.qty.is_finite()
                or fill.qty <= 0 or fill.qty > Decimal(request['qty'])):
            raise ValueError('entry fill conflicts with retained request')

        _require_cumulative_quantity(conn, store, fill, request)


def _require_cumulative_quantity(conn: sqlite3.Connection, store: Store, fill: Fill,
                                 request: dict[str, Any]) -> None:
    query = ("FROM fills f LEFT JOIN accounted_fill_bindings b ON b.fill_id=f.id "
             "WHERE f.order_id=?")
    sizes = conn.execute("SELECT COUNT(*), COUNT(b.callback_id), "
                         "COALESCE(SUM(length(CAST(b.callback_payload AS BLOB)) + "
                         "length(CAST(b.record AS BLOB)) + length(CAST(f.payload AS BLOB))),0), "
                         "COALESCE(MAX(MAX(length(CAST(b.callback_payload AS BLOB)), "
                         "length(CAST(b.record AS BLOB)),length(CAST(f.payload AS BLOB)))),0) " + query,
                         (fill.order_id,)).fetchone()
    if sizes[0] != sizes[1] or sizes[0] > 10000 or sizes[2] > 4 * 1024 * 1024 or sizes[3] > 65536:
        raise ValueError('entry cumulative fill history missing bindings or exceeds budget')
    rows = conn.execute('SELECT b.callback_id,b.callback_payload ' + query + ' ORDER BY f.id',
                        (fill.order_id,)).fetchall()
    with localcontext() as ctx:
        ctx.prec = 420
        total = fill.qty
        for row in rows:
            callback = json.loads(row['callback_payload'])
            store.validate_accounted_fill_binding(conn, row['callback_id'], callback)
            if (not isinstance(callback, dict) or
                    (callback.get('order_id'), callback.get('symbol'), callback.get('strategy'), callback.get('side')) !=
                    (fill.order_id, request['symbol'], request['strategy'], request['side'])):
                raise ValueError('entry cumulative fill identity mismatch')
            raw = callback.get('qty')
            if not isinstance(raw, str) or len(raw) > 100:
                raise ValueError('invalid entry cumulative fill quantity')
            qty = Decimal(raw)
            if not qty.is_finite() or qty <= 0 or abs(qty.adjusted()) > 100:
                raise ValueError('invalid entry cumulative fill quantity')
            total += qty
        if total > Decimal(request['qty']):
            raise ValueError('entry cumulative fill quantity exceeds retained request')
