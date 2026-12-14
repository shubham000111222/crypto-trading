from datetime import UTC, datetime, timedelta

import pytest

from tradebot.core.clock import iso
from tradebot.core.store import Store

NOW = datetime(2024, 1, 1, tzinfo=UTC)


def test_loss_cooldown_survives_reopen_and_expires_without_clearing_record(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    until = NOW + timedelta(minutes=30)
    store.record_loss_cooldown('BTC/USDT', now=NOW, until=until)
    store.close()
    store = Store(path)
    assert store.loss_cooldowns(now=NOW + timedelta(minutes=10)) == {'BTC/USDT': until}
    assert store.loss_cooldowns(now=until) == {}
    assert store.kv_get('loss_cooldowns_v1') is not None
    store.close()


def test_existing_longer_cooldown_cannot_be_shortened():
    store = Store()
    until = NOW + timedelta(hours=1)
    store.record_loss_cooldown('BTC/USDT', now=NOW, until=until)
    result = store.record_loss_cooldown('BTC/USDT', now=NOW + timedelta(minutes=1),
                                       until=NOW + timedelta(minutes=10))
    assert result['BTC/USDT'] == until


@pytest.mark.parametrize('fault', ['shape', 'version', 'timestamp', 'naive', 'future', 'interval', 'symbol'])
def test_invalid_cooldown_state_refuses(fault):
    store = Store()
    state = {'version': 1, 'as_of': iso(NOW), 'until': {'BTC/USDT': iso(NOW + timedelta(hours=1))}}
    if fault == 'shape':
        state['extra'] = True
    elif fault == 'version':
        state['version'] = True
    elif fault == 'timestamp':
        state['as_of'] = 'not-a-time'
    elif fault == 'naive':
        state['as_of'] = '2024-01-01T00:00:00'
    elif fault == 'future':
        state['as_of'] = iso(NOW + timedelta(minutes=1))
    elif fault == 'interval':
        state['until']['BTC/USDT'] = iso(NOW - timedelta(minutes=1))
    else:
        state['until'] = {'': iso(NOW)}
    store.kv_set('loss_cooldowns_v1', state)
    with pytest.raises(ValueError):
        store.loss_cooldowns(now=NOW)


def test_cooldown_write_rolls_back_with_owning_accounting_transaction():
    store = Store()
    with pytest.raises(RuntimeError), store.transaction():
        store.record_loss_cooldown('BTC/USDT', now=NOW, until=NOW + timedelta(minutes=30))
        raise RuntimeError('later fill persistence failed')
    assert store.loss_cooldowns(now=NOW) == {}
    assert store.kv_get('loss_cooldowns_v1') is None
