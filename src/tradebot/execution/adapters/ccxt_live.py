"""Live / testnet adapter over ccxt.

It implements exactly the same interface as the paper exchange, so nothing in the
strategy, risk or portfolio layers changes when you switch modes.

**Unproven.** This file has not been run against a real exchange from this
repository (the build sandbox has no exchange connectivity, and running it needs
your keys). Before it touches money: run it against testnet, check the fill
detection against your own exchange app, and leave the live-mode guards on.

Safety choices baked in here:
  * client order ids are sent as ``newClientOrderId`` so retries cannot duplicate;
  * ccxt errors are split into "safe to retry" and "never retry";
  * withdrawals are checked at startup and reported, never used;
  * the adapter refuses to trade a symbol whose market rules it could not load.
"""

from __future__ import annotations

import asyncio
import inspect
import math
from contextlib import suppress
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, NoReturn

from ...config import Config, Mode
from ...core.clock import Clock, utcnow
from ...core.logging import get_logger
from ...core.models import (
    BookLevel,
    Fill,
    MarketRules,
    Order,
    OrderBook,
    OrderRequest,
    OrderStatus,
    OrderType,
    Side,
)
from ...core.money import ZERO, D, round_price, round_qty
from ...data.hub import MarketData
from ...risk.killswitch import KillSwitch
from ...risk.live_guards import RampController
from ..dust import plan_dust
from ..market_filters import check_market_notional
from ..order_reconciliation import reconcile_terminal_order
from .base import ExchangeAdapter, PermanentExchangeError, TransientExchangeError

log = get_logger(__name__)

_STATUS_MAP = {
    "open": OrderStatus.SUBMITTED,
    "new": OrderStatus.NEW,
    "partially_filled": OrderStatus.PARTIALLY_FILLED,
    "closed": OrderStatus.FILLED,
    "canceled": OrderStatus.CANCELED,
    "cancelled": OrderStatus.CANCELED,
    "expired": OrderStatus.EXPIRED,
    "rejected": OrderStatus.REJECTED,
}


def _status_of(raw: str | None) -> OrderStatus:
    if not isinstance(raw, str) or raw.lower() not in _STATUS_MAP:
        raise ValueError("missing or unsupported venue order status")
    return _STATUS_MAP[raw.lower()]


def _venue_precision_step(raw: Any, mode: Any, fallback: Decimal) -> Decimal:
    """CCXT constants: DECIMAL_PLACES=2, SIGNIFICANT_DIGITS=3, TICK_SIZE=4."""
    if mode is None:
        from ...data.feed import _precision_to_step

        return _precision_to_step(raw, fallback)  # legacy absent-mode compatibility
    if type(mode) is not int or mode not in (2, 4):
        raise ValueError("unsupported venue precision mode")
    if isinstance(raw, bool) or raw is None:
        raise ValueError("missing or invalid venue precision")
    value = D(str(raw))
    if not value.is_finite():
        raise ValueError("invalid venue precision")
    if mode == 2:
        if value != value.to_integral_value() or not ZERO <= value <= 18:
            raise ValueError("unsupported decimal-place precision")
        return Decimal(1).scaleb(-int(value))
    if value <= ZERO:
        raise ValueError("invalid venue tick precision")
    return value


