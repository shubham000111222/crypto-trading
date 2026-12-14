from copy import deepcopy

import pytest

from tradebot.core.store import Store
from tradebot.execution.cashflow import reconstruct_movements
from tradebot.execution.order_reconciliation import ReconciliationError
from tradebot.execution.scan_receipts import retain_scan_receipt


def scan():
    order = {'order_id': '42', 'symbol': 'BTC/USDT', 'client_order_id': 'tb-42', 'status': 'CANCELED',
             'side': 'BUY', 'qty': '1', 'filled_qty': '0', 'quote_qty': '0'}
    execution = {'account_uid': '12345', 'account_identity_source': 'binance_private_account', 'mode': 'testnet',
                 'order': order, 'trades': [], 'totals_match': True, 'safe_to_replay': False,
                 'safe_to_clear_hold': False, 'account_reconciled': False}
    inventory = {'venue': 'binance', 'mode': 'testnet', 'account_uid': '12345', 'balances_stable': True,
                 'orders_stable': True, 'atomic_snapshot': False, 'account_reconciled': False, 'safe_to_clear_hold': False,
                 'balances': {'USDT': {'free': '100', 'locked': '0', 'total': '100'}}, 'open_orders': []}
    return {'venue': 'binance', 'mode': 'testnet', 'account_uid': '12345', 'requested_symbols': ['BTC/USDT'],
            'opening_inventory': deepcopy(inventory), 'closing_inventory': deepcopy(inventory),
            'histories': {'BTC/USDT': {'account_uid': '12345', 'orders': [deepcopy(order)],
                                      'query': {'from_order_id': '0', 'complete_under_endpoint_contract': True}}},
            'terminal_executions': [execution], 'active_orders': [], 'order_count': 1,
            'terminal_order_count': 1, 'trade_count': 0, 'retained_history_movements': reconstruct_movements([execution]),
            'history_complete': False, 'atomic_snapshot': False, 'account_reconciled': False,
            'safe_to_apply': False, 'safe_to_clear_hold': False}


def test_receipt_and_terminal_evidence_deduplicate_after_restart(tmp_path):
    path = tmp_path / 'state.sqlite'
    store = Store(path)
    first = retain_scan_receipt(store, scan(), account_scope='test-account')
    assert first['new_receipt'] is True
    assert first['new_orders'] == 1
    assert len(first['digest']) == 64
    store.close()
    store = Store(path)
    try:
        second = retain_scan_receipt(store, scan(), account_scope='test-account')
        assert second['digest'] == first['digest']
        assert second['new_receipt'] is False
        assert second['new_orders'] == 0
        assert store.fills() == []
        assert len(store.events(kinds=['recovery_scan_receipt_retained'])) == 1
    finally:
        store.close()


@pytest.mark.parametrize('fault', ['authority', 'count', 'missing-history', 'missing-terminal', 'inventory-uid',
                                   'inventory-total', 'inventory-change', 'unknown-mode', 'nonzero-cursor', 'movement'])
def test_inconsistent_receipt_refuses_without_retaining_anything(tmp_path, fault):
    raw = scan()
    if fault == 'authority':
        raw['safe_to_apply'] = True
    elif fault == 'count':
        raw['order_count'] = 2
    elif fault == 'missing-history':
        raw['histories'] = {}
    elif fault == 'missing-terminal':
        raw['terminal_executions'] = []
    elif fault == 'inventory-uid':
        raw['closing_inventory']['account_uid'] = '67890'
    elif fault == 'inventory-total':
        raw['closing_inventory']['balances']['USDT']['total'] = '101'
    elif fault == 'inventory-change':
        raw['closing_inventory']['balances']['USDT'].update(free='101', total='101')
    elif fault == 'unknown-mode':
        raw['mode'] = 'paper'
    elif fault == 'nonzero-cursor':
        raw['histories']['BTC/USDT']['query']['from_order_id'] = '40'
    else:
        raw['retained_history_movements']['asset_movements']['USDT'] = '100'
    store = Store(tmp_path / 'state.sqlite')
    try:
        with pytest.raises(ValueError):
            retain_scan_receipt(store, raw, account_scope='test-account')
        for table in ('recovery_scan_receipts', 'recovery_order_evidence', 'recovery_account_bindings'):
            assert store._query(f'SELECT COUNT(*) AS n FROM {table}')[0]['n'] == 0
    finally:
        store.close()


def test_receipt_audit_failure_rolls_back_receipt_terminal_evidence_and_account_binding(tmp_path, monkeypatch):
    store = Store(tmp_path / 'state.sqlite')
    original = store.log_event

    def fail_receipt(kind, *args, **kwargs):
        if kind == 'recovery_scan_receipt_retained':
            raise OSError('final receipt audit failed')
        return original(kind, *args, **kwargs)

    monkeypatch.setattr(store, 'log_event', fail_receipt)
    try:
        with pytest.raises(OSError):
            retain_scan_receipt(store, scan(), account_scope='test-account')
        for table in ('recovery_scan_receipts', 'recovery_order_evidence', 'recovery_account_bindings', 'events'):
            assert store._query(f'SELECT COUNT(*) AS n FROM {table}')[0]['n'] == 0
    finally:
        store.close()


