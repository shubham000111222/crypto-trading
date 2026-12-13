import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal

import pytest
from test_execution_cashflow import evidence

from tradebot.core.store import Store
from tradebot.execution.economic_journal import journal_executions
from tradebot.execution.order_reconciliation import ReconciliationError


def rows(store):
    with store.transaction() as conn:
        return conn.execute('SELECT * FROM economic_journal').fetchall()


def test_retry_after_reopen_deduplicates_actual_trade_identity(tmp_path):
    path = tmp_path / 'journal.db'
    store = Store(path)
    result = journal_executions(store, [evidence()])
    assert result['new_trades'] == 1
    assert result['live_ledger_applied'] is result['safe_to_clear_hold'] is False
    store.close()
    store = Store(path)
    assert journal_executions(store, [evidence()])['new_trades'] == 0
    assert len(rows(store)) == 1
    store.close()


@pytest.mark.parametrize('asset', ['BNB', 'BTC', 'USDT'])
def test_asset_commissions_not_converted_to_modeled_quote_fee(asset):
    store = Store()
    journal_executions(store, [evidence(fee_asset=asset)])
    delta = {k: Decimal(v) for k, v in json.loads(rows(store)[0]['movements']).items()}
    expected = {'BTC': Decimal(1), 'USDT': Decimal(-10), asset: Decimal(0)}
    expected['BTC'] = Decimal(1)
    expected['USDT'] = Decimal(-10)
    expected[asset] -= Decimal('.01')
    assert delta == expected


def test_late_conflict_rolls_back_earlier_new_trade_in_batch():
    store = Store()
    journal_executions(store, [evidence()])
    correction = evidence(fee='.02')
    with pytest.raises(ReconciliationError, match='conflicts'):
        journal_executions(store, [evidence(oid='43', tid='100'), correction])
    assert len(rows(store)) == 1
    assert journal_executions(store, [evidence(oid='43', tid='100')])['new_trades'] == 1


def test_equivalent_decimal_representation_is_idempotent():
    store = Store()
    original = evidence()
    journal_executions(store, [original])
    changed = deepcopy(original)
    changed['trades'][0]['commission'] = '.0100'
    assert journal_executions(store, [changed])['duplicate_trades'] == 1


def test_two_connections_cannot_apply_same_trade_twice(tmp_path):
    path = tmp_path / 'journal.db'
    stores = [Store(path), Store(path)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda store: journal_executions(store, [evidence()]), stores))
    assert sum(result['new_trades'] for result in results) == 1
    assert len(rows(stores[0])) == 1
    for store in stores:
        store.close()


def test_environment_and_uid_are_separate_economic_scopes():
    store = Store()
    for mode, uid in [('live', '12345'), ('testnet', '12345'), ('testnet', '67890')]:
        raw = evidence()
        raw.update(mode=mode, account_uid=uid)
        assert journal_executions(store, [raw])['new_trades'] == 1
    assert len(rows(store)) == 3


@pytest.mark.parametrize('when,expected', [('during-insert', 0), ('after-commit', 1)])
def test_process_exit_never_retains_partial_trade_economics(tmp_path, when, expected):
    import os
    import subprocess
    import sys

    path = tmp_path / 'crash.db'
    raw = json.dumps(evidence())
    script = '''
import json, os, sys
from tradebot.core.store import Store
from tradebot.execution.economic_journal import journal_executions
store = Store(sys.argv[1])
if sys.argv[2] == 'during-insert':
    with store.transaction() as conn:
        conn.create_function('crash_now', 0, lambda: os._exit(73))
        conn.execute('CREATE TEMP TRIGGER crash BEFORE INSERT ON economic_journal BEGIN SELECT crash_now(); END')
journal_executions(store, [json.loads(sys.argv[3])])
os._exit(73)
'''
    result = subprocess.run([sys.executable, '-c', script, str(path), when, raw],
                            env=os.environ.copy(), timeout=15)
    assert result.returncode == 73
    store = Store(path)
    assert len(rows(store)) == expected
    assert journal_executions(store, [evidence()])['new_trades'] == 1 - expected
    assert len(rows(store)) == 1
    store.close()


