"""Offline contract tests, not authenticated exchange acceptance."""
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tradebot.core.models import MarketRules
from tradebot.execution.dust import plan_dust
from tradebot.execution.market_filters import MarketFilterError, check_market_notional
from tradebot.execution.order_reconciliation import ReconciliationError, reconcile_terminal_order


def venue():
    return SimpleNamespace(id='binance', markets={'BTC/USDT': {
        'id': 'BTCUSDT', 'spot': True, 'info': {'filters': [
            {'filterType': 'NOTIONAL', 'minNotional': '5', 'maxNotional': '100',
             'applyMinToMarket': True, 'applyMaxToMarket': True, 'avgPriceMins': 5}
        ]}}}, public_get_avgprice=AsyncMock(return_value={'price': '10', 'mins': 5, 'closeTime': 10000}))


@pytest.mark.asyncio
@pytest.mark.parametrize('qty', ['0.5', '10'])
async def test_market_notional_exact_boundaries(qty):
    exchange = venue()
    report = await check_market_notional(exchange, 'BTC/USDT', Decimal(qty), lambda: 10000)
    assert Decimal(report['estimated_notional']) == Decimal(qty) * 10
    exchange.public_get_avgprice.assert_awaited_once_with({'symbol': 'BTCUSDT'})


@pytest.mark.asyncio
@pytest.mark.parametrize('qty', ['0.49', '10.01'])
async def test_market_notional_outside_bounds(qty):
    with pytest.raises(MarketFilterError, match='outside'):
        await check_market_notional(venue(), 'BTC/USDT', Decimal(qty), lambda: 10000)


@pytest.mark.asyncio
@pytest.mark.parametrize('change', ['stale', 'future', 'window', 'nan', 'unsupported', 'missing', 'flag'])
async def test_market_reference_or_filter_uncertainty_refuses(change):
    exchange = venue()
    raw = exchange.public_get_avgprice.return_value
    if change == 'stale':
        raw['closeTime'] = 4999
    elif change == 'future':
        raw['closeTime'] = 10001
    elif change == 'window':
        raw['mins'] = 1
    elif change == 'nan':
        raw['price'] = 'NaN'
    elif change == 'unsupported':
        exchange.id = 'other'
    elif change == 'missing':
        exchange.markets['BTC/USDT']['info']['filters'] = []
    else:
        exchange.markets['BTC/USDT']['info']['filters'][0]['applyMinToMarket'] = 'true'
    with pytest.raises(MarketFilterError):
        await check_market_notional(exchange, 'BTC/USDT', Decimal(1), lambda: 10000)


def rules():
    return MarketRules(symbol='BTC/USDT', tick_size=Decimal('.01'), lot_step=Decimal('.1'),
                       min_qty=Decimal('.2'), max_qty=Decimal(2), min_notional=Decimal(5),
                       maker_fee=Decimal(0), taker_fee=Decimal(0))


@pytest.mark.parametrize('qty,price,chunk,residual', [('1.05', '10', '1.0', '.05'),
                                                    ('.15', '10', '0', '.15'),
                                                    ('3', '10', '2', '1'),
                                                    ('1', None, '0', '1')])
def test_dust_conserves_all_exposure_and_never_authorizes_writeoff(qty, price, chunk, residual):
    result = plan_dust(Decimal(qty), rules(), Decimal(price) if price else None)
    assert Decimal(result['proposed_chunk']) == Decimal(chunk)
    assert Decimal(result['retained_qty']) == Decimal(residual)
    assert Decimal(result['proposed_chunk']) + Decimal(result['retained_qty']) == Decimal(qty)
    assert result['safe_to_execute'] is result['safe_to_write_off'] is False


def terminal_venue():
    exchange = venue()
    order = {'symbol': 'BTCUSDT', 'orderId': 42, 'clientOrderId': 'bot-42', 'status': 'FILLED',
             'side': 'SELL', 'origQty': '1', 'executedQty': '1', 'cummulativeQuoteQty': '10'}
    trade = {'symbol': 'BTCUSDT', 'orderId': 42, 'id': 99, 'isBuyer': False,
             'qty': '1', 'quoteQty': '10', 'price': '10', 'commission': '.01',
             'commissionAsset': 'BNB', 'time': 10000}
    exchange.private_get_account = AsyncMock(return_value={'uid': 12345, 'accountType': 'SPOT'})
    exchange.private_get_order = AsyncMock(return_value=order)
    exchange.private_get_mytrades = AsyncMock(return_value=[trade])
    return exchange


@pytest.mark.asyncio
async def test_terminal_private_evidence_preserves_economic_trade_id_and_fee_currency():
    exchange = terminal_venue()
    report = await reconcile_terminal_order(exchange, 'BTC/USDT', '42')
    assert report['totals_match'] is True
    assert report['trades'][0]['trade_id'] == '99'
    assert report['trades'][0]['commission_asset'] == 'BNB'
    assert report['safe_to_replay'] is report['safe_to_clear_hold'] is report['account_reconciled'] is False
    assert exchange.private_get_order.await_count == 2
    exchange.private_get_mytrades.assert_awaited_once_with({'symbol': 'BTCUSDT', 'orderId': '42', 'limit': 1000, 'fromId': 0})


@pytest.mark.asyncio
@pytest.mark.parametrize('fault', ['missing-trade', 'duplicate', 'capped', 'wrong-order', 'wrong-side',
                                   'quote', 'nonterminal', 'changed', 'fee', 'symbol'])
