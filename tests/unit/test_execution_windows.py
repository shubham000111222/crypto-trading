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


def reserve(store, cid='entry', minute=1):
    return store.reserve_entry_quota(cid, now=NOW, minute_limit=minute, day_limit=10, reject_seconds=300)


def test_concurrent_connections_reserve_only_one_last_slot(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / 'quota.db'
    stores = [Store(path), Store(path)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda index: reserve(stores[index], f'entry-{index}'), [0, 1]))
    assert sum(value is not None for value in result) == 1
    assert stores[0].execution_window_counts(now=NOW, reject_seconds=300)['minute'] == 1
    for store in stores:
        store.close()
    restored = Store(path)
    assert reserve(restored, 'after-restart') is None
    restored.close()


def test_acceptance_event_replaces_reservation_without_double_counting():
    store = Store()
    identifier = reserve(store)
    with store.transaction():
        event = store.log_event('order_submitted', {'client_order_id': 'entry',
                'quota_reservation_id': identifier}, ts=NOW)
        store.reflect_entry_quota(identifier, 'entry', event)
    assert store.execution_window_counts(now=NOW, reject_seconds=300)['minute'] == 1
    assert reserve(store, 'second') is None
    with pytest.raises(ValueError, match='owning'):
        store.reflect_entry_quota(identifier, 'entry', event)


def test_failed_acceptance_transaction_preserves_reservation_and_rolls_back_event():
    store = Store()
    identifier = reserve(store)
    with pytest.raises(RuntimeError), store.transaction():
        event = store.log_event('order_recovered', {'client_order_id': 'entry',
                'quota_reservation_id': identifier}, ts=NOW)
        store.reflect_entry_quota(identifier, 'entry', event)
        raise RuntimeError('interrupted acceptance')
    assert store.count_events('order_recovered') == 0
    assert store.execution_window_counts(now=NOW, reject_seconds=300)['minute'] == 1
    assert reserve(store, 'another') is None


def test_unmatched_acceptance_event_cannot_release_reserved_capacity():
    store = Store()
    identifier = reserve(store)
    with store.transaction():
        event = store.log_event('order_submitted', {'client_order_id': 'different'}, ts=NOW)
        with pytest.raises(ValueError, match='differs'):
            store.reflect_entry_quota(identifier, 'entry', event)
    assert store.execution_window_counts(now=NOW, reject_seconds=300)['minute'] == 2


def test_uncertain_reservation_expires_by_window_not_restart_or_manual_release():
    store = Store()
    assert reserve(store) is not None
    assert store.execution_window_counts(now=NOW + timedelta(seconds=61), reject_seconds=300) == {
        'minute': 0, 'day': 1, 'rejects': 0}
    with pytest.raises(ValueError, match='clock'):
        store.execution_window_counts(now=NOW - timedelta(seconds=1), reject_seconds=300)
