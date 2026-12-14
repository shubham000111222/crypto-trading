"""The live ccxt adapter, exercised through a fake exchange.

The adapter cannot be run against a real venue from this repository (no exchange egress,
no keys), and untested code on a money path is the worst kind. So everything between the
bot and the network is tested here against a fake that behaves like a ccxt exchange: the
same method names, the same shapes of dictionary, and the same exceptions. What is *not*
covered is ccxt's own HTTP layer and the venue's real behaviour - the module says so.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC
from decimal import Decimal
from typing import Any

import pytest

from tradebot.config import Mode, load_config
from tradebot.core.clock import Clock
from tradebot.core.models import KillLevel, OrderRequest, OrderStatus, OrderType, Side
from tradebot.core.store import Store
from tradebot.data.hub import MarketData
from tradebot.execution.adapters.base import PermanentExchangeError, TransientExchangeError
from tradebot.execution.adapters.ccxt_live import CcxtLiveAdapter
from tradebot.risk.killswitch import KillSwitch

SYMBOL = "BTC/USDT"


class FakeCcxtError(Exception):
    """A ccxt-shaped error: the adapter classifies by exception *name*."""


class RateLimitExceeded(FakeCcxtError):
    pass


class NetworkError(FakeCcxtError):
    pass


class OrderNotFound(FakeCcxtError):
    pass


class BadSymbol(FakeCcxtError):
    pass


MARKETS: dict[str, dict[str, Any]] = {
    SYMBOL: {
        "limits": {"amount": {"min": 0.0001}, "cost": {"min": 5.0}},
        "precision": {"price": 2, "amount": 6},
        "maker": 0.0002,
        "taker": 0.0004,
    },
    "ETH/USDT": {
        "limits": {"amount": {"min": 0.001}, "cost": {"min": 5.0}},
        "precision": {"price": 2, "amount": 4},
        "maker": 0.0002,
        "taker": 0.0004,
    },
}


class FakeExchange:
    """Just enough of the ccxt async interface to run the adapter's real code paths."""

    def __init__(self, *, fail_on_create: Exception | None = None, symbols: list[str] | None = None) -> None:
        # every configured symbol must exist, or connect() refuses - which is the point
        self.markets = {
            symbol: MARKETS.get(symbol, MARKETS[SYMBOL]) for symbol in (symbols or list(MARKETS))
        }
        from copy import deepcopy

        self.markets = deepcopy(self.markets)
        self.id = "binance"
        for symbol, market in self.markets.items():
            market.update(spot=True, id=symbol.replace("/", ""), info={"filters": [
                {"filterType": "MIN_NOTIONAL", "applyToMarket": True, "minNotional": "5", "avgPriceMins": 5}
            ]})
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.created: list[dict[str, Any]] = []
        self.order_state: dict[str, dict[str, Any]] = {}
        self.fail_on_create = fail_on_create
        self.balance: dict[str, Any] = {"free": {"USDT": 250.0, "BTC": 0.01}, "total": {}}
        self.permissions: Any = {"info": {"enableWithdrawals": False, "ipRestrict": True}}
        self.book: dict[str, Any] = {
            "bids": [[44000.0, 0.5], [43990.0, 1.0]],
            "asks": [[44010.0, 0.4], [44020.0, 0.9]],
        }
        self.closed = False
        self.sandbox = False

    async def public_get_avgprice(self, params):
        from datetime import datetime

        return {"price": "44000", "mins": 5, "closeTime": int(datetime.now(UTC).timestamp() * 1000)}

    async def load_markets(self) -> dict[str, Any]:
        self.calls.append(("load_markets", (), {}))
        return self.markets

    def set_sandbox_mode(self, enabled: bool) -> None:
        self.sandbox = enabled

    async def fetch_permissions(self) -> Any:
        if isinstance(self.permissions, Exception):
            raise self.permissions
        return self.permissions

    async def create_order(
        self, symbol: str, type: str, side: str, amount: float, price: float | None, params: dict[str, Any]
    ) -> dict[str, Any]:
        self.calls.append(("create_order", (symbol, type, side, amount, price), dict(params)))
        if self.fail_on_create is not None:
            raise self.fail_on_create
        order_id = f"x{len(self.created) + 1}"
        self.created.append(
            {"symbol": symbol, "type": type, "side": side, "amount": amount, "price": price, "params": params}
        )
        state = {"status": "open", "filled": 0.0, "average": None, "id": order_id}
        self.order_state[order_id] = state
        return dict(state, fee={"cost": 0.0})

    async def cancel_order(self, order_id: str, symbol: str) -> dict[str, Any]:
        self.calls.append(("cancel_order", (order_id, symbol), {}))
        if order_id not in self.order_state:
            raise OrderNotFound("unknown order")
        self.order_state[order_id]["status"] = "canceled"
        return self.order_state[order_id]

    async def fetch_order(self, order_id: str, symbol: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("fetch_order", (order_id, symbol), dict(params)))
        if order_id not in self.order_state:
            raise OrderNotFound("unknown order")
        return dict(self.order_state[order_id])

    async def fetch_balance(self) -> dict[str, Any]:
        self.calls.append(("fetch_balance", (), {}))
        return self.balance

    async def fetch_order_book(self, symbol: str, levels: int) -> dict[str, Any]:
        self.calls.append(("fetch_order_book", (symbol, levels), {}))
        return self.book

    async def close(self) -> None:
        self.closed = True


def build(exchange: FakeExchange) -> CcxtLiveAdapter:
    cfg = load_config()
    cfg = replace(cfg, settings=cfg.settings.model_copy(update={"mode": Mode.LIVE}))
    market = MarketData(cfg.symbol_names(), timeframes=())
    return CcxtLiveAdapter(cfg, market, Clock(), exchange=exchange,
                           killswitch=KillSwitch(Store(":memory:"), kill_file=None, mode=Mode.LIVE))


def adapter_with(**kwargs: Any) -> tuple[CcxtLiveAdapter, FakeExchange]:
    exchange = FakeExchange(symbols=load_config().symbol_names(), **kwargs)
    adapter = build(exchange)
    asyncio.run(adapter.connect())
    return adapter, exchange


def request(**overrides: Any) -> OrderRequest:
    payload: dict[str, Any] = {
        "symbol": SYMBOL,
        "side": Side.BUY,
        "qty": Decimal("0.00331234"),
        "type": OrderType.LIMIT,
        "price": Decimal("44000.567"),
        "client_order_id": "tb-abc123",
        "strategy": "S1_ema_trend",
        "signal_id": "sig-1",
        "sized_ramp_multiplier": Decimal("0.10"),
    }
    payload.update(overrides)
    return OrderRequest(**payload)


class TestConnect:
    def test_rules_come_from_the_venue_not_from_the_adapter(self):
        adapter, _ = adapter_with()
        rules = adapter.get_market_rules(SYMBOL)
        assert rules.tick_size == Decimal("0.01")
        assert rules.min_qty == Decimal("0.0001")
        assert rules.min_notional == Decimal("5")
        assert rules.taker_fee == Decimal("0.0004")

    def test_a_symbol_the_venue_does_not_list_stops_the_connect(self):
        cfg = load_config()
        exchange = FakeExchange(symbols=[SYMBOL])
        adapter = CcxtLiveAdapter(cfg, MarketData(cfg.symbol_names(), timeframes=()), Clock(), exchange=exchange)
        with pytest.raises(ValueError, match="not listed"):
            asyncio.run(adapter.connect())

    def test_unknown_rules_raise_rather_than_guessing(self):
        adapter, _ = adapter_with()
        with pytest.raises(KeyError):
            adapter.get_market_rules("DOGE/USDT")


class TestOrders:
    def test_a_limit_order_carries_its_client_id_and_rounded_numbers(self):
        adapter, exchange = adapter_with()
        order = asyncio.run(adapter.place_order(request()))
        assert order.exchange_order_id == "x1"
        assert order.qty == Decimal("0.003312"), "qty rounded to the lot step"
        assert order.price == Decimal("44000.56"), "a buy price rounds DOWN, never up"
        method, args, params = exchange.calls[-1]
        assert method == "create_order"
        assert args[0] == SYMBOL and args[1] == "limit" and args[2] == "buy"
        assert params["newClientOrderId"] == "tb-abc123", "retries must not duplicate"

    def test_a_sell_price_rounds_up_so_the_bot_never_asks_for_less(self):
        adapter, _ = adapter_with()
        order = asyncio.run(adapter.place_order(request(side=Side.SELL)))
        assert order.price == Decimal("44000.57")

    def test_the_same_client_id_is_never_sent_twice(self):
        adapter, exchange = adapter_with()
        asyncio.run(adapter.place_order(request()))
        again = asyncio.run(adapter.place_order(request()))
        assert again.exchange_order_id == "x1"
        assert len([c for c in exchange.calls if c[0] == "create_order"]) == 1

    def test_a_limit_order_without_a_price_is_refused_before_any_call(self):
        adapter, exchange = adapter_with()
        with pytest.raises(PermanentExchangeError, match="requires a price"):
            asyncio.run(adapter.place_order(request(price=None)))
        assert not [c for c in exchange.calls if c[0] == "create_order"]

    def test_a_venue_error_is_translated_not_leaked(self):
        adapter, _ = adapter_with(fail_on_create=RateLimitExceeded("too many requests"))
        with pytest.raises(TransientExchangeError):
            asyncio.run(adapter.place_order(request()))

    def test_an_unknown_error_is_permanent(self):
        adapter, _ = adapter_with(fail_on_create=BadSymbol("no such symbol"))
        with pytest.raises(PermanentExchangeError):
            asyncio.run(adapter.place_order(request()))

    def test_a_stop_order_carries_its_trigger(self):
        adapter, exchange = adapter_with()
        asyncio.run(
            adapter.place_order(
                request(type=OrderType.STOP_MARKET, price=None, stop_price=Decimal("43000"))
            )
        )
        _, args, params = exchange.calls[-1]
        assert args[1] == "stop_market"
        assert params["stopPrice"] == 43000.0

    def test_cancel_marks_the_order_and_reports_success(self):
        adapter, _ = adapter_with()
        order = asyncio.run(adapter.place_order(request()))
        assert asyncio.run(adapter.cancel_order(order.client_order_id)) is True
        assert adapter.orders[order.client_order_id].status is OrderStatus.CANCELED

    def test_cancelling_something_unknown_is_false_not_an_error(self):
        adapter, _ = adapter_with()
        assert asyncio.run(adapter.cancel_order("nope")) is False

    def test_cancel_all_only_touches_open_orders(self):
        adapter, _ = adapter_with()
        asyncio.run(adapter.place_order(request()))
        asyncio.run(adapter.place_order(request(client_order_id="tb-2")))
        assert asyncio.run(adapter.cancel_all()) == 2
        assert asyncio.run(adapter.cancel_all()) == 0


