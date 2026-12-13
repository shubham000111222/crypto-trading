from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from tradebot.core.models import Order, OrderStatus, OrderType, Position, Side
from tradebot.core.store import Store
from tradebot.execution.order_reconciliation import ReconciliationError
from tradebot.execution.protection_comparison import compare_protection


@pytest.fixture
def state(tmp_path):
    path = tmp_path / 'state.sqlite'
    store = Store(path)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    pos = Position(symbol='BTC/USDT', strategy='s1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), initial_stop=Decimal('90'), target=Decimal('120'), opened_at=now,
                   stop_order_id='tb-stop')
    store.save_position(pos)
    store.bind_exit_position('tb-stop', pos.persisted_id, pos.symbol, pos.strategy)
    order = Order(client_order_id='tb-stop', symbol=pos.symbol, strategy=pos.strategy, side=Side.SELL,
                  type=OrderType.STOP_MARKET, qty=Decimal('1'), price=None, stop_price=Decimal('90'),
                  status=OrderStatus.SUBMITTED, exchange_order_id='42', reduce_only=True, created_at=now, updated_at=now)
    store.upsert_order(order)
    with store.transaction() as conn:
        conn.execute('INSERT INTO recovery_account_bindings VALUES (?,?,?,?)', ('binance', 'testnet', 'test-account', '12345'))
        conn.execute('INSERT INTO equity(ts,equity,cash,positions_value,realized,unrealized,fees) VALUES (?,?,?,?,?,?,?)',
                     (now.isoformat(), '200', '100', '100', '0', '0', '0'))
    inventory = {'venue': 'binance', 'mode': 'testnet', 'account_uid': '12345',
                 'balances_stable': True, 'orders_stable': True,
                 'balances': {'BTC': {'total': '1'}, 'USDT': {'total': '100'}},
                 'open_orders': [{'client_order_id': 'tb-stop', 'venue_symbol': 'BTCUSDT', 'order_id': '42',
                                  'side': 'SELL', 'type': 'STOP_LOSS', 'qty': '1', 'filled_qty': '0',
                                  'remaining_qty': '1', 'stop_price': '90'}]}
    yield store, path, pos, order, inventory
    store.close()


def compare(state, inventory=None):
    return compare_protection(inventory or state[4], path=state[1], symbols={'BTC/USDT': 'BTCUSDT'}, quote='USDT')


def test_matching_snapshot_reports_no_issues_but_never_recovery_authority(state):
    store = state[0]
    before = store._conn.total_changes
    result = compare(state)
    assert result['issues'] == []
    assert result['matched_protection_count'] == 1
    assert result['comparison_verified'] is result['account_reconciled'] is result['safe_to_clear_hold'] is False
    assert store._conn.total_changes == before


@pytest.mark.parametrize('field,value', [('side', 'BUY'), ('remaining_qty', '.9'), ('stop_price', '89'),
                                        ('order_id', '43'), ('venue_symbol', 'ETHUSDT'), ('type', 'STOP_LOSS_LIMIT')])
def test_wrong_protection_is_not_counted_as_coverage(state, field, value):
    inventory = deepcopy(state[4])
    inventory['open_orders'][0][field] = value
    result = compare(state, inventory)
    assert result['matched_protection_count'] == 0
    assert any('coverage' in row['issue'] for row in result['issues'])


@pytest.mark.parametrize('fault', ['missing-order', 'missing-binding', 'stale-binding', 'missing-stop',
                                   'base-balance', 'quote-balance', 'unstable', 'extra-stop'])
def test_unresolved_inventory_or_lifecycle_problems_are_explicit(state, fault):
    store, _, pos, _, inventory = state
    if fault == 'missing-order':
        inventory['open_orders'].clear()
    elif fault == 'missing-binding':
        store._exec("DELETE FROM kv WHERE key='exit_position:tb-stop'")
    elif fault == 'stale-binding':
        store.kv_set('exit_position:tb-stop', {'position_id': pos.persisted_id + 1, 'symbol': pos.symbol, 'strategy': pos.strategy})
    elif fault == 'missing-stop':
        pos.stop_order_id = None
        store.save_position(pos)
    elif fault == 'base-balance':
        inventory['balances']['BTC']['total'] = '.9'
    elif fault == 'quote-balance':
        inventory['balances']['USDT']['total'] = '99'
    elif fault == 'unstable':
        inventory['orders_stable'] = False
    else:
        extra = deepcopy(inventory['open_orders'][0])
        extra.update(client_order_id='unexpected', order_id='43')
        inventory['open_orders'].append(extra)
    result = compare(state)
    assert result['issues']
    assert result['safe_to_clear_hold'] is False


