"""Malformed fills must not partially mutate financial state."""
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from tradebot.core.models import Fill, Side
from tradebot.portfolio.ledger import EntryPlan, Ledger

NOW = datetime(2024, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize('side', [Side.BUY, Side.SELL])
@pytest.mark.parametrize('change', [
    {'qty': Decimal('-1')}, {'qty': Decimal('0')}, {'qty': Decimal('NaN')}, {'qty': True},
    {'price': Decimal('Infinity')}, {'price': Decimal('-1')}, {'price': '100'},
    {'fee': Decimal('-1')}, {'fee': Decimal('NaN')}, {'fee': False},
    {'side': 'SELL'}, {'order_id': ''}, {'strategy': ''}, {'symbol': ''},
    {'ts': NOW.replace(tzinfo=None)},
])
def test_invalid_fill_refuses_without_financial_mutation(side, change):
    ledger = Ledger(Decimal('1000'))
    plan = EntryPlan(symbol='BTC/USDT', strategy='S1', stop=Decimal('90'), target=Decimal('120'))
    opening = Fill(order_id='entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                   price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=NOW)
    ledger.on_fill(opening, plan)
    before = deepcopy(ledger)
    invalid = replace(opening, **({'order_id': 'malformed', 'side': side} | change))
    with pytest.raises(ValueError, match='invalid ledger fill'):
        ledger.on_fill(invalid, plan)
    assert ledger == before


@pytest.mark.parametrize('change', [
    {'symbol': 'ETH/USDT'}, {'strategy': 'different'}, {'stop': Decimal('NaN')},
    {'stop': Decimal('0')}, {'target': Decimal('Infinity')}, {'target': Decimal('80')},
    {'stop': True}, {'atr': Decimal('-1')}, {'atr': Decimal('NaN')}, {'atr': False},
    {'bars_held': True}, {'bars_held': -1}, {'bars_held': '0'},
])
def test_invalid_opening_plan_preserves_cash_and_positions(change):
    ledger = Ledger(Decimal('1000'))
    plan = EntryPlan(symbol='BTC/USDT', strategy='S1', stop=Decimal('90'), target=Decimal('120'))
    fill = Fill(order_id='entry', symbol=plan.symbol, strategy=plan.strategy, side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0.1'), ts=NOW)
    before = deepcopy(ledger)
    with pytest.raises(ValueError, match='invalid ledger entry plan'):
        ledger.on_fill(fill, replace(plan, **change))
    assert ledger == before


@pytest.mark.parametrize('side', [Side.BUY, Side.SELL])
def test_decimal_failure_after_mutation_restores_position_object_and_totals(side, monkeypatch):
    from decimal import InvalidOperation

    ledger = Ledger(Decimal('1000'))
    plan = EntryPlan(symbol='BTC/USDT', strategy='S1', stop=Decimal('90'), target=Decimal('120'))
    opening = Fill(order_id='entry', symbol=plan.symbol, strategy=plan.strategy, side=Side.BUY,
                   price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=NOW)
    ledger.on_fill(opening, plan)
    original = ledger.get(plan.symbol, plan.strategy)
    before = deepcopy(ledger)
    method = '_apply_buy' if side is Side.BUY else '_apply_sell'
    real = getattr(Ledger, method)

    def interrupted(self, fill, argument):
        real(self, fill, argument)
        raise InvalidOperation('injected after accounting mutation')

    monkeypatch.setattr(Ledger, method, interrupted)
    with pytest.raises(InvalidOperation):
        ledger.on_fill(replace(opening, order_id='next', side=side), plan)
    assert ledger == before
    assert ledger.get(plan.symbol, plan.strategy) is original


def test_nontrapping_decimal_overflow_is_rejected_and_rolled_back():
    from decimal import Overflow, localcontext

    ledger = Ledger(Decimal('1000'))
    plan = EntryPlan(symbol='BTC/USDT', strategy='S1', stop=Decimal('90'), target=Decimal('120'))
    fill = Fill(order_id='overflow', symbol=plan.symbol, strategy=plan.strategy, side=Side.BUY,
                price=Decimal('1e100'), qty=Decimal('1e100'), fee=Decimal('0'), ts=NOW)
    before = deepcopy(ledger)
    with localcontext() as context:
        context.Emax = 150
        context.traps[Overflow] = False
        with pytest.raises(ValueError, match='nonfinite derived'):
            ledger.on_fill(fill, plan)
    assert ledger == before