class TestFillDetection:
    def test_a_partial_fill_is_emitted_once_and_only_for_the_delta(self):
        adapter, exchange = adapter_with()
        asyncio.run(adapter.place_order(request()))
        fills: list[Any] = []
        adapter.on_fill = fills.append

        exchange.order_state["x1"].update({"status": "partially_filled", "filled": 0.001, "average": 44000.5})
        asyncio.run(adapter.drain_pending())
        assert len(fills) == 1
        assert fills[0].qty == Decimal("0.001")
        assert fills[0].price == Decimal("44000.5")

        asyncio.run(adapter.drain_pending())
        assert len(fills) == 1, "the same fill must not be counted twice"

        exchange.order_state["x1"].update({"status": "closed", "filled": 0.003312, "average": 44000.5})
        asyncio.run(adapter.drain_pending())
        assert len(fills) == 2
        assert fills[1].qty == Decimal("0.002312"), "only the new quantity"

    def test_terminal_order_fill_is_retried_after_callback_failure(self):
        adapter, exchange = adapter_with()
        order = asyncio.run(adapter.place_order(request()))
        exchange.order_state["x1"].update({"status": "canceled", "filled": 0.001, "average": 44000.5})

        def fail(_fill):
            raise RuntimeError("journal unavailable")

        adapter.on_fill = fail
        with pytest.raises(RuntimeError, match="journal unavailable"):
            asyncio.run(adapter.drain_pending())
        assert adapter.seen_fills.get(order.client_order_id, Decimal("0")) == 0
        fills: list[Any] = []
        adapter.on_fill = fills.append
        asyncio.run(adapter.drain_pending())
        assert len(fills) == 1 and fills[0].qty == Decimal("0.001")
        asyncio.run(adapter.drain_pending())
        assert len(fills) == 1

    def test_the_fee_comes_from_the_venue_taker_fee(self):
        adapter, exchange = adapter_with()
        asyncio.run(adapter.place_order(request(qty=Decimal("0.01"))))
        fills: list[Any] = []
        adapter.on_fill = fills.append
        exchange.order_state["x1"].update({"status": "closed", "filled": 0.01, "average": 10000.0})
        asyncio.run(adapter.drain_pending())
        assert fills[0].fee == Decimal("0.01") * Decimal("10000.0") * adapter.get_market_rules(SYMBOL).taker_fee

    def test_a_polling_error_does_not_stop_the_other_orders(self):
        adapter, exchange = adapter_with()
        asyncio.run(adapter.place_order(request()))
        asyncio.run(adapter.place_order(request(client_order_id="tb-2")))

        original = exchange.fetch_order

        async def flaky(order_id: str, symbol: str, params: dict[str, Any]) -> dict[str, Any]:
            if order_id == "x1":
                raise NetworkError("socket closed")
            return await original(order_id, symbol, params)

        exchange.fetch_order = flaky  # type: ignore[method-assign]
        exchange.order_state["x2"].update({"status": "canceled", "filled": 0.001, "average": 44000.0})
        fills: list[Any] = []
        adapter.on_fill = fills.append
        asyncio.run(adapter.drain_pending())
        assert len(fills) == 1, "one broken order must not hide the other's fill"


class TestStatusAndAccounts:
    def test_status_mapping(self):
        adapter, exchange = adapter_with()
        order = asyncio.run(adapter.place_order(request()))
        exchange.order_state["x1"].update({"status": "closed", "filled": 0.003312, "average": 44000.0})
        fresh = asyncio.run(adapter.get_order(order.client_order_id))
        assert fresh is not None and fresh.status is OrderStatus.FILLED
        other = asyncio.run(adapter.place_order(request(client_order_id="tb-rejected")))
        exchange.order_state["x2"]["status"] = "rejected"
        fresh = asyncio.run(adapter.get_order(other.client_order_id))
        assert fresh is not None and fresh.status is OrderStatus.REJECTED

    def test_an_unknown_order_is_none(self):
        adapter, _ = adapter_with()
        assert asyncio.run(adapter.get_order("missing")) is None

    def test_balances_are_the_free_amounts(self):
        adapter, _ = adapter_with()
        balances = asyncio.run(adapter.get_balances())
        assert balances["USDT"] == Decimal("250.0")
        assert balances["BTC"] == Decimal("0.01")

    def test_market_rules_are_loaded_per_symbol(self):
        adapter, _ = adapter_with()
        assert adapter.get_market_rules("ETH/USDT").lot_step == Decimal("0.0001")


class TestPermissions:
    def test_withdrawals_disabled_and_ip_restricted_passes(self):
        adapter, _ = adapter_with()
        result = asyncio.run(adapter.verify_permissions())
        assert result["passed"] is True

    def test_withdrawals_enabled_fails_the_check(self):
        adapter, exchange = adapter_with()
        exchange.permissions = {"info": {"enableWithdrawals": True, "ipRestrict": True}}
        result = asyncio.run(adapter.verify_permissions())
        assert result["passed"] is False
        assert "withdrawals are ENABLED" in result["detail"]

    def test_unverifiable_permissions_fail_closed(self):
        adapter, exchange = adapter_with()
        exchange.permissions = {"info": {}}
        result = asyncio.run(adapter.verify_permissions())
        assert result["passed"] is False

    def test_a_permission_api_that_raises_fails_closed(self):
        adapter, exchange = adapter_with()
        exchange.permissions = NetworkError("timeout")
        result = asyncio.run(adapter.verify_permissions())
        assert result["passed"] is False
        assert "unavailable" in result["detail"]


class TestMarketData:
    def test_the_book_is_parsed_into_decimal_levels(self):
        adapter, _ = adapter_with()
        book = asyncio.run(adapter.refresh_book(SYMBOL))
        assert book is not None
        assert book.best_bid == Decimal("44000.0")
        assert book.best_ask == Decimal("44010.0")

    def test_an_empty_book_is_none_not_a_zero_priced_book(self):
        adapter, exchange = adapter_with()
        exchange.book = {"bids": [], "asks": []}
        assert asyncio.run(adapter.refresh_book(SYMBOL)) is None

    def test_close_closes_the_venue_client(self):
        adapter, exchange = adapter_with()
        asyncio.run(adapter.close())
        assert exchange.closed is True


def test_live_adapter_refuses_direct_entry_without_killswitch():
    cfg = load_config()
    cfg = replace(cfg, settings=cfg.settings.model_copy(update={"mode": Mode.LIVE}))
    exchange = FakeExchange(symbols=cfg.symbol_names())
    adapter = CcxtLiveAdapter(cfg, MarketData(cfg.symbol_names(), timeframes=()), Clock(), exchange=exchange)
    asyncio.run(adapter.connect())
    with pytest.raises(PermanentExchangeError, match="not attached"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]


