from datetime import UTC, datetime
from decimal import Decimal

import pytest

from tradebot.core.models import Fill, Side
from tradebot.core.store import Store
from tradebot.execution.fill_recovery import FillInspectionError, inspect_pending_fills


def fill():
    return Fill(order_id="order-1", symbol="BTC/USDT", side=Side.BUY, price=Decimal("100.123456789"),
                qty=Decimal("0.123456789"), fee=Decimal("0.00001"), ts=datetime(2024, 1, 1, tzinfo=UTC),
                strategy="S1", expected_price=Decimal("100"))


def test_inspect_pending_committed_wal_without_modification(tmp_path):
    path = tmp_path / "state.db"
    store = Store(path)
    identifier = store.journal_pending_fill(fill())
    result = inspect_pending_fills(path)
    assert result["pending_count"] == 1
    assert result["pending"][0]["callback_id"] == identifier
    assert result["pending"][0]["fill"]["price"] == "100.123456789"
    assert result["verified"] is result["usable_for_reset"] is False
    assert store.has_pending_fill()
    store.add_fill(fill(), pending_id=identifier)
    assert inspect_pending_fills(path)["pending_count"] == 0
    store.close()


def test_missing_db_is_not_created(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(FillInspectionError):
        inspect_pending_fills(path)
    assert not path.exists()


@pytest.mark.parametrize("bad", [None, {}, {"bad": 1}, "x" * 70000])
def test_corrupt_or_oversized_journal_fails_without_clearing(tmp_path, bad):
    path = tmp_path / "state.db"
    store = Store(path)
    identifier = store.journal_pending_fill(fill())
    store.kv_set(f"fill_pending:{identifier}", bad)
    with pytest.raises(FillInspectionError):
        inspect_pending_fills(path)
    assert store.has_pending_fill()
    store.close()


def test_invalid_key_fails(tmp_path):
    path = tmp_path / "state.db"
    store = Store(path)
    store.kv_set("fill_pending:invalid", {})
    with pytest.raises(FillInspectionError):
        inspect_pending_fills(path)
    assert store.has_pending_fill()
    store.close()


def test_inspection_distinguishes_claimed_callback_without_replay_authority(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    try:
        identifier = store.journal_pending_fill(fill())
        assert inspect_pending_fills(path)['pending'][0]['processing_claimed'] is False
        store.claim_pending_fill(identifier, fill())
        before = store.kv_get('fill_processing:' + identifier)
        row = inspect_pending_fills(path)['pending'][0]
        assert row['processing_claimed'] is True and row['safe_to_replay'] is False
        assert store.kv_get('fill_processing:' + identifier) == before
        assert store.has_pending_fill()
        store.kv_set('fill_processing:' + identifier, {'different': 'payload'})
        with pytest.raises(FillInspectionError, match='claim differs'):
            inspect_pending_fills(path)
        assert store.has_pending_fill()
    finally:
        store.close()


def test_orphan_processing_claim_is_not_a_clean_pending_snapshot(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    try:
        store.kv_set('fill_processing:' + 'a' * 32, {'unknown': 'outcome'})
        assert store.has_pending_fill()
        status = store.execution_recovery_status()
        assert status['processing_fill_claims'] == 1 and status['recovery_required']
        with pytest.raises(FillInspectionError, match='orphan processing'):
            inspect_pending_fills(path)
        assert store.kv_get('fill_processing:' + 'a' * 32) == {'unknown': 'outcome'}
    finally:
        store.close()


def test_accounted_pending_protection_is_distinguished_without_release_authority(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    identifier = store.journal_pending_fill(fill())
    store.claim_pending_fill(identifier, fill())
    store.add_fill(fill(), pending_id=identifier, require_claim=True, retain_pending=True)
    result = inspect_pending_fills(path)
    assert result['accounting_recorded_count'] == 1
    assert result['unaccounted_or_legacy_count'] == 0
    row = result['pending'][0]
    assert row['accounting_receipt_present'] is True
    assert row['local_stage'] == 'accounting_recorded_protection_unconfirmed'
    assert row['safe_to_replay'] is row['safe_to_clear_hold'] is False
    assert store.has_pending_fill()
    assert len(store.fills()) == 1
    store.finish_accounted_fill(identifier, fill())
    # Completed receipts are historical, not orphan pending claims.
    assert inspect_pending_fills(path)['pending_count'] == 0
    assert store.kv_get('fill_accounted:' + identifier) is not None
    store.close()


@pytest.mark.parametrize('fault', ['missing-claim', 'changed', 'null', 'oversized'])
def test_accounting_receipt_inconsistencies_refuse_without_clearing(tmp_path, fault):
    path = tmp_path / 'state.db'
    store = Store(path)
    identifier = store.journal_pending_fill(fill())
    store.claim_pending_fill(identifier, fill())
    store.add_fill(fill(), pending_id=identifier, require_claim=True, retain_pending=True)
    if fault == 'missing-claim':
        store.kv_delete('fill_processing:' + identifier)
    elif fault == 'changed':
        changed = store.kv_get('fill_accounted:' + identifier)
        changed['fee'] = '999'
        store.kv_set('fill_accounted:' + identifier, changed)
    elif fault == 'null':
        store.kv_set('fill_accounted:' + identifier, None)
    else:
        store.kv_set('fill_accounted:' + identifier, 'x' * 70000)
    with pytest.raises(FillInspectionError):
        inspect_pending_fills(path)
    assert store.has_pending_fill()
    assert len(store.fills()) == 1
    store.close()


def test_no_receipt_does_not_certify_callback_unapplied(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    store.journal_pending_fill(fill())
    result = inspect_pending_fills(path)
    assert result['accounting_recorded_count'] == 0
    assert result['unaccounted_or_legacy_count'] == 1
    row = result['pending'][0]
    assert row['local_stage'] == 'unaccounted_or_legacy_ambiguous'
    assert row['safe_to_replay'] is row['safe_to_clear_hold'] is False
    store.close()


@pytest.mark.parametrize('fault', ['missing-binding', 'missing-fill', 'changed-payload', 'changed-column',
                                  'changed-callback', 'changed-row-id', 'oversized-binding'])
def test_accounted_receipt_requires_exact_bound_fill_for_inspection_and_completion(tmp_path, fault):
    path = tmp_path / 'state.db'
    store = Store(path)
    callback = fill()
    identifier = store.journal_pending_fill(callback)
    store.claim_pending_fill(identifier, callback)
    store.add_fill(callback, pending_id=identifier, require_claim=True, retain_pending=True)
    assert inspect_pending_fills(path)['pending'][0]['bound_local_fill_id'] > 0
    with store.transaction() as conn:
        if fault == 'missing-binding':
            conn.execute('DELETE FROM accounted_fill_bindings')
        elif fault == 'missing-fill':
            conn.execute('DELETE FROM fills')
        elif fault == 'changed-payload':
            conn.execute("UPDATE fills SET payload='{}'")
        elif fault == 'changed-column':
            conn.execute("UPDATE fills SET qty='999'")
        elif fault == 'changed-callback':
            conn.execute("UPDATE accounted_fill_bindings SET callback_payload='{}'")
        elif fault == 'changed-row-id':
            conn.execute('UPDATE accounted_fill_bindings SET fill_id=fill_id+100')
        else:
            conn.execute('UPDATE accounted_fill_bindings SET record=?', ('x' * 70000,))
    with pytest.raises(FillInspectionError):
        inspect_pending_fills(path)
    with pytest.raises(ValueError):
        store.finish_accounted_fill(identifier, callback)
    assert store.has_pending_fill()
    assert store.kv_get('fill_processing:' + identifier) is not None
    assert store.kv_get('fill_accounted:' + identifier) is not None
    store.close()


def test_failed_outer_transaction_never_keeps_fill_binding_or_receipt(tmp_path):
    path = tmp_path / 'state.db'
    store = Store(path)
    callback = fill()
    identifier = store.journal_pending_fill(callback)
    store.claim_pending_fill(identifier, callback)
    with pytest.raises(RuntimeError), store.transaction():
        store.add_fill(callback, pending_id=identifier, require_claim=True, retain_pending=True)
        raise RuntimeError('later accounting step failed')
    with store.transaction() as conn:
        assert conn.execute('SELECT COUNT(*) FROM accounted_fill_bindings').fetchone()[0] == 0
    assert store.fills() == []
    assert store.kv_get('fill_accounted:' + identifier) is None
    assert inspect_pending_fills(path)['pending'][0]['bound_local_fill_id'] is None
    store.close()
