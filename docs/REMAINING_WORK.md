# Remaining work — implementation and acceptance register

Updated 2026-11-02. PR #8 merged; continuation work is on `arena/48c34508-delhi-aqi`. Unfinished acceptance items remain open after that code merge. This consolidates the open items in CHECKLIST.md, BUILD_PLAN_20_21.md, SIGNED_RECOVERY.md and WINDOWS_LOCAL_LIVE_READINESS.md. Those documents retain detailed procedures and caveats. No item below is complete merely because it is listed or has a diagnostic command.

**Status:** [x] implemented with local automated tests; [ ] incomplete. **External** means sandbox tests cannot establish acceptance. Live trading and live/testnet resets remain blocked. Do not manually delete holds to make checks pass.

## New pre-trade Time Machine requirement

- [x] Phase 5 bar/return and generic replay foundations, outside risk, tested on synthetic fixtures.
- [x] Bounded decision-time Parquet history provider wired through the research engine bridge; no resampling, synthetic fallback or gap filling. Real archive provenance/coverage and latency remain unverified.
- [x] Deterministic existing-strategy context/replay bindings with versioned settings and market EMA plan parity.
- [ ] Complete strategy-specific limit-order entry/fill semantics, default-strategy replay parity and stateful ML support; existing bindings explicitly refuse unsupported entries.
- [x] Phase 6 standalone Monte Carlo/verdicts, simulated risk-reducing engine bridge, bounded caches/cooperative deadlines, alert callbacks, concrete four-engine research runner and evidence CLI.
- [ ] Phase 6 hard end-to-end250ms acceptance, external alert verification, supported entry/exit parity and meaningful recorded four-variant OOS retention study.
- [x] Phase 8 research-engine audit persistence, dashboard check panel beside Trades, computed order tickets and bounded daily skipped/down lists. External alert delivery and live integration remain unverified.
- [ ] Verify on real recorded OOS data without final-holdout tuning before enabling; otherwise keep disabled.

Full criteria and honest limits: [TIMEMACHINE_PLAN.md](TIMEMACHINE_PLAN.md).

## D — execution, authority and durable recovery (finish before E–I integration)

- [x] Confirm CCXT cancellation through a follow-up order query and deliver final observed fills; failed or unconfirmed outcomes latch the durable observation fault. Venue consistency and restart-safe cancellation recovery remain unverified.
- [x] Persist invalid CCXT observation hold with first-fault audit; check it on ordinary entries and transactional resets across restart. Failed persistence retains the local hold. No release workflow is supplied.
- [x] Persist CCXT pre-submission client identity fences and unresolved-submission holds; duplicate client identities are refused after adapter restart.
- [ ] Reconcile ambiguous submissions with verified venue identities and authenticated recovery. The fence has no migration of earlier orders, request/quantity proof, automatic replay or release workflow.
- [ ] Retrieve authoritative venue trade identities, fees/currencies and pagination; detect missing/duplicate/late/corrected trades and cumulative-average rounding.
- [x] Bind saved/loaded Position objects to existing SQLite row identity; stale updates/reinsertion and bound same-timestamp ABA closes refuse without destructive migration.
- [ ] Complete identity propagation through all ledger/fill/symbol-only mutation paths; remove legacy unbound identity ambiguity and establish cross-database/venue identity migration.
- [x] Transactional shadow economic journal keyed by venue/environment/UID/symbol/trade ID, actual-asset commission movements, conflict rollback and process-exit/reopen retry tests. Not yet wired to position/risk/live ledger or release.
- [x] Normal engine fill persistence now shares an outer transaction across positions, close/loss-streak controls, fill/audit/receipt and cash/totals checkpoint; memory rollback and post-commit protection pending hold tested, including subprocess exits. Still local callback identity/modeled fees, not venue economic replay.
- [ ] Make fill application replayable and idempotent with durable transaction boundaries covering position/risk/fill state; rebuild in-memory ledger safely after crashes.
- [ ] Independently reconcile complete venue balances, cash, open orders, fills and protective orders against the local ledger with explicit coverage/freshness provenance. Diagnostic comparisons are not verification.
- [ ] Build authenticated, evidence-bound recovery/replay/release for pending fills, observation faults, incident-history holds, strategy disables and size reductions. Invalid/missing evidence must refuse release.
- [ ] Complete action-bound one-use approvals for allocation increases, ramp advances, re-enable and live/testnet reset, with independent health/reconciliation evidence, expiry and concurrent-consumption tests.
- [ ] Provision and protect the operator trust bundle outside the trading process. **External:** verify OS permissions and offline signing/key rotation/revocation procedures.
- [ ] Enforce actual quantity and protective SELL constraints rather than trusting caller labels or multiplier assertions; prove venue semantics. **External:** validate exchange-side behavior.
- [ ] Cover all supported mutation paths/adapters and healer actions with forbidden-action tests; document remaining raw SQL/Python/venue privilege boundary and constrain deployment credentials.
- [ ] Migrate or explicitly quarantine legacy audit/incident/fault/streak history; do not fabricate missing history.
- [x] Read-only process/durable entry-blocker reasons surfaced in dashboard and research-study integrity; no release authority.
- [x] Carry read-only entry-blocker reasons through engine health, health CLI and component Health API separately from component scores.
- [x] Kill-switch live preflight names observed blockers and limits passing wording to that gate, excluding other-process local holds.
- [x] Audit changed entry-blocker sets and submit change-only notifier diagnostics without release authority; failed sends audited.
- [ ] Verify independent external blocker-alert delivery/retry and complete promotion evidence coverage in alerts/remaining preflight gates; verify consistency across consumers.