@pytest.mark.parametrize("level", [KillLevel.L1, KillLevel.L2, KillLevel.L3])
def test_live_adapter_direct_entry_obeys_persisted_kill_level(level):
    adapter, exchange = adapter_with()
    assert adapter.killswitch is not None
    adapter.killswitch.trigger(level, trigger="test", reason="pause")
    with pytest.raises(PermanentExchangeError, match="blocks entry"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    assert adapter.killswitch.store.count_events("autonomy_refused") == 1


def test_live_adapter_rejects_buy_disguised_as_reduce_only():
    adapter, exchange = adapter_with()
    assert adapter.killswitch is not None
    adapter.killswitch.trigger(KillLevel.L1, trigger="test", reason="pause")
    with pytest.raises(PermanentExchangeError, match="reduce-only buy"):
        asyncio.run(adapter.place_order(request(reduce_only=True)))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    assert adapter.killswitch.store.count_events("autonomy_refused") == 1


def test_live_adapter_keeps_protective_sell_available_at_l3():
    adapter, exchange = adapter_with()
    assert adapter.killswitch is not None
    adapter.killswitch.trigger(KillLevel.L3, trigger="test", reason="pause")
    asyncio.run(adapter.place_order(request(side=Side.SELL, reduce_only=True, qty=Decimal("0.003312"))))
    assert len([call for call in exchange.calls if call[0] == "create_order"]) == 1


def test_live_adapter_checks_kill_file_for_direct_entry(tmp_path):
    adapter, exchange = adapter_with()
    assert adapter.killswitch is not None
    kill_file = tmp_path / "KILL"
    kill_file.write_text("emergency stop")
    adapter.killswitch.kill_file = kill_file
    with pytest.raises(PermanentExchangeError, match="blocks entry"):
        asyncio.run(adapter.place_order(request()))
    assert adapter.killswitch.level is KillLevel.L2
    assert not [call for call in exchange.calls if call[0] == "create_order"]


def test_live_adapter_fails_closed_if_kill_state_cannot_be_read(monkeypatch):
    adapter, exchange = adapter_with()
    assert adapter.killswitch is not None

    def broken():
        raise OSError("database unavailable")

    monkeypatch.setattr(adapter.killswitch, "can_open_entries", broken)
    with pytest.raises(OSError, match="database unavailable"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]


@pytest.mark.parametrize("mutation", ["mode", "adapter_mode", "risk"])
def test_live_adapter_refuses_direct_entries_after_runtime_changes(mutation):
    adapter, exchange = adapter_with()
    if mutation == "mode":
        adapter.cfg.settings.mode = Mode.PAPER
    elif mutation == "adapter_mode":
        adapter.mode = Mode.PAPER
    else:
        adapter.cfg = replace(adapter.cfg, risk=adapter.cfg.risk.model_copy(update={"risk_per_trade": Decimal("0.02")}))
    with pytest.raises(PermanentExchangeError, match="configuration"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]


def test_live_adapter_refuses_kill_switch_with_wrong_mode():
    adapter, exchange = adapter_with()
    adapter.killswitch = KillSwitch(Store(":memory:"), kill_file=None, mode=Mode.PAPER)
    with pytest.raises(PermanentExchangeError, match="kill switch changed"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    adapter.killswitch.store.close()


def test_direct_live_adapter_refuses_disabled_strategy():
    adapter, exchange = adapter_with()
    store = adapter.killswitch.store
    store.disable_strategy("S1", "fault", faults=3, ts=adapter.clock.now())
    order = replace(request(), strategy="S1")
    with pytest.raises(PermanentExchangeError, match="durably disabled"):
        asyncio.run(adapter.place_order(order))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    store.close()


@pytest.mark.parametrize("multiplier", [None, Decimal("NaN"), Decimal("0"), Decimal("0.10")])
def test_direct_live_entry_refuses_stale_sizing(multiplier):
    adapter, exchange = adapter_with()
    store = adapter.killswitch.store
    store.kv_set("operator_allocation_cap", {"cap": "0.05"})
    with pytest.raises(PermanentExchangeError, match="sizing multiplier"):
        asyncio.run(adapter.place_order(request(sized_ramp_multiplier=multiplier)))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    store.close()


def test_live_protective_sell_does_not_require_sizing_assertion():
    adapter, exchange = adapter_with()
    store = adapter.killswitch.store
    store.kv_set("operator_allocation_cap", {"cap": "invalid"})
    order = asyncio.run(adapter.place_order(request(side=Side.SELL, reduce_only=True, qty=Decimal("0.003312"), sized_ramp_multiplier=None)))
    assert order.reduce_only
    assert [call for call in exchange.calls if call[0] == "create_order"]
    store.close()


def test_cap_reduction_between_manager_and_adapter_blocks_venue_call():
    from tradebot.core.models import Signal
    from tradebot.execution.order_manager import OrderManager

    adapter, exchange = adapter_with()
    store = adapter.killswitch.store
    manager = OrderManager(adapter.cfg, adapter, store, adapter.killswitch, adapter.clock)
    original = adapter.place_order

    async def reduce_before_adapter(request):
        store.kv_set("operator_allocation_cap", {"cap": "0.05"})
        return await original(request)

    adapter.place_order = reduce_before_adapter
    signal = Signal(id="cap-race", strategy="S1", symbol=SYMBOL, timeframe="15m", side=Side.BUY,
                    entry_type=OrderType.MARKET, ts=adapter.clock.now(),
                    stop=Decimal("43000"), target=Decimal("46000"))
    result = asyncio.run(manager.submit_entry(signal, Decimal("0.001"), price=Decimal("44000"),
                                              sized_ramp_multiplier=Decimal("0.10")))
    assert result is None
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    assert store.count_events("order_rejected") == 1
    store.close()


@pytest.mark.parametrize("invalid", [None, "unknown", "garbage", "disabled", "yes", "", 2, -1, [], {}, 0.0, 1.0])
@pytest.mark.parametrize("field", ["enableWithdrawals", "ipRestrict"])
def test_unknown_permission_values_never_mean_safe(invalid, field):
    adapter, exchange = adapter_with()
    flags = {"enableWithdrawals": False, "ipRestrict": True}
    flags[field] = invalid
    exchange.permissions = {"info": flags}
    assert asyncio.run(adapter.verify_permissions())["passed"] is False
    assert asyncio.run(adapter.verify_permissions(require_ip_whitelist=False))["passed"] is False
    adapter.killswitch.store.close()


@pytest.mark.parametrize("false", [False, 0, "0", "false", " FALSE "])
@pytest.mark.parametrize("true", [True, 1, "1", "true", " TRUE "])
def test_explicit_permission_values(false, true):
    adapter, exchange = adapter_with()
    exchange.permissions = {"info": {"enableWithdrawals": false, "ipRestrict": true}}
    assert asyncio.run(adapter.verify_permissions())["passed"] is True
    exchange.permissions = {"info": {"enableWithdrawals": false, "ipRestrict": false}}
    assert asyncio.run(adapter.verify_permissions())["passed"] is False
    assert asyncio.run(adapter.verify_permissions(require_ip_whitelist=False))["passed"] is True
    adapter.killswitch.store.close()


def test_failed_permission_refresh_replaces_previous_pass_without_exposing_error():
    adapter, exchange = adapter_with()
    assert asyncio.run(adapter.verify_permissions())["passed"] is True
    exchange.permissions = NetworkError("secret-error-token")
    result = asyncio.run(adapter.verify_permissions())
    assert result["passed"] is False
    assert adapter._key_permissions == result
    assert "secret-error-token" not in result["detail"]
    adapter.killswitch.store.close()


def test_direct_venue_entry_obeys_timed_strategy_pause():
    from datetime import timedelta

    adapter, exchange = adapter_with()
    store = adapter.killswitch.store
    now = adapter.clock.now()
    store.extend_strategy_pause("S1_ema_trend", until=now + timedelta(hours=1), reason="losses", now=now)
    with pytest.raises(PermanentExchangeError, match="disabled or paused"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    store.close()


def test_direct_venue_entry_rechecks_strategy_size():
    adapter, exchange = adapter_with()
    store = adapter.killswitch.store
    store.reduce_strategy_size("S1_ema_trend", Decimal("0.5"), now=adapter.clock.now(), reason="losses")
    with pytest.raises(PermanentExchangeError, match="strategy size multiplier"):
        asyncio.run(adapter.place_order(request()))
    assert not [call for call in exchange.calls if call[0] == "create_order"]
    store.close()


@pytest.mark.parametrize("status", ["closed", "canceled", "partially_filled"])
def test_placement_immediate_fill_is_emitted_exactly_once(status):
    adapter, exchange = adapter_with()
    original = exchange.create_order
    req = request(qty=Decimal("0.001")) if status == "closed" else request()

    async def filled_on_create(*args, **kwargs):
        raw = await original(*args, **kwargs)
        exchange.order_state["x1"].update({"status": status, "filled": 0.001, "average": 44000.5})
        return raw | exchange.order_state["x1"]

    exchange.create_order = filled_on_create
    fills: list[Any] = []
    adapter.on_fill = fills.append
    order = asyncio.run(adapter.place_order(req))
    assert len(fills) == 1 and fills[0].qty == Decimal("0.001")
    assert adapter.seen_fills[order.client_order_id] == Decimal("0.001")
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert asyncio.run(adapter.place_order(req)) is order
    assert len([c for c in exchange.calls if c[0] == "create_order"]) == 1


def test_immediate_terminal_fill_callback_failure_can_be_retried():
    adapter, exchange = adapter_with()
    original = exchange.create_order

    async def filled_on_create(*args, **kwargs):
        raw = await original(*args, **kwargs)
        exchange.order_state["x1"].update({"status": "canceled", "filled": 0.001, "average": 44000.5})
        return raw | exchange.order_state["x1"]

    exchange.create_order = filled_on_create

    def fail(_fill):
        raise RuntimeError("journal unavailable")

    adapter.on_fill = fail
    with pytest.raises(RuntimeError, match="journal unavailable"):
        asyncio.run(adapter.place_order(request()))
    assert len([c for c in exchange.calls if c[0] == "create_order"]) == 1
    fills: list[Any] = []
    adapter.on_fill = fills.append
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1 and fills[0].qty == Decimal("0.001")
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1


@pytest.mark.parametrize("invalid", ["false", "true", 0, 1, None, [], {}])
def test_live_adapter_rejects_non_boolean_reduce_only(invalid):
    adapter, exchange = adapter_with()
    with pytest.raises(PermanentExchangeError, match="reduce_only must be boolean"):
        asyncio.run(adapter.place_order(request(side=Side.SELL, reduce_only=invalid)))
    assert not [call for call in exchange.calls if call[0] == "create_order"]


def test_partial_fill_uses_incremental_notional_and_preserves_watermark_on_failure():
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    fills: list[Any] = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='partially_filled', filled='0.001', average='100')
    asyncio.run(adapter.drain_pending())
    exchange.order_state['x1'].update(status='canceled', filled='0.003', average='120')

    def fail(_fill):
        raise RuntimeError('journal failed')

    adapter.on_fill = fail
    with pytest.raises(RuntimeError, match='journal failed'):
        asyncio.run(adapter.drain_pending())
    assert adapter.seen_fill_notional['tb-abc123'] == Decimal('0.1')
    adapter.on_fill = fills.append
    asyncio.run(adapter.drain_pending())
    assert fills[1].price == Decimal('130')
    assert sum(f.qty * f.price for f in fills) == Decimal('0.36')
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 2


@pytest.mark.parametrize('quantity,average', [('NaN', '100'), ('Infinity', '100'),
    ('-1', '100'), ('0.001', None), ('0.001', 'NaN'), ('0.001', '-1')])
def test_invalid_cumulative_fill_is_not_booked(quantity, average):
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    fills: list[Any] = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='canceled', filled=quantity, average=average)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.drain_pending())
    assert not fills
    assert adapter.seen_fills['tb-abc123'] == 0
    assert adapter.killswitch is not None
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('quantity,average', [('0.0005', '100'), ('0.002', '40')])
def test_regressing_partial_fill_state_does_not_advance_watermarks(quantity, average):
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    fills: list[Any] = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='partially_filled', filled='0.001', average='100')
    asyncio.run(adapter.drain_pending())
    exchange.order_state['x1'].update(status='canceled', filled=quantity, average=average)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert adapter.seen_fills['tb-abc123'] == Decimal('0.001')
    assert adapter.seen_fill_notional['tb-abc123'] == Decimal('0.1')


