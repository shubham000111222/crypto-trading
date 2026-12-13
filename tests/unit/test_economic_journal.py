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