## Remaining self-healing requirements (§20)

- [ ] Wire five feed failures in ten minutes to bounded REST fallback and L1; test restoration and rate limits.
- [ ] Implement candle mismatch detection, authoritative REST repair and marked repaired windows without fabricated candles.
- [ ] Implement safe memory-pressure restart with durable restart budget and independent recovery verification.
- [ ] Implement bounded database-lock handling, integrity checks, verified backup restoration and replay without overwriting active/unreviewed state.
- [ ] Implement safe clock-drift response and platform-specific NTP remediation/verification; never assume privileged resync succeeded.
- [ ] Implement model-registry rollback, rules fallback and flat escalation; quarantine feature NaN spikes.
- [ ] Implement validated config reload with last-known-good retention and immutable risk envelope.
- [ ] Implement outage/status polling and complete per-symbol feed, clock, venue and account post-heal gates before any eligible resume.
- [ ] Complete independent watchdog venue client, protection quantity/side checks and dead-man behavior; keep live/testnet automatic restart blocked until verified.
- [ ] Complete managed/unmanaged process ownership checks, heartbeat generation and safe stop/restart behavior on Windows and deployment hosts.
- [ ] Implement deployment health-window rollback and test it on the actual runtime. **External:** Docker/host execution.
- [ ] Add uptime, flapping, heal and escalation reporting with persistent evidence; exercise every new playbook row with failure-injection tests.

## E — market graph (§21.2)

- [ ] Persist asset/strategy/source graph and provenance; compute correlation, lead-lag, beta and contagion signals without look-ahead.
- [ ] Integrate bounded, risk-reducing contagion exposure cuts; test stale/missing/corrupt input, concurrency and audit.
- [ ] Validate graph behavior on recorded market data, not only synthetic fixtures. **External data required.**

## F — allocator (§21.3)

- [ ] Implement inverse-volatility weights and shrunken performance tilt with stable numerical behavior and stale/missing-data handling.
- [ ] Enforce 35% per-strategy bound, at least 20% cash, no more than 10 percentage points change per week, and no rebalance at L1 or above.
- [ ] Integrate authenticated approval for increases, durable weekly rebalance identity and audited risk-reducing cuts.
- [ ] Compare against equal weighting on identical out-of-sample inputs after costs; retain equal weights unless the alternative earns deployment. **External data required.**

## G — strategy lifecycle (§21.4)

- [ ] Implement all nine specified lifecycle states, durable gated transitions and authenticated promotion/re-enable.
- [ ] Integrate decay detection, automatic disable, review candidates and 60-day retirement; cover late data and concurrent workers.
- [ ] Validate lifecycle/decay against recorded histories and adversarial cases without inventing performance.

## H — funding, learning and operator absence (§21.5–21.8)

- [ ] Build cost ledger, cost attribution, self-funding ratio, break-even capital, reserves/profit waterfall and budget caps. No negative/unknown balance may fund new risk.
- [ ] Schedule drift monitoring, weekly retraining, monthly research and quarterly audit with persistent idempotent job records; no automatic promotion.
- [ ] Implement authenticated operator check-ins and absence ladder: seven-day warning, fourteen-day half size, twenty-one-day L1; survive restart and clock anomalies.
- [ ] Produce weekly digest of costs, performance, approvals, incidents, drift, lifecycle and absence status, with delivery evidence.