@pytest.mark.parametrize('filled,average', [('garbage', '100'), (True, '100'),
    ('0.001', False), ('0.001', {}), ('sNaN', '100')])
def test_malformed_poll_preserves_order_and_blocks_entries(filled, average):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills: list[Any] = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='canceled', filled=filled, average=average)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.drain_pending())
    assert order.status.is_open
    assert order.filled_qty == 0
    assert not fills
    assert adapter.killswitch is not None
    assert not adapter.killswitch.can_open_entries()
    exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert not adapter.killswitch.can_open_entries(), 'a good response cannot clear the hold'


@pytest.mark.parametrize('payload', [None, {'filled': True}, {'filled': 'bad'},
    {'filled': '0.001', 'average': None}, {'fee': {'cost': 'bad'}},
    {'fee': False}, {'fee': {'cost': 'NaN'}}, {'fee': {'cost': True}}])
def test_malformed_create_response_retains_identity_without_resubmission(payload):
    adapter, exchange = adapter_with()
    original = exchange.create_order

    async def malformed(*args, **kwargs):
        raw = await original(*args, **kwargs)
        if payload is None:
            return None
        return raw | payload

    exchange.create_order = malformed
    fills: list[Any] = []
    adapter.on_fill = fills.append
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill|invalid venue order identity'):
        asyncio.run(adapter.place_order(request()))
    assert len(exchange.created) == 1
    assert not fills
    if payload is None:
        assert 'tb-abc123' not in adapter.orders
        assert adapter.killswitch.store.has_pending_submission()
        assert not adapter.killswitch.can_open_entries()
        return
    cached = adapter.orders['tb-abc123']
    assert cached.status.is_open and cached.filled_qty == 0
    assert asyncio.run(adapter.place_order(request())) is cached
    assert len(exchange.created) == 1
    assert adapter.killswitch is not None
    assert not adapter.killswitch.can_open_entries()
    if payload is not None:
        exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')
        asyncio.run(adapter.drain_pending())
        assert len(fills) == 1
        assert not adapter.killswitch.can_open_entries()


def test_cancel_delivers_final_partial_fill_from_post_cancel_query():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills: list[Any] = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(filled='0.001', average='100')
    assert asyncio.run(adapter.cancel_order(order.client_order_id))
    assert order.status is OrderStatus.CANCELED
    assert len(fills) == 1 and fills[0].qty == Decimal('0.001')
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1


@pytest.mark.parametrize('failure', [OrderNotFound('missing'), NetworkError('timeout')])
def test_failed_cancel_does_not_invent_terminal_status(failure):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))

    async def fail(*args):
        raise failure

    exchange.cancel_order = fail
    with pytest.raises((PermanentExchangeError, TransientExchangeError)):
        asyncio.run(adapter.cancel_order(order.client_order_id))
    assert order.status.is_open
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()


def test_cancel_ack_without_terminal_query_is_not_success():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))

    async def acknowledge(*args):
        return {'status': 'canceled'}

    exchange.cancel_order = acknowledge
    with pytest.raises(PermanentExchangeError, match='unconfirmed'):
        asyncio.run(adapter.cancel_order(order.client_order_id))
    assert order.status.is_open
    assert not adapter.killswitch.can_open_entries()


def test_cancel_final_fill_callback_failure_remains_retryable():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(filled='0.001', average='100')

    def fail(fill):
        raise RuntimeError('journal unavailable')

    adapter.on_fill = fail
    with pytest.raises(PermanentExchangeError, match='journal unavailable'):
        asyncio.run(adapter.cancel_order(order.client_order_id))
    assert adapter.seen_fills[order.client_order_id] == 0
    fills: list[Any] = []
    adapter.on_fill = fills.append
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert not adapter.killswitch.can_open_entries()


def test_restart_cannot_resubmit_successfully_observed_client_id():
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    restarted = CcxtLiveAdapter(adapter.cfg, adapter.market, adapter.clock, exchange=exchange,
                                killswitch=adapter.killswitch)
    asyncio.run(restarted.connect())
    with pytest.raises(PermanentExchangeError, match='reserve submission identity'):
        asyncio.run(restarted.place_order(request()))
    assert len(exchange.created) == 1


def test_network_create_error_leaves_durable_pending_intent():
    adapter, exchange = adapter_with(fail_on_create=NetworkError('unknown outcome'))
    with pytest.raises(TransientExchangeError):
        asyncio.run(adapter.place_order(request()))
    assert adapter.killswitch.store.has_pending_submission()
    assert not adapter.killswitch.can_open_entries()
    assert len([c for c in exchange.calls if c[0] == 'create_order']) == 1
    with pytest.raises(PermanentExchangeError):
        asyncio.run(adapter.place_order(request()))
    assert len([c for c in exchange.calls if c[0] == 'create_order']) == 1


def test_submission_snapshot_records_rounded_wire_values():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    rows = adapter.killswitch.store._query("SELECT key FROM kv WHERE key GLOB 'order_identity:*'")
    payload = adapter.killswitch.store.kv_get(rows[0]['key'])['request']
    assert payload['qty'] == str(order.qty)
    assert payload['price'] == str(order.price)
    assert payload['mode'] == 'live'
    assert payload['symbol'] == SYMBOL
    assert payload['reduce_only'] is False
    assert float(payload['qty']) == exchange.calls[-1][1][3]


@pytest.mark.parametrize('change', [
    {'symbol': 'ETH/USDT'}, {'side': Side.SELL}, {'type': OrderType.MARKET},
    {'qty': Decimal('0.01')}, {'price': Decimal('45000')},
    {'stop_price': Decimal('43000')}, {'strategy': 'different'},
    {'signal_id': 'another-signal'}, {'side': Side.SELL, 'reduce_only': True},
])
def test_cached_client_id_cannot_silently_change_intent(change):
    adapter, exchange = adapter_with()
    original = asyncio.run(adapter.place_order(request()))
    with pytest.raises(PermanentExchangeError, match='conflicting order intent'):
        asyncio.run(adapter.place_order(request(**change)))
    assert len(exchange.created) == 1
    assert adapter.orders[original.client_order_id] is original
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()


def test_cached_id_accepts_equivalent_rounded_wire_intent():
    adapter, exchange = adapter_with()
    original = asyncio.run(adapter.place_order(request()))
    result = asyncio.run(adapter.place_order(request(qty=original.qty, price=original.price)))
    assert result is original
    assert len(exchange.created) == 1
    assert not adapter.killswitch.store.has_execution_observation_fault()


