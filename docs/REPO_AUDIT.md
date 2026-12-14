# Repository-wide audit — 2026-11-02

> **Post-audit implementation update:** normal engine local accounting has since gained a shared SQLite transaction, local applied receipt, revisioned cash/totals checkpoint, memory rollback and post-commit protection hold. Latest suite: **2263 passed, 2 skipped**. The inventory below describes audited revision4b52f0c; its observation about the old separate accounting writes is historical. This narrows Phase D's local accounting gap but does not complete venue-ID deduplication, authoritative fees/baselines/history, full risk rebuild or verified recovery. See the latest RESULTS.md and EXECUTION_RECOVERY.md sections.

## Verdict

**A substantial, locally tested paper/research trading application exists. The full requested project is not complete, and real-money readiness is not established.**

Audited branch: `arena/48c34508-delhi-aqi`; implementation revision: `4b52f0c` (this audit's documentation changes follow it). PR #9 remains open. This is a repository inventory and local validation pass, not a line-by-line formal proof, penetration test, exchange certification or profitable-strategy certification.

The critical distinction is **implemented component ≠ integrated workflow ≠ external acceptance**. In particular, the economic journal and its replay are shadow accounting, not crash-atomic application to the live ledger.

## Fresh checks

| Check | Result |
|---|---|
| Entire pytest suite | **2,107 passed, 2 skipped, 2 warnings**, 127.05 seconds |
| Ruff, including `tools` | Passed |
| mypy | Passed, 119 source files |
| Dependency consistency (`pip check`) | Passed |
| Configuration (`python -m tradebot check`) | Passed |
| CLI help/command registration | Passed |
| Non-editable wheel build | Passed; 125 archive entries, dashboard HTML included |
| Tracked-file `detect-secrets-hook`, existing baseline | Passed; not a credential audit or vulnerability scan |
| CI and Compose YAML parsing | Passed; actual GitHub CI/Docker deployment not re-executed |
| `git diff --check` | Passed before documentation update |
| Existing dashboard HTTP `/`, `/api/snapshot`, `/api/health` | All 200 locally; process PID 2735, port 8000 preserved |

Two skips are conditional sample cases, not missing-credentials skips: `test_engine.py:131` synthetic run ended flat, and `test_meta.py:161` sample happened to gate profitably. Warnings concern Starlette/httpx and SQLAlchemy `noload`; pytest-asyncio also emits an unset future loop-scope deprecation notice.

The first no-build-isolation wheel attempt lacked the environment's `wheel` command. Installing the audit tools `wheel` and `detect-secrets` fixed that environment prerequisite; the subsequent wheel build passed. No application dependency pins were changed.

Inventory: **119 source Python files; 75 unit-test and 20 integration-test Python files**. These counts do not measure feature completeness. `REMAINING_WORK.md` currently contains 60 checked and 80 open bullet items, including overlapping implementation/acceptance items; they must not be converted to a completion percentage.

## What is built, and its actual boundary

| Area | Built in repository | Boundary / remaining work |
|---|---|---|
| Configuration/core | Typed configuration, Decimal models, event bus, clocks, SQLite state/event storage | Configuration validation does not authenticate runtime/operator/venue state; deployment and trust boundaries remain |
| Data | Synthetic feed, CCXT REST, stream/reconnect infrastructure, Parquet/DuckDB archives, bounded backfill and resume-state validation | No historical data files are present in this checkout's `data` directory; real coverage/provenance and live service acceptance are unverified |
| Strategies | EMA trend, mean reversion, breakout, regime and indicator machinery; optional ML strategy/registry | S1–S3 enabled for default paper configuration; ML disabled by default; no demonstrated deployable edge |
| Research/backtesting | Engine-driven backtest, archive replay, walk-forward, sensitivity, robustness/actual modeled-cost reruns, metrics, IC/leakage screens, experiment/MLflow support, research searches | Verified recorded OOS provenance and promotion evidence not complete; scripts and synthetic results are not OOS acceptance |
| Risk | Sizing/veto checks, L0–L3 kill switches, durable holds, transactionally checked escalation/reset paths, loss-streak controls, strategy pauses and reductions, ramp checks | End-to-end mutation authorization, independently trusted feed/clock/account evidence and supported-adapter coverage incomplete |
| Paper execution | Order-book/slippage/fee/latency/rejection simulation, order manager, entry/exit/protection lifecycle tests | Simulated behavior is not exchange acceptance; bar-derived archive books are modeled |
| CCXT execution | Live/testnet adapter, durable submission identity fences, request/response consistency, cancellation follow-up, cumulative quantity/notional/fee checks, callback containment, bounded cached-terminal audits, market-notional and dust refusal policies | Actual venue permission/partial-fill/cancel/protection semantics unverified; reduce-only labels are not ownership proof; modeled callback fees remain distinct from authoritative trade commissions |
| NSE support | Instrument/calendar/cost/session/square-off modules and injected-client Kite adapter tests | Not equivalent to hardened Binance recovery path; no broker acceptance or universal safe retry guarantee |
| Ledger/persistence | Position/PnL/tax accounting, bound position row identities, pending callback/submission records, close/loss-streak transactions, interruption containment | Normal engine still mutates memory, positions, protection and fill records in separate steps; global crash-atomic cash/position/risk/fill application is unfinished |
| Reconciliation evidence | Private Binance inventory/order/trade discovery, bounded pagination, local balance/protection comparisons, immutable UID-bound registry, scan receipts and inspection | These are bounded observations/diagnostics, not a verified opening baseline, global complete history, authenticated environment or external-flow coverage |
| Shadow economic accounting | Atomic evidence + trade-ID journal + audit retention; actual-asset commissions; conflict rollback, concurrent dedup and subprocess-exit tests; read-only replay/digest/evidence cross-check | Not normal engine fill application; not a balance or strategy-position ledger; no trusted completeness, automatic recovery or hold release |
| Signed operator actions | Offline Ed25519 incident-tracking acknowledgement, allocation-cap reductions and strategy-size reductions; single-use/action-bound checks | Not general reset/re-enable/increase/ramp/replay approval; incident acknowledgement does not lower kill level; host key provisioning/security external |
| Time Machine | Bootstrap/verdict/replay foundations, archive history provider, versioned strategy bindings, paper research gate, four-variant research runner, persistence and dashboard diagnostics | Research-only, not approved for live use; bridge supports market entries while default EMA uses limit entries; full replay/ML parity, hard latency and recorded OOS retention study unfinished |
| Health/healing/watchdog | Component health model, bounded playbook/breakers, selected engine healing rows, flapping/restart budgets, heartbeat/dead-man primitives and supervisor/alert infrastructure | Not complete §20 playbooks; CLI watchdog lacks independent verified venue client; live/testnet automated restart remains blocked |
| Alerts/reporting | File-floor/retry/Telegram/webhook implementations, command handling, daily reports, tax reserve records | Real delivery, independence, retries and operator observation need external verification; tax output is not tax/legal certification |
| Dashboard | FastAPI/HTML views, snapshots, health/autonomy/blocker visibility, research tickets and PNG rendering; controls disabled by default | Read APIs are unauthenticated; authenticated HTTPS deployment boundary required; full release/approval/MTTR/go-no-go views incomplete |
| Packaging/operations | CLI, wheel asset inclusion, Linux CI workflow, Dockerfile/Compose, runbooks and Windows instructions | No Docker runtime available in this audit; no Windows execution, deployment rollback, long soak or real restore drill acceptance |

Representative implementation paths: `engine.py`, `risk/{engine,killswitch,live_guards}.py`, `execution/{adapters/ccxt_live,evidence_registry,economic_journal,reconciliation_scan}.py`, `analysis/{timemachine,engine_gate,strategy_replay}.py`, `backtest/`, `signed_*.py`, `heal.py`, `watchdog/`, `dashboard/app.py`, and their unit/integration tests. Paths are relative to `src/tradebot/` unless stated otherwise.

## What remains, in priority order

### 1. Finish Phase D — accounting, reconciliation and recovery

- Bind authoritative trade IDs and actual fee assets into normal fill ingestion, not just explicit shadow evidence retention.
- Define trusted opening asset/position state, full history coverage and external deposits/withdrawals/transfers/conversions, with explicit time/environment/account identity and freshness.
- Apply cash, positions, risk state and fill acceptance under a coherent durable transaction boundary; safely rebuild memory after process death without double application.
- Reconcile ambiguous submissions, pending callbacks and protection/cancellation windows using venue evidence; do not guess whether side effects already occurred.
- Build evidence-bound authenticated recovery/replay/release for each hold category, with exact action/state binding, expiry and concurrent single-use consumption.
- Complete actual protected SELL ownership/quantity/venue semantics and remaining mutation-path/adapter boundaries; quarantine unsupported/legacy state.
- Verify operator trust-store provisioning, revocation/rotation and host permission boundaries externally.

**Code evidence:** `Engine._apply_pending_fill` applies in-memory ledger state, saves positions, awaits protection and later records the fill. The shadow journal is invoked by evidence retention, not this normal path. Transaction safety in one table is not end-to-end crash safety.

### 2. Finish Time Machine integration and research acceptance

- Supported limit-entry/intrabar/exit parity, default-strategy compatibility and stateful ML handling.
- Measured end-to-end 250ms behavior and prescribed degraded-path handling; cooperative timeouts are not hard preemption.
- Recorded point-in-time four-variant OOS study; no final-holdout tuning; disable if retention criterion fails.
- Trusted data/cost provenance and external alert verification before enabling beyond its current research boundary.

### 3. Complete §20 operational healing

Explicit five-failures-in-ten-minutes REST fallback; candle repair/marking; safe memory restart; bounded DB lock/corruption/backup restoration and replay; clock response; model rollback/feature quarantine; last-known-good config reload; exchange-outage polling and full independent post-heal gates; independent watchdog protection checks; Windows process ownership; deployment rollback; durable uptime/MTTR/game-day evidence.

### 4. Implement/integrate remaining E–I scope after D

- **E:** persistent market/strategy/source graph, correlation/lead-lag/beta/contagion and bounded risk-reducing response.
- **F:** inverse-volatility/shrunk allocator, 35% strategy ceiling, ≥20% cash, weekly-change bound and authenticated increases.
- **G:** nine-state strategy lifecycle, decay/review/retirement and gated promotion/re-enable.
- **H:** operating cost/self-funding ledger, reserves/waterfall/budgets, persistent learning/audit jobs, authenticated operator check-ins and 7/14/21-day absence ladder, delivered digest.
- **I:** complete secured Health/Autonomy/approval views, forbidden-action/failure drills, measurable release/go-no-go and recovery acceptance.

Current AI research modules, loss-streak pauses and tax reserves do **not** constitute the full allocator/lifecycle/self-funding/absence requirements.

### 5. External data, runtime and elapsed-time acceptance

- Acquire and verify real recorded archive/OOS coverage, costs and meaningful decision/fill parity.
- Preserve gates: PF >1.3, Sharpe >1, DD <15%, ≥200 OOS trades, profitable actual 2× cost rerun, Monte Carlo p95 DD <20%, and approximately 10% edge across ≥3 windows.
- Actual remote alerts, exchange/testnet permissions/orders/reconciliation, slippage and fire-drill measurements.
- Windows 11/PowerShell runtime, Docker/HTTPS/auth/access controls, backup restore and deployment rollback.
- Required real-price paper soak and two-week testnet trial; elapsed time cannot be replaced by unit tests.

## Issues in status wording found during this audit

1. Previous `REPO_AUDIT.md` reported 758 tests/88 files and was dated 2026-11-04. Replaced with this current 2026-11-02 audit.
2. README's opening “live-ready” and “audit-grade ledger” claims overstated integration. Corrected to explicitly paper-first / live-unverified wording.
3. `BUILD_PLAN_20_21.md` contains historical green labels such as startup reconciliation/healing verification; these must not be read as authoritative venue reconciliation or complete operational acceptance. Added a prominent current-status qualification rather than rewriting historical evidence.
4. Some checked historical bullets describe an earlier open limitation subsequently narrowed by another bullet. The detailed consolidated register remains necessary; raw checkbox counts are not completion estimates.
5. Kite adapter docstring claims a timeout retry cannot double a position, but tag lookup is not an idempotent broker submission primitive. It should not claim that guarantee; wording corrected without declaring the adapter safe.

## Practical current use

Continue with the read-only **paper/synthetic dashboard at realtime 1×** and offline research/tests. No live activation, hold removal, credential changes, exchange writes or preview restart was performed for this audit. Local HTTP was checked; proxy/browser/HTTPS authentication was not certified.

**Bottom line:** the engine/research/safety-observation foundations are built and broadly tested. The largest unfinished work is authoritative integration—not another observation parser check—and the complete E–I/§20 acceptance scope remains substantial. See [REMAINING_WORK.md](REMAINING_WORK.md) for individually tracked tasks and [GO_NO_GO.md](GO_NO_GO.md) for deployment acceptance. Do not merge PR #9 as full-project completion on the strength of passing local tests.

Post-audit continuation: version2 accounting checkpoints now bind persisted open-position economic/lifecycle rows and refuse missing/extra/changed state before restart adoption or subsequent fill commits. This is local consistency only, not independent venue/baseline authority.

Post-audit continuation: normal closing-fill loss cooldowns now persist atomically and restore on restart with strict timestamp/state validation; complete risk-window/legacy reconstruction remains open.

Post-audit continuation: pending-fill inspection now reports receipt-backed local accounting stages while retaining explicit legacy ambiguity and no replay/release authority.

Post-audit continuation: new local accounted callbacks now bind exact fill-row IDs/snapshots for normal completion and read-only diagnostics; older unbound receipts refuse automatic adoption.

Post-audit continuation: normal fill accounting now refuses in-memory totals/serialized position drift against its current checkpoint; independent venue authority and full recovery remain open.

Post-audit continuation: normal engine entries now refuse local accounting/cooldown drift before risk/submission, including rechecks after awaited research; not global venue authorization.

Post-audit continuation: engine-bound manager admission now rechecks local accounting immediately before entry placement attempts after manager waits; standalone/direct/venue authority remains unverified.

Post-audit continuation: manager execution windows now consult durable local event history across restart; independent venue coverage and atomic quota reservations remain open.

Post-audit continuation: cooperating manager entry quotas now use atomic SQLite reservations with event-bound acceptance replacement; direct/external venue actor coverage remains open.

Post-audit continuation: active reflected quota links now require existing matching accepted events; local history inconsistency refuses new capacity.

Post-audit continuation: failures persisting observed accepted/recovered orders now hold before surfacing a non-retry persistence error; no blind resend from transient-shaped local failures.

Post-audit continuation: manager submission interruption now holds before diagnostics and preserves original cancellation plus quota reservations across wait/place/lookup/backoff boundaries.

Post-audit continuation: normal manager entries with supplied typed plans retain immutable exact plan/request context before submission, with read-only inspection library; no automatic replay/adoption.