## I — dashboard, drills and release

- [ ] Complete Health/Autonomy views, approval authorization, full audit coverage, durable fault visibility, go/no-go and MTTR metrics.
- [ ] Secure dashboard read access at the deployment boundary; controls remain disabled by default. **External:** HTTPS/authenticated proxy verification.
- [ ] Exercise every playbook row in paper game day; record feed <10 s, worker <5 s and restart/reconcile <60 s targets as measured results, not guarantees.
- [ ] Verify actual Arena browser access, not just localhost HTTP response. Dashboard must remain on port 8000, paper/synthetic/read-only at speed 1.
- [ ] Verify Windows 11 + PowerShell procedures, backup/restore and process management on the user's host. **External.**
- [ ] Run Docker/compose health and rollback tests, package install/upgrade and clean database migration tests. **External runtime where unavailable here.**
- [ ] Update old overstatements in runbooks and release docs; reconcile checklist statuses with implemented behavior and evidence.
- [ ] Run CI, inspect the final combined draft PR #8, mark ready and merge only after the agreed acceptance scope genuinely passes. Do not create separate phase PRs.

## Data, strategy and live acceptance — cannot be simulated into completion

- [x] Fix backfill calendar subtraction for 12+ months and test year/leap-day boundaries plus invalid ranges.
- [x] Bind backfill resume metadata to source/settings/archive root; refuse legacy/unbound/mismatched state rather than reuse completion across sources.
- [ ] Acquire and verify sufficient real historical data, symbol/time coverage, timestamps, missing chunks and cost sources; authenticate archive contents and revalidate saved completed chunks.
- [ ] Integrate verified input/cost/OOS provenance with walk-forward, robustness and all promotion consumers; compare identical nominal and actual 2× modeled-cost reruns.
- [ ] Evaluate at least three real OOS windows and the §19.2 approximately 10% net-edge criterion without parameter leakage.
- [ ] Require OOS PF >1.3, Sharpe >1.0, drawdown <15%, at least 200 OOS trades, a profitable actual 2× cost rerun and Monte Carlo p95 drawdown <20%. A failed strategy is a valid result, not permission to relax gates.
- [ ] Demonstrate meaningful recorded/replay decision and fill parity; zero-decision synthetic matches are insufficient.
- [ ] Run real-price paper trial, calibrate actual execution costs/slippage, and measure flatten/fire-drill outcomes. **External exchange connectivity/data.**
- [ ] Verify real Telegram/webhook delivery, failure retry and independent alert channels; optional integrations remain optional. **External configuration/connectivity.**
- [ ] Validate testnet permissions, orders, partial fills, cancellation, reduce-only/protection and reconciliation, then complete the two-week testnet trial. **External credentials, network and elapsed time.**
- [ ] Only after implementation, approval, provenance and trial gates pass: supervised live-readiness assessment and live ramp with twice-daily operator review. This is not currently authorized.

## Recurring operational duties (not one-off implementation completion)

- [ ] Export experiment/multiple-testing audit trails; prune archives according to retention while preserving required evidence.
- [ ] Back up databases and archive; perform verified restoration drills.
- [ ] Conduct monthly game day, quarterly audit and continuous cost/performance/health review.
- [ ] Record durable numbers and failures in RESULTS.md; never report synthetic evidence as venue validation.

The operator's quote currency, symbols, capital cap, hosting and optional integration choices remain deployment configuration, not facts the agent may silently decide to enable real-money trading.

- [x] Continuation: exact-window backfill resume keys and bounds/symbol/timeframe checks; archive-content validation remains open.

- [x] Continuation: structural backfill candle validation and conflicting-duplicate refusal; real provenance and stored archive reinspection remain open.

- [x] Continuation: atomic bounded resume-state replacement; independent archive verification and concurrent-writer protection remain open.

- [x] Continuation: remove archive reader stale/shared-mutable process cache. Atomic multisymbol snapshots and authenticated provenance remain open.

- [x] Identity propagation: engine fill prechecks, trailing-stop ratchets and exit submission prechecks now validate local lifecycle; late-fill/order binding and atomic crash recovery remain unfinished.

- [x] Exit binding creation now transactional/insert-only with lifecycle verification; protective and legacy orders, restart-safe client sequencing and durable fill replay remain open.