@pytest.mark.parametrize('initial', [True, False])
def test_overfilled_observation_never_reaches_callback(initial):
    adapter, exchange = adapter_with()
    original = exchange.create_order
    fills: list[Any] = []
    adapter.on_fill = fills.append
    if initial:
        async def overfilled(*args, **kwargs):
            raw = await original(*args, **kwargs)
            return raw | {'filled': '100', 'average': '100'}
        exchange.create_order = overfilled
        with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
            asyncio.run(adapter.place_order(request()))
    else:
        asyncio.run(adapter.place_order(request()))
        exchange.order_state['x1'].update(status='closed', filled='100', average='100')
        with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
            asyncio.run(adapter.drain_pending())
    assert not fills
    assert adapter.orders['tb-abc123'].filled_qty == 0
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()


def test_poll_cannot_erase_observed_but_undelivered_partial_fill():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='partially_filled', filled='0.002', average='100')

    def fail(fill):
        raise RuntimeError('journal unavailable')

    adapter.on_fill = fail
    with pytest.raises(RuntimeError):
        asyncio.run(adapter.drain_pending())
    assert order.filled_qty == Decimal('0.002')
    assert adapter.seen_fills[order.client_order_id] == 0
    exchange.order_state['x1'].update(filled='0.001')
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.drain_pending())
    assert order.filled_qty == Decimal('0.002')
    assert adapter.killswitch.store.has_execution_observation_fault()


@pytest.mark.parametrize('average', ['101', '99', 'NaN', '0'])
def test_unchanged_quantity_corrected_notional_faults_without_new_fill(average):
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='partially_filled', filled='0.001', average='100')
    asyncio.run(adapter.drain_pending())
    current = adapter.orders['tb-abc123']
    with pytest.raises(PermanentExchangeError, match='corrected or invalid cumulative notional'):
        adapter._emit_observed_fill('tb-abc123', replace(current, avg_fill_price=Decimal(average)))
    assert len(fills) == 1
    assert adapter.seen_fills['tb-abc123'] == Decimal('0.001')
    assert adapter.seen_fill_notional['tb-abc123'] == Decimal('0.1')
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('status', [None, '', 'mystery', True, 1, {}, []])
def test_unknown_observed_status_never_defaults_to_submitted(status):
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    order = adapter.orders['tb-abc123']
    before = replace(order)
    raw = {'status': status, 'filled': '0', 'average': None}
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        adapter._apply_order_observation(order, raw)
    assert order == before
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('change', [
    {'id': 'other-order'}, {'id': True}, {'id': {}}, {'id': ''},
    {'clientOrderId': 'other-client'}, {'symbol': 'ETH/USDT'}, {'side': 'sell'},
])
def test_observed_identity_mismatch_never_mutates_cached_order(change):
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    order = adapter.orders['tb-abc123']
    before = replace(order)
    raw = {'id': order.exchange_order_id, 'clientOrderId': order.client_order_id,
           'symbol': order.symbol, 'side': order.side.value, 'status': 'open',
           'filled': '0', 'average': None} | change
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        adapter._apply_order_observation(order, raw)
    assert order == before
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('identifier', [None, '', '  ', True, {}, [], -1, 1.5])
def test_creation_requires_usable_venue_order_id_and_retains_submission(identifier):
    adapter, exchange = adapter_with()
    original = exchange.create_order

    async def malformed(*args, **kwargs):
        raw = await original(*args, **kwargs)
        raw['id'] = identifier
        return raw

    exchange.create_order = malformed
    with pytest.raises(PermanentExchangeError, match='invalid venue order identity'):
        asyncio.run(adapter.place_order(request()))
    assert 'tb-abc123' not in adapter.orders
    assert adapter.killswitch.store.has_pending_submission()
    assert not adapter.killswitch.can_open_entries()
    assert len(exchange.created) == 1


@pytest.mark.parametrize('change', [
    {'qty': Decimal('0')}, {'qty': Decimal('-1')}, {'qty': Decimal('NaN')}, {'qty': True},
    {'qty': Decimal('0.00000000001')}, {'price': Decimal('0')}, {'price': Decimal('Infinity')},
    {'price': True}, {'stop_price': Decimal('-1')}, {'price': None},
    {'type': OrderType.STOP_MARKET, 'stop_price': None},
])
def test_invalid_order_values_never_reach_exchange_or_submission_fence(change):
    adapter, exchange = adapter_with()
    with pytest.raises(PermanentExchangeError, match='invalid order|rounds to zero|requires a price'):
        asyncio.run(adapter.place_order(request(**change)))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


@pytest.mark.parametrize('change', [
    {'qty': Decimal('1e400')}, {'qty': Decimal('1e-400')},
    {'price': Decimal('1e400')}, {'price': Decimal('1e-400')},
    {'stop_price': Decimal('1e400')}, {'stop_price': Decimal('1e-400')},
    {'price': Decimal('0.00000001')},
])
def test_decimal_transport_overflow_underflow_or_zero_rounded_price_is_refused(change):
    adapter, exchange = adapter_with()
    with pytest.raises(PermanentExchangeError, match='transport range'):
        asyncio.run(adapter.place_order(request(**change)))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


@pytest.mark.parametrize('order_type', [OrderType.STOP_MARKET, OrderType.STOP_LIMIT])
@pytest.mark.parametrize('stop', ['43000.001', '43000.009'])
def test_off_grid_protective_trigger_refuses_without_implicit_rounding(order_type, stop):
    adapter, exchange = adapter_with()
    with pytest.raises(PermanentExchangeError, match='tick grid'):
        asyncio.run(adapter.place_order(request(type=order_type, stop_price=Decimal(stop))))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


@pytest.mark.parametrize('bounds', [
    {'min_qty': Decimal('0.01')}, {'max_qty': Decimal('0.001')},
    {'min_qty': Decimal('NaN')}, {'max_qty': Decimal('Infinity')},
    {'min_qty': Decimal('0')}, {'max_qty': True},
    {'min_qty': Decimal('2'), 'max_qty': Decimal('1')},
])
def test_venue_quantity_bounds_refuse_without_clamping_or_submission(bounds, monkeypatch):
    adapter, exchange = adapter_with()
    rules = replace(adapter.get_market_rules(SYMBOL), **bounds)
    monkeypatch.setattr(adapter, 'get_market_rules', lambda symbol: rules)
    with pytest.raises(PermanentExchangeError, match='quantity.*bounds'):
        asyncio.run(adapter.place_order(request()))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


def test_market_rules_load_maximum_and_preserve_explicit_zero_fees():
    from copy import deepcopy

    adapter, exchange = adapter_with()
    exchange.markets = deepcopy(exchange.markets)
    exchange.markets[SYMBOL]['limits']['amount']['max'] = '0.002'
    exchange.markets[SYMBOL].update(maker=0, taker=0)
    asyncio.run(adapter._load_rules())
    rules = adapter.get_market_rules(SYMBOL)
    assert rules.max_qty == Decimal('0.002')
    assert rules.maker_fee == rules.taker_fee == 0
    with pytest.raises(PermanentExchangeError, match='quantity.*bounds'):
        asyncio.run(adapter.place_order(request()))
    assert exchange.created == []


@pytest.mark.parametrize('field,value', [('max', True), ('max', 'NaN'), ('max', 0),
                                        ('maker', True), ('maker', '-0.01'), ('taker', 'Infinity'),
                                        ('taker', 1)])
def test_invalid_maximum_or_fee_metadata_refuses_rule_reload(field, value):
    from copy import deepcopy

    adapter, exchange = adapter_with()
    exchange.markets = deepcopy(exchange.markets)
    if field == 'max':
        exchange.markets[SYMBOL]['limits']['amount']['max'] = value
    else:
        exchange.markets[SYMBOL][field] = value
    with pytest.raises(ValueError, match='invalid venue'):
        asyncio.run(adapter._load_rules())


def test_failed_later_symbol_rule_reload_preserves_entire_previous_snapshot():
    from copy import deepcopy

    adapter, exchange = adapter_with()
    previous = dict(adapter.rules)
    exchange.markets = deepcopy(exchange.markets)
    symbols = adapter.cfg.symbol_names()
    exchange.markets[symbols[0]]['taker'] = '0.0009'
    exchange.markets[symbols[-1]]['limits']['cost']['min'] = 'NaN'
    with pytest.raises(ValueError, match='minimum metadata'):
        asyncio.run(adapter._load_rules())
    assert adapter.rules == previous
    assert all(adapter.rules[key] is previous[key] for key in previous)


@pytest.mark.parametrize('field,value', [('amount', True), ('amount', 0), ('amount', '-1'),
                                        ('cost', True), ('cost', '-1'), ('cost', 'Infinity')])
def test_invalid_minimum_metadata_refuses_without_publishing_partial_rules(field, value):
    from copy import deepcopy

    adapter, exchange = adapter_with()
    previous = dict(adapter.rules)
    exchange.markets = deepcopy(exchange.markets)
    exchange.markets[SYMBOL]['limits'][field]['min'] = value
    with pytest.raises(ValueError, match='minimum metadata'):
        asyncio.run(adapter._load_rules())
    assert adapter.rules == previous


@pytest.mark.parametrize('raw,mode,expected', [(1, 4, '1'), (2, 4, '2'), ('0.01', 4, '0.01'),
                                             (0, 2, '1'), (2, 2, '0.01')])
def test_declared_precision_mode_controls_integer_interpretation(raw, mode, expected):
    from tradebot.execution.adapters.ccxt_live import _venue_precision_step

    assert _venue_precision_step(raw, mode, Decimal('0.0001')) == Decimal(expected)


