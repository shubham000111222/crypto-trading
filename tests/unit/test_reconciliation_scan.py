from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tradebot.core.clock import Clock
from tradebot.execution.order_reconciliation import ReconciliationError
from tradebot.execution.reconciliation_scan import scan_reconciliation


@pytest.fixture
def inputs(monkeypatch):
    inventory = {'account_uid': '12345', 'balances_stable': True, 'orders_stable': True,
                 'balances': {'BTC': {'total': '1'}, 'USDT': {'total': '90'}}, 'open_orders': []}
    order = {'symbol': 'BTC/USDT', 'order_id': '42', 'client_order_id': 'tb-42', 'status': 'FILLED',
             'side': 'BUY', 'qty': '1', 'filled_qty': '1', 'quote_qty': '10'}
    history = {'account_uid': '12345', 'orders': [deepcopy(order)]}
    execution = {'account_uid': '12345', 'account_identity_source': 'binance_private_account',
                 'order': deepcopy(order), 'trades': [{'venue': 'binance', 'symbol': 'BTC/USDT', 'order_id': '42',
                     'trade_id': '99', 'qty': '1', 'quote_qty': '10', 'price': '10', 'commission': '.01',
                     'commission_asset': 'BNB', 'time_ms': '10000'}],
                 'totals_match': True, 'safe_to_replay': False, 'safe_to_clear_hold': False, 'account_reconciled': False}
    inv_mock = AsyncMock(side_effect=lambda *a, **kw: deepcopy(inventory))
    hist_mock = AsyncMock(side_effect=lambda *a, **kw: deepcopy(history))
    exec_mock = AsyncMock(side_effect=lambda *a, **kw: deepcopy(execution))
    for name, mock in [('collect_account_inventory', inv_mock), ('discover_orders', hist_mock),
                       ('reconcile_terminal_order', exec_mock)]:
        monkeypatch.setattr('tradebot.execution.reconciliation_scan.' + name, mock)
    venue = SimpleNamespace(markets={'BTC/USDT': {'spot': True, 'id': 'BTCUSDT'}})
    return venue, inventory, history, execution, inv_mock, hist_mock, exec_mock


@pytest.mark.asyncio
async def test_scan_collects_terminal_evidence_and_movements_then_rechecks_history_inventory(inputs):
    venue, _, _, _, inv, hist, exe = inputs
    result = await scan_reconciliation(venue, symbols=['BTC/USDT'], mode='testnet', clock=Clock())
    assert result['order_count'] == result['terminal_order_count'] == result['trade_count'] == 1
    assert result['retained_history_movements']['asset_movements']['BNB'] == '-0.01'
    assert inv.await_count == hist.await_count == 2
    assert exe.await_count == 1
    assert result['history_complete'] is result['account_reconciled'] is result['safe_to_apply'] is result['safe_to_clear_hold'] is False


@pytest.mark.asyncio
@pytest.mark.parametrize('fault', ['unstable-opening', 'wrong-discovery-account', 'wrong-execution-account',
                                   'execution-side', 'execution-amount', 'history-changed', 'closing-account',
                                   'closing-balances', 'closing-orders', 'order-budget', 'terminal-budget', 'trade-budget'])
async def test_scan_refuses_partial_conflicting_or_changing_evidence(inputs, fault):
    venue, inventory, history, execution, inv, hist, _ = inputs
    if fault == 'unstable-opening':
        inventory['balances_stable'] = False
    elif fault == 'wrong-discovery-account':
        history['account_uid'] = '67890'
    elif fault == 'wrong-execution-account':
        execution['account_uid'] = '67890'
    elif fault == 'execution-side':
        execution['order']['side'] = 'SELL'
    elif fault == 'execution-amount':
        execution['order']['quote_qty'] = '9'
    elif fault == 'history-changed':
        changed = deepcopy(history)
        changed['orders'] = []
        hist.side_effect = [history, changed]
    elif fault in {'closing-account', 'closing-balances', 'closing-orders'}:
        changed = deepcopy(inventory)
        if fault == 'closing-account':
            changed['account_uid'] = '67890'
        elif fault == 'closing-balances':
            changed['balances']['BTC']['total'] = '.9'
        else:
            changed['orders_stable'] = False
        inv.side_effect = [inventory, changed]
    elif fault == 'order-budget':
        history['orders'] *= 1001
    elif fault == 'terminal-budget':
        history['orders'] *= 101
    else:
        execution['trades'] *= 5001
    with pytest.raises(ReconciliationError):
        await scan_reconciliation(venue, symbols=['BTC/USDT'], mode='testnet', clock=Clock())


@pytest.mark.asyncio
async def test_active_orders_remain_explicit_not_forced_into_terminal_recovery(inputs):
    venue, _, history, _, _, _, exe = inputs
    history['orders'][0].update(status='NEW', filled_qty='0', quote_qty='0')
    result = await scan_reconciliation(venue, symbols=['BTC/USDT'], mode='testnet', clock=Clock())
    assert len(result['active_orders']) == 1
    assert result['terminal_order_count'] == 0
    assert result['retained_history_movements'] is None
    exe.assert_not_awaited()


@pytest.mark.asyncio
async def test_second_symbol_failure_cannot_return_first_symbol_as_complete_scan(inputs):
    venue, _, history, _, inv, hist, _ = inputs
    venue.markets['ETH/USDT'] = {'spot': True, 'id': 'ETHUSDT'}
    hist.side_effect = [history, OSError('lost')]
    with pytest.raises(OSError):
        await scan_reconciliation(venue, symbols=['BTC/USDT', 'ETH/USDT'], mode='testnet', clock=Clock())
    assert inv.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('symbols', [[], ['BTC/USDT', 'BTC/USDT'], ['UNKNOWN'], ['BTC/USDT'] * 11])
async def test_invalid_symbol_scope_refuses_before_private_reads(inputs, symbols):
    venue, _, _, _, inv, _, _ = inputs
    with pytest.raises(ReconciliationError):
        await scan_reconciliation(venue, symbols=symbols, mode='testnet', clock=Clock())
    inv.assert_not_awaited()


@pytest.mark.asyncio
async def test_two_symbol_success_aggregates_quote_and_commission_without_merging_trade_ids(inputs):
    venue, _, history, execution, _, hist, exe = inputs
    venue.markets['ETH/USDT'] = {'spot': True, 'id': 'ETHUSDT'}

    async def discover(exchange, *, symbol):
        result = deepcopy(history)
        result['orders'][0]['symbol'] = symbol
        return result

    async def collect(exchange, symbol, order_id):
        result = deepcopy(execution)
        result['order']['symbol'] = symbol
        result['trades'][0]['symbol'] = symbol
        return result

    hist.side_effect = discover
    exe.side_effect = collect
    result = await scan_reconciliation(venue, symbols=['BTC/USDT', 'ETH/USDT'], mode='testnet', clock=Clock())
    assert result['terminal_order_count'] == result['trade_count'] == 2
    movements = result['retained_history_movements']['asset_movements']
    assert movements == {'BNB': '-0.02', 'BTC': '1', 'ETH': '1', 'USDT': '-20'}
    assert hist.await_count == 4
