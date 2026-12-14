"""Bounded cumulative local callback consistency; not venue execution identity."""
from __future__ import annotations

import json
import sqlite3
from decimal import Decimal, localcontext
from typing import Any

from ..core.models import Fill
from ..core.store import Store


def require_cumulative_quantity(conn: sqlite3.Connection, store: Store, fill: Fill,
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
        raise ValueError('order cumulative fill history missing bindings or exceeds budget')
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
                raise ValueError('order cumulative fill identity mismatch')
            raw = callback.get('qty')
            if not isinstance(raw, str) or len(raw) > 100:
                raise ValueError('invalid order cumulative fill quantity')
            qty = Decimal(raw)
            if not qty.is_finite() or qty <= 0 or abs(qty.adjusted()) > 100:
                raise ValueError('invalid order cumulative fill quantity')
            total += qty
        if total > Decimal(request['qty']):
            raise ValueError('order cumulative fill quantity exceeds retained request')
