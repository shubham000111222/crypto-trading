"""Retained economic identities are not applied fills or reset authority."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal

import pytest

from tradebot.core.store import Store
from tradebot.execution.evidence_registry import retain_execution_evidence
from tradebot.execution.order_reconciliation import ReconciliationError


def report():
    return {'account_uid': '12345', 'account_identity_source': 'binance_private_account', 'totals_match': True, 'safe_to_replay': False, 'safe_to_clear_hold': False,
            'account_reconciled': False,
            'order': {'order_id': '42', 'symbol': 'BTC/USDT', 'client_order_id': 'tb-42',
                      'status': 'FILLED', 'side': 'SELL', 'qty': '1', 'filled_qty': '1', 'quote_qty': '10'},
            'trades': [{'venue': 'binance', 'symbol': 'BTC/USDT', 'trade_id': '99', 'order_id': '42',
                        'qty': '1', 'quote_qty': '10', 'price': '10', 'commission': '.01',
                        'commission_asset': 'BNB', 'time_ms': '10000'}]}


def retain(store, payload=None, **kwargs):
    return retain_execution_evidence(store, payload or report(), mode='testnet', account_scope='account-a', **kwargs)


def count(store, table):
    # Table names are constants in these tests, not untrusted inputs.
    return store._query(f'SELECT COUNT(*) AS n FROM {table}')[0]['n']


def test_restart_deduplicates_same_economic_trade_without_accounting_or_hold_mutation(tmp_path):
    path = tmp_path / 'state.sqlite'
    store = Store(path)
    store.latch_execution_observation_fault('existing-fault')
    assert retain(store)['new_order'] is True
    store.close()
    reopened = Store(path)
    try:
        result = retain(reopened)
        assert result['new_order'] is False
        assert result['safe_to_replay'] is result['safe_to_clear_hold'] is False
        assert count(reopened, 'recovery_trade_evidence') == 1
        assert count(reopened, 'recovery_order_evidence') == 1
        assert count(reopened, 'fills') == count(reopened, 'positions') == 0
        assert reopened.has_execution_observation_fault()
        assert len(reopened.events(kinds=['execution_evidence_retained'])) == 1
    finally:
        reopened.close()


def test_equivalent_decimal_spelling_and_trade_order_are_idempotent(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        raw = report()
        raw['trades'][0].update(qty='.4', quote_qty='4', commission='.004')
        second = deepcopy(raw['trades'][0])
        second.update(trade_id='100', qty='.6', quote_qty='6', commission='.006')
        raw['trades'].append(second)
        retain(store, raw)
        raw['order']['qty'] = '1.000'
        raw['trades'].reverse()
        raw['trades'][0]['price'] = '10.0000'
        assert retain(store, raw)['new_order'] is False
        assert count(store, 'recovery_trade_evidence') == 2
    finally:
        store.close()


@pytest.mark.parametrize('field,value', [('commission', '.02'), ('commission_asset', 'BTC'),
                                        ('price', '11'), ('time_ms', '10001')])
def test_changed_economic_trade_is_never_overwritten(tmp_path, field, value):
    store = Store(tmp_path / 'state.sqlite')
    try:
        retain(store)
        changed = report()
        changed['trades'][0][field] = value
        with pytest.raises(ReconciliationError, match='conflicting'):
            retain(store, changed)
        assert count(store, 'recovery_trade_evidence') == 1
        assert len(store.events(kinds=['execution_evidence_retained'])) == 1
    finally:
        store.close()


def test_trade_reuse_across_different_orders_rolls_back_earlier_inserts(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        retain(store)
        changed = report()
        changed['order'].update(order_id='43', qty='2', filled_qty='2', quote_qty='20')
        changed['trades'][0]['order_id'] = '43'
        earlier = deepcopy(changed['trades'][0])
        earlier['trade_id'] = '98'
        changed['trades'].insert(0, earlier)
        with pytest.raises(ReconciliationError, match='economic trade identity'):
            retain(store, changed)
        assert count(store, 'recovery_trade_evidence') == 1
        assert count(store, 'recovery_order_evidence') == 1
    finally:
        store.close()


def test_audit_failure_rolls_back_all_evidence(tmp_path, monkeypatch):
    store = Store(tmp_path / 'state.sqlite')

    def fail(*args, **kwargs):
        raise OSError('audit failed')

    monkeypatch.setattr(store, 'log_event', fail)
    try:
        with pytest.raises(OSError, match='audit failed'):
            retain(store)
        assert count(store, 'recovery_trade_evidence') == count(store, 'recovery_order_evidence') == 0
    finally:
        store.close()


def test_two_connections_racing_retain_exactly_once(tmp_path):
    path = tmp_path / 'state.sqlite'
    one, two = Store(path), Store(path)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(retain, [one, two]))
        assert sum(result['new_order'] for result in results) == 1
        assert count(one, 'recovery_trade_evidence') == 1
        assert len(one.events(kinds=['execution_evidence_retained'])) == 1
    finally:
        one.close()
        two.close()


@pytest.mark.parametrize('scope,mode', [('', 'live'), ('api/key', 'live'), ('account-a', 'paper')])
def test_explicit_scope_and_mode_required(tmp_path, scope, mode):
    store = Store(tmp_path / 'state.sqlite')
    try:
        with pytest.raises(ReconciliationError):
            retain_execution_evidence(store, report(), account_scope=scope, mode=mode)
        assert count(store, 'recovery_trade_evidence') == 0
    finally:
        store.close()


def test_accounts_and_modes_are_separate_namespaces(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        for mode, scope in [('live', 'a'), ('testnet', 'a'), ('testnet', 'b')]:
            raw = report()
            raw['account_uid'] = '67890' if scope == 'b' else '12345'
            retain_execution_evidence(store, raw, mode=mode, account_scope=scope)
        assert count(store, 'recovery_trade_evidence') == 3
    finally:
        store.close()


@pytest.mark.parametrize('fault', ['authority', 'totals', 'duplicate', 'missing', 'nonfinite'])
def test_untrusted_report_cannot_bypass_validation(tmp_path, fault):
    store = Store(tmp_path / 'state.sqlite')
    raw = report()
    if fault == 'authority':
        raw['safe_to_replay'] = True
    elif fault == 'totals':
        raw['trades'][0]['qty'] = '.5'
    elif fault == 'duplicate':
        raw['trades'].append(deepcopy(raw['trades'][0]))
    elif fault == 'missing':
        del raw['trades'][0]['commission_asset']
    else:
        raw['trades'][0]['qty'] = str(Decimal('NaN'))
    try:
        with pytest.raises(ValueError):
            retain(store, raw)
        assert count(store, 'recovery_trade_evidence') == 0
    finally:
        store.close()


def test_different_aliases_for_same_uid_cannot_duplicate_or_evade_conflicts(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        retain(store)
        second = retain_execution_evidence(store, report(), mode='testnet', account_scope='alias-b')
        assert second['new_order'] is False
        assert count(store, 'recovery_trade_evidence') == 1
        conflict = report()
        conflict['trades'][0]['commission'] = '.02'
        with pytest.raises(ReconciliationError, match='conflicting'):
            retain_execution_evidence(store, conflict, mode='testnet', account_scope='alias-c')
        assert count(store, 'recovery_account_bindings') == 2  # failed alias-c binding rolled back
    finally:
        store.close()


def test_restart_rejects_reuse_of_account_label_for_other_uid(tmp_path):
    path = tmp_path / 'state.sqlite'
    store = Store(path)
    retain(store)
    store.close()
    store = Store(path)
    try:
        switched = report()
        switched['account_uid'] = '67890'
        with pytest.raises(ReconciliationError, match='different private UID'):
            retain(store, switched)
        assert count(store, 'recovery_trade_evidence') == 1
        assert len(store.events(kinds=['recovery_account_bound'])) == 1
    finally:
        store.close()


@pytest.mark.parametrize('uid,source', [(None, 'binance_private_account'), ('0', 'binance_private_account'),
                                      ('12345', 'operator-label'), (True, 'binance_private_account')])
def test_report_without_private_uid_source_cannot_enter_registry(tmp_path, uid, source):
    store = Store(tmp_path / 'state.sqlite')
    try:
        raw = report()
        raw.update(account_uid=uid, account_identity_source=source)
        with pytest.raises(ReconciliationError):
            retain(store, raw)
        assert count(store, 'recovery_account_bindings') == 0
        assert count(store, 'recovery_trade_evidence') == 0
    finally:
        store.close()


def test_legacy_unbound_evidence_is_not_silently_adopted(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        with store.transaction() as conn:
            conn.execute('INSERT INTO recovery_order_evidence VALUES (?,?,?,?,?,?)',
                         ('binance', 'testnet', 'account-a', 'BTC/USDT', '42', 'legacy-unbound'))
        retain(store)
        assert count(store, 'recovery_order_evidence') == 2
        legacy = store._query("SELECT payload FROM recovery_order_evidence WHERE account_scope='account-a'")
        assert legacy[0]['payload'] == 'legacy-unbound'
        assert count(store, 'fills') == 0
    finally:
        store.close()


def test_registry_retains_and_deduplicates_more_than_one_page(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    raw = report()
    size = 1001
    raw['order'].update(qty=str(size), filled_qty=str(size), quote_qty=str(size * 10))
    template = raw['trades'][0]
    raw['trades'] = [dict(template, trade_id=str(i)) for i in range(size)]
    try:
        assert retain(store, raw)['new_order'] is True
        assert retain(store, raw)['new_order'] is False
        assert count(store, 'recovery_trade_evidence') == size
    finally:
        store.close()


def test_atomic_batch_retains_all_orders_and_deduplicates_on_restart(tmp_path):
    from tradebot.execution.evidence_registry import retain_execution_batch

    path = tmp_path / 'state.sqlite'
    one, two = report(), report()
    two['order']['order_id'] = two['trades'][0]['order_id'] = '43'
    two['trades'][0]['trade_id'] = '100'
    store = Store(path)
    try:
        result = retain_execution_batch(store, [one, two], mode='testnet', account_scope='batch-a')
        assert result['new_orders'] == 2
        assert result['safe_to_replay'] is False
        assert count(store, 'recovery_trade_evidence') == 2
        assert count(store, 'fills') == count(store, 'positions') == 0
    finally:
        store.close()
    store = Store(path)
    try:
        result = retain_execution_batch(store, [one, two], mode='testnet', account_scope='batch-a')
        assert result['new_orders'] == 0
        assert count(store, 'recovery_trade_evidence') == 2
    finally:
        store.close()


@pytest.mark.parametrize('fault', ['last-report', 'cross-order-trade', 'mixed-uid', 'mixed-mode', 'audit'])
def test_failed_batch_retains_no_earlier_evidence_binding_or_audit(tmp_path, monkeypatch, fault):
    from tradebot.execution.evidence_registry import retain_execution_batch

    store = Store(tmp_path / 'state.sqlite')
    one, two = report(), report()
    two['order']['order_id'] = two['trades'][0]['order_id'] = '43'
    if fault == 'last-report':
        two['trades'][0]['qty'] = '.5'
    elif fault == 'mixed-uid':
        two['account_uid'] = '67890'
    elif fault == 'mixed-mode':
        two['mode'] = 'live'
    elif fault == 'audit':
        original = store.log_event

        def fail_batch(kind, *args, **kwargs):
            if kind == 'execution_evidence_batch_retained':
                raise OSError('final audit failed')
            return original(kind, *args, **kwargs)

        monkeypatch.setattr(store, 'log_event', fail_batch)
    try:
        with pytest.raises((ValueError, OSError)):
            retain_execution_batch(store, [one, two], mode='testnet', account_scope='batch-a')
        assert count(store, 'recovery_account_bindings') == 0
        assert count(store, 'recovery_order_evidence') == count(store, 'recovery_trade_evidence') == 0
        assert store.events() == []
    finally:
        store.close()


@pytest.mark.parametrize('size', [0, 101])
def test_empty_or_oversized_batch_refuses(tmp_path, size):
    from tradebot.execution.evidence_registry import retain_execution_batch

    store = Store(tmp_path / 'state.sqlite')
    try:
        with pytest.raises(ReconciliationError):
            retain_execution_batch(store, [report()] * size, mode='testnet', account_scope='batch-a')
        assert count(store, 'recovery_account_bindings') == 0
    finally:
        store.close()


def test_two_batch_connections_commit_economic_evidence_exactly_once(tmp_path):
    from tradebot.execution.evidence_registry import retain_execution_batch

    path = tmp_path / 'state.sqlite'
    one, two = Store(path), Store(path)
    try:
        def retain_batch(store):
            return retain_execution_batch(store, [report()], mode='testnet', account_scope='batch-a')

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(retain_batch, [one, two]))
        assert sum(result['new_orders'] for result in results) == 1
        assert count(one, 'recovery_trade_evidence') == 1
        assert len(one.events(kinds=['execution_evidence_retained'])) == 1
    finally:
        one.close()
        two.close()


def test_failed_batch_preserves_prior_evidence_and_existing_holds(tmp_path):
    from tradebot.execution.evidence_registry import retain_execution_batch

    store = Store(tmp_path / 'state.sqlite')
    try:
        retain(store)
        store.latch_execution_observation_fault('unresolved')
        before = len(store.events(limit=1000))
        added, conflict = report(), report()
        added['order']['order_id'] = added['trades'][0]['order_id'] = '43'
        added['trades'][0]['trade_id'] = '100'
        conflict['trades'][0]['commission'] = '.02'
        with pytest.raises(ReconciliationError, match='conflicting'):
            retain_execution_batch(store, [added, conflict], mode='testnet', account_scope='batch-alias')
        assert count(store, 'recovery_trade_evidence') == count(store, 'recovery_order_evidence') == 1
        assert count(store, 'recovery_account_bindings') == 1
        assert store.has_execution_observation_fault()
        assert len(store.events(limit=1000)) == before
    finally:
        store.close()
