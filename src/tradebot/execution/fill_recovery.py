"""Read-only inspection of pending fill callbacks, never recovery authority.

A journal record can refer to a fill applied partly or completely before a crash.
Do not automatically replay or remove it. Local callback IDs are not venue trade IDs.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ..core.clock import iso, utcnow
from ..core.store import Store

_MAX_ROWS = 10000
_MAX_BYTES = 65536
_MAX_TOTAL_BYTES = 4 * 1024 * 1024
_FIELDS = frozenset({"order_id", "symbol", "side", "price", "qty", "fee", "ts", "strategy", "liquidity",
                     "slippage_bps", "expected_price", "reason"})


class FillInspectionError(ValueError):
    """Local state could not be safely inspected."""


def inspect_pending_fills(path: Path) -> dict[str, Any]:
    """Return a bounded SQLite snapshot, preserving WAL, without modifying the database."""
    started = iso(utcnow())
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            limits = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(length(CAST(value AS BLOB))),0), "
                "COALESCE(MAX(length(CAST(value AS BLOB))),0) FROM kv "
                "WHERE key GLOB 'fill_pending:*' OR key GLOB 'fill_processing:*' "
                "OR key IN (SELECT 'fill_accounted:' || substr(key,14) FROM kv WHERE key GLOB 'fill_pending:*')"
            ).fetchone()
            if limits[0] > _MAX_ROWS or limits[1] > _MAX_TOTAL_BYTES or limits[2] > _MAX_BYTES:
                raise FillInspectionError("pending-fill snapshot exceeds size limit")
            records = conn.execute(
                "SELECT p.key,p.value,p.updated_at,c.value AS claim_value,a.value AS accounted_value "
                "FROM kv p LEFT JOIN kv c ON c.key='fill_processing:' || substr(p.key,14) "
                "LEFT JOIN kv a ON a.key='fill_accounted:' || substr(p.key,14) "
                "WHERE p.key GLOB 'fill_pending:*' ORDER BY p.key LIMIT ?",
                (_MAX_ROWS + 1,),
            ).fetchall()
            if len(records) > _MAX_ROWS:
                raise FillInspectionError("pending-fill row limit exceeded")
            orphans = conn.execute(
                "SELECT count(*) FROM kv c LEFT JOIN kv p ON p.key='fill_pending:' || substr(c.key,17) "
                "WHERE c.key GLOB 'fill_processing:*' AND p.key IS NULL"
            ).fetchone()[0]
            if orphans:
                raise FillInspectionError("orphan processing claims require independent recovery investigation")
            if any(row["accounted_value"] is not None for row in records):
                binding_budget = conn.execute(
                    "SELECT COALESCE(SUM(length(CAST(b.callback_payload AS BLOB)) + "
                    "length(CAST(b.record AS BLOB)) + length(CAST(f.payload AS BLOB))),0) "
                    "FROM kv p JOIN accounted_fill_bindings b ON b.callback_id=substr(p.key,14) "
                    "LEFT JOIN fills f ON f.id=b.fill_id WHERE p.key GLOB 'fill_pending:*'"
                ).fetchone()[0]
                if binding_budget > _MAX_TOTAL_BYTES:
                    raise FillInspectionError("accounted binding snapshot exceeds size limit")
            pending: list[dict[str, Any]] = []
            for row in records:
                key, raw, updated_at = row["key"], row["value"], row["updated_at"]
                if not isinstance(key, str) or not isinstance(raw, str) or len(raw.encode("utf-8")) > _MAX_BYTES:
                    raise FillInspectionError("invalid or oversized pending-fill record")
                identifier = key.removeprefix("fill_pending:")
                if len(identifier) != 32 or any(char not in "0123456789abcdef" for char in identifier):
                    raise FillInspectionError("invalid pending-fill identifier")
                try:
                    payload = json.loads(raw)
                except (TypeError, ValueError) as exc:
                    raise FillInspectionError("malformed pending-fill record") from exc
                if (not isinstance(payload, dict) or set(payload) != _FIELDS
                        or any(not isinstance(payload[k], str) for k in _FIELDS - {"expected_price"})
                        or payload["expected_price"] is not None and not isinstance(payload["expected_price"], str)
                        or not isinstance(updated_at, str)):
                    raise FillInspectionError("invalid pending-fill record shape")
                claim = row["claim_value"]
                if claim is not None and claim != raw:
                    raise FillInspectionError("processing claim differs from pending callback")
                receipt = row["accounted_value"]
                bound_fill_id = None
                if receipt is not None:
                    if claim is None:
                        raise FillInspectionError("accounted callback lacks processing claim")
                    if receipt != raw:
                        raise FillInspectionError("accounting receipt differs from pending callback")
                    bound_fill_id = Store.validate_accounted_fill_binding(conn, identifier, payload)
                pending.append({"callback_id": identifier, "journal_updated_at": updated_at, "fill": payload,
                                "processing_claimed": claim is not None,
                                "accounting_receipt_present": receipt is not None,
                                "bound_local_fill_id": bound_fill_id,
                                "local_stage": ("accounting_recorded_protection_unconfirmed" if receipt is not None
                                                else "unaccounted_or_legacy_ambiguous"),
                                "safe_to_replay": False, "safe_to_clear_hold": False})
            return {"read_started_at": started, "read_finished_at": iso(utcnow()), "pending_count": len(pending),
                    "accounting_recorded_count": sum(row["accounting_receipt_present"] for row in pending),
                    "unaccounted_or_legacy_count": sum(not row["accounting_receipt_present"] for row in pending),
                    "pending": pending, "verified": False, "usable_for_reset": False,
                    "warning": "Diagnostic only. A callback may be partially applied; do not replay or clear it. "
                               "Local receipts describe committed accounting only on the new normal path, not venue proof. "
                               "Absent receipts can be legacy partial application, never safe automatic replay. "
                               "Local IDs do not identify venue trades, and absence does not prove reconciliation."}
        finally:
            conn.close()
    except FillInspectionError:
        raise
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise FillInspectionError("cannot read local state database") from exc