@pytest.mark.parametrize('batch', [False, True])
def test_retention_and_journal_commit_together_and_deduplicate(batch):
    from tradebot.execution.evidence_registry import retain_execution_batch, retain_execution_evidence

    store = Store()
    fn = retain_execution_batch if batch else retain_execution_evidence
    reports = [evidence()] if batch else evidence()
    result = fn(store, reports, mode='testnet', account_scope='primary')
    assert result['journal_new_trades'] == 1
    assert len(rows(store)) == 1
    assert fn(store, reports, mode='testnet', account_scope='primary')['journal_new_trades'] == 0
    assert store.count_events('execution_evidence_retained') == 1


@pytest.mark.parametrize('batch', [False, True])
def test_journal_conflict_rolls_back_retention_bindings_and_audit(batch):
    from tradebot.execution.evidence_registry import retain_execution_batch, retain_execution_evidence

    store = Store()
    journal_executions(store, [evidence(fee='.02')])
    fn = retain_execution_batch if batch else retain_execution_evidence
    reports = [evidence()] if batch else evidence()
    with pytest.raises(ReconciliationError, match='conflicts'):
        fn(store, reports, mode='testnet', account_scope='primary')
    with store.transaction() as conn:
        for table in ['recovery_account_bindings', 'recovery_order_evidence', 'recovery_trade_evidence']:
            assert conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0
    assert store.count_events('execution_evidence_retained') == 0
    assert store.count_events('recovery_account_bound') == 0
    assert len(rows(store)) == 1


def test_retention_audit_failure_rolls_back_new_shadow_journal(monkeypatch):
    from tradebot.execution.evidence_registry import retain_execution_batch

    store = Store()
    original = store.log_event

    def audit(kind, *args, **kwargs):
        if kind == 'execution_evidence_batch_retained':
            raise RuntimeError('audit failed after journal insert')
        return original(kind, *args, **kwargs)

    monkeypatch.setattr(store, 'log_event', audit)
    with pytest.raises(RuntimeError, match='audit failed'):
        retain_execution_batch(store, [evidence()], mode='testnet', account_scope='primary')
    assert rows(store) == []
    assert store.count_events('execution_evidence_retained') == 0


def test_legacy_retained_evidence_gets_journal_on_explicit_reretention():
    from tradebot.execution.evidence_registry import retain_execution_evidence

    store = Store()
    retain_execution_evidence(store, evidence(), mode='testnet', account_scope='primary')
    with store.transaction() as conn:
        conn.execute('DELETE FROM economic_journal')  # Model pre-journal retained state.
    result = retain_execution_evidence(store, evidence(), mode='testnet', account_scope='primary')
    assert result['new_order'] is False
    assert result['journal_new_trades'] == 1
    assert store.count_events('execution_evidence_retained') == 1


def test_replay_rebuilds_multiasset_movements_and_stable_digest_after_restart(tmp_path):
    from tradebot.execution.economic_journal import replay_journal

    path = tmp_path / 'state.db'
    store = Store(path)
    journal_executions(store, [evidence(), evidence('SELL', fee_asset='BTC', oid='43', tid='100')])
    first = replay_journal(path, mode='testnet', account_uid='12345')
    assert {k: Decimal(v) for k, v in first['asset_movements'].items()} == {
        'BTC': Decimal('-.01'), 'BNB': Decimal('-.01'), 'USDT': Decimal(0)}
    assert first['local_consistency_checked'] is True
    assert first['history_complete'] is first['safe_to_clear_hold'] is first['live_ledger_applied'] is False
    store.close()
    assert replay_journal(path, mode='testnet', account_uid='12345') == first
    assert replay_journal(path, mode='live', account_uid='12345')['trade_count'] == 0
    assert replay_journal(path, mode='testnet', account_uid='67890')['digest'] != first['digest']


