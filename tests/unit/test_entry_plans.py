from dataclasses import replace
from decimal import Decimal

import pytest

from tradebot.core.models import OrderRequest, OrderType, Side
from tradebot.core.store import Store
from tradebot.execution.entry_plans import read_entry_plan, retain_entry_plan
from tradebot.portfolio.ledger import EntryPlan


def request():
    return OrderRequest(symbol='BTC/USDT', strategy='S1', signal_id='signal', client_order_id='entry-1',
                        side=Side.BUY, type=OrderType.LIMIT, qty=Decimal('.123456789'), price=Decimal('100'))


def plan():
    return EntryPlan(symbol='BTC/USDT', strategy='S1', signal_id='signal', stop=Decimal('90.123456789'),
                     target=Decimal('120'), atr=Decimal('.123456789'))


def test_retained_plan_survives_reopen_exactly_without_replay_authority(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    digest = retain_entry_plan(store, request(), plan(), mode='testnet')
    assert retain_entry_plan(store, request(), plan(), mode='testnet') == digest
    store.close()
    result = read_entry_plan(path, 'entry-1')
    assert result['digest'] == digest
    assert result['context']['plan']['stop'] == '90.123456789'
    assert result['context']['request']['qty'] == '0.123456789'
    assert result['safe_to_replay'] is result['safe_to_clear_hold'] is False


@pytest.mark.parametrize('field,value', [('stop', Decimal('80')), ('target', Decimal('130')), ('atr', Decimal('2'))])
def test_changed_entry_plan_cannot_overwrite_retained_context(field, value):
    store = Store()
    retain_entry_plan(store, request(), plan(), mode='paper')
    with pytest.raises(ValueError, match='conflict'):
        retain_entry_plan(store, request(), replace(plan(), **{field: value}), mode='paper')


@pytest.mark.parametrize('fault', ['identity', 'nonfinite', 'stop-target', 'bars', 'request'])
def test_invalid_plan_refuses_before_retention(fault):
    store = Store()
    req, value = request(), plan()
    if fault == 'identity':
        value.strategy = 'other'
    elif fault == 'nonfinite':
        value.atr = Decimal('NaN')
    elif fault == 'stop-target':
        value.stop = Decimal('130')
    elif fault == 'bars':
        value.bars_held = -1
    else:
        req = replace(req, qty=Decimal('0'))
    with pytest.raises(ValueError):
        retain_entry_plan(store, req, value, mode='paper')
    with store.transaction() as conn:
        assert conn.execute('SELECT COUNT(*) FROM entry_plan_intents').fetchone()[0] == 0


def test_read_only_plan_reader_refuses_corruption(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    retain_entry_plan(store, request(), plan(), mode='paper')
    with store.transaction() as conn:
        conn.execute("UPDATE entry_plan_intents SET digest='changed'")
    with pytest.raises(ValueError, match='digest'):
        read_entry_plan(path, 'entry-1')
    store.close()


@pytest.mark.parametrize('conflicting', [False, True])
def test_concurrent_entry_plan_writers_keep_one_immutable_winner(tmp_path, conflicting):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / 'concurrent.db'
    Store(path).close()
    barrier = Barrier(2)

    def write(index):
        store = Store(path)
        value = plan()
        if conflicting and index:
            value.atr = Decimal('5')
        barrier.wait(timeout=5)
        try:
            return ('ok', retain_entry_plan(store, request(), value, mode='paper'))
        except ValueError as exc:
            return ('refused', str(exc))
        finally:
            store.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(write, range(2)))
    assert sum(outcome[0] == 'ok' for outcome in outcomes) == (1 if conflicting else 2)
    if conflicting:
        assert 'conflict' in next(outcome[1] for outcome in outcomes if outcome[0] == 'refused')
    else:
        assert outcomes[0][1] == outcomes[1][1]
    result = read_entry_plan(path, 'entry-1')
    assert result['digest'] in [outcome[1] for outcome in outcomes if outcome[0] == 'ok']
    store = Store(path)
    with store.transaction() as conn:
        assert conn.execute('SELECT COUNT(*) FROM entry_plan_intents').fetchone()[0] == 1
    store.close()


@pytest.mark.parametrize('field', ['payload', 'digest'])
def test_retention_and_reader_refuse_oversized_existing_columns_without_loading(tmp_path, field):
    path = tmp_path / 'oversized.db'
    store = Store(path)
    retain_entry_plan(store, request(), plan(), mode='paper')
    with store.transaction() as conn:
        conn.execute(f'UPDATE entry_plan_intents SET {field}=?', ('x' * 65537,))
    seen = []
    store._conn.set_trace_callback(seen.append)
    with pytest.raises(ValueError, match='oversized'):
        retain_entry_plan(store, request(), plan(), mode='paper')
    assert not any('SELECT digest,payload' in statement for statement in seen)
    with pytest.raises(ValueError, match='oversized'):
        read_entry_plan(path, 'entry-1')
    store._conn.set_trace_callback(None)
    with store.transaction() as conn:
        assert conn.execute(f'SELECT length({field}) FROM entry_plan_intents').fetchone()[0] == 65537
    store.close()


@pytest.mark.parametrize('fault', ['none', 'symbol', 'strategy', 'side', 'qty', 'missing', 'changed'])
def test_entry_callback_matches_retained_request_before_and_after_plan_consumption(tmp_path, fault):
    from dataclasses import replace
    from datetime import UTC, datetime

    from tradebot.core.models import Fill
    from tradebot.execution.entry_plans import require_entry_fill_request

    store = Store(tmp_path / 'fills.db')
    digest = retain_entry_plan(store, request(), plan(), mode='paper')
    fill = Fill(order_id='entry-1', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                qty=Decimal('.01'), price=Decimal('100'), fee=Decimal('0'), ts=datetime.now(UTC))
    if fault in ('symbol', 'strategy'):
        fill = replace(fill, **{fault: 'other'})
    elif fault == 'side':
        fill = replace(fill, side=Side.SELL)
    elif fault == 'qty':
        fill = replace(fill, qty=Decimal('1'))
    elif fault in ('missing', 'changed'):
        with store.transaction() as conn:
            if fault == 'missing':
                conn.execute('DELETE FROM entry_plan_intents')
            else:
                conn.execute('UPDATE entry_plan_intents SET digest=?', ('0' * 64,))
    if fault == 'none':
        require_entry_fill_request(store, fill, digest)
        require_entry_fill_request(store, replace(fill, qty=Decimal('.02')), digest)
    else:
        with pytest.raises(ValueError):
            require_entry_fill_request(store, fill, digest)
    store.close()


def _account_callback(store, qty):
    from datetime import UTC, datetime

    from tradebot.core.models import Fill
    fill = Fill(order_id='entry-1', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                qty=Decimal(qty), price=Decimal('100'), fee=Decimal('0'), ts=datetime.now(UTC))
    pending = store.journal_pending_fill(fill)
    store.claim_pending_fill(pending, fill)
    store.add_fill(fill, pending_id=pending, require_claim=True, retain_pending=True)
    return fill, pending


def test_cumulative_callback_quantity_exact_boundary_survives_reopen(tmp_path):
    from dataclasses import replace

    from tradebot.execution.entry_plans import require_entry_fill_request

    path = tmp_path / 'cumulative.db'
    store = Store(path)
    digest = retain_entry_plan(store, request(), plan(), mode='paper')
    prior, _ = _account_callback(store, '.100000000')
    store.close()
    store = Store(path)
    require_entry_fill_request(store, replace(prior, qty=Decimal('.023456789')), digest)
    with pytest.raises(ValueError, match='cumulative.*exceeds'):
        require_entry_fill_request(store, replace(prior, qty=Decimal('.023456790')), digest)
    store.close()


@pytest.mark.parametrize('fault', ['missing-binding', 'changed-record', 'oversized', 'legacy'])
def test_cumulative_quantity_refuses_inconsistent_history(fault):
    from dataclasses import replace

    from tradebot.execution.entry_plans import require_entry_fill_request

    store = Store()
    digest = retain_entry_plan(store, request(), plan(), mode='paper')
    prior, _ = _account_callback(store, '.01')
    with store.transaction() as conn:
        if fault == 'missing-binding':
            conn.execute('DELETE FROM accounted_fill_bindings')
        elif fault == 'changed-record':
            conn.execute("UPDATE fills SET qty='0.00001'")
        elif fault == 'oversized':
            conn.execute('UPDATE accounted_fill_bindings SET callback_payload=?', ('x' * 65537,))
    if fault == 'legacy':
        store.add_fill(replace(prior, qty=Decimal('.001')))
    with pytest.raises(ValueError):
        require_entry_fill_request(store, replace(prior, qty=Decimal('.01')), digest)
    store.close()
