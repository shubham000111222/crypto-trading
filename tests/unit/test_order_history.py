from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tradebot.execution.order_history import discover_orders
from tradebot.execution.order_reconciliation import ReconciliationError


def exchange(size=1):
    rows = [{'symbol': 'BTCUSDT', 'orderId': i, 'clientOrderId': 'bot-' + str(i), 'side': 'BUY',
             'status': 'FILLED', 'origQty': '1', 'executedQty': '1', 'cummulativeQuoteQty': '10',
             'time': 10000, 'updateTime': 11000} for i in range(size)]

    async def page(params):
        start = params['orderId']
        return rows[start:start + params['limit']]

    return SimpleNamespace(id='binance', markets={'BTC/USDT': {'spot': True, 'id': 'BTCUSDT'}},
                           private_get_allorders=AsyncMock(side_effect=page),
                           private_get_account=AsyncMock(return_value={'uid': 12345, 'accountType': 'SPOT'})), rows


@pytest.mark.asyncio
@pytest.mark.parametrize('size,pages', [(0, 1), (1, 1), (1000, 2), (1001, 2), (10000, 11)])
async def test_discovery_paginates_from_explicit_zero_without_asserting_global_coverage(size, pages):
    venue, _ = exchange(size)
    result = await discover_orders(venue, symbol='BTC/USDT')
    assert len(result['orders']) == size
    assert result['query']['pages'] == pages
    assert result['history_complete'] is result['safe_to_apply'] is result['safe_to_clear_hold'] is False
    assert venue.private_get_account.await_count == 2
    cursors = [c.args[0]['orderId'] for c in venue.private_get_allorders.await_args_list]
    assert cursors == list(range(0, pages * 1000, 1000))


@pytest.mark.asyncio
async def test_explicit_resume_cursor_is_not_described_as_complete_history():
    venue, _ = exchange(10)
    result = await discover_orders(venue, symbol='BTC/USDT', from_order_id='5')
    assert result['orders'][0]['order_id'] == '5'
    assert len(result['orders']) == 5
    assert result['query']['from_order_id'] == '5'
    assert result['history_complete'] is False


@pytest.mark.asyncio
@pytest.mark.parametrize('fault', ['symbol', 'unknown-status', 'missing-client', 'negative-quote', 'partial-zero',
                                   'filled-short', 'backward-time', 'duplicate', 'wrong-account', 'budget'])
async def test_malformed_incomplete_or_changed_account_discovery_refuses(fault):
    venue, rows = exchange(10001 if fault == 'budget' else 1)
    if fault == 'symbol':
        rows[0]['symbol'] = 'ETHUSDT'
    elif fault == 'unknown-status':
        rows[0]['status'] = 'UNKNOWN'
    elif fault == 'missing-client':
        rows[0]['clientOrderId'] = ''
    elif fault == 'negative-quote':
        rows[0]['cummulativeQuoteQty'] = '-1'
    elif fault == 'partial-zero':
        rows[0].update(status='PARTIALLY_FILLED', executedQty='0', cummulativeQuoteQty='0')
    elif fault == 'filled-short':
        rows[0]['executedQty'] = '.5'
    elif fault == 'backward-time':
        rows[0]['updateTime'] = 9000
    elif fault == 'duplicate':
        rows.append(deepcopy(rows[0]))
    elif fault == 'wrong-account':
        venue.private_get_account.side_effect = [{'uid': 12345, 'accountType': 'SPOT'},
                                                 {'uid': 67890, 'accountType': 'SPOT'}]
    with pytest.raises(ValueError):
        await discover_orders(venue, symbol='BTC/USDT')


@pytest.mark.asyncio
async def test_later_transport_failure_returns_no_partial_discovery():
    venue, rows = exchange(1000)
    venue.private_get_allorders.side_effect = [rows, OSError('lost connection')]
    with pytest.raises(OSError):
        await discover_orders(venue, symbol='BTC/USDT')


@pytest.mark.asyncio
async def test_duplicate_client_ids_on_distinct_historical_orders_are_not_merged():
    venue, rows = exchange(2)
    rows[1]['clientOrderId'] = rows[0]['clientOrderId']
    result = await discover_orders(venue, symbol='BTC/USDT')
    assert len(result['orders']) == 2
    assert result['orders'][0]['order_id'] != result['orders'][1]['order_id']


@pytest.mark.asyncio
async def test_unsupported_venue_refuses_without_private_queries():
    venue, _ = exchange()
    venue.id = 'unknown'
    with pytest.raises(ReconciliationError):
        await discover_orders(venue, symbol='BTC/USDT')
    venue.private_get_account.assert_not_awaited()
