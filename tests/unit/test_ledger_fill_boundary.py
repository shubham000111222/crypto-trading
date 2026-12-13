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
