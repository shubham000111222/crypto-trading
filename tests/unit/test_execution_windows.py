from datetime import UTC, datetime, timedelta

import pytest

from tradebot.core.store import Store

NOW = datetime(2024, 1, 2, tzinfo=UTC)


def test_windows_survive_reopen_include_recovery_and_cross_midnight(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    store.log_event('order_submitted', {}, ts=NOW - timedelta(seconds=30))
    store.log_event('order_recovered', {}, ts=NOW)
    store.log_event('order_rejected', {}, ts=NOW - timedelta(seconds=100))
    store.log_event('order_rejected', {}, ts=NOW - timedelta(seconds=301))
    store.close()
    store = Store(path)
    assert store.execution_window_counts(now=NOW, reject_seconds=300) == {'minute': 2, 'day': 1, 'rejects': 1}
    assert store.execution_window_counts(now=NOW + timedelta(minutes=6), reject_seconds=300) == {
        'minute': 0, 'day': 1, 'rejects': 0}
    store.close()


@pytest.mark.parametrize('kind', ['order_submitted', 'order_recovered', 'order_rejected'])
def test_future_execution_history_refuses_instead_of_disappearing_from_window(kind):
    store = Store()
    store.log_event(kind, {}, ts=NOW + timedelta(seconds=1))
    with pytest.raises(ValueError, match='clock'):
        store.execution_window_counts(now=NOW, reject_seconds=300)