@pytest.mark.parametrize('raw,mode', [(2, 3), (2, 99), (2, True), (None, 4), (True, 4),
                                    ('NaN', 4), (0, 4), (-1, 2), ('1.5', 2), (19, 2)])
def test_declared_unsupported_precision_refuses_instead_of_guessing(raw, mode):
    from tradebot.execution.adapters.ccxt_live import _venue_precision_step

    with pytest.raises(ValueError, match='precision'):
        _venue_precision_step(raw, mode, Decimal('0.0001'))


@pytest.mark.parametrize('side,limit,trigger', [(Side.BUY, '43999', '44000'),
                                               (Side.SELL, '44001', '44000')])
def test_stop_limit_wrong_side_refuses_before_network(side, limit, trigger):
    adapter, exchange = adapter_with()
    with pytest.raises(PermanentExchangeError, match='unsupported side'):
        asyncio.run(adapter.place_order(request(type=OrderType.STOP_LIMIT, side=side,
                                               price=Decimal(limit), stop_price=Decimal(trigger))))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


@pytest.mark.parametrize('order_type', [OrderType.LIMIT, OrderType.STOP_LIMIT])
def test_minimum_notional_uses_rounded_limit_values(order_type, monkeypatch):
    adapter, exchange = adapter_with()
    rules = replace(adapter.get_market_rules(SYMBOL), min_notional=Decimal('145.7429705'))
    monkeypatch.setattr(adapter, 'get_market_rules', lambda symbol: rules)
    # Raw intent exceeds minimum, but the actual rounded request does not.
    req = request(type=order_type, stop_price=Decimal('44000') if order_type is OrderType.STOP_LIMIT else None)
    assert req.qty * req.price > rules.min_notional
    with pytest.raises(PermanentExchangeError, match='below venue minimum notional'):
        asyncio.run(adapter.place_order(req))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


@pytest.mark.parametrize('value', [Decimal('NaN'), Decimal('-1'), True])
def test_invalid_notional_rule_refuses_before_submission(value, monkeypatch):
    adapter, exchange = adapter_with()
    rules = replace(adapter.get_market_rules(SYMBOL), min_notional=value)
    monkeypatch.setattr(adapter, 'get_market_rules', lambda symbol: rules)
    with pytest.raises(PermanentExchangeError, match='invalid venue minimum notional'):
        asyncio.run(adapter.place_order(request()))
    assert exchange.created == []


@pytest.mark.parametrize('order_type', [OrderType.MARKET, OrderType.LIMIT,
                                       OrderType.STOP_MARKET, OrderType.STOP_LIMIT])
def test_reduce_only_does_not_silently_round_away_exposure(order_type):
    adapter, exchange = adapter_with()
    with pytest.raises(PermanentExchangeError, match='no partial coverage'):
        asyncio.run(adapter.place_order(request(side=Side.SELL, reduce_only=True, type=order_type,
                                               stop_price=Decimal('45000'))))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


@pytest.mark.parametrize('side,limit', [(Side.BUY, '44000'), (Side.SELL, '44000'),
                                      (Side.BUY, '44001'), (Side.SELL, '43999')])
def test_supported_stop_limit_relation_and_exact_minimum_are_accepted(side, limit, monkeypatch):
    adapter, exchange = adapter_with()
    qty = Decimal('0.003312')
    rules = replace(adapter.get_market_rules(SYMBOL), min_notional=qty * Decimal(limit))
    monkeypatch.setattr(adapter, 'get_market_rules', lambda symbol: rules)
    order = asyncio.run(adapter.place_order(request(type=OrderType.STOP_LIMIT, side=side, qty=qty,
                                                   price=Decimal(limit), stop_price=Decimal('44000'))))
    assert order.qty == qty
    assert len(exchange.created) == 1


def test_cached_reduce_only_order_requires_exact_quantity_not_same_rounded_quantity():
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request(side=Side.SELL, reduce_only=True, qty=Decimal('0.003312'))))
    with pytest.raises(PermanentExchangeError, match='conflicting order intent'):
        asyncio.run(adapter.place_order(request(side=Side.SELL, reduce_only=True)))
    assert len(exchange.created) == 1


@pytest.mark.parametrize('order_type', [OrderType.MARKET, OrderType.STOP_MARKET])
def test_market_notional_refusal_has_no_order_or_submission_marker(order_type):
    adapter, exchange = adapter_with()

    async def stale_reference(params):
        return {'price': '44000', 'mins': 5, 'closeTime': 0}

    exchange.public_get_avgprice = stale_reference
    with pytest.raises(PermanentExchangeError, match='market notional admission'):
        asyncio.run(adapter.place_order(request(type=order_type, stop_price=Decimal('43000'))))
    assert exchange.created == []
    assert not adapter.killswitch.store.has_pending_submission()


def test_dust_refusal_durably_retains_exposure_and_blocks_entries():
    adapter, exchange = adapter_with()
    req = request(side=Side.SELL, reduce_only=True)
    with pytest.raises(PermanentExchangeError, match='no partial coverage'):
        asyncio.run(adapter.place_order(req))
    record = adapter.killswitch.store.kv_get(f'dust_recovery:{req.client_order_id}')
    assert record['symbol'] == SYMBOL
    plan = record['plan']
    assert Decimal(plan['requested_qty']) == req.qty
    assert Decimal(plan['proposed_chunk']) + Decimal(plan['retained_qty']) == req.qty
    assert plan['safe_to_write_off'] is False
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()
    assert exchange.created == []


def test_terminal_inspection_retains_evidence_once_and_latches_on_conflict(monkeypatch):
    from copy import deepcopy

    adapter, _ = adapter_with()
    report = {'account_uid': '12345', 'account_identity_source': 'binance_private_account',
              'totals_match': True, 'safe_to_replay': False, 'safe_to_clear_hold': False,
              'account_reconciled': False,
              'order': {'order_id': '42', 'symbol': SYMBOL, 'client_order_id': 'tb-42',
                        'status': 'CANCELED', 'side': 'SELL', 'qty': '1', 'filled_qty': '0', 'quote_qty': '0'},
              'trades': []}

    async def collect(*args):
        return deepcopy(report)

    monkeypatch.setattr('tradebot.execution.adapters.ccxt_live.reconcile_terminal_order', collect)
    first = asyncio.run(adapter.inspect_terminal_execution(SYMBOL, '42', account_scope='test-account'))
    second = asyncio.run(adapter.inspect_terminal_execution(SYMBOL, '42', account_scope='test-account'))
    assert first['retention']['new_order'] is True
    assert second['retention']['new_order'] is False
    report['order']['client_order_id'] = 'conflicting'
    with pytest.raises(ValueError, match='conflicting'):
        asyncio.run(adapter.inspect_terminal_execution(SYMBOL, '42', account_scope='test-account'))
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()
    assert len(adapter.killswitch.store.events(kinds=['execution_evidence_retained'])) == 1


@pytest.mark.parametrize('operation', ['create', 'cancel', 'cancel-followup', 'fetch', 'inspect'])
@pytest.mark.parametrize('fault_write_fails', [False, True])
def test_adapter_private_call_cancellation_holds_and_preserves_unknown_outcome(operation, fault_write_fails, monkeypatch):
    async def scenario():
        adapter, exchange = adapter_with_without_connect()
        await adapter.connect()
        req = request()
        if operation != 'create':
            await adapter.place_order(req)
        entered = asyncio.Event()
        original_create, original_cancel = exchange.create_order, exchange.cancel_order

        async def blocked(*args, **kwargs):
            # A request has crossed the adapter boundary. Do not infer whether the
            # venue acted simply because the caller stopped waiting.
            if operation == 'create':
                await original_create(*args, **kwargs)
            elif operation == 'cancel':
                await original_cancel(*args, **kwargs)
            entered.set()
            await asyncio.Event().wait()

        if operation == 'create':
            monkeypatch.setattr(exchange, 'create_order', blocked)
            coroutine = adapter.place_order(req)
        elif operation == 'cancel':
            monkeypatch.setattr(exchange, 'cancel_order', blocked)
            coroutine = adapter.cancel_order(req.client_order_id)
        elif operation == 'cancel-followup':
            monkeypatch.setattr(exchange, 'fetch_order', blocked)
            coroutine = adapter.cancel_order(req.client_order_id)
        elif operation == 'fetch':
            monkeypatch.setattr(exchange, 'fetch_order', blocked)
            coroutine = adapter.get_order(req.client_order_id)
        else:
            monkeypatch.setattr('tradebot.execution.adapters.ccxt_live.reconcile_terminal_order', blocked)
            coroutine = adapter.inspect_terminal_execution(SYMBOL, '42', account_scope='test-account')
        task = asyncio.create_task(coroutine)
        await asyncio.wait_for(entered.wait(), timeout=2)
        if fault_write_fails:
            def fail(*args, **kwargs):
                raise OSError('fault persistence unavailable')

            monkeypatch.setattr(adapter.killswitch.store, 'latch_execution_observation_fault', fail)
        task.cancel('interrupted private operation')
        with pytest.raises(asyncio.CancelledError, match='interrupted private operation'):
            await task
        assert not adapter.killswitch.can_open_entries()
        if not fault_write_fails:
            assert adapter.killswitch.store.has_execution_observation_fault()
        if operation == 'create':
            assert adapter.killswitch.store.has_pending_submission()
            assert req.client_order_id not in adapter.orders
            assert len(exchange.created) == 1
        else:
            assert adapter.orders[req.client_order_id].status is OrderStatus.SUBMITTED
        assert not adapter.killswitch.store.fills()

    def adapter_with_without_connect():
        exchange = FakeExchange(symbols=load_config().symbol_names())
        return build(exchange), exchange

    asyncio.run(scenario())


