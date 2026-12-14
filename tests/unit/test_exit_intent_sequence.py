"""Durable local intent uniqueness, not venue reconciliation or replay authority."""
from concurrent.futures import ThreadPoolExecutor

import pytest

from tradebot.core.store import Store


def test_exit_intents_survive_restart(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    first = store.next_exit_intent()
    store.close()
    store = Store(path)
    try:
        second = store.next_exit_intent()
        assert first.rsplit(':', 1)[0] == second.rsplit(':', 1)[0]
        assert first.endswith(':1') and second.endswith(':2')
    finally:
        store.close()


def test_concurrent_exit_intents_are_unique(tmp_path):
    path = tmp_path / 'state.db'
    stores = [Store(path), Store(path)]
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            tokens = list(pool.map(lambda i: stores[i % 2].next_exit_intent(), range(40)))
        assert len(set(tokens)) == 40
        assert sorted(int(token.rsplit(':', 1)[1]) for token in tokens) == list(range(1, 41))
    finally:
        for store in stores:
            store.close()


@pytest.mark.parametrize('state', [None, {}, {'namespace': 'a'*32, 'counter': True},
                                  {'namespace': 'bad', 'counter': 2},
                                  {'namespace': 'a'*32, 'counter': 2**63-1}])
def test_corrupt_exit_sequence_refuses_without_reset(state):
    store = Store(':memory:')
    try:
        store.kv_set('exit_intent_sequence', state)
        before = store.kv_get('exit_intent_sequence')
        with pytest.raises(ValueError, match='exit intent sequence'):
            store.next_exit_intent()
        assert store.kv_get('exit_intent_sequence') == before
    finally:
        store.close()
