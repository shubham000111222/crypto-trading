from copy import deepcopy
from decimal import Decimal

import pytest

from tradebot.execution.cashflow import compare_movements, reconstruct_movements
from tradebot.execution.order_reconciliation import ReconciliationError


def evidence(side='BUY', fee_asset='BNB', fee='.01', oid='42', tid='99'):
    return {'mode': 'testnet', 'account_uid': '12345', 'account_identity_source': 'binance_private_account',
            'totals_match': True, 'safe_to_replay': False, 'safe_to_clear_hold': False, 'account_reconciled': False,
            'order': {'order_id': oid, 'symbol': 'BTC/USDT', 'client_order_id': 'tb-' + oid, 'status': 'FILLED',
                      'side': side, 'qty': '1', 'filled_qty': '1', 'quote_qty': '10'},
            'trades': [{'venue': 'binance', 'symbol': 'BTC/USDT', 'order_id': oid, 'trade_id': tid, 'qty': '1',
                        'quote_qty': '10', 'price': '10', 'commission': fee, 'commission_asset': fee_asset,
                        'time_ms': '10000'}]}


@pytest.mark.parametrize('side,asset,expected', [
    ('BUY', 'BNB', {'BTC': '1', 'USDT': '-10', 'BNB': '-0.01'}),
    ('SELL', 'BNB', {'BTC': '-1', 'USDT': '10', 'BNB': '-0.01'}),
    ('BUY', 'BTC', {'BTC': '.99', 'USDT': '-10'}),
    ('SELL', 'BTC', {'BTC': '-1.01', 'USDT': '10'}),
    ('BUY', 'USDT', {'BTC': '1', 'USDT': '-10.01'}),
    ('SELL', 'USDT', {'BTC': '-1', 'USDT': '9.99'}),
])
def test_cash_reconstruction_keeps_commission_in_its_actual_currency(side, asset, expected):
    result = reconstruct_movements([evidence(side, asset)])
    assert {k: Decimal(v) for k, v in result['asset_movements'].items()} == {k: Decimal(v) for k, v in expected.items()}
    assert Decimal(result['commissions'][asset]) == Decimal('.01')
    assert result['history_complete'] is result['safe_to_apply'] is result['safe_to_clear_hold'] is False


def test_repeated_economic_evidence_does_not_double_count_assets_or_fees():
    raw = evidence()
    same = deepcopy(raw)
    same['trades'][0]['commission'] = '.0100'
    result = reconstruct_movements([raw, same])
    assert result['trade_count'] == result['order_count'] == 1
    assert Decimal(result['asset_movements']['BTC']) == 1
    assert Decimal(result['commissions']['BNB']) == Decimal('.01')


def test_buy_sell_round_trip_keeps_both_actual_fees():
    result = reconstruct_movements([evidence(), evidence('SELL', oid='43', tid='100')])
    assert Decimal(result['asset_movements']['BTC']) == Decimal(result['asset_movements']['USDT']) == 0
    assert Decimal(result['asset_movements']['BNB']) == Decimal('-.02')


@pytest.mark.parametrize('fault', ['fee-correction', 'reassigned-trade', 'account', 'mode', 'missing-mode'])
def test_conflicts_and_mixed_accounts_or_environments_refuse(fault):
    first, second = evidence(), evidence()
    if fault == 'fee-correction':
        second['trades'][0]['commission'] = '.02'
    elif fault == 'reassigned-trade':
        second['order']['order_id'] = second['trades'][0]['order_id'] = '43'
    elif fault == 'account':
        second['account_uid'] = '67890'
    elif fault == 'mode':
        second['mode'] = 'live'
    else:
        del second['mode']
    with pytest.raises(ReconciliationError):
        reconstruct_movements([first, second])


def test_explicit_baseline_comparison_retains_unexplained_external_movements():
    result = compare_movements([evidence()], opening={'BTC': '0', 'USDT': '100', 'BNB': '1'},
                               closing={'BTC': '1', 'USDT': '95', 'BNB': '.99'})
    assert result['issues'] == [{'asset': 'USDT', 'issue': 'unexplained inventory movement', 'difference': '5'}]
    assert result['comparison_verified'] is False


def test_matching_baseline_comparison_is_not_proof_of_history_completeness():
    result = compare_movements([evidence()], opening={'BTC': '0', 'USDT': '100', 'BNB': '1'},
                               closing={'BTC': '1', 'USDT': '90', 'BNB': '.99'})
    assert result['issues'] == []
    assert result['history_complete'] is result['safe_to_apply'] is False


def test_missing_baseline_asset_is_not_assumed_zero():
    result = compare_movements([evidence()], opening={'USDT': '100'}, closing={'USDT': '90', 'BTC': '1'})
    assert len(result['issues']) == 2
    assert all('unavailable' in issue['issue'] for issue in result['issues'])


def test_negative_projection_refuses_a_clean_comparison():
    result = compare_movements([evidence()], opening={'BTC': '0', 'USDT': '1', 'BNB': '1'},
                               closing={'BTC': '1', 'USDT': '0', 'BNB': '.99'})
    assert any('negative' in row['issue'] for row in result['issues'])


def test_quote_total_not_rounded_price_times_quantity_is_used():
    raw = evidence()
    raw['trades'][0]['price'] = '10.00000001'
    result = reconstruct_movements([raw])
    assert Decimal(result['asset_movements']['USDT']) == -10


def test_retained_reader_reconstructs_one_readonly_snapshot(tmp_path):
    from tradebot.core.store import Store
    from tradebot.execution.cashflow import retained_movements
    from tradebot.execution.evidence_registry import retain_execution_evidence

    path = tmp_path / 'state.sqlite'
    store = Store(path)
    try:
        retain_execution_evidence(store, evidence(), mode='testnet', account_scope='account-a')
        before = store._conn.total_changes
        result = retained_movements(path, mode='testnet', account_uid='12345')
        assert result['trade_count'] == 1
        assert Decimal(result['asset_movements']['BNB']) == Decimal('-.01')
        assert store._conn.total_changes == before
        assert store.fills() == []
    finally:
        store.close()


@pytest.mark.parametrize('fault', ['missing-index', 'orphan-index', 'changed-fee', 'unknown-account', 'mode'])
def test_retained_reader_does_not_trust_incomplete_or_mismatched_registry(tmp_path, fault):
    import json

    from tradebot.core.store import Store
    from tradebot.execution.cashflow import retained_movements
    from tradebot.execution.evidence_registry import retain_execution_evidence

    path = tmp_path / 'state.sqlite'
    store = Store(path)
    try:
        retain_execution_evidence(store, evidence(), mode='testnet', account_scope='account-a')
        if fault == 'missing-index':
            store._exec('DELETE FROM recovery_trade_evidence')
        elif fault == 'orphan-index':
            store._exec('DELETE FROM recovery_order_evidence')
        elif fault == 'changed-fee':
            raw = evidence()['trades'][0]
            raw['commission'] = '.02'
            store._exec('UPDATE recovery_trade_evidence SET payload=?', (json.dumps(raw),))
        with pytest.raises(ReconciliationError):
            retained_movements(path, mode='live' if fault == 'mode' else 'testnet',
                               account_uid='67890' if fault == 'unknown-account' else '12345')
    finally:
        store.close()


def test_retained_reader_does_not_create_absent_database(tmp_path):
    from tradebot.execution.cashflow import retained_movements

    path = tmp_path / 'missing.sqlite'
    with pytest.raises(ReconciliationError):
        retained_movements(path, mode='testnet', account_uid='12345')
    assert not path.exists()