@pytest.mark.parametrize('missing', [True, False])
def test_missing_or_null_fill_total_cannot_replace_valid_cached_observation(missing):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    prior = (order.status, order.filled_qty, order.avg_fill_price, order.updated_at)
    if missing:
        del exchange.order_state['x1']['filled']
    else:
        exchange.order_state['x1']['filled'] = None
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert (order.status, order.filled_qty, order.avg_fill_price, order.updated_at) == prior
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('missing', [True, False])
def test_initial_response_without_explicit_fill_total_keeps_submission_unresolved(missing, monkeypatch):
    adapter, exchange = adapter_with()
    original = exchange.create_order

    async def create(*args, **kwargs):
        raw = await original(*args, **kwargs)
        if missing:
            del raw['filled']
        else:
            raw['filled'] = None
        return raw

    monkeypatch.setattr(exchange, 'create_order', create)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.place_order(request()))
    assert len(exchange.created) == 1
    assert adapter.killswitch.store.has_pending_submission()
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert adapter.killswitch.store.fills() == []
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('status,filled', [('partially_filled', '0'), ('partially_filled', '0.003312'),
                                         ('new', '0.001'), ('rejected', '0.001'), ('open', '0.003312')])
def test_explicit_status_quantity_contradiction_refuses_before_cached_mutation(status, filled):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    prior = (order.status, order.filled_qty, order.avg_fill_price)
    exchange.order_state['x1'].update(status=status, filled=filled,
                                      average='100' if Decimal(filled) > 0 else None)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert (order.status, order.filled_qty, order.avg_fill_price) == prior
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()


def test_generic_ccxt_open_with_partial_quantity_preserves_partial_economics():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='open', filled='0.001', average='100')
    observed = asyncio.run(adapter.get_order(order.client_order_id))
    assert observed.status is OrderStatus.PARTIALLY_FILLED
    assert observed.filled_qty == Decimal('0.001')


@pytest.mark.parametrize('filled', ['0', '0.001'])
def test_closed_order_with_incomplete_quantity_is_not_accepted_as_filled(filled):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='closed', filled=filled,
                                      average='100' if Decimal(filled) else None)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.status is OrderStatus.SUBMITTED
    assert order.filled_qty == 0
    assert adapter.killswitch.store.has_execution_observation_fault()


@pytest.mark.parametrize('status', ['canceled', 'expired'])
def test_terminal_partial_is_not_misrepresented_as_full_fill(status):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status=status, filled='0.001', average='100')
    observed = asyncio.run(adapter.get_order(order.client_order_id))
    assert observed.status is (OrderStatus.CANCELED if status == 'canceled' else OrderStatus.EXPIRED)
    assert observed.filled_qty == Decimal('0.001')


@pytest.mark.parametrize('next_status', ['open', 'expired'])
def test_terminal_status_change_is_held_instead_of_silently_reopening_or_reclassifying(next_status):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='canceled', filled='0', average=None)
    asyncio.run(adapter.get_order(order.client_order_id))
    exchange.order_state['x1']['status'] = next_status
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.status is OrderStatus.CANCELED
    assert order.filled_qty == 0
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('fee', [{}, {'cost': None}, {'cost': '0.01'},
                                  {'cost': '0.01', 'currency': 'BTC'}, {'cost': '0.01', 'currency': 'BNB'}])
def test_unrepresentable_fee_observation_refuses_before_cached_mutation(fee):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1']['fee'] = fee
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.fee == 0
    assert order.status is OrderStatus.SUBMITTED
    assert adapter.killswitch.store.has_execution_observation_fault()


def test_explicit_quote_fee_is_retained_but_decreasing_cumulative_fee_refuses():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1']['fee'] = {'cost': '0.01', 'currency': 'USDT'}
    asyncio.run(adapter.get_order(order.client_order_id))
    assert order.fee == Decimal('0.01')
    exchange.order_state['x1']['fee']['cost'] = '0.005'
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.fee == Decimal('0.01')
    assert not adapter.killswitch.can_open_entries()


def test_multi_fee_response_requires_private_trade_reconciliation():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1']['fees'] = [{'cost': '0.01', 'currency': 'USDT'}]
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.fee == 0
    assert adapter.killswitch.store.has_execution_observation_fault()


def test_same_quantity_fee_increase_after_callback_refuses_before_cached_mutation():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='partially_filled', filled='0.001', average='100',
                                     fee={'cost': '0.01', 'currency': 'USDT'})
    asyncio.run(adapter.drain_pending())
    assert adapter.seen_fill_fee[order.client_order_id] == Decimal('0.01')
    exchange.order_state['x1']['fee']['cost'] = '0.02'
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.fee == Decimal('0.01')
    assert adapter.seen_fills[order.client_order_id] == Decimal('0.001')
    assert len(fills) == 1
    assert not adapter.killswitch.can_open_entries()


def test_cached_same_quantity_fee_change_cannot_bypass_emitter_validation():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')
    asyncio.run(adapter.drain_pending())
    order.fee = Decimal('0.01')
    with pytest.raises(PermanentExchangeError, match='corrected cumulative fee'):
        adapter._emit_observed_fill(order.client_order_id, order)
    assert len(fills) == 1
    assert adapter.seen_fill_fee[order.client_order_id] == 0
    assert adapter.killswitch.store.has_execution_observation_fault()


def test_failed_callback_does_not_advance_fee_observation_watermark():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='partially_filled', filled='0.001', average='100',
                                     fee={'cost': '0.01', 'currency': 'USDT'})

    def fail(fill):
        raise OSError('journal failed')

    adapter.on_fill = fail
    with pytest.raises(OSError, match='journal failed'):
        asyncio.run(adapter.drain_pending())
    assert order.client_order_id not in adapter.seen_fill_fee
    fills = []
    adapter.on_fill = fills.append
    asyncio.run(adapter.drain_pending())
    assert adapter.seen_fill_fee[order.client_order_id] == Decimal('0.01')
    assert len(fills) == 1


@pytest.mark.parametrize('handler', ['missing', 'not-callable', 'async', 'returns-value', 'raises'])
def test_positive_fill_requires_synchronous_callback_acceptance_before_watermarks(handler):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')
    ran = []

    async def asynchronous(fill):
        ran.append(fill)

    def raises(fill):
        raise OSError('journal did not acknowledge')

    adapter.on_fill = {'missing': None, 'not-callable': False, 'async': asynchronous,
                       'returns-value': lambda fill: True, 'raises': raises}[handler]
    with pytest.raises((PermanentExchangeError, OSError)):
        asyncio.run(adapter.drain_pending())
    assert not ran
    assert adapter.seen_fills[order.client_order_id] == 0
    assert order.client_order_id not in adapter.seen_fill_notional
    assert order.client_order_id not in adapter.seen_fill_fee
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert not adapter.killswitch.can_open_entries()


def test_initial_positive_fill_without_callback_retains_submission_fence(monkeypatch):
    adapter, exchange = adapter_with()
    original = exchange.create_order

    async def filled(*args, **kwargs):
        response = await original(*args, **kwargs)
        return response | {'status': 'canceled', 'filled': '0.001', 'average': '100'}

    monkeypatch.setattr(exchange, 'create_order', filled)
    with pytest.raises(PermanentExchangeError, match='synchronous journal callback'):
        asyncio.run(adapter.place_order(request()))
    assert len(exchange.created) == 1
    assert adapter.killswitch.store.has_pending_submission()
    assert adapter.killswitch.store.has_execution_observation_fault()
    assert adapter.seen_fills['tb-abc123'] == 0


def test_reentrant_same_order_fill_delivery_never_invokes_callback_twice():
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')
    calls = []

    def reentrant(fill):
        calls.append(fill)
        adapter._emit_observed_fill(order.client_order_id, order)

    adapter.on_fill = reentrant
    with pytest.raises(PermanentExchangeError, match='re-entrant'):
        asyncio.run(adapter.drain_pending())
    assert len(calls) == 1
    assert adapter.seen_fills[order.client_order_id] == 0
    assert not adapter._delivering_fills
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('field,value', [('fee', Decimal('0.01')), ('filled_qty', Decimal('0.002')),
                                        ('symbol', 'ETH/USDT'), ('status', OrderStatus.FILLED)])
def test_callback_mutation_cannot_silently_acknowledge_different_observed_state(field, value):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')

    def mutate(fill):
        setattr(order, field, value)

    adapter.on_fill = mutate
    with pytest.raises(PermanentExchangeError, match='changed observed order'):
        asyncio.run(adapter.drain_pending())
    assert adapter.seen_fills['tb-abc123'] == 0
    assert 'tb-abc123' not in adapter.seen_fill_fee
    assert not adapter._delivering_fills
    assert adapter.killswitch.store.has_execution_observation_fault()


