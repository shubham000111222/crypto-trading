"""Private inventory contract tests; no live account or reconciliation authority."""
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tradebot.core.clock import Clock
from tradebot.execution.account_inventory import collect_account_inventory
from tradebot.execution.order_reconciliation import ReconciliationError


def exchange():
    account = {'uid': 12345, 'accountType': 'SPOT', 'balances': [
        {'asset': 'BTC', 'free': '.4', 'locked': '.6'},
        {'asset': 'USDT', 'free': '100', 'locked': '0'}]}
    order = {'symbol': 'BTCUSDT', 'orderId': 42, 'clientOrderId': 'tb-42', 'side': 'SELL',
             'type': 'STOP_LOSS', 'status': 'PARTIALLY_FILLED', 'origQty': '1',
             'executedQty': '.4', 'price': '0', 'stopPrice': '40000'}
    return SimpleNamespace(id='binance', private_get_account=AsyncMock(return_value=account),
                           private_get_openorders=AsyncMock(return_value=[order]))


@pytest.mark.asyncio
async def test_private_inventory_preserves_protection_and_balance_components_without_authority():
    venue = exchange()
    report = await collect_account_inventory(venue, mode='testnet', clock=Clock())
    assert report['account_uid'] == '12345'
    assert report['balances']['BTC'] == {'free': '0.4', 'locked': '0.6', 'total': '1'}
    order = report['open_orders'][0]
    assert order['remaining_qty'] == '0.6'
    assert order['stop_price'] == '40000'
    assert order['side'] == 'SELL'
    assert order['type'] == 'STOP_LOSS'
    assert report['balances_stable'] is report['orders_stable'] is True
    assert report['atomic_snapshot'] is report['account_reconciled'] is report['safe_to_clear_hold'] is False
    venue.private_get_account.assert_awaited_with({})
    venue.private_get_openorders.assert_awaited_with({})
    assert venue.private_get_openorders.await_count == venue.private_get_account.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize('change', ['balance', 'order', 'uid'])
async def test_repeated_inventory_reads_detect_changes(change):
    venue = exchange()
    before = deepcopy(venue.private_get_account.return_value)
    after = deepcopy(before)
    if change == 'balance':
        after['balances'][0]['free'] = '.5'
    elif change == 'uid':
        after['uid'] = 67890
    else:
        first_orders = deepcopy(venue.private_get_openorders.return_value)
        next_orders = deepcopy(first_orders)
        next_orders[0]['stopPrice'] = '41000'
        venue.private_get_openorders.side_effect = [first_orders, next_orders]
    venue.private_get_account.side_effect = [before, after]
    if change == 'uid':
        with pytest.raises(ReconciliationError, match='account changed'):
            await collect_account_inventory(venue, mode='testnet', clock=Clock())
    else:
        report = await collect_account_inventory(venue, mode='testnet', clock=Clock())
        assert report['balances_stable'] is (change != 'balance')
        assert report['orders_stable'] is (change != 'order')
        assert report['safe_to_clear_hold'] is False


@pytest.mark.asyncio
@pytest.mark.parametrize('fault', ['duplicate-asset', 'nan-balance', 'missing-uid', 'duplicate-order',
                                   'duplicate-client', 'negative-filled', 'fully-filled', 'new-filled',
                                   'unknown-type', 'no-trigger', 'trailing', 'bad-side', 'oversized', 'zero-partial'])
async def test_malformed_or_unsupported_private_inventory_refuses(fault):
    venue = exchange()
    account, orders = venue.private_get_account.return_value, venue.private_get_openorders.return_value
    if fault == 'duplicate-asset':
        account['balances'].append(deepcopy(account['balances'][0]))
    elif fault == 'nan-balance':
        account['balances'][0]['free'] = 'NaN'
    elif fault == 'missing-uid':
        del account['uid']
    elif fault == 'duplicate-order':
        orders.append(deepcopy(orders[0]))
    elif fault == 'duplicate-client':
        other = deepcopy(orders[0])
        other['orderId'] = 43
        orders.append(other)
    elif fault == 'negative-filled':
        orders[0]['executedQty'] = '-1'
    elif fault == 'fully-filled':
        orders[0]['executedQty'] = '1'
    elif fault == 'new-filled':
        orders[0]['status'] = 'NEW'
    elif fault == 'zero-partial':
        orders[0]['executedQty'] = '0'
    elif fault == 'unknown-type':
        orders[0]['type'] = 'UNKNOWN'
    elif fault == 'no-trigger':
        del orders[0]['stopPrice']
    elif fault == 'trailing':
        orders[0]['trailingDelta'] = 100
    elif fault == 'bad-side':
        orders[0]['side'] = 'sell'
    else:
        venue.private_get_openorders.return_value = orders * 10000
    with pytest.raises(ValueError):
        await collect_account_inventory(venue, mode='testnet', clock=Clock())


@pytest.mark.asyncio
async def test_canonical_decimal_spelling_and_ordering_do_not_invent_change():
    venue = exchange()
    account_after = deepcopy(venue.private_get_account.return_value)
    account_after['balances'].reverse()
    account_after['balances'][1]['free'] = '0.40000'
    venue.private_get_account.side_effect = [venue.private_get_account.return_value, account_after]
    report = await collect_account_inventory(venue, mode='testnet', clock=Clock())
    assert report['balances_stable'] is True
    assert Decimal(report['balances']['BTC']['total']) == 1


@pytest.mark.asyncio
async def test_later_network_failure_returns_no_partial_report():
    venue = exchange()
    venue.private_get_openorders.side_effect = [venue.private_get_openorders.return_value, OSError('lost')]
    with pytest.raises(OSError):
        await collect_account_inventory(venue, mode='testnet', clock=Clock())
