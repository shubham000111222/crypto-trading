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
