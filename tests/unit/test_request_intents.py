from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from tradebot.core.models import Fill, OrderRequest, OrderType, Side
from tradebot.core.store import Store
from tradebot.execution.request_intents import require_request_fill, retain_request


def request():
    return OrderRequest(symbol='BTC/USDT', strategy='S1', side=Side.SELL, reduce_only=True,
                        type=OrderType.MARKET, qty=Decimal('.1'), client_order_id='exit-bound')


def fill(qty='.03'):
    return Fill(order_id='exit-bound', symbol='BTC/USDT', strategy='S1', side=Side.SELL,
                qty=Decimal(qty), price=Decimal('100'), fee=Decimal('0'), ts=datetime.now(UTC))


def account(store, value):
    pending = store.journal_pending_fill(value)
    store.claim_pending_fill(pending, value)
    store.add_fill(value, pending_id=pending, require_claim=True, retain_pending=True)


def test_request_and_exact_cumulative_exit_limit_survive_reopen(tmp_path):
    path = tmp_path / 'requests.db'
    store = Store(path)
    digest = retain_request(store, request(), mode='paper')
    assert retain_request(store, request(), mode='paper') == digest
    account(store, fill('.06'))
    store.close()
    store = Store(path)
    require_request_fill(store, fill('.04'), digest)
    with pytest.raises(ValueError, match='cumulative.*exceeds'):
        require_request_fill(store, fill('.040000001'), digest)
    store.close()


@pytest.mark.parametrize('field,value', [('symbol', 'ETH/USDT'), ('strategy', 'S2'), ('side', Side.BUY),
                                        ('qty', Decimal('.2'))])
def test_request_conflicting_callback_refuses(field, value):
    store = Store()
    digest = retain_request(store, request(), mode='testnet')
    with pytest.raises(ValueError, match='conflicts'):
        require_request_fill(store, replace(fill(), **{field: value}), digest)
    store.close()


@pytest.mark.parametrize('field,value', [('qty', Decimal('.2')), ('strategy', 'S2'), ('reduce_only', False)])
def test_immutable_manager_request_cannot_be_replaced(field, value):
    store = Store()
    digest = retain_request(store, request(), mode='paper')
    with pytest.raises(ValueError, match='conflict'):
        retain_request(store, replace(request(), **{field: value}), mode='paper')
    require_request_fill(store, fill(), digest)
    store.close()


@pytest.mark.parametrize('fault', ['missing', 'oversized', 'digest'])
def test_request_callback_refuses_changed_or_missing_storage(fault):
    store = Store()
    digest = retain_request(store, request(), mode='paper')
    with store.transaction() as conn:
        if fault == 'missing':
            conn.execute('DELETE FROM order_request_intents')
        elif fault == 'oversized':
            conn.execute('UPDATE order_request_intents SET payload=?', ('x' * 65537,))
        else:
            conn.execute('UPDATE order_request_intents SET digest=?', ('0' * 64,))
    with pytest.raises(ValueError):
        require_request_fill(store, fill(), digest)
    store.close()


def test_two_connections_preserve_immutable_request_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / 'race.db'
    Store(path).close()
    barrier = Barrier(2)

    def write(qty):
        store = Store(path)
        barrier.wait(timeout=5)
        try:
            return retain_request(store, replace(request(), qty=qty), mode='paper')
        except ValueError:
            return None
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(write, [Decimal('.1'), Decimal('.2')]))
    assert sum(value is not None for value in outcomes) == 1
