"""Real SQLite transaction behavior, including interrupted/failed commit paths."""
import os
import sqlite3
import subprocess
import sys

import pytest

from tradebot.core.store import Store


@pytest.mark.parametrize('failure', [ValueError, KeyboardInterrupt, SystemExit])
def test_exception_or_interrupt_rolls_back_and_connection_can_start_new_transaction(tmp_path, failure):
    store = Store(tmp_path / 'state.sqlite')
    try:
        with pytest.raises(failure), store.transaction() as conn:
            conn.execute("INSERT INTO meta VALUES ('unfinished','value')")
            raise failure('injected interruption')
        assert not store._conn.in_transaction
        assert store._query("SELECT * FROM meta WHERE key='unfinished'") == []
        with store.transaction() as conn:
            conn.execute("INSERT INTO meta VALUES ('later','value')")
        assert store._query("SELECT * FROM meta WHERE key='later'")
    finally:
        store.close()


def test_real_deferred_constraint_commit_failure_rolls_back_all_writes(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    try:
        store._exec('CREATE TABLE parent (id INTEGER PRIMARY KEY)')
        store._exec('CREATE TABLE child (id INTEGER REFERENCES parent(id) DEFERRABLE INITIALLY DEFERRED)')
        with pytest.raises(sqlite3.IntegrityError), store.transaction() as conn:
            conn.execute("INSERT INTO meta VALUES ('unfinished','value')")
            conn.execute('INSERT INTO child VALUES (99)')
        assert not store._conn.in_transaction
        assert store._query('SELECT * FROM child') == []
        assert store._query("SELECT * FROM meta WHERE key='unfinished'") == []
        with store.transaction() as conn:
            conn.execute('INSERT INTO parent VALUES (99)')
            conn.execute('INSERT INTO child VALUES (99)')
        assert len(store._query('SELECT * FROM child')) == 1
    finally:
        store.close()


class FaultConnection:
    def __init__(self, conn, fault):
        self.conn, self.fault = conn, fault

    def __getattr__(self, name):
        return getattr(self.conn, name)

    def execute(self, sql, *args):
        if self.fault == 'rollback' and sql == 'ROLLBACK':
            raise sqlite3.OperationalError('rollback failed')
        result = self.conn.execute(sql, *args)
        if self.fault == 'postcommit' and sql == 'COMMIT':
            raise sqlite3.OperationalError('failure observed after commit')
        return result


def test_rollback_failure_retires_connection_without_masking_original_error(tmp_path):
    path = tmp_path / 'state.sqlite'
    store = Store(path)
    store._conn = FaultConnection(store._conn, 'rollback')
    with pytest.raises(ValueError, match='original'), store.transaction() as conn:
        conn.execute("INSERT INTO meta VALUES ('unfinished','value')")
        raise ValueError('original')
    with pytest.raises(sqlite3.ProgrammingError, match='closed'):
        store._query('SELECT 1')
    reopened = Store(path)
    try:
        assert reopened._query("SELECT * FROM meta WHERE key='unfinished'") == []
    finally:
        reopened.close()


def test_error_after_commit_is_not_misrepresented_as_rollback_or_automatically_retried(tmp_path):
    store = Store(tmp_path / 'state.sqlite')
    store._conn = FaultConnection(store._conn, 'postcommit')
    try:
        with pytest.raises(sqlite3.OperationalError, match='after commit'), store.transaction() as conn:
            conn.execute("INSERT INTO meta VALUES ('committed','value')")
        assert not store._conn.in_transaction
        assert len(store._query("SELECT * FROM meta WHERE key='committed'")) == 1
    finally:
        store.close()


@pytest.mark.parametrize('commit', [False, True])
def test_abrupt_process_exit_reopens_without_partial_transaction(tmp_path, commit):
    path = tmp_path / 'state.sqlite'
    script = '''
import os, sys
from tradebot.core.store import Store
store = Store(sys.argv[1])
with store.transaction() as conn:
    conn.execute("INSERT INTO meta VALUES ('first','value')")
    conn.execute("INSERT INTO meta VALUES ('second','value')")
    if sys.argv[2] == 'before':
        os._exit(23)
os._exit(24)
'''
    result = subprocess.run([sys.executable, '-c', script, str(path), 'after' if commit else 'before'],
                            env=os.environ.copy(), capture_output=True, timeout=15, check=False)
    assert result.returncode == (24 if commit else 23), result.stderr.decode()
    reopened = Store(path)
    try:
        rows = reopened._query("SELECT key FROM meta WHERE key IN ('first','second')")
        assert len(rows) == (2 if commit else 0)
        assert reopened._query('PRAGMA integrity_check')[0][0] == 'ok'
    finally:
        reopened.close()


def test_nested_success_does_not_commit_before_outer_transaction(tmp_path):
    store = Store(tmp_path / 'nested.db')
    with pytest.raises(RuntimeError), store.transaction():
        store.kv_set('outer', 1)
        with store.transaction():
            store.kv_set('inner', 2)
        raise RuntimeError('fail after nested release')
    assert store.kv_get('outer') is None
    assert store.kv_get('inner') is None


def test_caught_nested_error_only_rolls_back_savepoint(tmp_path):
    store = Store(tmp_path / 'nested.db')
    with store.transaction():
        store.kv_set('outer', 1)
        with pytest.raises(ValueError), store.transaction():
            store.kv_set('inner', 2)
            raise ValueError('nested')
        store.kv_set('after', 3)
    assert store.kv_get('outer') == 1
    assert store.kv_get('after') == 3
    assert store.kv_get('inner') is None