def test_duplicate_venue_client_identity_refuses_comparison(state):
    state[4]['open_orders'].append(deepcopy(state[4]['open_orders'][0]))
    with pytest.raises(ReconciliationError, match='ambiguous'):
        compare(state)


def test_missing_database_is_not_created(tmp_path):
    path = tmp_path / 'absent.sqlite'
    with pytest.raises(ReconciliationError):
        compare_protection({'venue': 'binance', 'mode': 'testnet', 'account_uid': '12345', 'balances': {}, 'open_orders': []},
                           path=path, symbols={'BTC/USDT': 'BTCUSDT'}, quote='USDT')
    assert not path.exists()


def test_trailing_stop_is_compared_not_weaker_base_stop(state):
    store, _, pos, _, _ = state
    pos.trailing_stop = Decimal('95')
    store.save_position(pos)
    assert compare(state)['matched_protection_count'] == 0
    state[4]['open_orders'][0]['stop_price'] = '95'
    assert compare(state)['matched_protection_count'] == 1


def test_one_stop_cannot_cover_multiple_local_position_lifecycles(state):
    store, _, pos, _, _ = state
    from dataclasses import replace

    other = replace(pos, strategy='s2', persisted_id=None)
    store.save_position(other)
    result = compare(state)
    assert any(row['issue'] == 'protective order reused across positions' for row in result['issues'])
    assert result['matched_protection_count'] < result['position_count']


def test_missing_cash_is_unknown_not_zero_balance_match(state):
    state[0]._exec('DELETE FROM equity')
    result = compare(state)
    assert any(row['issue'] == 'local cash snapshot unavailable' for row in result['issues'])
    assert result['local_cash_snapshot_at'] is None


@pytest.mark.parametrize('marker', ['fill_pending', 'fill_processing', 'submission_pending',
                                    'cancellation_pending', 'kill_incident_pending', 'dust_recovery'])
def test_matching_inventory_cannot_hide_unresolved_recovery_journals(state, marker):
    store = state[0]
    store.kv_set(marker + ':test-id', {'unresolved': True})
    before = store.kv_get(marker + ':test-id')
    result = compare(state)
    assert result['recovery_marker_counts'][marker] == 1
    assert any(row['issue'] == 'unresolved local recovery marker' and row['marker'] == marker
               for row in result['issues'])
    assert store.kv_get(marker + ':test-id') == before
    assert result['safe_to_clear_hold'] is False


def test_existing_observation_fault_is_reported_and_preserved(state):
    state[0].latch_execution_observation_fault('unresolved-order')
    result = compare(state)
    assert any(row['issue'] == 'execution observation fault remains unresolved' for row in result['issues'])
    assert state[0].has_execution_observation_fault()


@pytest.mark.parametrize('binding', ['missing', 'other-uid', 'other-mode'])
def test_matching_stops_do_not_substitute_for_private_uid_binding(state, binding):
    store = state[0]
    if binding == 'missing':
        store._exec('DELETE FROM recovery_account_bindings')
    elif binding == 'other-uid':
        store._exec("UPDATE recovery_account_bindings SET account_uid='67890'")
    else:
        store._exec("UPDATE recovery_account_bindings SET mode='live'")
    result = compare(state)
    assert result['account_uid_bound'] is False
    assert any(row['issue'] == 'private account UID not bound in local recovery registry' for row in result['issues'])


def test_multi_account_local_registry_is_not_claimed_single_account_reconciliation(state):
    state[0]._exec('INSERT INTO recovery_account_bindings VALUES (?,?,?,?)',
                   ('binance', 'testnet', 'other-account', '67890'))
    result = compare(state)
    assert result['account_uid_bound'] is True
    assert any(row['issue'] == 'local recovery registry includes other account UIDs' for row in result['issues'])


def test_unknown_local_order_status_cannot_disappear_from_comparison(state):
    state[0]._exec("UPDATE orders SET status='UNKNOWN'")
    with pytest.raises(ReconciliationError, match='unknown local order status'):
        compare(state)