@pytest.mark.parametrize('mutation', ['mode', 'risk', 'guard', 'ramp', 'strategy-size', 'strategy-disable',
                                     'rules', 'exchange'])
def test_market_entry_rechecks_authority_and_transport_after_reference_await(mutation, monkeypatch):
    adapter, exchange = adapter_with()
    original = exchange.public_get_avgprice
    guard = adapter.killswitch

    async def reference(params):
        response = await original(params)
        if mutation == 'mode':
            adapter.mode = Mode.PAPER
        elif mutation == 'risk':
            adapter.cfg = replace(adapter.cfg, risk=adapter.cfg.risk.model_copy(update={'risk_per_trade': Decimal('0.02')}))
        elif mutation == 'guard':
            adapter.killswitch = None
        elif mutation == 'ramp':
            guard.store.kv_set('operator_allocation_cap', {'cap': '0.05'})
        elif mutation == 'strategy-size':
            guard.store.reduce_strategy_size('S1_ema_trend', Decimal('0.5'), now=adapter.clock.now(), reason='test')
        elif mutation == 'strategy-disable':
            guard.store.disable_strategy('S1_ema_trend', 'test', faults=3, ts=adapter.clock.now())
        elif mutation == 'rules':
            adapter.rules[SYMBOL] = replace(adapter.rules[SYMBOL], lot_step=Decimal('0.001'))
        else:
            adapter.exchange = FakeExchange(symbols=load_config().symbol_names())
        return response

    monkeypatch.setattr(exchange, 'public_get_avgprice', reference)
    with pytest.raises(PermanentExchangeError):
        asyncio.run(adapter.place_order(request(type=OrderType.MARKET, price=None)))
    assert exchange.created == []
    assert adapter.exchange.created == []
    assert not guard.store.has_pending_submission()


def test_late_terminal_fee_correction_is_detected_by_scheduled_audit():
    from datetime import timedelta

    from tradebot.core.clock import SimClock

    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='canceled', filled='0.001', average='100')
    asyncio.run(adapter.drain_pending())
    adapter.clock = SimClock(adapter.clock.now() + timedelta(seconds=31))
    exchange.order_state['x1']['fee'] = {'cost': '0.01', 'currency': 'USDT'}
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert order.fee == 0
    assert not adapter.killswitch.can_open_entries()


def test_terminal_audit_obeys_batch_interval_and_oldest_first_fairness():
    from datetime import timedelta

    from tradebot.core.clock import SimClock

    adapter, exchange = adapter_with()
    for index in range(12):
        order = asyncio.run(adapter.place_order(request(client_order_id=f'tb-terminal-{index}')))
        exchange.order_state[order.exchange_order_id]['status'] = 'canceled'
        asyncio.run(adapter.get_order(order.client_order_id))
    before = len([call for call in exchange.calls if call[0] == 'fetch_order'])
    asyncio.run(adapter.audit_terminal_orders())
    assert len([call for call in exchange.calls if call[0] == 'fetch_order']) == before
    adapter.clock = SimClock(adapter.clock.now() + timedelta(seconds=31))
    asyncio.run(adapter.audit_terminal_orders())
    assert len([call for call in exchange.calls if call[0] == 'fetch_order']) == before + 10
    asyncio.run(adapter.audit_terminal_orders())
    assert len([call for call in exchange.calls if call[0] == 'fetch_order']) == before + 12
    asyncio.run(adapter.audit_terminal_orders())
    assert len([call for call in exchange.calls if call[0] == 'fetch_order']) == before + 12


def test_terminal_audit_transient_failure_holds_and_rate_limits_attempts(monkeypatch):
    from datetime import timedelta

    from tradebot.core.clock import SimClock

    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1']['status'] = 'canceled'
    asyncio.run(adapter.get_order(order.client_order_id))
    adapter.clock = SimClock(adapter.clock.now() + timedelta(seconds=31))
    attempts = []

    async def fail(*args):
        attempts.append(args)
        raise NetworkError('unavailable')

    monkeypatch.setattr(exchange, 'fetch_order', fail)
    asyncio.run(adapter.audit_terminal_orders())
    asyncio.run(adapter.audit_terminal_orders())
    assert len(attempts) == 1
    assert order.status is OrderStatus.CANCELED
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('failure', ['missing', 'permanent', 'canceled', 'lost-cache'])
def test_terminal_audit_uncertainty_latches_hold_and_preserves_outcome(failure, monkeypatch):
    from datetime import timedelta

    from tradebot.core.clock import SimClock

    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1']['status'] = 'canceled'
    asyncio.run(adapter.get_order(order.client_order_id))
    adapter.clock = SimClock(adapter.clock.now() + timedelta(seconds=31))
    attempts = []

    async def fail(*args):
        attempts.append(args)
        if failure == 'missing':
            raise OrderNotFound('missing')
        if failure == 'permanent':
            raise BadSymbol('invalid symbol')
        if failure == 'canceled':
            raise asyncio.CancelledError()
        return None

    if failure == 'lost-cache':
        monkeypatch.setattr(adapter, 'get_order', fail)
    else:
        monkeypatch.setattr(exchange, 'fetch_order', fail)
    expected = asyncio.CancelledError if failure == 'canceled' else PermanentExchangeError
    with pytest.raises(expected):
        asyncio.run(adapter.audit_terminal_orders())
    assert order.status is OrderStatus.CANCELED
    assert order.filled_qty == 0
    assert not adapter.killswitch.can_open_entries()
    assert adapter.killswitch.store.count_events('execution_observation_fault') >= 1
    asyncio.run(adapter.audit_terminal_orders())
    assert len(attempts) == 1


def test_terminal_audit_clock_rollback_holds_before_private_request():
    from datetime import timedelta

    from tradebot.core.clock import SimClock

    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1']['status'] = 'canceled'
    asyncio.run(adapter.get_order(order.client_order_id))
    before = len(exchange.calls)
    adapter.clock = SimClock(adapter.clock.now() - timedelta(seconds=1))
    with pytest.raises(PermanentExchangeError, match='clock moved backwards'):
        asyncio.run(adapter.audit_terminal_orders())
    assert len(exchange.calls) == before
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('cost', ['0.11', '-1', 'NaN', 'Infinity', True, {}, []])
def test_cumulative_cost_contradiction_refuses_before_cached_mutation(cost):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='open', filled='0.001', average='100', cost=cost)
    with pytest.raises(PermanentExchangeError, match='invalid cumulative fill'):
        asyncio.run(adapter.drain_pending())
    assert order.filled_qty == 0
    assert order.status is OrderStatus.SUBMITTED
    assert fills == []
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('filled,average,cost', [('0', None, '1'), ('0.001', '100', '0')])
def test_cumulative_cost_must_match_zero_and_positive_fill_totals(filled, average, cost):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    exchange.order_state['x1'].update(status='open', filled=filled, average=average, cost=cost)
    with pytest.raises(PermanentExchangeError):
        asyncio.run(adapter.get_order(order.client_order_id))
    assert order.filled_qty == 0
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('cost', ['0.1', Decimal('0.100'), 0.1, None])
def test_matching_or_unavailable_cumulative_cost_preserves_existing_fill_contract(cost):
    adapter, exchange = adapter_with()
    asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='open', filled='0.001', average='100', cost=cost)
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert adapter.seen_fill_notional[request().client_order_id] == Decimal('0.1')


@pytest.mark.parametrize('field,value', [
    ('amount', '1'), ('amount', '0'), ('amount', '-1'), ('amount', True),
    ('amount', 'NaN'), ('amount', {}), ('remaining', '0'), ('remaining', '-1'),
    ('remaining', 'Infinity'), ('remaining', False), ('remaining', []),
])
def test_explicit_amount_remaining_contradictions_refuse_without_mutation(field, value):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='open', filled='0.001', average='100')
    exchange.order_state['x1'][field] = value
    with pytest.raises(PermanentExchangeError):
        asyncio.run(adapter.drain_pending())
    assert order.filled_qty == 0
    assert fills == []
    assert not adapter.killswitch.can_open_entries()


@pytest.mark.parametrize('terminal', [False, True])
def test_matching_quantity_metadata_accepts_open_or_canceled_partial(terminal):
    adapter, exchange = adapter_with()
    order = asyncio.run(adapter.place_order(request()))
    fills = []
    adapter.on_fill = fills.append
    exchange.order_state['x1'].update(status='canceled' if terminal else 'open', filled='0.001',
                                     average='100', amount=str(order.qty), remaining=str(order.qty - Decimal('0.001')))
    asyncio.run(adapter.drain_pending())
    assert len(fills) == 1
    assert order.filled_qty == Decimal('0.001')


def test_immediate_submission_quantity_contradiction_retains_submission_fence(monkeypatch):
    adapter, exchange = adapter_with()
    original = exchange.create_order

    async def create(*args, **kwargs):
        raw = await original(*args, **kwargs)
        return raw | {'amount': '123'}

    monkeypatch.setattr(exchange, 'create_order', create)
    with pytest.raises(PermanentExchangeError):
        asyncio.run(adapter.place_order(request()))
    assert adapter.killswitch.store.has_pending_submission()
    assert not adapter.killswitch.can_open_entries()
    assert len(exchange.created) == 1
    assert adapter.orders[request().client_order_id].filled_qty == 0