@pytest.mark.parametrize('fault', ['delta', 'identity', 'json', 'side', 'fee', 'extra'])
def test_replay_refuses_corrupt_payload_or_projection_without_modification(tmp_path, fault):
    from tradebot.execution.economic_journal import replay_journal

    path = tmp_path / 'state.db'
    store = Store(path)
    journal_executions(store, [evidence()])
    with store.transaction() as conn:
        if fault == 'delta':
            conn.execute("UPDATE economic_journal SET movements='{}'")
        elif fault == 'identity':
            conn.execute("UPDATE economic_journal SET trade_id='123'")
        elif fault == 'json':
            conn.execute("UPDATE economic_journal SET payload='invalid'")
        else:
            payload = json.loads(
                conn.execute('SELECT payload FROM economic_journal').fetchone()[0])
            if fault == 'side':
                payload['side'] = 'bad'
            elif fault == 'fee':
                payload['trade']['commission'] = '-1'
            else:
                payload['authority'] = True
            conn.execute('UPDATE economic_journal SET payload=?', (json.dumps(payload),))
    before = [tuple(row) for row in rows(store)]
    with pytest.raises(ReconciliationError):
        replay_journal(path, mode='testnet', account_uid='12345')
    assert [tuple(row) for row in rows(store)] == before


def test_replay_missing_database_does_not_create_it(tmp_path):
    from tradebot.execution.economic_journal import replay_journal

    path = tmp_path / 'missing.db'
    with pytest.raises(ReconciliationError):
        replay_journal(path, mode='testnet', account_uid='12345')
    assert not path.exists()


def test_replay_crosschecks_retained_evidence_in_same_snapshot(tmp_path):
    from tradebot.execution.economic_journal import replay_journal
    from tradebot.execution.evidence_registry import retain_execution_evidence

    path = tmp_path / 'state.db'
    store = Store(path)
    retain_execution_evidence(store, evidence(), mode='testnet', account_scope='primary')
    result = replay_journal(path, mode='testnet', account_uid='12345', compare_evidence=True)
    assert result['retained_evidence_checked'] is True
    assert result['safe_to_clear_hold'] is False
    assert result['trade_count'] == 1


@pytest.mark.parametrize('fault', ['missing-journal', 'missing-order', 'missing-index', 'extra-journal',
                                  'attribution', 'index-payload', 'order-key'])
def test_evidence_crosscheck_refuses_incomplete_or_conflicting_representations(tmp_path, fault):
    from tradebot.execution.economic_journal import replay_journal
    from tradebot.execution.evidence_registry import retain_execution_evidence

    path = tmp_path / 'state.db'
    store = Store(path)
    retain_execution_evidence(store, evidence(), mode='testnet', account_scope='primary')
    if fault == 'extra-journal':
        journal_executions(store, [evidence(oid='43', tid='100')])
    else:
        with store.transaction() as conn:
            if fault == 'missing-journal':
                conn.execute('DELETE FROM economic_journal')
            elif fault == 'missing-order':
                conn.execute('DELETE FROM recovery_order_evidence')
            elif fault == 'missing-index':
                conn.execute('DELETE FROM recovery_trade_evidence')
            elif fault == 'order-key':
                conn.execute("UPDATE recovery_order_evidence SET order_id='123'")
            elif fault == 'index-payload':
                conn.execute("UPDATE recovery_trade_evidence SET payload='{}'")
            else:
                payload = json.loads(conn.execute('SELECT payload FROM economic_journal').fetchone()[0])
                payload['client_order_id'] = 'different'
                conn.execute('UPDATE economic_journal SET payload=?', (json.dumps(payload),))
    with pytest.raises(ReconciliationError):
        replay_journal(path, mode='testnet', account_uid='12345', compare_evidence=True)