async def test_incomplete_or_conflicting_private_execution_evidence_refuses(fault):
    exchange = terminal_venue()
    trades = exchange.private_get_mytrades.return_value
    order = exchange.private_get_order.return_value
    if fault == 'missing-trade':
        trades.clear()
    elif fault == 'duplicate':
        trades.append(deepcopy(trades[0]))
    elif fault == 'capped':
        exchange.private_get_mytrades.return_value = trades * 1000
    elif fault == 'wrong-order':
        trades[0]['orderId'] = 43
    elif fault == 'wrong-side':
        trades[0]['isBuyer'] = True
    elif fault == 'quote':
        trades[0]['quoteQty'] = '9'
    elif fault == 'nonterminal':
        order['status'] = 'NEW'
    elif fault == 'changed':
        after = deepcopy(order)
        after['clientOrderId'] = 'changed'
        exchange.private_get_order.side_effect = [order, after]
    elif fault == 'fee':
        trades[0]['commissionAsset'] = ''
    else:
        trades[0]['symbol'] = 'ETHUSDT'
    with pytest.raises((ReconciliationError, MarketFilterError)):
        await reconcile_terminal_order(exchange, 'BTC/USDT', '42')


@pytest.mark.asyncio
@pytest.mark.parametrize('qty', ['.9', '2.1', '1.05'])
async def test_market_specific_lot_filter_is_not_replaced_by_limit_lot_grid(qty):
    exchange = venue()
    exchange.markets['BTC/USDT']['info']['filters'].append(
        {'filterType': 'MARKET_LOT_SIZE', 'minQty': '1', 'maxQty': '2', 'stepSize': '.1'})
    with pytest.raises(MarketFilterError, match='market lot'):
        await check_market_notional(exchange, 'BTC/USDT', Decimal(qty), lambda: 10000)
    exchange.public_get_avgprice.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('account', [{'accountType': 'SPOT'}, {'uid': True, 'accountType': 'SPOT'},
                                     {'uid': '0', 'accountType': 'SPOT'},
                                     {'uid': '12345', 'accountType': 'MARGIN'}])
async def test_private_account_identity_is_required_before_order_queries(account):
    exchange = terminal_venue()
    exchange.private_get_account.return_value = account
    with pytest.raises(ReconciliationError):
        await reconcile_terminal_order(exchange, 'BTC/USDT', '42')
    exchange.private_get_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_account_switch_during_collection_refuses_even_when_order_totals_match():
    exchange = terminal_venue()
    exchange.private_get_account.side_effect = [
        {'uid': 12345, 'accountType': 'SPOT'}, {'uid': 67890, 'accountType': 'SPOT'}]
    with pytest.raises(ReconciliationError, match='account changed'):
        await reconcile_terminal_order(exchange, 'BTC/USDT', '42')


def paged_terminal_venue(size):
    exchange = terminal_venue()
    exchange.private_get_order.return_value.update(origQty=str(size), executedQty=str(size),
                                                   cummulativeQuoteQty=str(size * 10))
    template = exchange.private_get_mytrades.return_value[0]
    history = [dict(template, id=i) for i in range(size)]

    async def page(params):
        start = params['fromId']
        return history[start:start + params['limit']]

    exchange.private_get_mytrades = AsyncMock(side_effect=page)
    return exchange


@pytest.mark.asyncio
@pytest.mark.parametrize('size,pages', [(1000, 2), (1001, 2), (10000, 11)])
async def test_paginated_history_starts_at_zero_and_finishes_with_no_truncation(size, pages):
    exchange = paged_terminal_venue(size)
    report = await reconcile_terminal_order(exchange, 'BTC/USDT', '42')
    assert len(report['trades']) == size
    assert report['trade_query']['pages'] == pages
    assert report['trade_query']['complete_under_endpoint_contract'] is True
    assert report['safe_to_replay'] is False
    cursors = [call.args[0]['fromId'] for call in exchange.private_get_mytrades.await_args_list]
    assert cursors == list(range(0, pages * 1000, 1000))
    assert exchange.private_get_account.await_count == 2


@pytest.mark.asyncio
async def test_over_row_budget_never_returns_partial_reconciliation():
    exchange = paged_terminal_venue(10001)
    with pytest.raises(ReconciliationError, match='row budget'):
        await reconcile_terminal_order(exchange, 'BTC/USDT', '42')
    assert exchange.private_get_mytrades.await_count == 11
    assert exchange.private_get_order.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('fault', ['repeat', 'reverse', 'oversized', 'network'])
async def test_bad_later_page_cannot_complete_reconciliation(fault):
    exchange = paged_terminal_venue(1001)
    template = terminal_venue().private_get_mytrades.return_value[0]
    first_page = [dict(template, id=i) for i in range(1000)]
    if fault == 'repeat':
        second = [dict(template, id=999)]
    elif fault == 'reverse':
        second = [dict(template, id=1001), dict(template, id=1000)]
    elif fault == 'oversized':
        second = [dict(template, id=i) for i in range(1000, 2001)]
    else:
        second = OSError('connection dropped')
    exchange.private_get_mytrades = AsyncMock(side_effect=[first_page, second])
    with pytest.raises((ReconciliationError, OSError)):
        await reconcile_terminal_order(exchange, 'BTC/USDT', '42')
    assert exchange.private_get_order.await_count == 1