def test_changed_observation_is_new_receipt_not_overwrite_or_new_order(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        first = retain_scan_receipt(store, scan(), account_scope='test-account')
        new = scan()
        new['note'] = 'later separately observed scan; not recovery authority'
        second = retain_scan_receipt(store, new, account_scope='test-account')
        assert first['digest'] != second['digest']
        assert second['new_receipt'] is True
        assert second['new_orders'] == 0
        assert second['safe_to_clear_hold'] is False
    finally:
        store.close()


def test_conflicting_existing_receipt_index_refuses_and_preserves_hold(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        retain_scan_receipt(store, scan(), account_scope='test-account')
        store.latch_execution_observation_fault('existing')
        store._exec("UPDATE recovery_scan_receipts SET account_uid='67890'")
        with pytest.raises(ReconciliationError, match='digest/content conflict'):
            retain_scan_receipt(store, scan(), account_scope='new-alias')
        assert store.has_execution_observation_fault()
        assert store._query('SELECT COUNT(*) AS n FROM recovery_account_bindings')[0]['n'] == 1
    finally:
        store.close()


def test_inspector_verifies_snapshot_without_mutating_accounting_or_holds(tmp_path):
    from tradebot.execution.scan_receipts import inspect_scan_receipt

    path = tmp_path / 'state.sqlite'
    store = Store(path)
    try:
        receipt = retain_scan_receipt(store, scan(), account_scope='test-account')
        store.latch_execution_observation_fault('unresolved')
        before = store._conn.total_changes
        result = inspect_scan_receipt(path, digest=receipt['digest'])
        assert result['local_content_consistent'] is True
        assert result['freshness_verified'] is result['provenance_verified'] is result['safe_to_clear_hold'] is False
        assert store._conn.total_changes == before
        assert store.has_execution_observation_fault()
        assert store.fills() == []
    finally:
        store.close()


@pytest.mark.parametrize('fault', ['hash', 'index', 'binding', 'order', 'trade'])
def test_inspector_refuses_corrupt_or_missing_retained_evidence(tmp_path, fault):
    from tradebot.execution.scan_receipts import inspect_scan_receipt

    path = tmp_path / 'state.sqlite'
    store = Store(path)
    try:
        raw = scan()
        # Give the scan one real execution so trade-index integrity is exercised.
        order = raw['terminal_executions'][0]['order']
        order.update(status='FILLED', filled_qty='1', quote_qty='10')
        raw['histories']['BTC/USDT']['orders'][0].update(order)
        raw['terminal_executions'][0]['trades'] = [
            {'venue': 'binance', 'symbol': 'BTC/USDT', 'order_id': '42', 'trade_id': '99',
             'qty': '1', 'quote_qty': '10', 'price': '10', 'commission': '.01',
             'commission_asset': 'BNB', 'time_ms': '10000'}]
        raw['trade_count'] = 1
        raw['retained_history_movements'] = reconstruct_movements(raw['terminal_executions'])
        receipt = retain_scan_receipt(store, raw, account_scope='test-account')
        if fault == 'hash':
            store._exec("UPDATE recovery_scan_receipts SET payload=payload || ' '")
        elif fault == 'index':
            store._exec("UPDATE recovery_scan_receipts SET mode='live'")
        elif fault == 'binding':
            store._exec('DELETE FROM recovery_account_bindings')
        elif fault == 'order':
            store._exec('DELETE FROM recovery_order_evidence')
        else:
            store._exec('DELETE FROM recovery_trade_evidence')
        with pytest.raises(ReconciliationError):
            inspect_scan_receipt(path, digest=receipt['digest'])
    finally:
        store.close()


def test_inspector_never_creates_missing_database(tmp_path):
    from tradebot.execution.scan_receipts import inspect_scan_receipt

    path = tmp_path / 'missing.sqlite'
    with pytest.raises(ReconciliationError):
        inspect_scan_receipt(path, digest='a' * 64)
    assert not path.exists()


@pytest.mark.parametrize('digest', ['', 'A' * 64, '../state.sqlite', '0' * 65])
def test_inspector_rejects_malformed_digest_before_open(tmp_path, digest):
    from tradebot.execution.scan_receipts import inspect_scan_receipt

    path = tmp_path / 'missing.sqlite'
    with pytest.raises(ReconciliationError, match='digest'):
        inspect_scan_receipt(path, digest=digest)
    assert not path.exists()