- [x] Persist exit-intent namespace/counter for ordinary restart/concurrent-manager client-ID separation. Backup rollback/fork reconciliation, protection coverage and durable replay remain open.

- [x] Bind newly created protective stops before placement and refuse stale lifecycle.
- [ ] Reconcile/replace existing protection with confirmed cancellation/final fills and correct remaining quantity; repeated ensure must not leave duplicate outstanding stops.

- [x] Stop blind protection stacking and unconfirmed cancel-then-SELL; recalculate exit quantity/check lifecycle after cancellation.

- [x] Durable pre-cancel attempt marker and attempt-scoped normal completion; crash evidence blocks restart entries.
- [ ] Bind cancellation completion to independent venue evidence and cover post-cancel/pre-exit crash window with authenticated recovery.

- [x] Retain cancellation attempt across post-cancel/pre-exit gap until replacement submission returns an order.
- [ ] Validate returned exit-order status/identity and independently reconcile fills before treating exposure as resolved; no automatic recovery approval.

- [x] Engine-owned protection intent journals pre-placement through validated local persistence; adapter venue fence remains independent. Authenticated orphan recovery remains open.

- [x] In-memory fill exception rollback restores affected lifecycle/totals/close list; durable cross-ledger/database/risk fill transactions remain open.

- [x] One-use local callback processing claims prevent same-journal-ID concurrent/restart replay; different callback IDs still require authoritative venue-trade deduplication.

### Latest execution preflight scope

Limit/stop-limit rounded-value minimum notional, conservative stop-limit side relationship, and exact reduce-only lot-grid quantity are implemented/tested. Remaining: venue-specific market/stop-market reference/average notional filters, explicit dust recovery, fresh/authenticated metadata and authoritative position/order/trade reconciliation. Do not treat stop trigger as executable price or refusals as proof exposure has been removed.

### Market-filter and recovery implementation increment

Implemented Binance spot submission-time market/stop-market notional/optional market-lot admission, conservative durable dust retention and private single-terminal-order execution evidence (order-evidence CLI). Details/PowerShell usage: [EXECUTION_RECOVERY.md](EXECUTION_RECOVERY.md). Earlier broad market-filter gap is now narrowed to unsupported venues/windows, metadata freshness and activation-time changes. Dust records are retained proposals, not completed liquidation. Global authoritative reconciliation, economic-ID recovery deduplication and crash-atomic position/risk/accounting application remain open; do not mark D–I/live readiness complete.

- [x] Durable private economic-evidence deduplication across inspection/restart/connections, with scoped conflict refusal and all-or-nothing retention.
- [ ] Economic-ID deduplication during actual fill/accounting application (distinct from evidence retention); independent account/environment attestation, global coverage and crash acceptance remain open.

- [x] Private account UID bracketing and immutable UID-scoped alias binding for retained recovery evidence; legacy unbound rows are not silently adopted.
- [ ] Global paginated history/balance/protection reconciliation, crash-atomic fill application and signed evidence-bound recovery release remain unfinished despite successful UID binding.

- [x] Per-terminal-order private trade pagination up to10000 rows with explicit fromId=0, monotonic cursors and bounded whole-operation deadline; no silent recent-tail acceptance.
- [ ] Account-wide discovery/coverage, active/protective orders and balances/external activity still require independent reconciliation; per-order pagination is not global coverage.

- [x] Private Binance balances/openOrders inventory preserves free/locked and protection fields, repeated-read stability and UID identity; venue-inventory CLI is read-only.
- [ ] Bind inventory/protective orders to current local lifecycles/ownership and reconcile cash/history; repeated matching private reads are not an atomic snapshot or reset authority.

- [x] Diagnose local current position/order/protective lifecycle/trigger/quantity ownership against private inventory and compare base balances/latest cash snapshot through --compare-local.
- [ ] Complete history-driven current-cash accounting, pending-journal/global reconciliation and evidence-bound authenticated replay/release; diagnostic comparisons cannot establish these.

- [x] Account/recovery-aware local comparison flags unbound/other UIDs and unresolved fill/claim/submission/cancel/incident/dust journals/observation fault without deleting them.
- [ ] Full independent health/recovery approval must still cover process-local holds, strategy/ramp/incident policies and complete historical/crash-atomic accounting.

