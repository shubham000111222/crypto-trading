"""Manager request consistency, not authenticated venue/recovery authority."""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any

from ..core.models import Fill, OrderRequest
from ..core.store import Store
from .cumulative_fills import require_cumulative_quantity


def _text(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _validate(value: Any, client_id: str) -> dict[str, Any]:
    if (not isinstance(value, dict) or set(value) != {'version', 'mode', 'request'}
            or type(value['version']) is not int or value['version'] != 1
            or value['mode'] not in ('paper', 'testnet', 'live')):
        raise ValueError('invalid manager request envelope')
    req = value['request']
    if (not isinstance(req, dict) or set(req) != {'client_order_id', 'symbol', 'strategy', 'signal_id',
            'side', 'type', 'qty', 'price', 'stop_price', 'time_in_force', 'reduce_only'}
            or req['client_order_id'] != client_id
            or any(not isinstance(req[key], str) or not 1 <= len(req[key]) <= 256
                   for key in ('client_order_id', 'symbol', 'strategy'))
            or not isinstance(req['signal_id'], str) or len(req['signal_id']) > 256
            or req['side'] not in ('buy', 'sell') or type(req['reduce_only']) is not bool
            or (req['reduce_only'] and req['side'] != 'sell')
            or req['type'] not in ('market', 'limit', 'stop_market', 'stop_limit')
            or req['time_in_force'] not in ('GTC', 'IOC', 'FOK')):
        raise ValueError('invalid manager request identity')
    for key in ('qty', 'price', 'stop_price'):
        raw = req[key]
        if raw is None and key != 'qty':
            continue
        if not isinstance(raw, str) or len(raw) > 100:
            raise ValueError('invalid manager request quantity/price')
        number = Decimal(raw)
        if not number.is_finite() or number <= 0 or abs(number.adjusted()) > 100:
            raise ValueError('invalid manager request quantity/price')
    if req['type'] in ('limit', 'stop_limit') and req['price'] is None:
        raise ValueError('manager limit request needs price')
    if req['type'] in ('stop_market', 'stop_limit') and req['stop_price'] is None:
        raise ValueError('manager stop request needs trigger price')
    return req


def retain_request(store: Store, request: OrderRequest, *, mode: str) -> str:
    value = {'version': 1, 'mode': mode, 'request': {
        'client_order_id': request.client_order_id, 'symbol': request.symbol, 'strategy': request.strategy,
        'signal_id': request.signal_id, 'side': request.side.value, 'type': request.type.value,
        'qty': str(request.qty), 'price': str(request.price) if request.price is not None else None,
        'stop_price': str(request.stop_price) if request.stop_price is not None else None,
        'time_in_force': request.time_in_force.value, 'reduce_only': request.reduce_only}}
    _validate(value, request.client_order_id)
    text = _text(value)
    if len(text.encode()) > 65536:
        raise ValueError('manager request exceeds size budget')
    digest = hashlib.sha256(text.encode()).hexdigest()
    with store.transaction() as conn:
        conn.execute('INSERT INTO order_request_intents VALUES (?,?,?) '
                     'ON CONFLICT(client_order_id) DO NOTHING', (request.client_order_id, digest, text))
        prior = _read(conn, request.client_order_id, digest)
        if prior != value['request']:
            raise ValueError('immutable manager request conflict')
    return digest


def _read(conn: Any, client_id: str, digest: str) -> dict[str, Any]:
    size = conn.execute('SELECT length(CAST(payload AS BLOB)),length(CAST(digest AS BLOB)) '
                        'FROM order_request_intents WHERE client_order_id=?', (client_id,)).fetchone()
    if size is None or size[0] is None or size[0] > 65536 or size[1] != 64:
        raise ValueError('manager request missing or oversized')
    row = conn.execute('SELECT digest,payload FROM order_request_intents WHERE client_order_id=?',
                       (client_id,)).fetchone()
    text = row['payload']
    value = json.loads(text)
    request = _validate(value, client_id)
    if row['digest'] != digest or hashlib.sha256(text.encode()).hexdigest() != digest or _text(value) != text:
        raise ValueError('immutable manager request conflict')
    return request


def require_request_fill(store: Store, fill: Fill, digest: str) -> None:
    """Caller must keep its accounting transaction open through the fill commit."""
    with store.transaction() as conn:
        request = _read(conn, fill.order_id, digest)
        if ((fill.symbol, fill.strategy, fill.side.value) !=
                (request['symbol'], request['strategy'], request['side'])
                or not isinstance(fill.qty, Decimal) or not fill.qty.is_finite() or fill.qty <= 0
                or fill.qty > Decimal(request['qty'])):
            raise ValueError('fill conflicts with retained manager request')
        require_cumulative_quantity(conn, store, fill, request)
