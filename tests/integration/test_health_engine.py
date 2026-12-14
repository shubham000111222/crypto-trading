"""The health model as the engine actually feeds it (§20.2, §20.4).

The unit tests pin the model; these pin the wiring, which is where a health check usually
rots: a component registered but never reported, a state change nobody audits, a restart
budget that never refuses anything.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tradebot.config import Mode
from tradebot.core.clock import SimClock
from tradebot.core.models import KillLevel
from tradebot.core.store import Store
from tradebot.engine import Engine

START = datetime(2024, 1, 1, tzinfo=UTC)


@pytest.fixture
async def engine(fast_cfg):
    fast_cfg.ensure_dirs()
    built = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(":memory:"))
    yield built
    built.close()


async def test_a_cold_engine_is_healthy_rather_than_degraded(engine):
    """Nothing has gone wrong before the first tick; saying DEGRADED here is a false alarm
    that teaches the reader to ignore the word."""
    health = await engine.health_check()

    components = health["components"]
    assert components["overall"] == "HEALTHY"
    assert components["components"]["feed"]["state"] == "HEALTHY"
    assert "not sampled" in components["components"]["feed"]["checks"]["stream"]["detail"]


async def test_every_component_reports_all_three_questions(engine):
    health = await engine.health_check()

    registered = set(engine.health.components)
    assert {"feed", "candles", "strategies", "orders", "store", "adapter"} <= registered
    for name, info in health["components"]["components"].items():
        assert info["state"] in {"HEALTHY", "DEGRADED", "FAILED"}
        for check in info["checks"].values():
            assert {"liveness", "readiness", "correctness"} == set(check) & {
                "liveness",
                "readiness",
                "correctness",
            }, name


async def test_a_stale_feed_degrades_the_feed_and_is_audited(engine):
    await engine.run(stop_at=START + timedelta(hours=6))
    assert engine.stats.bars > 0

    # no new bars for an hour: every symbol is stale, which is the real thing this check
    # exists for. The kill switch also fires here - that is the documented behaviour.
    engine.clock = SimClock(START + timedelta(hours=7))
    health = await engine.health_check()

    assert health["components"]["components"]["feed"]["state"] == "DEGRADED"
    assert health["components"]["components"]["candles"]["state"] == "DEGRADED"
    kinds = [row["kind"] for row in engine.store._query("select kind from events")]
    assert "health_change" in kinds, "a state change without an event is a number nobody reads"


async def test_the_third_fault_pauses_and_the_fourth_disables_the_strategy(engine):
    name = "S1_ema_trend"

    for _ in range(3):
        engine._handle_strategy_fault(name, reason="exception: boom")

    assert name not in engine._disabled_strategies
    assert engine._strategy_blocked(name) is True, "a paused strategy must not trade"

    engine._handle_strategy_fault(name, reason="exception: boom")

    assert name in engine._disabled_strategies
    assert engine.strategy_faults.used(name, now=engine.clock.now()) == 3
    kinds = [row["kind"] for row in engine.store._query("select kind from events")]
    assert "strategy_disabled" in kinds

    # the strategy stays blocked even after the one-hour pause would have expired
    engine.clock = SimClock(START + timedelta(hours=48))
    assert engine._strategy_blocked(name) is True
    health = await engine.health_check()
    assert health["components"]["components"]["strategies"]["state"] == "FAILED"


async def test_the_daily_report_carries_the_health_line(engine):
    await engine.run(stop_at=START + timedelta(hours=2))
    report = await engine.emit_daily_report()

    markdown = Path(report["paths"]["markdown"]).read_text(encoding="utf-8")
    assert "Component health:" in markdown
    line = markdown.split("Component health:", 1)[1].splitlines()[0].strip("- ").strip()
    assert line and "not sampled" not in line, line


async def test_critical_flapping_pauses_and_prevents_existing_l1_auto_resume(engine):
    from tradebot.core.models import KillLevel
    from tradebot.health import Check

    engine.killswitch.trigger(KillLevel.L1, trigger="stale_feeds", reason="test")
    for step in range(1, 7):
        engine.health.report(
            "feed", now=START + timedelta(seconds=step), ticks=Check(readiness=step % 2 == 0)
        )
    now = START + timedelta(seconds=7)
    assert engine._hold_on_flapping(now=now) == ["feed"]
    engine._resume(reason="feed recovered", now=now, expected_state=engine.killswitch.state)
    assert engine.killswitch.level is KillLevel.L1


async def test_flapping_raises_l1_and_optional_component_does_not(engine):
    from tradebot.core.models import KillLevel
    from tradebot.health import Check

    engine.health.register("optional-test", critical=False)
    for step in range(1, 7):
        engine.health.report(
            "optional-test", now=START + timedelta(seconds=step), ticks=Check(readiness=step % 2 == 0)
        )
    assert engine._hold_on_flapping(now=START + timedelta(seconds=7)) == []
    assert engine.killswitch.level is KillLevel.L0
    for step in range(1, 7):
        engine.health.report(
            "feed", now=START + timedelta(seconds=step), ticks=Check(readiness=step % 2 == 0)
        )
    assert engine._hold_on_flapping(now=START + timedelta(seconds=7)) == ["feed"]
    assert engine.killswitch.level is KillLevel.L1
    assert engine.autonomy.recent()[-1]["action"] == "hold_for_flapping"


async def test_flapping_hold_survives_restart_and_blocks_manual_and_auto_resume(engine):
    from tradebot.core.models import KillLevel
    from tradebot.health import Check
    from tradebot.risk.killswitch import KillSwitch

    for step in range(1, 7):
        engine.health.report(
            "feed", now=START + timedelta(seconds=step), ticks=Check(readiness=step % 2 == 0)
        )
    engine.clock.set(START + timedelta(seconds=7))
    engine._hold_on_flapping(now=engine.clock.now())
    restarted_switch = KillSwitch(engine.store, clock=engine.clock, kill_file=None, mode=Mode.PAPER)
    assert restarted_switch.level is KillLevel.L1
    assert not restarted_switch.auto_resume(reason="restart")
    with pytest.raises(PermissionError, match="flapping"):
        restarted_switch.reset(reason="operator")
    # Six transitions are no longer in the window after the first ages out.
    engine.clock.set(START + timedelta(minutes=10, seconds=2))
    restarted_switch.reset(reason="settled")
    assert restarted_switch.level is KillLevel.L0


async def test_corrupt_flapping_hold_fails_closed(engine):
    from tradebot.core.models import KillLevel
    from tradebot.risk.killswitch import KillSwitch

    engine.killswitch.trigger(KillLevel.L1, trigger="stale_feeds", reason="test")
    engine.store.kv_set("health_flapping_hold", {"until": "not a timestamp"})
    restarted_switch = KillSwitch(engine.store, clock=engine.clock, kill_file=None, mode=Mode.PAPER)
    assert not restarted_switch.auto_resume(reason="test")
    with pytest.raises(PermissionError):
        restarted_switch.reset(reason="test")


async def test_engine_restores_five_changes_so_restart_cannot_hide_the_sixth(fast_cfg):
    from tradebot.core.models import KillLevel
    from tradebot.health import Check

    fast_cfg.ensure_dirs()
    clock = SimClock(START + timedelta(seconds=6))
    store = Store(":memory:")
    for step in range(1, 6):
        store.log_event(
            "health_change",
            {"component": "feed", "from": "HEALTHY", "to": "DEGRADED" if step % 2 else "HEALTHY"},
            ts=START + timedelta(seconds=step),
        )
    engine = await Engine.build(fast_cfg, clock=clock, store=store)
    try:
        assert len(engine.health.components["feed"].transitions) == 5
        engine.health.report("feed", now=clock.now(), ticks=Check(readiness=True))
        assert engine._hold_on_flapping(now=clock.now()) == ["feed"]
        assert engine.killswitch.level is KillLevel.L1
    finally:
        engine.close()


async def test_engine_restores_six_changes_and_holds_immediately(fast_cfg):
    from tradebot.core.models import KillLevel

    fast_cfg.ensure_dirs()
    clock = SimClock(START + timedelta(seconds=7))
    store = Store(":memory:")
    for step in range(1, 7):
        store.log_event(
            "health_change", {"component": "feed", "from": "HEALTHY", "to": "DEGRADED"},
            ts=START + timedelta(seconds=step),
        )
    engine = await Engine.build(fast_cfg, clock=clock, store=store)
    try:
        assert engine.killswitch.level is KillLevel.L1
        assert engine.killswitch.flapping_hold_active()
    finally:
        engine.close()


async def test_remote_engine_resume_only_clears_reviewed_l1(engine, monkeypatch):
    engine.killswitch.trigger(KillLevel.L2, trigger="test", reason="pause")
    with pytest.raises(PermissionError, match="only clear L1"):
        await engine.resume("reviewed", actor="dashboard", l1_only=True)
    assert engine.killswitch.level is KillLevel.L2
    engine.killswitch.reset(reason="local review")
    engine.killswitch.trigger(KillLevel.L1, trigger="test", reason="pause")
    original = engine.killswitch.reset

    def race(*args, **kwargs):
        engine.killswitch.trigger(KillLevel.L3, trigger="test", reason="concurrent escalation")
        return original(*args, **kwargs)

    monkeypatch.setattr(engine.killswitch, "reset", race)
    with pytest.raises(PermissionError, match="changed"):
        await engine.resume("reviewed", actor="dashboard", l1_only=True)
    assert engine.killswitch.level is KillLevel.L3


async def test_engine_trailing_stop_ratchets_before_memory_update(engine, monkeypatch):
    import sqlite3
    from decimal import Decimal

    import tradebot.engine as engine_module
    from tradebot.core.models import Position

    pos = Position(
        symbol="BTC/USDT", strategy="S1_ema_trend", qty=Decimal("1"), avg_entry=Decimal("100"),
        stop=Decimal("90"), target=Decimal("120"), initial_stop=Decimal("90"), opened_at=START,
        highest_price=Decimal("100"),
    )
    engine.store.save_position(pos)
    engine.ledger.positions[(pos.symbol, pos.strategy)] = pos
    monkeypatch.setattr(engine.market, "price", lambda symbol: Decimal("110"))
    monkeypatch.setattr(engine, "_strategy_series", lambda p: object())
    monkeypatch.setattr(engine_module, "atr_value", lambda series, period: 2.0)
    await engine._manage_positions(pos.symbol)
    assert pos.effective_stop == Decimal("104")
    assert engine.store.open_positions()[0].effective_stop == Decimal("104")
    assert engine.store.count_events("trailing_stop_tightened") == 1
    engine.store._exec(
        "CREATE TRIGGER fail_stop BEFORE INSERT ON events WHEN NEW.kind='trailing_stop_tightened' "
        "BEGIN SELECT RAISE(ABORT, 'audit failed'); END"
    )
    monkeypatch.setattr(engine.market, "price", lambda symbol: Decimal("112"))
    with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
        await engine._manage_positions(pos.symbol)
    assert pos.effective_stop == Decimal("104")
    assert engine.store.open_positions()[0].effective_stop == Decimal("104")


async def test_engine_status_reports_effective_ramp_not_legacy_stage(engine):
    from tradebot.config import Mode

    engine.cfg.settings.mode = Mode.LIVE
    engine.store.kv_set("ramp", {"stage": 3, "critical_incidents": 0})
    ramp = engine.status()["ramp"]
    assert ramp["stage"] == 3
    assert ramp["recorded_stage_multiplier"] == "1.0000"
    assert ramp["multiplier"] == "0.1000"
    assert ramp["advancement_authorized"] is False


async def test_kill_continues_flatten_when_incident_write_fails(engine, monkeypatch):
    from unittest.mock import AsyncMock

    flatten = AsyncMock()
    monkeypatch.setattr(engine, "flatten_all", flatten)
    engine.store._exec("CREATE TRIGGER fail_incident BEFORE INSERT ON incidents "
                       "BEGIN SELECT RAISE(ABORT, 'incident write failed'); END")
    await engine.kill("emergency")
    assert engine.killswitch.level is KillLevel.L2
    assert engine.store.has_pending_kill_incident()
    flatten.assert_awaited_once_with("emergency")


async def test_flapping_hold_blocks_entries_if_l1_transition_fails(engine, monkeypatch):
    from tradebot.health import Check

    for step in range(1, 7):
        engine.health.report("feed", now=START + timedelta(seconds=step),
                             ticks=Check(readiness=step % 2 == 0))
    engine.clock.set(START + timedelta(seconds=7))

    def fail(*args, **kwargs):
        raise RuntimeError("interrupted before L1")

    monkeypatch.setattr(engine.killswitch, "trigger", fail)
    with pytest.raises(RuntimeError, match="interrupted"):
        engine._hold_on_flapping(now=engine.clock.now())
    assert engine.killswitch.level is KillLevel.L0
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize("invalid", [{"until": "bad"}, None, [], {}])
async def test_corrupt_flapping_hold_blocks_entries_at_l0(engine, invalid):
    engine.store.kv_set("health_flapping_hold", invalid)
    assert engine.killswitch.level is KillLevel.L0
    assert not engine.killswitch.can_open_entries()


async def test_disabled_strategy_survives_restart_and_does_not_expire(fast_cfg, tmp_path):
    name = "S1_ema_trend"
    path = tmp_path / "strategy-state.db"
    fast_cfg.ensure_dirs()
    engine = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(path))
    for _ in range(4):
        engine._handle_strategy_fault(name, reason="repeated failure")
    assert engine.store.strategy_disabled(name)
    assert engine.store.autonomy_actions()[-1]["action"] == "disable_strategy"
    engine.close()
    restarted = await Engine.build(fast_cfg, clock=SimClock(START + timedelta(days=400)), store=Store(path))
    try:
        assert restarted._strategy_blocked(name)
        assert name in restarted._disabled_strategies
        assert restarted.store.count_events("strategy_disabled") == 1
    finally:
        restarted.close()


async def test_disable_audit_failure_rolls_back_and_pauses_entries(engine):
    import sqlite3

    engine.store._exec("CREATE TRIGGER fail_disable BEFORE INSERT ON events WHEN NEW.kind='strategy_disabled' "
                       "BEGIN SELECT RAISE(ABORT, 'disable audit failure'); END")
    for _ in range(3):
        engine._handle_strategy_fault("S1_ema_trend", reason="fault")
    with pytest.raises(sqlite3.IntegrityError, match="disable audit failure"):
        engine._handle_strategy_fault("S1_ema_trend", reason="fault")
    assert not engine.store.strategy_disabled("S1_ema_trend")
    assert not [row for row in engine.store.autonomy_actions() if row["action"] == "disable_strategy"]
    assert engine.killswitch.level is KillLevel.L1
    assert engine._strategy_blocked("S1_ema_trend")


async def test_fault_budget_survives_restart_before_disable(fast_cfg, tmp_path):
    name = "S1_ema_trend"
    path = tmp_path / "fault-budget.db"
    fast_cfg.ensure_dirs()
    engine = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(path))
    for _ in range(3):
        engine._handle_strategy_fault(name, reason="fault")
    engine.close()
    restarted = await Engine.build(fast_cfg, clock=SimClock(START + timedelta(minutes=5)), store=Store(path))
    try:
        assert restarted.strategy_faults.used(name, now=restarted.clock.now()) == 3
        assert restarted._strategy_blocked(name)
        restarted._handle_strategy_fault(name, reason="fourth fault")
        assert restarted.store.strategy_disabled(name)
        assert restarted.store.count_events("strategy_disabled") == 1
    finally:
        restarted.close()


async def test_fault_pause_audit_failure_rolls_back_and_attempts_l1(engine):
    import sqlite3

    engine.store._exec("CREATE TRIGGER fail_pause BEFORE INSERT ON events WHEN NEW.kind='strategy_paused' "
                       "BEGIN SELECT RAISE(ABORT, 'pause audit failed'); END")
    with pytest.raises(sqlite3.IntegrityError, match="pause audit failed"):
        engine._handle_strategy_fault("S1_ema_trend", reason="fault")
    assert not engine.store.strategy_fault_attempts("S1_ema_trend", now=START)
    assert not [row for row in engine.store.autonomy_actions() if row["action"] == "pause_strategy"]
    assert engine.killswitch.level is KillLevel.L1


@pytest.mark.parametrize("mode", [Mode.LIVE, Mode.TESTNET])
async def test_venue_reconciliation_cannot_report_ok_from_local_cache(engine, mode):
    engine.cfg.settings.mode = mode
    # The paper adapter's balances and local orders may look consistent but are not
    # independent venue-wide evidence, even if fills are still queued.
    assert "unverified" in await engine.reconcile()
    engine.unapplied_fills = 1
    assert "unverified" in await engine.reconcile()


@pytest.mark.parametrize("mode", [Mode.LIVE, Mode.TESTNET])
async def test_venue_engine_does_not_initialize_reconciliation_to_ok(fast_cfg, mode):
    from dataclasses import replace

    cfg = replace(fast_cfg, settings=fast_cfg.settings.model_copy(update={"mode": mode}))
    # Inject paper feed/adapter to inspect venue-mode startup without network access.
    paper_engine = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(":memory:"))
    store = Store(":memory:")
    try:
        venue_engine = await Engine.build(cfg, clock=SimClock(START), store=store,
                                          feed=paper_engine.feed, adapter=paper_engine.adapter)
        assert venue_engine._reconcile_state == "venue reconciliation unverified"
    finally:
        store.close()
        paper_engine.close()


async def test_strategy_pause_audit_failure_rolls_back_and_attempts_l1(engine):
    import sqlite3

    engine.store._exec("CREATE TRIGGER fail_pause_write BEFORE INSERT ON events WHEN NEW.kind='strategy_paused' "
                       "BEGIN SELECT RAISE(ABORT, 'audit failure'); END")
    with pytest.raises(sqlite3.IntegrityError, match="audit failure"):
        engine._pause_strategy("S1_ema_trend", hours=2, reason="consecutive losses")
    assert engine.store.kv_get("paused_strategies") is None
    assert engine.killswitch.level is KillLevel.L1
    assert engine._strategy_blocked("S1_ema_trend")


async def test_engine_risk_context_applies_durable_size_reduction(engine):
    from decimal import Decimal

    engine.store.reduce_strategy_size("S1_ema_trend", Decimal("0.5"), now=engine.clock.now(), reason="losses")
    context = engine._risk_context("BTC/USDT", "S1_ema_trend")
    assert context.size_multiplier == Decimal("0.5")


async def test_fill_ledger_error_keeps_durable_hold(engine):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side

    fill = Fill(order_id="no-position", symbol="BTC/USDT", side=Side.SELL, price=Decimal("100"),
                qty=Decimal("1"), fee=Decimal("0"), ts=START, strategy="S1")
    engine.enqueue_fill(fill)
    assert engine.store.has_pending_fill()
    assert not engine.killswitch.can_open_entries()
    kind, payload = engine.queue.get_nowait()
    with pytest.raises(ValueError, match="no open position"):
        await engine.dispatch(kind, payload)
    assert engine.store.has_pending_fill()
    assert engine.unapplied_fills == 1
    assert not engine.store.fills()


async def test_fill_journal_and_kill_write_failure_still_latches_local_hold(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side

    fill = Fill(order_id="o", symbol="BTC/USDT", side=Side.BUY, price=Decimal("100"), qty=Decimal("1"),
                fee=Decimal("0"), ts=START, strategy="S1")

    def fail(*args, **kwargs):
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(engine.store, "journal_pending_fill", fail)
    monkeypatch.setattr(engine.store, "set_kill_state", fail)
    with pytest.raises(RuntimeError, match="storage unavailable"):
        engine.enqueue_fill(fill)
    assert not engine.killswitch.can_open_entries()
    with pytest.raises(PermissionError, match="local safety hold"):
        engine.killswitch.reset(reason="test")


async def test_health_reports_entry_hold_even_with_healthy_components(engine):
    engine.killswitch.latch_local_entry_hold()
    health = await engine.health_check()
    assert health['components']['overall'] == 'HEALTHY'
    assert health['entry_blockers']['available'] is True
    assert 'local_entry_hold' in health['entry_blockers']['reasons']
    assert 'not entry authorization' in health['entry_blockers']['note']
    assert not engine.killswitch.can_open_entries()


async def test_health_reports_durable_observation_fault_without_release(engine):
    engine.store.latch_execution_observation_fault('unverified-observation')
    health = await engine.health_check()
    assert 'execution_observation_fault' in health['entry_blockers']['reasons']
    assert engine.store.has_execution_observation_fault()
    assert not engine.killswitch.can_open_entries()


async def test_entry_blocker_alerts_are_change_only_and_never_authorize(engine):
    class Notifier:
        def __init__(self):
            self.messages = []

        async def send(self, message, *, level):
            self.messages.append((message, level))

    notifier = Notifier()
    engine.notifier = notifier
    await engine.health_check()
    assert notifier.messages == []
    engine.killswitch.latch_local_entry_hold()
    await engine.health_check()
    await engine.health_check()
    assert len(notifier.messages) == 1
    assert 'local_entry_hold' in notifier.messages[0][0]
    engine.store.latch_execution_observation_fault('fault')
    await engine.health_check()
    assert len(notifier.messages) == 2
    assert not engine.killswitch.can_open_entries()
    rows = engine.store.events(kinds=['entry_blockers_changed'])
    assert len(rows) == 2
    assert all(row['payload']['entry_authorized'] is False for row in rows)


async def test_failed_entry_blocker_alert_is_audited_without_releasing_hold(engine):
    class BrokenNotifier:
        async def send(self, message, *, level):
            raise OSError('secret transport details must not appear in audit')

    engine.notifier = BrokenNotifier()
    engine.killswitch.latch_local_entry_hold()
    await engine.health_check()
    await engine.health_check()
    assert not engine.killswitch.can_open_entries()
    rows = engine.store.events(kinds=['entry_blocker_alert_failed'])
    assert len(rows) == 1
    assert rows[0]['payload']['error_type'] == 'OSError'
    assert 'secret' not in str(rows)


async def test_empty_blocker_change_is_informational_not_resume_authority(engine):
    # Test the observer directly; do not add a production hold-release path.
    await engine._report_entry_blockers(('local_entry_hold',), now=engine.clock.now())
    await engine._report_entry_blockers((), now=engine.clock.now())
    rows = engine.store.events(kinds=['entry_blockers_changed'])
    assert len(rows) == 2
    empty = next(row for row in rows if not row['payload']['reasons'])
    assert empty['level'] == 'INFO'
    assert empty['payload']['entry_authorized'] is False


async def test_stale_fill_position_refuses_before_ledger_mutation(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Fill, Position, Side

    stale = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                     stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'),
                     opened_at=START, persisted_id=99999)
    fill = Fill(order_id='stale', symbol=stale.symbol, strategy=stale.strategy, side=Side.SELL,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=START)
    monkeypatch.setattr(engine.ledger, 'get', lambda *args: stale)

    def forbidden(*args):
        pytest.fail('ledger mutation reached despite stale position identity')

    monkeypatch.setattr(engine.ledger, 'on_fill', forbidden)
    before_cash = engine.ledger.cash
    with pytest.raises(ValueError, match='identity'):
        await engine._on_fill(fill, pending_id='unresolved')
    assert engine.ledger.cash == before_cash and stale.qty == Decimal('1')
    assert not engine.killswitch.can_open_entries()


async def test_stale_exit_cannot_cancel_protection_or_submit_sell(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Position

    stale = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                     stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'),
                     opened_at=START, persisted_id=99999, stop_order_id='protect')

    async def forbidden(*args, **kwargs):
        pytest.fail('stale lifecycle reached venue mutation')

    monkeypatch.setattr(engine.adapter, 'cancel_order', forbidden)
    monkeypatch.setattr(engine.om, 'submit_exit', forbidden)
    with pytest.raises(ValueError, match='identity'):
        await engine._exit_position(stale, 'test')
    assert stale.stop_order_id == 'protect'
    assert engine._exiting == {}
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('fraction', ['1', True, None, 0, float('nan')])
async def test_invalid_exit_fraction_refused_before_venue_work(engine, fraction):
    from decimal import Decimal

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    with pytest.raises(ValueError, match='exit fraction'):
        await engine._exit_position(pos, 'test', fraction=fraction)
    assert engine._exiting == {}


async def test_late_bound_exit_fill_cannot_reduce_replacement_position(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Fill, Position, Side

    current = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                       stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    engine.store.save_position(current)
    engine.store.kv_set('exit_position:old-exit', {
        'position_id': current.persisted_id + 100, 'symbol': current.symbol, 'strategy': current.strategy,
    })
    monkeypatch.setattr(engine.ledger, 'get', lambda *args: current)

    def forbidden(*args):
        pytest.fail('late fill reached ledger mutation')

    monkeypatch.setattr(engine.ledger, 'on_fill', forbidden)
    fill = Fill(order_id='old-exit', symbol=current.symbol, strategy=current.strategy, side=Side.SELL,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=START)
    with pytest.raises(ValueError, match='binding mismatch'):
        await engine._on_fill(fill, pending_id='unresolved')
    assert current.qty == Decimal('1')
    assert not engine.killswitch.can_open_entries()
    assert engine.store.kv_get('exit_position:old-exit') is not None


async def test_protection_has_distinct_durable_bound_intent_before_placement(engine):
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90.001'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    engine.store.save_position(pos)
    requests = []

    async def place(request):
        assert engine.store.has_pending_submission()
        assert not engine.killswitch.can_open_entries()
        binding = engine.store.kv_get('exit_position:' + request.client_order_id)
        assert binding['position_id'] == pos.persisted_id
        requests.append(request)
        from tradebot.core.models import Order, OrderStatus

        return Order(client_order_id=request.client_order_id, symbol=request.symbol, strategy=request.strategy,
                     side=request.side, type=request.type, qty=request.qty, price=None,
                     stop_price=request.stop_price, reduce_only=True, status=OrderStatus.SUBMITTED)

    original = engine.adapter
    engine.adapter = SimpleNamespace(mode=Mode.TESTNET, place_order=place, get_market_rules=original.get_market_rules)
    # Isolate order serialization from placement ordering; this is not a venue test.
    from unittest.mock import patch

    try:
        with patch.object(engine.store, 'upsert_order'):
            await engine._ensure_protection(pos)
            assert not engine.store.has_pending_submission()
            with pytest.raises(ValueError, match='existing protection'):
                await engine._ensure_protection(pos)
        assert requests[0].stop_price >= Decimal('90.001')
        rules = original.get_market_rules(pos.symbol)
        assert requests[0].stop_price % rules.tick_size == 0
        assert engine.store.open_positions()[0].stop == requests[0].stop_price
        assert len(requests) == 1
        assert not engine.killswitch.can_open_entries()
        assert all(request.reduce_only for request in requests)
    finally:
        engine.adapter = original


async def test_stale_protection_refuses_before_venue_placement(engine):
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START,
                   persisted_id=99999)

    async def forbidden(request):
        pytest.fail('stale protection reached venue')

    original = engine.adapter
    engine.adapter = SimpleNamespace(mode=Mode.TESTNET, place_order=forbidden)
    try:
        with pytest.raises(ValueError, match='identity'):
            await engine._ensure_protection(pos)
        assert not engine.killswitch.can_open_entries()
    finally:
        engine.adapter = original


@pytest.mark.parametrize('confirmation', [False, None, 1, 'true'])
async def test_unconfirmed_protection_cancel_never_submits_exit(engine, monkeypatch, confirmation):
    from decimal import Decimal

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START,
                   stop_order_id='existing-stop')
    engine.store.save_position(pos)

    async def cancel(*args):
        return confirmation

    async def forbidden(*args, **kwargs):
        pytest.fail('unconfirmed cancel reached SELL submission')

    monkeypatch.setattr(engine.adapter, 'cancel_order', cancel)
    monkeypatch.setattr(engine.om, 'submit_exit', forbidden)
    with pytest.raises(ValueError, match='unconfirmed'):
        await engine._exit_position(pos, 'test')
    assert pos.stop_order_id == 'existing-stop'
    assert engine.store.open_positions()[0].stop_order_id == 'existing-stop'
    assert engine.store.has_execution_observation_fault()
    from tradebot.risk.killswitch import KillSwitch

    restarted_switch = KillSwitch(engine.store, mode=Mode.PAPER, kill_file=None)
    assert not restarted_switch.can_open_entries()
    assert not engine.killswitch.can_open_entries()
    assert engine._exiting == {}


async def test_failed_cancel_fault_persistence_keeps_local_hold(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START,
                   stop_order_id='existing-stop')
    engine.store.save_position(pos)

    async def cancel(*args):
        return False

    def fail(*args):
        raise OSError('fault persistence unavailable')

    monkeypatch.setattr(engine.adapter, 'cancel_order', cancel)
    monkeypatch.setattr(engine.store, 'latch_execution_observation_fault', fail)
    with pytest.raises(ValueError, match='unconfirmed'):
        await engine._exit_position(pos, 'test')
    assert not engine.killswitch.can_open_entries()
    assert pos.stop_order_id == 'existing-stop'
    assert engine._exiting == {}


@pytest.mark.parametrize('outcome', ['rejected', 'exception', 'accepted', 'bad-status', 'bad-symbol',
                                     'text-status', 'partial-zero', 'partial-full', 'submitted-filled',
                                     'filled-zero', 'undersized'])
async def test_cancel_journal_is_retained_until_exit_submission_returns_order(engine, monkeypatch, outcome):
    from decimal import Decimal

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START,
                   stop_order_id='existing-stop')
    engine.store.save_position(pos)
    engine.ledger.positions[(pos.symbol, pos.strategy)] = pos

    async def cancel(*args):
        assert engine.store.has_pending_cancellation()
        return True

    async def submit(**kwargs):
        assert engine.store.has_pending_cancellation()
        assert not engine.killswitch.can_open_entries()
        if outcome == 'exception':
            raise OSError('submission interrupted')
        if outcome == 'rejected':
            return None
        from tradebot.core.models import Order, OrderStatus, OrderType, Side

        engine.store.bind_exit_position('accepted-exit', pos.persisted_id, pos.symbol, pos.strategy)
        status = {'bad-status': OrderStatus.REJECTED, 'text-status': 'SUBMITTED',
                  'partial-zero': OrderStatus.PARTIALLY_FILLED, 'partial-full': OrderStatus.PARTIALLY_FILLED,
                  'filled-zero': OrderStatus.FILLED}.get(outcome, OrderStatus.SUBMITTED)
        return Order(client_order_id='accepted-exit', symbol='ETH/USDT' if outcome == 'bad-symbol' else pos.symbol,
                     strategy=pos.strategy, side=Side.SELL, type=OrderType.MARKET,
                     qty=pos.qty / 2 if outcome == 'undersized' else pos.qty,
                     filled_qty=pos.qty if outcome in ('partial-full', 'submitted-filled') else Decimal('0'),
                     price=None, reduce_only=True, status=status)

    monkeypatch.setattr(engine.adapter, 'cancel_order', cancel)
    monkeypatch.setattr(engine.om, 'submit_exit', submit)
    if outcome not in ('accepted', 'rejected', 'exception'):
        with pytest.raises(ValueError, match='acknowledgement'):
            await engine._exit_position(pos, 'test')
    elif outcome == 'exception':
        with pytest.raises(OSError, match='interrupted'):
            await engine._exit_position(pos, 'test')
    else:
        await engine._exit_position(pos, 'test')
    assert engine.store.has_pending_cancellation() is (outcome != 'accepted')
    if outcome != 'accepted':
        assert not engine.killswitch.can_open_entries()
        assert engine._exiting == {}
    assert engine.store.open_positions()[0].stop_order_id is None


@pytest.mark.parametrize('fault', ['wrong-id', 'rejected', 'wrong-quantity', 'exception', 'save-failed', 'off-grid-quantity'])
async def test_ambiguous_protection_never_claims_protected_or_blindly_flattens(engine, monkeypatch, fault):
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Order, OrderStatus, Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    if fault == 'off-grid-quantity':
        pos.qty = Decimal('1.000000000001')
    engine.store.save_position(pos)

    async def place(request):
        if fault == 'off-grid-quantity':
            pytest.fail('unrepresentable full protection quantity reached placement')
        assert engine.store.has_pending_submission()
        if fault == 'exception':
            raise OSError('ambiguous venue response')
        return Order(client_order_id='wrong' if fault == 'wrong-id' else request.client_order_id,
                     symbol=request.symbol, strategy=request.strategy, side=request.side, type=request.type,
                     qty=Decimal('2') if fault == 'wrong-quantity' else request.qty,
                     price=None, stop_price=request.stop_price, reduce_only=True,
                     status=OrderStatus.REJECTED if fault == 'rejected' else OrderStatus.SUBMITTED)

    async def forbidden(*args, **kwargs):
        pytest.fail('ambiguous stop placement triggered blind exit')

    if fault == 'save-failed':
        def fail_save(*args):
            raise OSError('local protection persistence failed')

        monkeypatch.setattr(engine.store, 'save_position', fail_save)
        monkeypatch.setattr(engine.store, 'upsert_order', lambda *args: None)
    original = engine.adapter
    engine.adapter = SimpleNamespace(mode=Mode.TESTNET, place_order=place, get_market_rules=original.get_market_rules)
    monkeypatch.setattr(engine, '_exit_position', forbidden)
    try:
        with pytest.raises((ValueError, OSError)):
            await engine._ensure_protection(pos)
        if fault != 'save-failed':
            assert pos.stop_order_id is None
        assert engine.store.has_execution_observation_fault()
        assert engine.store.has_pending_submission() is (fault != 'off-grid-quantity')
        assert not engine.killswitch.can_open_entries()
    finally:
        engine.adapter = original


@pytest.mark.parametrize('journal', ['missing', 'changed', 'corrupt'])
async def test_unverified_pending_fill_never_reaches_ledger(engine, monkeypatch, journal):
    from dataclasses import replace
    from decimal import Decimal

    from tradebot.core.models import Fill, Side

    fill = Fill(order_id='entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=START)
    identifier = 'a' * 32
    if journal == 'changed':
        identifier = engine.store.journal_pending_fill(replace(fill, qty=Decimal('2')))
    elif journal == 'corrupt':
        engine.store.kv_set('fill_pending:' + identifier, 'not a callback payload')

    def forbidden(*args):
        pytest.fail('unverified callback reached ledger mutation')

    monkeypatch.setattr(engine.ledger, 'on_fill', forbidden)
    cash = engine.ledger.cash
    with pytest.raises(ValueError, match='pending fill'):
        await engine._on_fill(fill, pending_id=identifier)
    assert engine.ledger.cash == cash
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('error', [ValueError, ArithmeticError, OSError])
async def test_fill_failure_boundary_holds_and_preserves_callback(engine, monkeypatch, error):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side

    fill = Fill(order_id='failing-entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=START)
    identifier = engine.store.journal_pending_fill(fill)

    def fail(*args):
        raise error('injected accounting failure')

    monkeypatch.setattr(engine.ledger, 'on_fill', fail)
    with pytest.raises(error):
        await engine._on_fill(fill, pending_id=identifier)
    assert not engine.killswitch.can_open_entries()
    assert engine.store.has_pending_fill()
    # Processing claim rolls back with the failed accounting transaction.
    assert engine.store.kv_get('fill_processing:' + identifier) is None
    assert engine.store.fills() == []
    event = engine.store.events(kinds=['fill_application_failed'])[0]['payload']
    assert event['error_type'] == error.__name__ and event['recovery_required']


@pytest.mark.parametrize('diagnostic_fault', [None, 'log', 'fault-write'])
async def test_cancelled_protective_submission_keeps_journal_and_holds_before_diagnostics(engine, monkeypatch, diagnostic_fault):
    import asyncio
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    engine.store.save_position(pos)
    entered = asyncio.Event()

    async def place(request):
        assert engine.store.has_pending_submission()
        entered.set()
        await asyncio.Event().wait()

    def fail(*args, **kwargs):
        raise OSError('diagnostic persistence unavailable')

    original = engine.adapter
    engine.adapter = SimpleNamespace(mode=Mode.TESTNET, place_order=place, get_market_rules=original.get_market_rules)
    try:
        task = asyncio.create_task(engine._ensure_protection(pos))
        await asyncio.wait_for(entered.wait(), timeout=2)
        if diagnostic_fault == 'log':
            monkeypatch.setattr(engine, '_log', fail)
        elif diagnostic_fault == 'fault-write':
            monkeypatch.setattr(engine.store, 'latch_execution_observation_fault', fail)
        task.cancel('interrupted venue placement')
        with pytest.raises(asyncio.CancelledError, match='interrupted venue placement'):
            await task
        assert engine.store.has_pending_submission()
        assert pos.stop_order_id is None
        assert engine.store.open_positions()[0].stop_order_id is None
        assert not engine.killswitch.can_open_entries()
        if diagnostic_fault != 'fault-write':
            assert engine.store.has_execution_observation_fault()
    finally:
        engine.adapter = original


@pytest.mark.parametrize('diagnostic_fault', [None, 'log', 'fault-write'])
async def test_cancelled_fill_keeps_processing_claim_and_original_cancellation(engine, monkeypatch, diagnostic_fault):
    import asyncio
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    fill = Fill(order_id='interrupted-entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('0'), ts=START)
    identifier = engine.store.journal_pending_fill(fill)
    monkeypatch.setattr(engine.om, 'plan_for', lambda oid: EntryPlan(symbol=fill.symbol, strategy=fill.strategy,
                        stop=Decimal('90'), target=Decimal('120')))
    entered = asyncio.Event()

    async def protection(pos):
        entered.set()
        await asyncio.Event().wait()

    def fail(*args, **kwargs):
        raise OSError('diagnostic persistence unavailable')

    monkeypatch.setattr(engine, '_ensure_protection', protection)
    task = asyncio.create_task(engine._on_fill(fill, pending_id=identifier))
    await asyncio.wait_for(entered.wait(), timeout=2)
    if diagnostic_fault == 'log':
        monkeypatch.setattr(engine, '_log', fail)
    elif diagnostic_fault == 'fault-write':
        monkeypatch.setattr(engine.store, 'latch_execution_observation_fault', fail)
    task.cancel('interrupted fill application')
    with pytest.raises(asyncio.CancelledError, match='interrupted fill application'):
        await task
    assert engine.store.has_pending_fill()
    assert engine.store.kv_get('fill_processing:' + identifier) is not None
    # Accounting committed before the awaited protection work. Its receipt
    # distinguishes applied economics from unresolved external protection.
    assert len(engine.store.fills()) == 1
    assert engine.store.kv_get('fill_accounted:' + identifier) is not None
    assert not engine.killswitch.can_open_entries()
    if diagnostic_fault != 'fault-write':
        assert engine.store.has_execution_observation_fault()


@pytest.mark.parametrize('failure_point', ['record-fill', 'checkpoint'])
async def test_atomic_fill_failure_restores_memory_positions_cash_and_plan(engine, monkeypatch, failure_point):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    fill = Fill(order_id='atomic-entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    plan = EntryPlan(symbol=fill.symbol, strategy=fill.strategy, stop=Decimal('90'), target=Decimal('120'))
    engine.om.plans[fill.order_id] = plan
    identifier = engine.store.journal_pending_fill(fill)
    cash = engine.ledger.cash
    original = engine.store.kv_set

    def fail_checkpoint(key, *args, **kwargs):
        if key == 'accounting_checkpoint_v1':
            raise OSError('checkpoint failed')
        return original(key, *args, **kwargs)

    def fail_record(*args, **kwargs):
        raise OSError('record failed')

    if failure_point == 'record-fill':
        monkeypatch.setattr(engine.om, 'record_fill', fail_record)
    else:
        monkeypatch.setattr(engine.store, 'kv_set', fail_checkpoint)
    with pytest.raises(OSError):
        await engine._on_fill(fill, pending_id=identifier)
    assert engine.ledger.cash == cash
    assert engine.ledger.fees_paid == 0
    assert engine.ledger.open_positions == []
    assert engine.store.open_positions() == []
    assert engine.store.fills() == []
    assert engine.store.kv_get('accounting_checkpoint_v1') is None
    assert engine.om.plans[fill.order_id] is plan
    assert engine.store.has_pending_fill()
    assert not engine.killswitch.can_open_entries()


async def test_committed_accounting_is_visible_before_protection_without_write_lock(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    fill = Fill(order_id='atomic-entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[fill.order_id] = EntryPlan(symbol=fill.symbol, strategy=fill.strategy,
                                               stop=Decimal('90'), target=Decimal('120'))
    identifier = engine.store.journal_pending_fill(fill)
    cash = engine.ledger.cash
    called = []

    async def protection(pos):
        called.append(pos)
        assert not engine.store._conn.in_transaction
        assert len(engine.store.fills()) == len(engine.store.open_positions()) == 1
        assert engine.store.has_pending_fill()
        assert engine.store.kv_get('fill_accounted:' + identifier) is not None
        assert Decimal(engine.store.kv_get('accounting_checkpoint_v1')['totals']['cash']) == cash - 101

    monkeypatch.setattr(engine, '_ensure_protection', protection)
    await engine._on_fill(fill, pending_id=identifier)
    assert len(called) == 1
    assert not engine.store.has_pending_fill()
    assert engine.ledger.cash == cash - 101
    # A duplicate callback identity cannot apply the economics again.
    with pytest.raises(ValueError):
        await engine._on_fill(fill, pending_id=identifier)
    assert engine.ledger.cash == cash - 101
    assert len(engine.store.fills()) == 1


async def test_checkpoint_restores_cash_with_open_positions_and_refuses_stale_writer(fast_cfg):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    path = fast_cfg.settings.db_path
    first = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(path))
    stale = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(path))
    fill = Fill(order_id='restart-entry', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
                price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    first.om.plans[fill.order_id] = EntryPlan(symbol=fill.symbol, strategy=fill.strategy,
                                              stop=Decimal('90'), target=Decimal('120'))
    identifier = first.store.journal_pending_fill(fill)
    await first._on_fill(fill, pending_id=identifier)
    cash = first.ledger.cash
    fees = first.ledger.fees_paid
    first.close()
    restored = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(path))
    assert restored.ledger.cash == cash
    assert restored.ledger.fees_paid == fees
    assert len(restored.ledger.open_positions) == 1
    other = Fill(order_id='stale-entry', symbol='ETH/USDT', strategy='S1', side=Side.BUY,
                 price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    pending = stale.store.journal_pending_fill(other)
    with pytest.raises(ValueError, match='another writer'):
        await stale._on_fill(other, pending_id=pending)
    assert len(restored.store.fills()) == 1
    assert not stale.killswitch.can_open_entries()
    stale.close()
    restored.close()


async def test_failed_sell_checkpoint_rolls_back_close_risk_and_original_position(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    buy = Fill(order_id='atomic-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    original_pos = engine.ledger.get(buy.symbol, buy.strategy)
    cash = engine.ledger.cash
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    sell = Fill(order_id='atomic-sell', symbol=buy.symbol, strategy=buy.strategy, side=Side.SELL,
                price=Decimal('90'), qty=Decimal('1'), fee=Decimal('1'), ts=START, reason='stop')
    identifier = engine.store.journal_pending_fill(sell)
    original = engine.store.kv_set

    def fail_checkpoint(key, *args, **kwargs):
        if key == 'accounting_checkpoint_v1':
            raise OSError('checkpoint failed')
        return original(key, *args, **kwargs)

    monkeypatch.setattr(engine.store, 'kv_set', fail_checkpoint)
    with pytest.raises(OSError):
        await engine._on_fill(sell, pending_id=identifier)
    assert engine.ledger.get(buy.symbol, buy.strategy) is original_pos
    assert original_pos.qty == 1
    assert engine.ledger.cash == cash
    assert engine.ledger.closed_trades == []
    assert len(engine.store.open_positions()) == 1
    assert len(engine.store.fills()) == 1
    assert engine.store.kv_get('accounting_checkpoint_v1') == checkpoint
    assert engine.store.kv_get('fill_accounted:' + identifier) is None
    assert engine.store.kv_get('loss_cooldowns_v1') is None
    assert engine._cooldowns == {}
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('when,committed', [('before-commit', False), ('during-protection', True)])
def test_process_death_preserves_atomic_engine_accounting_and_pending_hold(tmp_path, when, committed):
    import os
    import subprocess
    import sys

    path = tmp_path / 'accounting.db'
    script = '''
import asyncio, os, sys
from datetime import UTC, datetime
from decimal import Decimal
from tradebot.config import load_config
from tradebot.core.clock import SimClock
from tradebot.core.models import Fill, Side
from tradebot.core.store import Store
from tradebot.engine import Engine
from tradebot.portfolio.ledger import EntryPlan
async def main():
    cfg = load_config(environ={}, overrides={'data_dir':sys.argv[3], 'report':{'dir':sys.argv[3]+'/reports'}})
    store = Store(sys.argv[1])
    engine = await Engine.build(cfg, clock=SimClock(datetime(2024,1,1,tzinfo=UTC)), store=store)
    fill = Fill(order_id='crash-entry',symbol='BTC/USDT',strategy='S1',side=Side.BUY,
                price=Decimal('100'),qty=Decimal('1'),fee=Decimal('1'),ts=engine.clock.now())
    engine.om.plans[fill.order_id] = EntryPlan(symbol=fill.symbol,strategy=fill.strategy,
                                                stop=Decimal('90'),target=Decimal('120'))
    identifier = store.journal_pending_fill(fill)
    original = store.kv_set
    def save(key,*args,**kwargs):
        if key == 'accounting_checkpoint_v1' and sys.argv[2] == 'before-commit':
            os._exit(73)
        return original(key,*args,**kwargs)
    store.kv_set = save
    async def protection(pos):
        os._exit(73)
    engine._ensure_protection = protection
    await engine._on_fill(fill,pending_id=identifier)
asyncio.run(main())
'''
    result = subprocess.run([sys.executable, '-c', script, str(path), when, str(tmp_path / 'runtime')],
                            env=os.environ.copy(), timeout=20)
    assert result.returncode == 73
    store = Store(path)
    assert len(store.open_positions()) == len(store.fills()) == int(committed)
    assert (store.kv_get('accounting_checkpoint_v1') is not None) is committed
    assert store.has_pending_fill()
    with store.transaction() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kv WHERE key LIKE 'fill_accounted:%'").fetchone()[0] == int(committed)
    store.close()


@pytest.mark.parametrize('fault', ['missing', 'extra', 'row-qty', 'payload-qty', 'both-qty', 'identity', 'fees'])
async def test_checkpoint_position_binding_refuses_restore_and_next_fill(engine, fault):
    import json
    from decimal import Decimal

    from tradebot.core.models import Fill, Position, Side
    from tradebot.portfolio.ledger import EntryPlan

    buy = Fill(order_id='bound-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    assert checkpoint['version'] == 2
    assert len(checkpoint['positions']) == 1
    if fault == 'extra':
        engine.store.save_position(Position(symbol='ETH/USDT', strategy='other', qty=Decimal('1'),
            avg_entry=Decimal('100'), stop=Decimal('90'), target=Decimal('120'),
            initial_stop=Decimal('90'), opened_at=START))
    else:
        with engine.store.transaction() as conn:
            row = conn.execute('SELECT id,payload FROM positions WHERE closed_at IS NULL').fetchone()
            payload = json.loads(row['payload'])
            if fault == 'missing':
                conn.execute('DELETE FROM positions')
            elif fault == 'row-qty':
                conn.execute("UPDATE positions SET qty='2.00000000'")
            elif fault == 'identity':
                conn.execute('UPDATE positions SET id=id+100')
            else:
                key = 'fees' if fault == 'fees' else 'qty'
                payload[key] = '2.00000000'
                conn.execute('UPDATE positions SET payload=?', (json.dumps(payload),))
                if fault in ('both-qty', 'fees'):
                    conn.execute(f'UPDATE positions SET {key}=?', ('2.00000000',))
    with pytest.raises(ValueError, match='accounting|position'):
        engine._restore_positions()
    # An already-running engine must not bless altered state on its next commit.
    sell = Fill(order_id='refused-sell', symbol=buy.symbol, strategy=buy.strategy, side=Side.SELL,
                price=Decimal('110'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    with pytest.raises(ValueError, match='accounting|position'):
        await engine._on_fill(sell, pending_id=engine.store.journal_pending_fill(sell))
    assert len(engine.store.fills()) == 1
    assert engine.store.kv_get('accounting_checkpoint_v1') == checkpoint
    assert not engine.killswitch.can_open_entries()


async def test_checkpoint_allows_stop_ratchet_without_rewriting_accounting(engine):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    buy = Fill(order_id='ratchet-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    pos = engine.ledger.get(buy.symbol, buy.strategy)
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    pos.stop = Decimal('95')
    pos.stop_order_id = 'updated-protection'
    pos.bars_held += 1
    engine.store.save_position(pos)
    engine._restore_positions()
    assert engine.store.accounting_position_state() == checkpoint['positions']
    assert engine.ledger.get(buy.symbol, buy.strategy).stop == 95
    sell = Fill(order_id='ratchet-sell', symbol=buy.symbol, strategy=buy.strategy, side=Side.SELL,
                price=Decimal('110'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    await engine._on_fill(sell, pending_id=engine.store.journal_pending_fill(sell))
    assert engine.store.kv_get('accounting_checkpoint_v1')['positions'] == []
    assert engine.store.kv_get('accounting_checkpoint_v1')['revision'] == 2


async def test_unbound_old_checkpoint_requires_explicit_recovery_not_silent_adoption(engine):
    engine.store.kv_set('accounting_checkpoint_v1', {'version': 1, 'revision': 1, 'quote': 'USDT',
        'totals': {'cash': '1000', 'fees_paid': '0', 'realized_pnl': '0', 'tax_reserve': '0',
                   'tds_paid': '0', 'gross_sales': '0'}})
    with pytest.raises(ValueError, match='position state mismatch'):
        engine._restore_positions()


async def test_stopped_trade_cooldown_is_committed_with_close_and_restored(fast_cfg):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    store = Store(fast_cfg.settings.db_path)
    engine = await Engine.build(fast_cfg, clock=SimClock(START), store=store)
    buy = Fill(order_id='cooldown-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=store.journal_pending_fill(buy))
    sell = Fill(order_id='cooldown-stop', symbol=buy.symbol, strategy=buy.strategy, side=Side.SELL,
                price=Decimal('90'), qty=Decimal('1'), fee=Decimal('1'), ts=START, reason='stop')
    await engine._on_fill(sell, pending_id=store.journal_pending_fill(sell))
    expected = START + timedelta(minutes=fast_cfg.risk.cooldown_minutes_after_stop)
    assert engine._cooldowns[buy.symbol] == expected
    assert len(store.fills()) == 2
    assert store.open_positions() == []
    engine.close()
    restored = await Engine.build(fast_cfg, clock=SimClock(START + timedelta(seconds=1)),
                                  store=Store(fast_cfg.settings.db_path))
    assert restored._cooldowns[buy.symbol] == expected
    restored.close()


@pytest.mark.parametrize('fault', ['cash', 'fees', 'nonfinite-cash', 'qty', 'entry', 'position-fees',
                                  'row-id', 'missing', 'wrong-key'])
async def test_memory_drift_cannot_be_blessed_by_next_fill_checkpoint(engine, fault):
    from decimal import Decimal

    from tradebot.core.models import Fill, Side
    from tradebot.portfolio.ledger import EntryPlan

    buy = Fill(order_id='memory-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    pos = engine.ledger.get(buy.symbol, buy.strategy)
    if fault == 'cash':
        engine.ledger.cash += 1
    elif fault == 'fees':
        engine.ledger.fees_paid += 1
    elif fault == 'nonfinite-cash':
        engine.ledger.cash = Decimal('NaN')
    elif fault == 'qty':
        pos.qty += 1
    elif fault == 'entry':
        pos.avg_entry += 1
    elif fault == 'position-fees':
        pos.fees += 1
    elif fault == 'row-id':
        pos.persisted_id += 1
    elif fault == 'missing':
        engine.ledger.positions.clear()
    else:
        engine.ledger.positions[('BTC/USDT', 'wrong-strategy')] = engine.ledger.positions.pop((buy.symbol, buy.strategy))
    sell = Fill(order_id='memory-sell', symbol=buy.symbol, strategy=buy.strategy, side=Side.SELL,
                price=Decimal('110'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    identifier = engine.store.journal_pending_fill(sell)
    with pytest.raises(ValueError, match='in-memory'):
        await engine._on_fill(sell, pending_id=identifier)
    assert len(engine.store.fills()) == 1
    assert engine.store.kv_get('accounting_checkpoint_v1') == checkpoint
    assert engine.store.kv_get('fill_accounted:' + identifier) is None
    assert engine.store.has_pending_fill()
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('fault', ['memory', 'persisted-position', 'checkpoint', 'cooldown', 'after-research'])
async def test_entry_integrity_gate_refuses_before_risk_or_submission(engine, monkeypatch, fault):
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Fill, OrderType, Side, Signal
    from tradebot.portfolio.ledger import EntryPlan

    buy = Fill(order_id='entry-integrity-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    signal = Signal(id='integrity-candidate', strategy='S1', symbol='ETH/USDT', timeframe='15m',
                    side=Side.BUY, entry_type=OrderType.MARKET, ts=START,
                    stop=Decimal('90'), target=Decimal('120'))
    if fault == 'memory':
        engine.ledger.cash += 1
    elif fault == 'persisted-position':
        with engine.store.transaction() as conn:
            conn.execute('DELETE FROM positions')
    elif fault == 'checkpoint':
        checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
        checkpoint['revision'] += 1
        engine.store.kv_set('accounting_checkpoint_v1', checkpoint)
    elif fault == 'cooldown':
        engine.store.record_loss_cooldown(signal.symbol, now=START, until=START + timedelta(minutes=30))
    else:
        engine._research_candidate_gate = lambda *args: {}

        async def research(*args):
            engine.ledger.cash += 1
            return Decimal('1')

        monkeypatch.setattr(engine, '_research_candidate_multiplier', research)

    def risk(*args):
        pytest.fail('inconsistent accounting reached entry risk sizing')

    async def submit(*args, **kwargs):
        pytest.fail('inconsistent accounting reached submission')

    monkeypatch.setattr(engine.risk, 'approve_entry', risk)
    monkeypatch.setattr(engine.om, 'submit_entry', submit)
    await engine._try_enter(signal, SimpleNamespace(mark=Decimal('100')))
    assert not engine.killswitch.can_open_entries()
    assert engine.store.has_execution_observation_fault()
    assert len(engine.store.fills()) == 1
    assert engine.store.events(kinds=['accounting_entry_refused'])


async def test_entry_integrity_local_hold_survives_failed_diagnostics(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import OrderType, Side, Signal

    signal = Signal(id='broken-diagnostics', strategy='S1', symbol='BTC/USDT', timeframe='15m',
                    side=Side.BUY, entry_type=OrderType.MARKET, ts=START,
                    stop=Decimal('90'), target=Decimal('120'))
    engine._cooldowns['BTC/USDT'] = START + timedelta(minutes=30)

    def fail(*args, **kwargs):
        raise OSError('diagnostics unavailable')

    monkeypatch.setattr(engine.store, 'latch_execution_observation_fault', fail)
    monkeypatch.setattr(engine.store, 'save_verdict', fail)
    assert engine._accounting_entry_ready(signal) is False
    assert not engine.killswitch.can_open_entries()


async def test_manager_rechecks_engine_accounting_after_rate_limit_wait(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Fill, OrderRequest, OrderType, Side
    from tradebot.portfolio.ledger import EntryPlan

    buy = Fill(order_id='manager-check-buy', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               price=Decimal('100'), qty=Decimal('1'), fee=Decimal('1'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._on_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    monkeypatch.setattr(engine.om.bucket, 'try_acquire', lambda: False)
    monkeypatch.setattr(engine.om.bucket, 'time_until', lambda: .1)

    async def wait(seconds):
        engine.ledger.cash += 1

    async def forbidden(*args, **kwargs):
        pytest.fail('drift during manager wait reached adapter submission')

    monkeypatch.setattr(engine.clock, 'sleep', wait)
    monkeypatch.setattr(engine.adapter, 'place_order', forbidden)
    request = OrderRequest(symbol='ETH/USDT', side=Side.BUY, type=OrderType.MARKET,
                            qty=Decimal('.1'), client_order_id='manager-drift', strategy='S1')
    assert await engine.om._place(request) is None
    assert engine.store.kv_get('accounting_checkpoint_v1') == checkpoint
    assert engine.store.has_execution_observation_fault()
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('failure', ['false', 'integer', 'error', 'async', 'replaced'])
async def test_bound_manager_admission_must_remain_synchronous_and_explicit(engine, failure):
    from decimal import Decimal

    from tradebot.core.models import OrderRequest, OrderType, Side
    from tradebot.execution.order_manager import OrderManager

    manager = OrderManager(engine.cfg, engine.adapter, engine.store, engine.killswitch, engine.clock)

    async def asynchronous(request):
        return True

    def check(request):
        if failure == 'false':
            return False
        if failure == 'integer':
            return 1
        if failure == 'error':
            raise ValueError('integrity unknown')
        if failure == 'async':
            return asynchronous(request)
        return True

    manager.bind_entry_admission(check)
    with pytest.raises(ValueError, match='only once'):
        manager.bind_entry_admission(check)
    if failure == 'replaced':
        manager._entry_admission = None
    request = OrderRequest(symbol='ETH/USDT', side=Side.BUY, type=OrderType.MARKET,
                            qty=Decimal('.1'), client_order_id='manager-admission', strategy='S1')
    assert manager._entry_accounting_ready(request) is False
    assert not engine.killswitch.can_open_entries()
    assert engine.store.has_execution_observation_fault()


async def test_restarted_manager_reject_storm_refuses_before_adapter(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import OrderRequest, OrderType, Side
    from tradebot.execution.order_manager import OrderManager

    for _ in range(engine.cfg.risk.rejects_limit):
        engine.store.log_event('order_rejected', {}, ts=START)
    manager = OrderManager(engine.cfg, engine.adapter, engine.store, engine.killswitch, engine.clock)

    async def forbidden(*args, **kwargs):
        pytest.fail('restored rejection storm reached adapter')

    monkeypatch.setattr(engine.adapter, 'place_order', forbidden)
    request = OrderRequest(symbol='BTC/USDT', side=Side.BUY, qty=Decimal('.1'), type=OrderType.MARKET,
                            strategy='S1', client_order_id='restored-storm')
    assert await manager._place(request) is None
    assert engine.killswitch.level is KillLevel.L1
    assert engine.killswitch.state['trigger'] == 'reject_storm'


async def test_manager_midnight_reset_cannot_erase_trailing_minute_quota(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import OrderRequest, OrderType, Side

    for _ in range(engine.cfg.risk.orders_per_minute):
        engine.store.log_event('order_submitted', {}, ts=START - timedelta(seconds=1))
    engine.om.reset_windows()
    assert engine.om.orders_last_minute == engine.cfg.risk.orders_per_minute
    assert engine.om.orders_today == 0

    async def forbidden(*args, **kwargs):
        pytest.fail('restored order quota reached adapter')

    monkeypatch.setattr(engine.adapter, 'place_order', forbidden)
    request = OrderRequest(symbol='BTC/USDT', side=Side.BUY, qty=Decimal('.1'), type=OrderType.MARKET,
                            strategy='S1', client_order_id='restored-quota')
    assert await engine.om._place(request) is None
    assert engine.store.count_events('order_quota_refused') == 1


async def test_unreadable_execution_window_latches_hold_not_zero_counts(engine, monkeypatch):
    def fail(**kwargs):
        raise OSError('history unavailable')

    monkeypatch.setattr(engine.store, 'execution_window_counts', fail)
    with pytest.raises(ValueError, match='history unavailable'):
        _ = engine.om.orders_last_minute
    assert not engine.killswitch.can_open_entries()
    assert engine.store.has_execution_observation_fault()


@pytest.mark.parametrize('recovered', [False, True])
@pytest.mark.parametrize('stage', ['order', 'event', 'reflection', 'transient-instrumentation'])
async def test_accepted_order_persistence_failure_holds_without_resubmission(engine, monkeypatch, stage, recovered):
    from decimal import Decimal

    from tradebot.core.models import Order, OrderRequest, OrderStatus, OrderType, Side
    from tradebot.execution.adapters.base import TransientExchangeError
    from tradebot.execution.order_manager import SubmissionPersistenceError

    request = OrderRequest(symbol='BTC/USDT', side=Side.BUY, qty=Decimal('.1'), type=OrderType.MARKET,
                            strategy='S1', client_order_id='accepted-unpersisted')
    order = Order(client_order_id=request.client_order_id, symbol=request.symbol, side=request.side,
                  type=request.type, qty=request.qty, strategy=request.strategy, status=OrderStatus.SUBMITTED,
                  exchange_order_id='venue-accepted', price=None)
    calls = []

    async def place(req):
        calls.append(req)
        if recovered:
            raise TransientExchangeError('response lost after venue acceptance')
        return order

    async def lookup(cid):
        return order

    original_log = engine.store.log_event

    def log(kind, *args, **kwargs):
        if stage == 'event' and kind in ('order_submitted', 'order_recovered'):
            raise OSError('acceptance event persistence failed')
        return original_log(kind, *args, **kwargs)

    def persist(*args, **kwargs):
        if stage == 'transient-instrumentation':
            raise TransientExchangeError('local hook failed, not venue transport')
        raise OSError('local persistence failed')

    monkeypatch.setattr(engine.adapter, 'place_order', place)
    monkeypatch.setattr(engine.adapter, 'get_order', lookup)
    monkeypatch.setattr(engine.store, 'log_event', log)
    if stage in ('order', 'transient-instrumentation'):
        monkeypatch.setattr(engine.store, 'upsert_order', persist)
    elif stage == 'reflection':
        monkeypatch.setattr(engine.store, 'reflect_entry_quota', persist)
    with pytest.raises(SubmissionPersistenceError, match='reconciliation required'):
        await engine.om._place(request)
    assert len(calls) == 1
    assert engine.store.count_events('order_submitted') == 0
    assert engine.store.count_events('order_recovered') == 0
    assert engine.store.open_orders() == []
    with engine.store.transaction() as conn:
        row = conn.execute('SELECT reflected,accepted_event_id FROM entry_quota_reservations').fetchone()
        assert row['reflected'] == 0 and row['accepted_event_id'] is None
    assert engine.store.execution_window_counts(now=START, reject_seconds=300)['minute'] == 1
    assert not engine.killswitch.can_open_entries()
    assert engine.store.has_execution_observation_fault()
    assert engine.store.events(kinds=['accepted_order_persistence_failed'])


@pytest.mark.parametrize('stage', ['rate-wait', 'placement', 'lookup', 'backoff'])
@pytest.mark.parametrize('diagnostics_fail', [False, True])
async def test_manager_cancellation_preserves_uncertainty_and_original_exception(engine, monkeypatch, stage, diagnostics_fail):
    import asyncio
    from decimal import Decimal

    from tradebot.core.models import OrderRequest, OrderType, Side
    from tradebot.execution.adapters.base import TransientExchangeError

    entered = asyncio.Event()
    calls = []

    async def pause(*args):
        entered.set()
        await asyncio.Event().wait()

    async def place(req):
        calls.append(req)
        if stage == 'placement':
            await pause()
        raise TransientExchangeError('response uncertain')

    async def lookup(*args):
        if stage == 'lookup':
            await pause()
        return None

    monkeypatch.setattr(engine.adapter, 'place_order', place)
    monkeypatch.setattr(engine.adapter, 'get_order', lookup)
    if stage in ('rate-wait', 'backoff'):
        monkeypatch.setattr(engine.clock, 'sleep', pause)
    if stage == 'rate-wait':
        monkeypatch.setattr(engine.om.bucket, 'try_acquire', lambda: False)
        monkeypatch.setattr(engine.om.bucket, 'time_until', lambda: .1)
    request = OrderRequest(symbol='BTC/USDT', side=Side.BUY, qty=Decimal('.1'), type=OrderType.MARKET,
                            strategy='S1', client_order_id='manager-canceled')
    task = asyncio.create_task(engine.om._place(request))
    await asyncio.wait_for(entered.wait(), timeout=2)
    if diagnostics_fail:
        def fail(*args, **kwargs):
            raise OSError('diagnostics unavailable')
        monkeypatch.setattr(engine.store, 'latch_execution_observation_fault', fail)
        monkeypatch.setattr(engine.store, 'log_event', fail)
    task.cancel('manager interrupted')
    with pytest.raises(asyncio.CancelledError, match='manager interrupted'):
        await task
    assert not engine.killswitch.can_open_entries()
    assert len(calls) == (0 if stage == 'rate-wait' else 1)
    with engine.store.transaction() as conn:
        records = conn.execute('SELECT reflected FROM entry_quota_reservations').fetchall()
    assert len(records) == (0 if stage == 'rate-wait' else 1)
    assert all(row['reflected'] == 0 for row in records)
    assert engine.store.count_events('order_submitted') == 0
    if not diagnostics_fail:
        assert engine.store.has_execution_observation_fault()
        assert engine.store.events(kinds=['submission_interrupted'])


@pytest.mark.parametrize('persistence_fails', [False, True])
async def test_entry_plan_retention_precedes_adapter_and_failure_prevents_submission(fast_cfg, monkeypatch, persistence_fails):
    from decimal import Decimal

    from tradebot.core.models import Order, OrderStatus, OrderType, Side, Signal
    from tradebot.execution.entry_plans import read_entry_plan
    from tradebot.portfolio.ledger import EntryPlan

    engine = await Engine.build(fast_cfg, clock=SimClock(START), store=Store(fast_cfg.settings.db_path))
    signal = Signal(id='durable-plan', strategy='S1', symbol='BTC/USDT', timeframe='15m',
                    side=Side.BUY, entry_type=OrderType.MARKET, ts=START,
                    stop=Decimal('90'), target=Decimal('120'))
    plan = EntryPlan(symbol=signal.symbol, strategy=signal.strategy, signal_id=signal.id,
                     stop=signal.stop, target=signal.target, atr=Decimal('.123456789'))
    calls = []

    async def place(req):
        calls.append(req)
        context = read_entry_plan(Path(fast_cfg.settings.db_path), req.client_order_id)
        assert context['context']['plan']['atr'] == '0.123456789'
        assert context['context']['request']['signal_id'] == signal.id
        return Order(client_order_id=req.client_order_id, symbol=req.symbol, side=req.side, type=req.type,
                     qty=req.qty, price=req.price, strategy=req.strategy, signal_id=req.signal_id,
                     status=OrderStatus.SUBMITTED)

    def fail(*args, **kwargs):
        raise OSError('entry plan persistence failed')

    monkeypatch.setattr(engine.adapter, 'place_order', place)
    if persistence_fails:
        monkeypatch.setattr('tradebot.execution.order_manager.retain_entry_plan', fail)
        with pytest.raises(OSError, match='plan persistence'):
            await engine.om.submit_entry(signal, Decimal('.1'), plan=plan)
        assert calls == []
        assert not engine.killswitch.can_open_entries()
    else:
        order = await engine.om.submit_entry(signal, Decimal('.1'), plan=plan)
        assert order is not None
        assert len(calls) == 1
    engine.close()


@pytest.mark.parametrize('fault', ['none', 'memory', 'missing-memory', 'stored', 'missing-stored'])
async def test_fill_plan_consumption_requires_unchanged_submission_binding(engine, monkeypatch, fault):
    from decimal import Decimal

    from tradebot.core.models import Order, OrderStatus, OrderType, Side, Signal
    from tradebot.portfolio.ledger import EntryPlan

    signal = Signal(id='bound-plan', strategy='S1', symbol='BTC/USDT', timeframe='15m',
                    side=Side.BUY, entry_type=OrderType.MARKET, ts=START,
                    stop=Decimal('90'), target=Decimal('120'))
    plan = EntryPlan(symbol=signal.symbol, strategy=signal.strategy, signal_id=signal.id,
                     stop=signal.stop, target=signal.target)

    async def place(req):
        return Order(client_order_id=req.client_order_id, symbol=req.symbol, side=req.side, type=req.type,
                     qty=req.qty, price=req.price, strategy=req.strategy, signal_id=req.signal_id,
                     status=OrderStatus.SUBMITTED)

    monkeypatch.setattr(engine.adapter, 'place_order', place)
    order = await engine.om.submit_entry(signal, Decimal('.1'), plan=plan)
    assert order is not None
    cid = order.client_order_id
    if fault == 'memory':
        plan.stop = Decimal('80')
    elif fault == 'missing-memory':
        engine.om.plans.pop(cid)
    elif fault in ('stored', 'missing-stored'):
        with engine.store.transaction() as conn:
            if fault == 'stored':
                conn.execute("UPDATE entry_plan_intents SET digest=? WHERE client_order_id=?", ('0' * 64, cid))
            else:
                conn.execute('DELETE FROM entry_plan_intents WHERE client_order_id=?', (cid,))
    if fault == 'none':
        assert engine.om.plan_for(cid) is plan
        assert engine.om.plan_for(cid) is None  # Later partial fills reuse the existing position.
    else:
        with pytest.raises(ValueError):
            engine.om.plan_for(cid)
        assert not engine.killswitch.can_open_entries()
        assert engine.store.has_execution_observation_fault()
        if fault != 'missing-memory':
            assert engine.om.plans[cid] is plan


@pytest.mark.parametrize('fault', ['symbol', 'strategy', 'side', 'qty'])
async def test_bound_entry_callback_conflict_preserves_accounting_and_pending_fill(engine, fault):
    from dataclasses import replace
    from decimal import Decimal

    from tradebot.core.models import Fill, OrderRequest, OrderType, Side
    from tradebot.execution.entry_plans import retain_entry_plan
    from tradebot.portfolio.ledger import EntryPlan

    request = OrderRequest(symbol='BTC/USDT', strategy='S1', signal_id='bound', client_order_id='bound-fill',
                           side=Side.BUY, type=OrderType.MARKET, qty=Decimal('.1'))
    plan = EntryPlan(symbol=request.symbol, strategy=request.strategy, stop=Decimal('90'), target=Decimal('120'))
    engine.om.plans[request.client_order_id] = plan
    digest = retain_entry_plan(engine.store, request, plan, mode='paper')
    engine.om._retained_plan_digests[request.client_order_id] = digest
    engine.om._entry_request_digests[request.client_order_id] = digest
    fill = Fill(order_id=request.client_order_id, symbol=request.symbol, strategy=request.strategy,
                side=Side.BUY, qty=Decimal('.01'), price=Decimal('100'), fee=Decimal('0'), ts=START)
    if fault in ('symbol', 'strategy'):
        fill = replace(fill, **{fault: 'other'})
    elif fault == 'side':
        fill = replace(fill, side=Side.SELL)
    else:
        fill = replace(fill, qty=Decimal('1'))
    before = engine.ledger.cash
    pending = engine.store.journal_pending_fill(fill)
    with pytest.raises(ValueError, match='conflicts'):
        await engine._apply_pending_fill(fill, pending_id=pending)
    assert engine.ledger.cash == before
    assert engine.ledger.positions == {}
    assert engine.om.plans[request.client_order_id] is plan
    assert not engine.killswitch.can_open_entries()
    engine.store.require_pending_fill(pending, fill)
    assert engine.store.kv_get('fill_processing:' + pending) is None
    assert engine.store.kv_get('accounting_checkpoint_v1') is None


async def test_cumulative_entry_overfill_refused_after_first_partial_accounting(engine, monkeypatch):
    from dataclasses import replace
    from decimal import Decimal

    from tradebot.core.models import Fill, OrderRequest, OrderType, Side
    from tradebot.execution.entry_plans import retain_entry_plan
    from tradebot.portfolio.ledger import EntryPlan

    request = OrderRequest(symbol='BTC/USDT', strategy='S1', client_order_id='partial-bound',
                           side=Side.BUY, type=OrderType.MARKET, qty=Decimal('.1'))
    plan = EntryPlan(symbol=request.symbol, strategy=request.strategy, stop=Decimal('90'), target=Decimal('120'))
    digest = retain_entry_plan(engine.store, request, plan, mode='paper')
    engine.om.plans[request.client_order_id] = plan
    engine.om._retained_plan_digests[request.client_order_id] = digest
    engine.om._entry_request_digests[request.client_order_id] = digest

    async def protected(pos):
        pass

    monkeypatch.setattr(engine, '_ensure_protection', protected)
    fill = Fill(order_id=request.client_order_id, symbol=request.symbol, strategy=request.strategy,
                side=Side.BUY, qty=Decimal('.06'), price=Decimal('100'), fee=Decimal('0'), ts=START)
    await engine._apply_pending_fill(fill, pending_id=engine.store.journal_pending_fill(fill))
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    cash = engine.ledger.cash
    second = replace(fill, qty=Decimal('.05'))
    pending = engine.store.journal_pending_fill(second)
    with pytest.raises(ValueError, match='cumulative.*exceeds'):
        await engine._apply_pending_fill(second, pending_id=pending)
    assert engine.ledger.cash == cash
    assert engine.ledger.get(fill.symbol, fill.strategy).qty == Decimal('.06')
    assert engine.store.kv_get('accounting_checkpoint_v1') == checkpoint
    engine.store.require_pending_fill(pending, second)
    assert not engine.killswitch.can_open_entries()


async def test_manager_exit_request_caps_partial_accounting_below_available_position(engine, monkeypatch):
    from dataclasses import replace
    from decimal import Decimal

    from tradebot.core.models import Fill, Order, OrderStatus, Side
    from tradebot.portfolio.ledger import EntryPlan

    async def protected(pos):
        pass

    monkeypatch.setattr(engine, '_ensure_protection', protected)
    buy = Fill(order_id='initial', symbol='BTC/USDT', strategy='S1', side=Side.BUY,
               qty=Decimal('.2'), price=Decimal('100'), fee=Decimal('0'), ts=START)
    engine.om.plans[buy.order_id] = EntryPlan(symbol=buy.symbol, strategy=buy.strategy,
                                             stop=Decimal('90'), target=Decimal('120'))
    await engine._apply_pending_fill(buy, pending_id=engine.store.journal_pending_fill(buy))
    position = engine.ledger.get(buy.symbol, buy.strategy)

    async def place(req):
        assert req.reduce_only
        with engine.store.transaction() as conn:
            assert conn.execute('SELECT 1 FROM order_request_intents WHERE client_order_id=?',
                                (req.client_order_id,)).fetchone() is not None
        return Order(client_order_id=req.client_order_id, symbol=req.symbol, side=req.side, type=req.type,
                     qty=req.qty, price=req.price, strategy=req.strategy, signal_id=req.signal_id,
                     reduce_only=True, status=OrderStatus.SUBMITTED)

    monkeypatch.setattr(engine.adapter, 'place_order', place)
    order = await engine.om.submit_exit(buy.symbol, Decimal('.05'), buy.strategy, 'partial',
                                        position_id=position.persisted_id)
    assert order is not None
    sell = replace(buy, order_id=order.client_order_id, side=Side.SELL, qty=Decimal('.03'))
    await engine._apply_pending_fill(sell, pending_id=engine.store.journal_pending_fill(sell))
    cash = engine.ledger.cash
    checkpoint = engine.store.kv_get('accounting_checkpoint_v1')
    pending = engine.store.journal_pending_fill(sell)
    with pytest.raises(ValueError, match='cumulative.*exceeds'):
        await engine._apply_pending_fill(sell, pending_id=pending)
    assert position.qty == Decimal('.17')  # Position capacity alone would allow the invalid second fill.
    assert engine.ledger.cash == cash
    assert engine.store.kv_get('accounting_checkpoint_v1') == checkpoint
    engine.store.require_pending_fill(pending, sell)
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('exit_request', [False, True])
async def test_all_manager_requests_refuse_adapter_io_when_intent_retention_fails(engine, monkeypatch, exit_request):
    from decimal import Decimal

    from tradebot.core.models import OrderRequest, OrderType, Side

    calls = []

    async def place(req):
        calls.append(req)

    def failed(*args, **kwargs):
        raise OSError('request retention unavailable')

    monkeypatch.setattr(engine.adapter, 'place_order', place)
    monkeypatch.setattr('tradebot.execution.order_manager.retain_request', failed)
    request = OrderRequest(symbol='BTC/USDT', strategy='S1', side=Side.SELL if exit_request else Side.BUY,
                           qty=Decimal('.1'), type=OrderType.MARKET, reduce_only=exit_request)
    with pytest.raises(OSError, match='request retention'):
        await engine.om._place(request)
    assert calls == []
    assert not engine.killswitch.can_open_entries()


@pytest.mark.parametrize('fault', ['none', 'retention', 'callback-qty', 'missing-row'])
async def test_protective_request_binding_precedes_io_and_covers_callbacks(engine, monkeypatch, fault):
    import json
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Fill, Order, OrderStatus, Position, Side

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    engine.store.save_position(pos)
    calls = []

    async def place(request):
        calls.append(request)
        with engine.store.transaction() as conn:
            row = conn.execute('SELECT payload FROM order_request_intents WHERE client_order_id=?',
                               (request.client_order_id,)).fetchone()
        payload = json.loads(row['payload'])
        assert payload['mode'] == 'testnet'
        assert payload['request']['qty'] == '1'
        assert payload['request']['stop_price'] == str(request.stop_price)
        assert engine.store.has_pending_submission()
        return Order(client_order_id=request.client_order_id, symbol=request.symbol, strategy=request.strategy,
                     side=request.side, type=request.type, qty=request.qty, price=None,
                     stop_price=request.stop_price, reduce_only=True, status=OrderStatus.SUBMITTED)

    def fail(*args, **kwargs):
        raise OSError('protection request retention failed')

    original = engine.adapter
    engine.adapter = SimpleNamespace(mode=Mode.TESTNET, place_order=place, get_market_rules=original.get_market_rules)
    if fault == 'retention':
        monkeypatch.setattr('tradebot.execution.order_manager.retain_request', fail)
    try:
        if fault == 'retention':
            with pytest.raises(OSError, match='retention'):
                await engine._ensure_protection(pos)
            assert calls == []
            assert engine.store.has_pending_submission()
            assert not engine.killswitch.can_open_entries()
            return
        await engine._ensure_protection(pos)
        fill = Fill(order_id=pos.stop_order_id, symbol=pos.symbol, strategy=pos.strategy, side=Side.SELL,
                    price=Decimal('90'), qty=Decimal('2') if fault == 'callback-qty' else Decimal('.1'),
                    fee=Decimal('0'), ts=START)
        if fault == 'missing-row':
            with engine.store.transaction() as conn:
                conn.execute('DELETE FROM order_request_intents')
        if fault == 'none':
            engine.om.require_fill_request(fill)
        else:
            with pytest.raises(ValueError):
                engine.om.require_fill_request(fill)
            assert not engine.killswitch.can_open_entries()
    finally:
        engine.adapter = original


@pytest.mark.parametrize('stage', ['order', 'position', 'acknowledgement'])
@pytest.mark.parametrize('interrupted', [False, True])
async def test_protective_acceptance_persistence_is_atomic_and_restores_memory(engine, monkeypatch, stage, interrupted):
    import asyncio
    from decimal import Decimal
    from types import SimpleNamespace

    from tradebot.core.models import Order, OrderStatus, Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START)
    engine.store.save_position(pos)
    calls = []

    async def place(req):
        calls.append(req)
        return Order(client_order_id=req.client_order_id, symbol=req.symbol, strategy=req.strategy,
                     side=req.side, type=req.type, qty=req.qty, price=None, stop_price=req.stop_price,
                     reduce_only=True, status=OrderStatus.SUBMITTED)

    error_type = asyncio.CancelledError if interrupted else OSError
    method = {'order': 'upsert_order', 'position': 'save_position',
              'acknowledgement': 'acknowledge_order_submission'}[stage]
    original_method = getattr(engine.store, method)

    def fail_after_write(*args, **kwargs):
        original_method(*args, **kwargs)
        raise error_type('protective acceptance persistence interrupted')

    monkeypatch.setattr(engine.store, method, fail_after_write)
    original = engine.adapter
    engine.adapter = SimpleNamespace(mode=Mode.TESTNET, place_order=place, get_market_rules=original.get_market_rules)
    try:
        with pytest.raises(error_type, match='acceptance persistence'):
            await engine._ensure_protection(pos)
        assert len(calls) == 1
        assert pos.stop_order_id is None
        assert engine.store.open_positions()[0].stop_order_id is None
        assert engine.store.has_pending_submission()
        assert engine.store.events(kinds=['order_submission_observed']) == []
        with engine.store.transaction() as conn:
            assert conn.execute('SELECT COUNT(*) FROM orders WHERE client_order_id=?',
                                (calls[0].client_order_id,)).fetchone()[0] == 0
            assert conn.execute('SELECT COUNT(*) FROM order_request_intents WHERE client_order_id=?',
                                (calls[0].client_order_id,)).fetchone()[0] == 1
        assert not engine.killswitch.can_open_entries()
        assert engine.store.has_execution_observation_fault()
    finally:
        engine.adapter = original


@pytest.mark.parametrize('stage', ['cancel', 'replacement'])
@pytest.mark.parametrize('diagnostics_fail', [False, True])
async def test_interrupted_protection_to_exit_transition_preserves_original_cancellation(engine, monkeypatch, stage, diagnostics_fail):
    import asyncio
    from decimal import Decimal

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START,
                   stop_order_id='old-protection')
    engine.store.save_position(pos)
    engine.ledger.positions[(pos.symbol, pos.strategy)] = pos
    entered = asyncio.Event()
    submissions = []

    async def pause():
        entered.set()
        await asyncio.Event().wait()

    async def cancel(*args):
        if stage == 'cancel':
            await pause()
        return True

    async def submit(**kwargs):
        submissions.append(kwargs)
        await pause()

    def failed(*args, **kwargs):
        raise OSError('diagnostics unavailable')

    monkeypatch.setattr(engine.adapter, 'cancel_order', cancel)
    monkeypatch.setattr(engine.om, 'submit_exit', submit)
    task = asyncio.create_task(engine._exit_position(pos, 'test'))
    await asyncio.wait_for(entered.wait(), timeout=2)
    if diagnostics_fail:
        monkeypatch.setattr(engine.store, 'latch_execution_observation_fault', failed)
    task.cancel('exit transition interrupted')
    with pytest.raises(asyncio.CancelledError, match='exit transition interrupted'):
        await task
    assert not engine.killswitch.can_open_entries()
    assert engine.store.has_pending_cancellation()
    assert engine._exiting == {}
    assert len(submissions) == (1 if stage == 'replacement' else 0)
    expected = 'old-protection' if stage == 'cancel' else None
    assert pos.stop_order_id == expected
    assert engine.store.open_positions()[0].stop_order_id == expected


async def test_post_cancel_position_write_failure_rolls_back_stop_link_and_does_not_submit(engine, monkeypatch):
    from decimal import Decimal

    from tradebot.core.models import Position

    pos = Position(symbol='BTC/USDT', strategy='S1', qty=Decimal('1'), avg_entry=Decimal('100'),
                   stop=Decimal('90'), target=Decimal('120'), initial_stop=Decimal('90'), opened_at=START,
                   stop_order_id='old-protection')
    engine.store.save_position(pos)
    engine.ledger.positions[(pos.symbol, pos.strategy)] = pos

    async def cancel(*args):
        return True

    async def forbidden(**kwargs):
        pytest.fail('exit submitted after position write failure')

    original = engine.store.save_position

    def failed(value):
        original(value)
        raise OSError('post cancel write failed')

    monkeypatch.setattr(engine.adapter, 'cancel_order', cancel)
    monkeypatch.setattr(engine.om, 'submit_exit', forbidden)
    monkeypatch.setattr(engine.store, 'save_position', failed)
    with pytest.raises(OSError, match='post cancel write failed'):
        await engine._exit_position(pos, 'test')
    assert pos.stop_order_id == 'old-protection'
    assert engine.store.open_positions()[0].stop_order_id == 'old-protection'
    assert engine.store.has_pending_cancellation()
    assert not engine.killswitch.can_open_entries()
    assert engine._exiting == {}