- [x] Reconstruct exact economic asset movements from retained UID/mode-scoped private trades, including base/third-currency commission and cross-index consistency; explicit missing-baseline/delta diagnostics.
- [ ] Verify opening balances, complete order/transfer/conversion coverage and integrate with crash-atomic accounting; cash-flow reconstruction alone is not authoritative current cash or release approval.

- [x] Discover unknown active/terminal Binance spot orders per configured symbol through bounded private allOrders pagination, including explicit resume cursor and no historical client-ID merging.
- [ ] Prove multi-symbol/retention coverage, collect trades for required terminal orders and cover transfers/conversions; order discovery alone is not full account-history reconciliation.

- [x] Orchestrate requested-symbol private discovery, terminal trades, commission-currency movements and inventory/history rereads through reconciliation-scan.
- [ ] Establish global symbol/retention coverage and transfers/conversions/opening baseline; scan remains read-only and cannot establish crash-atomic accounting or authorize release.

- [x] Atomically retain complete terminal-order evidence batches after scan via explicit opt-in; conflicts/audit failures roll back all new evidence/bindings without clearing holds.
- [ ] Complete scan provenance/inventory/history authority persistence, verified opening baseline/external flows and crash-atomic accounting application remain open.

- [x] Persist full scan observations atomically with economic terminal evidence using immutable bounded canonical-JSON hash receipts and consistency checks.
- [ ] Receipts are not scan authority: verify authentic baseline/external flows/history retention/environment/freshness and implement crash-atomic accounting plus signed release approvals.

- [x] Inspect retained scan receipt and referenced economic registry evidence consistently in one read-only bounded snapshot, refusing corruption/missing data without migration or release.
- [ ] Independent freshness/provenance/coverage approval, verified baseline/external flows and crash-atomic accounting application remain unfinished.

- [x] Harden SQLite transaction interrupt/commit/rollback failure handling; real subprocess before/after COMMIT recovery tested locally without partial small-transaction state.
- [ ] Global fill/position/risk/cash atomic application, in-memory rebuild and authenticated recovery still require implementation; power-loss/actual deployment acceptance remains external.

- [x] Cancelled fill/protection tasks preserve claims/intents, latch local/best-effort durable fault and propagate original cancellation despite diagnostic failures.
- [ ] Cancellation containment does not complete atomic accounting/rebuild, safe protection reconciliation or independently authenticated replay/release.

- [x] Direct CCXT private-call interruption containment extends engine handling; unknown create/cancel/query outcomes held without invented status/resubmission.
- [ ] Durable observation coverage under failed storage/process death, complete accounting atomicity and independently verified venue recovery remain open.

- [x] Missing/null cumulative fill quantity refuses before cache mutation/acknowledgement; uncertainty retains observation hold and submission fence.

- [x] Explicit partial/new/rejected and generic open quantity checks; FILLED completeness and terminal transition reconciliation remain open.

- [x] FILLED completeness and conservative cached terminal-status immutability enforced; corrections require independent reconciliation, not silent cache rewriting.

- [x] Scalar order-fee representability checks; actual multi-asset commission application and authoritative callback fees remain unfinished (modeled callback fees unchanged).

- [x] Detect observed fee corrections after delivered quantity via callback-accepted fee watermark; authoritative fee application/durable economic replay remains unfinished.

- [x] Callback delivery-shape/failure containment for missing/asynchronous/nonacknowledging handlers; return shape is not durable exactly-once proof.

- [x] Synchronous same-order callback reentrancy/mutation containment; durable cross-process economic application and uncertain callback recovery remain unfinished.

- [x] Market-reference await-gap admission revalidation covers local mode/risk/guard/sizing/strategy and client/rules replacement; cross-process and venue authority remain unverified.

- [x] Scheduled drain-time cached-terminal audits expose late observed fee/notional/status changes; durable restart/unknown-order coverage and real rate-limit acceptance remain open.

- [x] Terminal audit permanent/missing-result failures latch original-guard hold before propagating; cancellation and backward-clock refusal regression tested. No automatic hold release.

- [x] Explicit cumulative quote cost must be finite/nonnegative and exactly match filled quantity × average before cache/callback acceptance; unavailable cost remains unknown.

- [x] Explicit order amount/remaining metadata must match cached quantity and quantity minus cumulative fills, including canceled partials and immediate submission responses.

- [x] Single/batch terminal evidence retention journals exact shadow trade movements in the same transaction as evidence, UID binding and audit; any conflict/audit failure rolls back all new state.

- [x] Bounded read-only journal-replay rebuilds relative asset movements from validated payloads, checks saved vectors and emits a scope-bound local digest; no live application/release.