class CcxtLiveAdapter(ExchangeAdapter):
    def __init__(
        self,
        config: Config,
        market: MarketData,
        clock: Clock,
        *,
        testnet: bool = False,
        exchange: Any = None,
        killswitch: KillSwitch | None = None,
    ) -> None:
        self.cfg = config
        self._initial_mode = Mode.TESTNET if testnet else Mode.LIVE
        config.risk.validate_envelope()
        self._risk_snapshot = config.risk.model_dump(mode="json")
        self.market = market
        self.clock = clock
        self.mode = Mode.TESTNET if testnet else Mode.LIVE
        self.name = f"ccxt:{config.secrets.exchange_id}{'-testnet' if testnet else ''}"
        self.testnet = testnet
        self.exchange = exchange
        self.killswitch = killswitch
        self._initial_killswitch = killswitch
        self.rules: dict[str, MarketRules] = {}
        self.orders: dict[str, Order] = {}
        self.seen_fills: dict[str, Decimal] = {}
        self.seen_fill_notional: dict[str, Decimal] = {}
        self.seen_fill_fee: dict[str, Decimal] = {}
        self._delivering_fills: set[str] = set()
        self._terminal_audit_at: dict[str, datetime] = {}
        self.on_fill: Any = None
        self.quote = config.settings.quote_currency
        self._key_permissions: dict[str, Any] | None = None

    # --- lifecycle --------------------------------------------------------
    async def connect(self) -> None:
        if self.exchange is None:
            import ccxt.async_support as ccxt

            klass = getattr(ccxt, self.cfg.secrets.exchange_id, None)
            if klass is None:
                raise ValueError(f"unknown exchange {self.cfg.secrets.exchange_id!r}")
            key = self.cfg.secrets.testnet_api_key if self.testnet else self.cfg.secrets.api_key
            secret = (
                self.cfg.secrets.testnet_api_secret if self.testnet else self.cfg.secrets.api_secret
            )
            if not key or not secret:
                raise PermissionError(
                    f"missing {'testnet' if self.testnet else 'live'} API credentials in .env"
                )
            self.exchange = klass(
                {
                    "apiKey": key,
                    "secret": secret,
                    "enableRateLimit": True,
                    "timeout": 15000,
                    "options": {"defaultType": "spot"},
                }
            )
            if self.testnet:
                self.exchange.set_sandbox_mode(True)
        await self.exchange.load_markets()
        await self._load_rules()
        log.info('{"event":"live_adapter_connected","adapter":"%s"}', self.name)

    async def _load_rules(self) -> None:
        precision_mode = getattr(self.exchange, "precisionMode", None)
        candidate_rules: dict[str, MarketRules] = {}
        for symbol in self.cfg.symbol_names():
            market = self.exchange.markets.get(symbol)
            if market is None:
                raise ValueError(f"{symbol} is not listed on this venue")
            limits = market.get("limits") or {}
            precision = market.get("precision") or {}
            amount_raw = (limits.get("amount") or {}).get("min")
            cost_raw = (limits.get("cost") or {}).get("min")
            if isinstance(amount_raw, bool) or isinstance(cost_raw, bool):
                raise ValueError("invalid venue minimum metadata")
            amount_min = D(str(amount_raw)) if amount_raw is not None else D("0.0001")
            cost_min = D(str(cost_raw)) if cost_raw is not None else D("5")
            if (not amount_min.is_finite() or amount_min <= ZERO
                    or not cost_min.is_finite() or cost_min < ZERO):
                raise ValueError("invalid venue minimum metadata")
            maximum_raw = (limits.get("amount") or {}).get("max")
            if isinstance(maximum_raw, bool):
                raise ValueError("invalid venue maximum quantity")
            maximum = D(str(maximum_raw)) if maximum_raw is not None else D("1000000")
            if not maximum.is_finite() or maximum <= ZERO:
                raise ValueError("invalid venue maximum quantity")

            def fee_rate(metadata: dict[str, Any], name: str, fallback: Decimal) -> Decimal:
                raw = metadata.get(name)
                if isinstance(raw, bool):
                    raise ValueError("invalid venue fee rate")
                value = D(str(raw)) if raw is not None else fallback
                if not value.is_finite() or not ZERO <= value < 1:
                    raise ValueError("invalid venue fee rate")
                return value

            if maximum < amount_min:
                raise ValueError("inverted venue quantity bounds")
            candidate_rules[symbol] = MarketRules(
                symbol=symbol,
                tick_size=_venue_precision_step(precision.get("price"), precision_mode, D("0.01")),
                lot_step=_venue_precision_step(precision.get("amount"), precision_mode, D("0.0001")),
                min_qty=amount_min,
                min_notional=cost_min,
                max_qty=maximum,
                maker_fee=fee_rate(market, "maker", self.cfg.settings.live_fees.maker),
                taker_fee=fee_rate(market, "taker", self.cfg.settings.live_fees.taker),
            )
        # Publish only the complete validated snapshot, never a mixed partial reload.
        self.rules = candidate_rules

    async def verify_permissions(self, require_ip_whitelist: bool = True) -> dict[str, Any]:
        """Withdrawals must be off and an IP whitelist must be in place, or we refuse."""
        def parse_flag(value: Any) -> bool | None:
            # Only explicit representations are evidence. Unknown, null, nested and
            # numeric values other than integer 0/1 must not be interpreted as safe.
            if isinstance(value, bool):
                return value
            if type(value) is int and value in (0, 1):
                return bool(value)
            if isinstance(value, str):
                lowered = value.strip().lower()
                if lowered in ("true", "1"):
                    return True
                if lowered in ("false", "0"):
                    return False
            return None

        try:
            permissions = await self.exchange.fetch_permissions()
            info = permissions.get("info", permissions) if isinstance(permissions, dict) else None
            if not isinstance(info, dict):
                return {"passed": False, "detail": "cannot verify permission response"}
            withdraw = parse_flag(info.get("enableWithdrawals"))
            restricted = parse_flag(info.get("ipRestrict"))
            if withdraw is None:
                withdrawal_detail = "cannot verify withdrawal permission"
            elif withdraw:
                withdrawal_detail = "withdrawals are ENABLED on this API key"
            else:
                withdrawal_detail = "withdrawals disabled"
            if restricted is None:
                restriction_detail = "cannot verify IP whitelist"
            elif restricted:
                restriction_detail = "IP whitelist enforced"
            else:
                restriction_detail = "IP whitelist is NOT enforced"
            passed = withdraw is False and (restricted is True or (restricted is False and not require_ip_whitelist))
            result = {"passed": passed, "detail": f"{withdrawal_detail}; {restriction_detail}"}
        except Exception:  # noqa: BLE001 - unverifiable means fail closed; avoid leaking venue error details
            result = {"passed": False, "detail": "permission check unavailable"}
        self._key_permissions = result
        return result

    async def close(self) -> None:
        if self.exchange is not None:
            await self.exchange.close()

    # --- orders -----------------------------------------------------------
    def _refuse_order(self, request: OrderRequest, reason: str) -> NoReturn:
        if self._initial_killswitch is not None:
            self._initial_killswitch.store.log_event(
                "autonomy_refused",
                {"actor": "live_adapter", "action": "place_order_without_kill_check",
                 "reason": reason, "client_order_id": request.client_order_id, "symbol": request.symbol},
                level="WARN", actor="live_adapter", ts=self.clock.now(),
            )
        raise PermanentExchangeError(reason)

    def _hold_interrupted_order(self, order_id: str) -> None:
        """Cancellation does not establish the outcome of a private venue call."""
        guard = self._initial_killswitch
        if guard is not None:
            guard.latch_local_entry_hold()
            with suppress(BaseException):
                guard.latch_execution_observation_fault(order_id)

    def _retain_dust(self, request: OrderRequest, rules: MarketRules) -> None:
        if self.killswitch is not None:
            self.killswitch.latch_execution_observation_fault(request.client_order_id)
            self.killswitch.store.kv_set(
                f"dust_recovery:{request.client_order_id}",
                {"symbol": request.symbol, "strategy": request.strategy,
                 "plan": plan_dust(request.qty, rules, request.price)},
            )

    def _check_entry_authority(self, request: OrderRequest) -> None:
        """Recheck synchronous admission both before and after awaited reference I/O."""
        if not request.reduce_only:
            if (self.cfg.mode != self._initial_mode or self.mode != self._initial_mode
                    or self.cfg.risk.model_dump(mode="json") != self._risk_snapshot):
                self._refuse_order(request, "runtime mode or risk configuration changed or mismatched")
            if self.killswitch is None:
                self._refuse_order(request, "kill switch is not attached")
            if self.killswitch is not self._initial_killswitch:
                self._refuse_order(request, "kill switch changed after adapter construction")
            if self.killswitch is not None and self.killswitch.mode != self._initial_mode:
                self._refuse_order(request, "kill switch mode does not match adapter mode")
            if self.killswitch is None or not self.killswitch.can_open_entries():
                self._refuse_order(request, "kill switch blocks entry")
            if self._initial_mode is Mode.LIVE:
                try:
                    size_current = RampController(self.cfg, self.killswitch.store).permits_sized_multiplier(
                        request.sized_ramp_multiplier
                    )
                except (ValueError, ArithmeticError):
                    size_current = False
                if not size_current:
                    self._refuse_order(request, "missing, invalid or stale live sizing multiplier")
            try:
                sized = request.sized_strategy_multiplier
                sized = Decimal("1") if sized is None else sized
                valid_size = (isinstance(sized, Decimal) and sized.is_finite() and 0 < sized <= 1
                              and sized <= self.killswitch.store.strategy_size_multiplier(request.strategy))
            except (ValueError, ArithmeticError):
                valid_size = False
            if not valid_size:
                self._refuse_order(request, "invalid or stale strategy size multiplier")
            if self.killswitch.store.strategy_paused(request.strategy, now=self.clock.now()):
                self._refuse_order(request, "strategy is durably disabled or paused")

    async def place_order(self, request: OrderRequest) -> Order:
        if request.type in (OrderType.LIMIT, OrderType.STOP_LIMIT) and request.price is None:
            self._refuse_order(request, "limit order requires a price")
        if (not isinstance(request.side, Side) or not isinstance(request.type, OrderType)
                or not isinstance(request.qty, Decimal) or not request.qty.is_finite() or request.qty <= ZERO
                or any(value is not None and (not isinstance(value, Decimal)
                       or not value.is_finite() or value <= ZERO) for value in (request.price, request.stop_price))
                or (request.type in (OrderType.LIMIT, OrderType.STOP_LIMIT) and request.price is None)
                or (request.type in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT) and request.stop_price is None)):
            self._refuse_order(request, "invalid order monetary values or enum fields")
        if any(value is not None and (not math.isfinite(float(value)) or float(value) <= 0)
               for value in (request.qty, request.price, request.stop_price)):
            self._refuse_order(request, "order values outside finite positive transport range")
        if type(request.reduce_only) is not bool:
            self._refuse_order(request, "reduce_only must be boolean")
        if request.reduce_only and request.side is not Side.SELL:
            self._refuse_order(request, "reduce-only buy is not a supported protective action")
        existing = self.orders.get(request.client_order_id)
        if existing is not None:
            # Idempotence means the same intent, not merely the same string ID.
            # Compare submitted fields, not mutable status/fill totals.
            same_intent = (
                (request.symbol, request.side, request.type, request.stop_price,
                 request.reduce_only, request.strategy, request.signal_id)
                == (existing.symbol, existing.side, existing.type, existing.stop_price,
                    existing.reduce_only, existing.strategy, existing.signal_id)
            )
            if same_intent:
                rules = self.get_market_rules(request.symbol)
                same_intent = (
                    (request.qty if request.reduce_only else round_qty(request.qty, rules.lot_step)) == existing.qty
                    and (round_price(request.price, rules.tick_size, request.side.value)
                         if request.price else None) == existing.price
                )
            if not same_intent:
                if self.killswitch is not None:
                    self.killswitch.latch_execution_observation_fault(request.client_order_id)
                self._refuse_order(request, "client ID reused with conflicting order intent")
            # A terminal order is still the outcome; never resubmit it.
            return existing
        # A sell's label is NOT proof that the venue enforces reduce-only or that
        # an independently verified balance/position exists.
        self._check_entry_authority(request)
        rules = self.get_market_rules(request.symbol)
        if request.stop_price is not None and (
                not rules.tick_size.is_finite() or rules.tick_size <= ZERO
                or request.stop_price % rules.tick_size != ZERO):
            self._refuse_order(request, "protective trigger must match venue tick grid; no implicit rounding")
        qty = round_qty(request.qty, rules.lot_step)
        if request.reduce_only and qty != request.qty:
            self._retain_dust(request, rules)
            self._refuse_order(request, "reduce-only quantity must match venue lot grid; no partial coverage")
        if qty <= ZERO:
            self._refuse_order(request, "order quantity rounds to zero")
        if (any(not isinstance(value, Decimal) or not value.is_finite() or value <= ZERO
                for value in (rules.min_qty, rules.max_qty)) or rules.min_qty > rules.max_qty):
            self._refuse_order(request, "invalid venue quantity bounds")
        if not rules.min_qty <= qty <= rules.max_qty:
            if request.reduce_only:
                self._retain_dust(request, rules)
            self._refuse_order(request, "rounded order quantity outside venue bounds")
        price = round_price(request.price, rules.tick_size, request.side.value) if request.price else None
        if (not math.isfinite(float(qty)) or float(qty) <= 0
                or (price is not None and (not price.is_finite() or not math.isfinite(float(price))
                                          or float(price) <= 0))):
            self._refuse_order(request, "rounded order values outside finite positive transport range")
        if (not isinstance(rules.min_notional, Decimal) or not rules.min_notional.is_finite()
                or rules.min_notional < ZERO):
            self._refuse_order(request, "invalid venue minimum notional")
        if request.type in (OrderType.LIMIT, OrderType.STOP_LIMIT):
            assert price is not None
            if qty * price < rules.min_notional:
                if request.reduce_only:
                    self._retain_dust(request, rules)
                self._refuse_order(request, "rounded limit order below venue minimum notional")
        if request.type is OrderType.STOP_LIMIT:
            assert price is not None and request.stop_price is not None
            if ((request.side is Side.SELL and price > request.stop_price)
                    or (request.side is Side.BUY and price < request.stop_price)):
                self._refuse_order(request, "stop-limit price is on unsupported side of trigger")
        market_reference: dict[str, str] | None = None
        reference_exchange = self.exchange
        if request.type in (OrderType.MARKET, OrderType.STOP_MARKET):
            try:
                market_reference = await check_market_notional(
                    self.exchange, request.symbol, qty, lambda: int(self.clock.now().timestamp() * 1000)
                )
            except Exception:  # noqa: BLE001 - no submission without supported reference
                if request.reduce_only:
                    self._retain_dust(request, rules)
                self._refuse_order(request, "market notional admission failed: unsupported, stale or out-of-bounds reference/filter")
        if self.exchange is not reference_exchange or self.get_market_rules(request.symbol) != rules:
            self._refuse_order(request, "exchange client or market rules changed during admission")
        self._check_entry_authority(request)
        params: dict[str, Any] = {
            "clientOrderId": request.client_order_id,
            "newClientOrderId": request.client_order_id,
        }
        if request.stop_price is not None:
            params["stopPrice"] = float(request.stop_price)
            params["triggerPrice"] = float(request.stop_price)
        if request.type is OrderType.LIMIT and price is None:
            raise PermanentExchangeError("limit order requires a price")
        if self.killswitch is None:
            raise PermanentExchangeError("durable submission tracking requires a kill switch")
        try:
            submission_id = self.killswitch.store.claim_order_submission(
                self.name, request.client_order_id, request_snapshot={
                    "mode": self.mode.value, "symbol": request.symbol,
                    "side": request.side.value, "type": request.type.value,
                    "qty": str(qty), "price": str(price) if price is not None else None,
                    "stop_price": str(request.stop_price) if request.stop_price is not None else None,
                    "reduce_only": request.reduce_only, "strategy": request.strategy,
                    "signal_id": request.signal_id, "market_notional_reference": market_reference,
                },
            )
        except Exception as exc:  # noqa: BLE001 - never submit without durable intent
            self.killswitch.latch_local_entry_hold()
            raise PermanentExchangeError("could not reserve submission identity") from exc
        try:
            if request.type is OrderType.LIMIT:
                if price is None:
                    raise PermanentExchangeError("limit order requires a price")
                raw = await self.exchange.create_order(
                    request.symbol, "limit", request.side.value, float(qty), float(price), params
                )
            elif request.type is OrderType.MARKET:
                raw = await self.exchange.create_order(
                    request.symbol, "market", request.side.value, float(qty), None, params
                )
            elif request.type in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT):
                raw = await self.exchange.create_order(
                    request.symbol,
                    "stop_market" if request.type is OrderType.STOP_MARKET else "stop_limit",
                    request.side.value,
                    float(qty),
                    float(price) if price else None,
                    params | {"stopPrice": float(request.stop_price or price or 0)},
                )
            else:  # pragma: no cover
                raise PermanentExchangeError(f"unsupported order type {request.type}")
        except (asyncio.CancelledError, KeyboardInterrupt, SystemExit):
            self._hold_interrupted_order(request.client_order_id)
            raise
        except Exception as exc:  # noqa: BLE001
            raise self._translate(exc) from exc

        venue_id = raw.get("id") if isinstance(raw, dict) else None
        if (isinstance(venue_id, bool) or not isinstance(venue_id, (str, int))
                or (isinstance(venue_id, str) and not venue_id.strip())
                or (isinstance(venue_id, int) and venue_id < 0)):
            self.killswitch.latch_execution_observation_fault(request.client_order_id)
            raise PermanentExchangeError("submission returned invalid venue order identity")
        order = Order(
            client_order_id=request.client_order_id,
            symbol=request.symbol,
            side=request.side,
            type=request.type,
            qty=qty,
            price=price,
            stop_price=request.stop_price,
            status=OrderStatus.SUBMITTED,
            strategy=request.strategy,
            signal_id=request.signal_id,
            reduce_only=request.reduce_only,
            reason=request.reason,
            exchange_order_id=str(venue_id),
            filled_qty=ZERO,
            avg_fill_price=ZERO,
            created_at=self.clock.now(),
            updated_at=self.clock.now(),
        )
        self.orders[request.client_order_id] = order
        self.seen_fills[request.client_order_id] = ZERO
        # The venue call succeeded; retain its identity before parsing the response.
        # A malformed response is an unknown outcome, not permission to resubmit.
        self._apply_order_observation(order, raw)
        # Immediate and initial partial fills need the same callback as polled fills.
        # Keep the delta unseen if the callback cannot durably journal it.
        self._emit_observed_fill(request.client_order_id, order)
        if not order.status.is_open:
            self._terminal_audit_at[request.client_order_id] = self.clock.now()
        try:
            self.killswitch.store.acknowledge_order_submission(submission_id)
        except Exception as exc:  # noqa: BLE001
            self.killswitch.latch_local_entry_hold()
            raise PermanentExchangeError("could not acknowledge submission outcome") from exc
        return order

    async def inspect_terminal_execution(
        self, symbol: str, exchange_order_id: str, *, account_scope: str
    ) -> dict[str, Any]:
        """Fetch private economic trade evidence; never replay or release entry holds."""
        try:
            report = await reconcile_terminal_order(self.exchange, symbol, exchange_order_id)
            if self.killswitch is None:
                raise PermanentExchangeError("durable reconciliation evidence store required")
            from ..evidence_registry import retain_execution_evidence

            report["mode"] = self.mode.value
            report["retention"] = retain_execution_evidence(
                self.killswitch.store, report, mode=self.mode.value, account_scope=account_scope
            )
            return report
        except (asyncio.CancelledError, KeyboardInterrupt, SystemExit):
            self._hold_interrupted_order(exchange_order_id)
            raise
        except Exception:  # noqa: BLE001 - incomplete private evidence must not release trading
            if self.killswitch is not None:
                self.killswitch.latch_execution_observation_fault(exchange_order_id)
            raise

    async def cancel_order(self, client_order_id: str, symbol: str | None = None) -> bool:
        order = self.orders.get(client_order_id)
        if order is None or not order.status.is_open:
            return False
        try:
            await self.exchange.cancel_order(order.exchange_order_id or client_order_id, symbol or order.symbol)
            # A cancellation acknowledgement is not proof of the final quantity.
            # Query the outcome before reporting success or allowing a terminal cache
            # to hide a fill that raced with cancellation.
            fresh = await self.get_order(client_order_id)
            if fresh is None or fresh.status.is_open:
                raise PermanentExchangeError("cancellation outcome is unconfirmed")
            self._emit_observed_fill(client_order_id, fresh)
        except (asyncio.CancelledError, KeyboardInterrupt, SystemExit):
            self._hold_interrupted_order(client_order_id)
            raise
        except Exception as exc:  # noqa: BLE001
            if self.killswitch is not None:
                self.killswitch.latch_execution_observation_fault(client_order_id)
            # Neither OrderNotFound nor a timeout proves cancellation. Keep the
            # observed cache state and let recovery inspect it; do not fabricate one.
            raise self._translate(exc) from exc
        return True

    async def cancel_all(self, symbol: str | None = None) -> int:
        count = 0
        for cid, order in list(self.orders.items()):
            if order.status.is_open and (symbol is None or order.symbol == symbol):
                try:
                    await self.cancel_order(cid, order.symbol)
                    count += 1
                except Exception:  # noqa: BLE001
                    continue
        return count

    async def get_order(self, client_order_id: str) -> Order | None:
        order = self.orders.get(client_order_id)
        if order is None:
            return None
        symbol = order.symbol
        try:
            raw = await self.exchange.fetch_order(
                order.exchange_order_id or client_order_id, symbol, {"clientOrderId": client_order_id}
            )
        except (asyncio.CancelledError, KeyboardInterrupt, SystemExit):
            self._hold_interrupted_order(client_order_id)
            raise
        except Exception as exc:  # noqa: BLE001
            raise self._translate(exc) from exc
        self._apply_order_observation(order, raw)
        if not order.status.is_open:
            self._terminal_audit_at[client_order_id] = self.clock.now()
        return order

    def _apply_order_observation(self, order: Order, raw: Any) -> None:
        # Parse before mutating the cached order. A malformed response must not
        # leave a terminal status cached with stale quantities and hide the retry.
        try:
            if not isinstance(raw, dict):
                raise ValueError("invalid order response shape")
            identities = (("clientOrderId", order.client_order_id), ("symbol", order.symbol),
                          ("side", order.side.value))
            for name, expected in identities:
                if name in raw and raw[name] is not None and raw[name] != expected:
                    raise ValueError("order response identity mismatch")
            if "id" in raw and raw["id"] is not None:
                identifier = raw["id"]
                if (isinstance(identifier, bool) or not isinstance(identifier, (str, int))
                        or not str(identifier)
                        or (order.exchange_order_id and str(identifier) != order.exchange_order_id)):
                    raise ValueError("exchange order identity mismatch")
            status = _status_of(raw.get("status"))
            filled_raw = raw.get("filled")
            average_raw = raw.get("average")
            if (isinstance(filled_raw, bool) or not isinstance(filled_raw, (str, int, float, Decimal))
                    or isinstance(average_raw, bool)):
                raise ValueError("missing or invalid explicit fill total")
            filled = D(str(filled_raw))
            average = D(str(average_raw if average_raw is not None else 0))
            if (not filled.is_finite() or filled < max(order.filled_qty, self.seen_fills.get(order.client_order_id, ZERO))
                    or filled > order.qty):
                raise ValueError("nonfinite, regressing or excessive quantity")
            if (status is OrderStatus.FILLED and filled != order.qty
                    or status is OrderStatus.PARTIALLY_FILLED and not ZERO < filled < order.qty
                    or status in (OrderStatus.NEW, OrderStatus.REJECTED) and filled != ZERO
                    or status is OrderStatus.SUBMITTED and filled == order.qty):
                raise ValueError("order status contradicts cumulative quantity")
            for field, expected_quantity in (("amount", order.qty), ("remaining", order.qty - filled)):
                value = raw.get(field)
                if value is None:
                    continue  # Unavailable metadata is not affirmative proof.
                if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
                    raise ValueError("invalid order quantity metadata")
                parsed = D(str(value))
                if not parsed.is_finite() or parsed < ZERO or parsed != expected_quantity:
                    raise ValueError("order quantity metadata contradicts cached order or fills")
            # CCXT generic open can describe a partially filled order. Preserve
            # its economics rather than interpreting open as necessarily unfilled.
            if status is OrderStatus.SUBMITTED and filled > ZERO:
                status = OrderStatus.PARTIALLY_FILLED
            if not order.status.is_open and status is not order.status:
                raise ValueError("terminal order status changed; independent reconciliation required")
            fee = order.fee
            # Order/Fill expose one quote-denominated scalar. Do not silently
            # coerce multi-asset commissions into it; private trades retain assets.
            if raw.get("fees") not in (None, []):
                raise ValueError("multi-fee observation requires private trade reconciliation")
            if raw.get("fee") is not None:
                if not isinstance(raw["fee"], dict):
                    raise ValueError("invalid fee shape")
                fee_raw = raw["fee"].get("cost")
                if isinstance(fee_raw, bool) or not isinstance(fee_raw, (str, int, float, Decimal)):
                    raise ValueError("missing or invalid explicit fee cost")
                fee = D(str(fee_raw))
                if not fee.is_finite() or fee < 0:
                    raise ValueError("invalid fee")
                if fee > ZERO and raw["fee"].get("currency") != self.quote:
                    raise ValueError("unrepresentable or unknown fee currency")
                if fee < order.fee:
                    raise ValueError("cumulative fee decreased; independent reconciliation required")
            if (filled > ZERO and filled == self.seen_fills.get(order.client_order_id, ZERO)
                    and fee != self.seen_fill_fee.get(order.client_order_id, ZERO)):
                raise ValueError("corrected cumulative fee requires reconciliation")
            if not average.is_finite() or average < 0 or (filled > 0 and average <= 0):
                raise ValueError("invalid cumulative average")
            if raw.get("cost") is not None:
                cost_raw = raw["cost"]
                if isinstance(cost_raw, bool) or not isinstance(cost_raw, (str, int, float, Decimal)):
                    raise ValueError("invalid cumulative quote cost")
                cost = D(str(cost_raw))
                if not cost.is_finite() or cost < ZERO or cost != filled * average:
                    # The scalar fill model cannot represent both observations.
                    # Do not pick one or invent a rounding tolerance for economics.
                    raise ValueError("cumulative quote cost contradicts quantity and average")
            if (filled > ZERO and filled == self.seen_fills.get(order.client_order_id, ZERO)
                    and filled * average != self.seen_fill_notional.get(order.client_order_id, ZERO)):
                raise ValueError("corrected cumulative notional requires reconciliation")
        except (InvalidOperation, TypeError, ValueError, AttributeError) as exc:
            if self.killswitch is not None:
                self.killswitch.latch_execution_observation_fault(order.client_order_id)
            raise PermanentExchangeError(f"invalid cumulative fill for {order.client_order_id}") from exc
        order.status = status
        order.filled_qty = filled
        order.avg_fill_price = average
        order.fee = fee
        order.updated_at = self.clock.now()

    async def get_open_orders(self, symbol: str | None = None) -> list[Order]:
        return [
            o for o in self.orders.values() if o.status.is_open and (symbol is None or o.symbol == symbol)
        ]

    async def get_balances(self) -> dict[str, Decimal]:
        raw = await self.exchange.fetch_balance()
        free = raw.get("free") or {}
        return {asset: D(repr(qty)) for asset, qty in free.items() if qty is not None}

    # --- market data ------------------------------------------------------
    def get_market_rules(self, symbol: str) -> MarketRules:
        if symbol not in self.rules:
            raise KeyError(f"market rules for {symbol} not loaded")
        return self.rules[symbol]

    def market_price(self, symbol: str) -> Decimal | None:
        return self.market.price(symbol)

    async def refresh_book(self, symbol: str, levels: int = 20) -> OrderBook | None:
        raw = await self.exchange.fetch_order_book(symbol, levels)
        bids = tuple(BookLevel(D(repr(p)), D(repr(q))) for p, q, *_ in raw.get("bids", [])[:levels])
        asks = tuple(BookLevel(D(repr(p)), D(repr(q))) for p, q, *_ in raw.get("asks", [])[:levels])
        if not bids or not asks:
            return None
        return OrderBook(symbol=symbol, ts=utcnow(), bids=bids, asks=asks)

    # --- fill polling (the engine awaits this after every market update) ---
    async def drain_pending(self) -> None:
        """Poll tracked orders and emit fills the bot has not seen yet."""
        for cid, order in list(self.orders.items()):
            already = self.seen_fills.get(cid, ZERO)
            if not order.status.is_open:
                # A callback can fail after get_order cached a terminal status. Do not
                # discard that observed delta just because the order is now closed.
                if order.filled_qty <= already:
                    continue
                fresh = order
            else:
                try:
                    observed = await self.get_order(cid)
                except PermanentExchangeError:
                    # Invalid observations have already latched a local entry hold.
                    # Surface them rather than silently treating corruption as a timeout.
                    raise
                except Exception:  # noqa: BLE001
                    continue
                if observed is None:
                    continue
                fresh = observed
            self._emit_observed_fill(cid, fresh)
        await self.audit_terminal_orders()

    async def audit_terminal_orders(self) -> None:
        """Recheck at most ten oldest cached terminal observations, no sooner than30s.

        Failure attempts are rate-limited too. This cache is process-local and does
        not discover unknown/restarted orders or authenticate venue history.
        """
        now = self.clock.now()
        due = []
        for cid, order in self.orders.items():
            if order.status.is_open:
                continue
            last = self._terminal_audit_at.get(cid)
            if last is not None and now < last:
                self._hold_interrupted_order(cid)
                raise PermanentExchangeError("terminal audit clock moved backwards")
            if last is None or now - last >= timedelta(seconds=30):
                due.append(cid)
        due.sort(key=lambda cid: (self._terminal_audit_at.get(cid, self.orders[cid].created_at or now), cid))
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 2.0
        for cid in due[:10]:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            self._terminal_audit_at[cid] = now
            try:
                fresh = await asyncio.wait_for(self.get_order(cid), timeout=remaining)
            except (TransientExchangeError, TimeoutError):
                # Old terminal observations are not fresh outcome proof. Hold
                # entries while retaining data and rate-limiting later inspection.
                self._hold_interrupted_order(cid)
                continue
            except BaseException:
                # Missing orders and permanent transport failures are not proof
                # of an unchanged terminal outcome. Cancellation must hold too.
                self._hold_interrupted_order(cid)
                raise
            if fresh is None:
                self._hold_interrupted_order(cid)
                raise PermanentExchangeError("terminal audit lost tracked order")
            self._emit_observed_fill(cid, fresh)

    def _emit_observed_fill(self, cid: str, fresh: Order) -> None:
        already = self.seen_fills.get(cid, ZERO)
        def invalid(reason: str) -> NoReturn:
            # No fabricated fill may advance the callback watermark. Persist a
            # hold, but do not claim this establishes reconciliation or recovery.
            if self.killswitch is not None:
                self.killswitch.latch_execution_observation_fault(cid)
            raise PermanentExchangeError(f"invalid cumulative fill for {cid}: {reason}")

        if cid in self._delivering_fills:
            invalid("re-entrant fill delivery for same order")
        quantity = fresh.filled_qty
        if not quantity.is_finite() or quantity < already or quantity > fresh.qty:
            invalid("nonfinite, regressing or excessive quantity")
        delta = quantity - already
        if delta == 0:
            if quantity > ZERO:
                average = fresh.avg_fill_price
                if (not average.is_finite() or average <= ZERO
                        or quantity * average != self.seen_fill_notional.get(cid, ZERO)):
                    invalid("unchanged quantity has corrected or invalid cumulative notional")
                if fresh.fee != self.seen_fill_fee.get(cid, ZERO):
                    invalid("unchanged quantity has corrected cumulative fee")
            return
        average = fresh.avg_fill_price
        if not average.is_finite() or average <= 0:
            invalid("missing or nonpositive average price")
        notional = quantity * average
        incremental_notional = notional - self.seen_fill_notional.get(cid, ZERO)
        if not incremental_notional.is_finite() or incremental_notional <= 0:
            invalid("nonpositive incremental notional")
        price = incremental_notional / delta
        fee = incremental_notional * self.get_market_rules(fresh.symbol).taker_fee
        # Cumulative averages supply incremental notional, not individual venue
        # trade identities. Fees remain modelled; reconciliation is unverified.
        fill = Fill(
            order_id=cid,
            symbol=fresh.symbol,
            side=fresh.side,
            price=price,
            qty=delta,
            fee=fee,
            ts=self.clock.now(),
            strategy=fresh.strategy,
            liquidity="taker",
            expected_price=fresh.price,
            reason=fresh.reason,
        )
        delivery_state = (fresh.client_order_id, fresh.symbol, fresh.strategy, fresh.side, fresh.type,
                          fresh.qty, fresh.filled_qty, fresh.avg_fill_price, fresh.fee, fresh.status)
        self._delivering_fills.add(cid)
        try:
            if not callable(self.on_fill):
                raise PermanentExchangeError("positive fill requires a synchronous journal callback")
            result = self.on_fill(fill)
            if result is not None:
                # Calling async def only creates a coroutine; it has not journaled
                # anything. Close that unstarted coroutine without running it.
                if inspect.iscoroutine(result):
                    result.close()
                raise PermanentExchangeError("fill callback did not synchronously acknowledge journaling")
            if delivery_state != (fresh.client_order_id, fresh.symbol, fresh.strategy, fresh.side, fresh.type,
                                  fresh.qty, fresh.filled_qty, fresh.avg_fill_price, fresh.fee, fresh.status):
                raise PermanentExchangeError("fill callback changed observed order during delivery")
        except BaseException:
            self._hold_interrupted_order(cid)
            raise
        finally:
            self._delivering_fills.discard(cid)
        self.seen_fills[cid] = quantity
        self.seen_fill_notional[cid] = notional
        self.seen_fill_fee[cid] = fresh.fee

    # --- helpers ----------------------------------------------------------
    def _translate(self, exc: Exception) -> Exception:
        """Map a ccxt error to retryable or permanent. Unknown errors are permanent."""
        name = type(exc).__name__.lower()
        message = str(exc).lower()
        if "ratelimit" in name or "network" in name or "timeout" in name or "ddos" in name:
            return TransientExchangeError(str(exc))
        if "429" in message or "502" in message or "503" in message or "504" in message:
            return TransientExchangeError(str(exc))
        return PermanentExchangeError(str(exc))