- [x] Optional journal replay cross-check verifies retained order payloads/trade index and shadow journal identity sets/attribution within one bounded read-only snapshot.

- [x] Position-bound accounting checkpoint version2 validates exact persisted open economic/lifecycle rows at restart and before normal fill commits; row/payload conflicts refuse. Unbound version1 checkpoints require explicit recovery, not automatic adoption.

- [x] Persist stop-loss symbol cooldowns with the normal closing-fill transaction and restore on startup; extend-only writes, bounded strict state validation and backward-clock refusal. Full risk-state/legacy reconstruction remains open.

- [x] Read-only pending-fill inspection cross-checks accounted receipts/claims, reports local accounting-recorded vs unaccounted-or-legacy stages, and refuses inconsistent/oversized receipts without replay/release authority.

- [x] Bind newly accounted callbacks to exact local fill-row IDs and record snapshots in the accounting transaction; normal completion/read-only inspection refuse missing/changed bindings or fill rows. Not venue-ID authority.

- [x] Before normal fill accounting, compare in-memory monetary totals and serialized position economics/identities against the current checkpoint; refuse drift without blessing a new checkpoint.

- [x] Normal engine entry admission checks local checkpoint/persisted economics/memory/active cooldown consistency before risk, after awaited research and before manager submission; uncertainty holds before diagnostics.

- [x] Engine-built manager binds a one-time synchronous accounting admission callback and rechecks immediately before every non-reduce-only placement attempt after waits/retry gaps; failed/replaced/non-explicit approval holds. Standalone/direct adapter authority remains open.

- [x] Manager minute/day accepted-order quotas and rejection storm checks now consult persisted submission/recovery/rejection events across restart; entry-attempt recheck and backward-time/history-error hold tested. Complete venue history/admission reservations remain open.

- [x] Serialize manager entry quota reservations in SQLite before adapter attempts; unresolved/rejected attempts retain capacity, and event-bound accepted/recovered transitions replace reservations atomically without double counting. Direct adapter/global venue quota coverage remains open.

- [x] Active reflected quota slots require matching accepted event type/identity/time/link; missing/changed event history refuses counts/reservation. Local checks do not authenticate history or solve full backlog.

- [x] Accepted/recovered order persistence failure now holds through original guard and raises a non-retry submission-persistence error; local transient-shaped failures cannot trigger blind resend.

- [x] Manager submission boundary contains task/system/unhandled failures with original-guard hold before best-effort diagnostics; original exceptions propagate and reservations remain intact.

- [x] Retain immutable validated typed entry-plan/request context before manager adapter submission when a plan is supplied, with bounded read-only retrieval/digest and conflict refusal; no automatic plan adoption or fill replay.

- [x] Serialize concurrent entry-plan retention with insert-first immutable winner comparison; bound existing payload/digest before loading in retention and read-only lookup. Two-connection same/conflicting writers and oversized-column refusal tested.

- [x] Before first plan consumption, compare live plan and bounded persisted context against the digest retained at submission; missing/changed context holds entries. Accounting rollback restores the consumption binding; later partial fills keep existing behavior.

- [x] Match each process-bound entry callback (including later partial fills) to retained request symbol/strategy/side and positive per-callback quantity no larger than the request before accounting mutation; conflicts retain pending evidence and hold entries. Cumulative fills and venue identity remain open.

- [x] Enforce cumulative locally accounted entry quantity against retained request within engine accounting transaction, using exact callback bindings and bounded history; refuse unbound/corrupt/oversized history. Venue-ID deduplication and authenticated restart recovery remain open.

- [x] Retain immutable bounded request context for every manager placement (including exits and planless entries) before adapter I/O; process-bound callbacks validate request identity and cumulative local quantity before accounting. Legacy/restart/direct adapter coverage and venue IDs remain open.

- [x] Engine protective-stop placement binds immutable request context before adapter I/O with actual adapter mode, retaining its separate unresolved-submission fence; protective callbacks now participate in process-bound request/cumulative checks.

- [x] Commit protective accepted-order row, position stop-order link and engine submission acknowledgement in one transaction; restore memory link on ordinary/system interruption and retain pending intent on rollback.

- [x] Contain task/system interruption during protective cancellation and replacement exit submission; preserve original errors despite failed fault diagnostics, retain cancellation markers and roll back failed post-cancel stop-link writes in memory/DB.
