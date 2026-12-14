# Execution preflight and recovery scope

## Market and stop-market admission

The CCXT adapter currently supports **Binance spot only** for market-notional preflight. Other venues refuse market/stop-market submission rather than use a guessed price. Explicit spot metadata and raw MIN_NOTIONAL/NOTIONAL filters are required. Applicable minimum/maximum flags must be real booleans. MARKET_LOT_SIZE is enforced when supplied, separately from the ordinary amount grid.

A direct Binance `avgPrice` query must match the filter's averaging window and report a positive price with closeTime no older than five seconds and not in the future relative to the bot clock. Windows of zero (last-price semantics), conflicting windows and unavailable references refuse. Endpoint calls have a ten-second timeout. Both bounds include equality. The actual rounded submitted quantity is used. The reference is saved in the durable submission snapshot. Network error text is not copied to refusal logs.

**Stop-market admission is a submission-time check only.** A trigger can activate much later; filters/reference/balances can change and the venue may reject activation. This implementation neither promises future execution nor treats trigger price as executable price. Market rules still use startup metadata, not independently authenticated/fresh filter snapshots. No market liquidity, slippage or fill-price guarantee is implied.

## Explicit dust retention

Off-grid reduce-only requests, quantity-bound failures, limit-notional failures and failed market-notional admission retain a durable `dust_recovery:<client-id>` record and latch an execution fault. Engine protection quantity refusal uses `dust_recovery:position:<position-id>`. Records are proposals, not execution authority:

- requested quantity, proposed representable chunk and retained remainder are explicit;
- no reference means the full quantity is retained;
- a below-minimum chunk is not proposed for submission;
- every plan says `safe_to_execute=false` and `safe_to_write_off=false`;
- no rounding, extra buy/top-up, write-off, cancellation, or hold release occurs automatically.

These records do not prove ownership of balances or absence of other venue orders. The residual remains exposure in the ledger. Before any actual recovery SELL, reconcile all relevant private orders/trades/balances and pending local journals. Automated dust liquidation and atomic recovery application are **not implemented**.

## Private terminal-order evidence

PowerShell example (use a real terminal exchange order ID and configured symbol):

```powershell
python -m tradebot order-evidence --mode testnet --symbol BTC/USDT --order-id 123456
```

This read-only command uses configured credentials through CCXT private Binance spot endpoints. It does not accept credentials as arguments, modify the local DB or submit/cancel orders. It queries the terminal order, its paginated orderId-scoped trades, then the terminal order again. It checks:

- terminal status, order/client/symbol/side identity and quantity consistency;
- unique economic trade IDs, exact cumulative base and quote totals;
- explicit commission amount **and asset**, including third-currency fees;
- stable before/after terminal order observations;
- history starts at fromId=0 and advances through strictly increasing economic IDs;
- 1000-row pages continue until a short/empty completion page; up to 10000 rows and 11 requests are allowed;
- cursor regression/duplicates, malformed/oversized pages, budget exhaustion or transport failure refuse the entire report;
- the whole collection has a 60-second deadline, in addition to ten-second per-request timeouts.

The adapter also exposes `inspect_terminal_execution` to audit the report in the existing event store; failed inspection latches a fault. CLI output is not signed recovery authority.

**This is not global authoritative reconciliation.** Reports explicitly say account_reconciled=false, safe_to_replay=false and safe_to_clear_hold=false. Missing/capped history, active orders, manual account activity, deposits/withdrawals, other positions, and atomic position/risk/fill recovery are not solved by one matching order. No economic trade is auto-applied to accounting; durable economic-ID deduplication across recovery application is still required. Private endpoint success cannot be independently authenticated in offline unit tests. Real testnet and crash/restart acceptance remain necessary before live use.

## Durable economic-evidence registry

`inspect_terminal_execution(symbol, exchange_order_id, account_scope=...)` now retains evidence transactionally in separate recovery-order/recovery-trade tables instead of only logging a transient report. Account scope is an explicit **nonsecret local label**, not an API key. It is now immutably bound to the UID from the private Binance account endpoint. Economic identity keys use mode, venue, private UID and symbol, so aliases cannot duplicate trades or evade conflicts. Do not reuse a label for another account.

Order/trade data is revalidated before insertion. Decimal spellings and trade ordering are canonicalized so equivalent evidence deduplicates across restarts and connections. A changed quantity/fee/fee asset/order assignment or other retained field conflicts rather than overwriting history. All batch inserts and one audit event commit together; conflicts or handled write/audit errors roll back the entire batch. The adapter latches an execution fault on failed inspection/retention. Returned retention status always refuses replay and hold clearance.

The registry is **not applied accounting**. Existing callback processing does not yet consume these identities. It does not solve global coverage, independent endpoint/environment attestation, database backup rollback/clones, process-kill/power-loss acceptance, or atomic position/risk/accounting application. SQLite durability remains the Store's existing WAL/NORMAL configuration. The CLI remains read-only and does not retain evidence. Do not interpret registry insertion as proof a fill has been applied—or as permission to apply it again.

### Private UID binding

The collector queries the private account endpoint before order/trade reads and again after successful reconciliation. Both responses must identify SPOT and the same positive numeric UID. Missing UID, unexpected account type or an account switch refuses the report. The registry requires the private-account source marker and UID, binds aliases immutably in the same transaction, and keys new evidence in an internal UID namespace distinct from old label-only rows. Older unbound evidence is retained unchanged, not adopted or used as replay authority. Multiple aliases for one UID deduplicate; one alias cannot switch UID across restarts. Failed evidence retention also rolls back newly proposed alias bindings/audit.

This trusts the configured CCXT private connection and endpoint responses; a Python report/source string is not a signature or external attestation. Missing UID on a testnet/venue variant refuses rather than fabricating identity. Mode remains selected by configured environment; endpoint/environment attestation, compromised-process resistance and actual live/testnet acceptance remain unverified. No account balances/history are declared globally reconciled by UID matching alone.

### Pagination contract

Implementation follows Binance's documented `symbol + orderId + fromId` parameter combination, with inclusive fromId: [Account trade list](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md#account-trade-list-user_data). The first request explicitly uses zero because omitted fromId returns recent trades rather than establishing the beginning of order history. Numeric gaps are allowed; repeated/out-of-order IDs are not. Exactly10000 trades requires an eleventh empty completion page. Matching terminal totals and stable UID/order checks remain mandatory even after pagination completes. A short page is completeness only under the configured endpoint's contract, not independent proof of exchange retention/history correctness. Registry retention accepts at most10000 trades atomically. No partial history is retained as a completed report.

## Private account inventory

PowerShell (read-only, no DB mutation):

```powershell
python -m tradebot venue-inventory --mode testnet
```

Binance spot inventory queries private account/openOrders/openOrders/account within45 seconds overall (10 seconds per request). It requires the same positive private account UID on both account reads. Free and locked amounts, total, account-wide venue symbols, client/exchange order identities, side/type/status, original/executed/remaining quantity, limit price and fixed conditional trigger are preserved. Duplicate assets/orders/client identities, inconsistent quantities/status, missing fixed triggers, unsupported venue trailing orders and capped/malformed inventories refuse. Balances and order ordering/decimal spellings are canonicalized before comparing reads.

Changed balances/orders are explicitly flagged via balances_stable/orders_stable=false; UID changes refuse. Even identical reads always report atomic_snapshot=false, account_reconciled=false and safe_to_clear_hold=false. Reads are separate; changes can occur and reverse between them. The unpaginated private openOrders endpoint's return is not independent completeness proof, nor does this discover historical filled/canceled orders or all conditional/algo mechanisms on every venue. A matching balance does not identify which strategy owns it. No stop coverage, balance ownership, local-state comparison or cash reconciliation is inferred. This is input for later reconciliation, not a recovery release workflow. Raw private transport errors are not printed by the CLI.

## Local protection comparison

```powershell
python -m tradebot venue-inventory --mode testnet --compare-local
```

Comparison opens the configured SQLite database read-only, takes one local read transaction, and uses the exact loaded unified-to-venue symbol map. It compares current local open orders to private inventory and checks each local position's saved stop client ID, persisted row lifecycle binding, strategy, side, exchange order identity, full remaining quantity and effective (including trailing) trigger. Only fixed Binance STOP_LOSS/long SELL observations match this narrow coverage check; stop-limit is not assumed equivalent. Missing/reused/stale bindings, unknown venue orders/stops, mismatched amounts/side/trigger and unstable inventories are explicit issues. Base balances are compared to summed local position quantities. Quote total is compared only to the latest possibly stale equity cash snapshot; missing cash is unknown, never zero. Local payload/row/read-size inconsistencies refuse.

Even no issues and matched_protection_count=position_count is **not verified protection or account reconciliation**. Venue and local reads are separate, inventory may omit unsupported mechanisms, balances may belong to external activity and the cash snapshot is not crash-atomic fill accounting. Pending claims, unprocessed histories, account/environment provenance and execution races still need reconciliation. The command neither writes local state nor clears holds, cancels orders or liquidates dust. Row/text budgets may conservatively refuse large historical databases; there is no automatic pruning.

### Account identity and unresolved work in comparison

The local comparison now requires a positive private account UID and reads matching-mode recovery-account bindings in the same SQLite read snapshot. Missing UID bindings and evidence for other account UIDs are explicit issues; labels or matching quantities are not account identity proof. No automatic adoption/binding occurs in this read-only path. The snapshot also counts pending fills, processing claims (including orphan claims), submissions, cancellations, kill-incident outbox entries and retained dust plans, and reports any execution-observation fault. Unknown local order statuses refuse rather than disappear from the open-order query. All markers/faults are retained unchanged; even matching protection cannot make these unresolved items disappear. This is not a complete health/reset gate: process-local holds, every strategy/ramp/incident policy and historical accounting provenance remain outside this diagnostic.

## Retained economic cash-flow reconstruction

```powershell
python -m tradebot retained-cashflows --mode testnet --account-uid 12345
```

This command reads a single bounded read-only SQLite snapshot of UID-bound retained terminal-order evidence. It revalidates orders/trades and cross-checks the separate economic-trade index; missing/orphan/conflicting index entries refuse. It does not query the exchange, create a database, adopt legacy evidence or mutate accounting. Empty/unbound histories refuse instead of fabricating zero movements.

BUY adds executed base and subtracts authoritative quoteQty; SELL does the opposite. Commissions are subtracted in their actual asset (including base or third-currency fees), never guessed/converted to quote. Economic IDs and complete repeated orders deduplicate; conflicting orders or cross-order ID reuse refuse. Histories cannot mix UID or selected mode. Output includes asset_movements and commissions, not strategy PnL or starting/current balances. Bounds:10000 input orders,10000 unique trades,20000 validated input trade occurrences,16MiB per retained table snapshot.

The Python compare_movements helper accepts explicit opening/closing totals, flags missing assets (never assumes zero), negative projected holdings and unexplained differences. Caller-supplied opening inventory is not authenticated baseline evidence. Neither matching movements nor retained terminal histories establish account-wide order coverage, transfer/conversion coverage, historical completeness, mode/environment attestation or crash-safe applied accounting. Every result denies history_complete/safe_to_apply/safe_to_clear_hold. No fill replay, cash overwrite, reserve/risk update or hold release occurs.

## Private order-history discovery

```powershell
python -m tradebot order-history --mode testnet --symbol BTC/USDT
python -m tradebot order-history --mode testnet --symbol BTC/USDT --from-order-id 123456
```

This read-only command uses Binance private allOrders for one configured spot symbol. It starts explicitly at inclusive orderId=0 (or an explicitly reported resume cursor), advances through strictly increasing exchange order IDs, and includes active/filled/canceled/rejected/expired orders. It does not merge by client ID: client IDs can be reused historically. Query contract: [Binance All orders](https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md#all-orders-user_data).

Limits are10000 rows/11 requests including an empty completion page,10 seconds per endpoint request,60 seconds overall. UID is checked before/after collection. Unknown/malformed statuses, inconsistent quantities or timestamps, negative historical quote totals (Binance's unavailable-data signal), cursor regression/duplicates, oversized pages, transport failures or budget exhaustion refuse rather than return a partial successful discovery. Observed rows include created/updated timestamps, side, status and cumulative quantities.

Endpoint-contract completion is not global history completeness. The exchange may not retain old orders; the caller may start after earlier activity; other symbols, transfers/conversions, live order changes and trade evidence still require coverage. No local DB state or holds are changed, orders are not canceled, and no discovered trade is applied. Single-symbol discovery does not automatically fetch/retain each terminal order's private trades. history_complete/atomic_snapshot/safe_to_apply/safe_to_clear_hold remain false.

## Bounded multi-symbol evidence scan

```powershell
python -m tradebot reconciliation-scan --mode testnet
python -m tradebot reconciliation-scan --mode testnet --compare-local
```

Uses the configured symbols (1..10 distinct explicit spot markets). Sequence: stable private inventory, private paginated order discovery for every requested symbol, private trade reconciliation for each discovered terminal order, repeated discovery for every symbol, then stable private inventory again. UID must match throughout; terminal identity/side/status/base/quote totals must agree with discovery; order history and balance/open-order inventory must remain unchanged across observed reads. Active orders remain explicit instead of being treated as settled executions. Empty terminal coverage reports movements=null, not a fabricated starting/current balance. Optional local comparison uses closing inventory and remains a separate local snapshot.

Sequential requests avoid unbounded fanout. Overall budget180 seconds,1000 discovered orders,100 terminal orders and5000 trades (individual collectors have their own tighter request/page limits). Any failed symbol, mismatch or exhausted budget refuses the entire scan report; no partial evidence is committed. No database state is written, no fills replayed and no orders canceled. Available terminal-history asset movements are computed with actual commission currencies.

This still reports history_complete/atomic_snapshot/account_reconciled/safe_to_apply/safe_to_clear_hold=false. Configured symbols are not proof of all account markets; exchange retention, transfers/conversions/deposits/withdrawals, authentic opening baseline, intervening changes that reverse between observations, local accounting crash atomicity and environment provenance remain unverified. By default the scan does not retain its terminal reports; explicit terminal-evidence retention is described below. Successful offline orchestration tests are not actual exchange acceptance or a reset approval.

## Opt-in atomic terminal-evidence batch retention

```powershell
python -m tradebot reconciliation-scan --mode testnet --retain-terminal-evidence --account-scope primary-testnet
```

Without --retain-terminal-evidence the scan remains read-only. The opt-in requires a nonsecret explicit label, validated before network access. Only after the complete scan returns does one local SQLite transaction retain all terminal-order/trade evidence, immutable account binding and their audits, plus batch audit. Any later report conflict, cross-order trade reuse, UID/mode mismatch or handled write/audit failure rolls back earlier batch writes and new aliases. Existing rows and holds remain intact. Empty terminal evidence refuses retention rather than creating account authority. Scope:<=100 reports/5000 input trades, consistent positive private UID, explicit mode. Repeated equivalent batches deduplicate across restart and competing connections.

This is atomic **terminal evidence retention**, not atomic scan certification or fill application. Active orders, inventory snapshots, local comparisons and coverage provenance are not persisted as a completed scan authority. A caller may still invoke single-order retention separately. Existing Store WAL/NORMAL durability and filesystem trust apply; power-loss/process-kill acceptance is not established by handled exception tests. No positions/fills/cash/risk states are changed; no replay markers or holds are cleared. Batches never grant safe_to_replay/safe_to_clear_hold/account_reconciled. --compare-local diagnostics, when requested, reflect the read snapshot before optional retention.

## Immutable full scan observation receipts

```powershell
python -m tradebot reconciliation-scan --mode testnet --retain-scan-receipt --account-scope primary-testnet
```

This opt-in supersedes terminal-only retention if both flags are supplied. It stores canonical JSON of the full collected scan (including any local comparison), addressed by SHA256, in recovery_scan_receipts. Inventories/account/mode, declared start-zero discovery coverage, discovered-vs-terminal identities/counts/totals, active-order list and reconstructed movements are cross-checked before writing. Maximum canonical payload8MiB; scan symbol/order/trade limits remain. At least one terminal report is required; empty/active-only scans remain observable but cannot use this retention path.

Full observation receipt, terminal economic evidence, account alias and associated audits commit in one SQLite transaction. A conflict or handled audit failure rolls back all new rows. Repeated identical canonical JSON reuses the receipt; changed observations create a new immutable receipt, not an overwrite. Matching content is checked against the digest-index fields on duplicate retention. Existing holds and accounting remain unchanged.

A content hash is **not a signature, independent provenance, freshness attestation or global scan authority**. Caller-supplied Python reports and configured private transport remain trusted process inputs. Repeated observations do not eliminate races. The receipt preserves completeness-denial flags and does not certify transfers, account-wide history/retention, opening baseline, environment or crash-atomic accounting application. Store WAL/NORMAL and backup/clone limitations remain; no power-loss acceptance is implied. No replay/reset approval is created.

## Read-only stored receipt verification

```powershell
python -m tradebot scan-receipt --mode testnet --digest <64-character-lowercase-sha256>
```

Use the actual digest returned by retention (replace the placeholder; do not include angle brackets). Opens an existing database mode=ro/query_only and one SQLite read transaction; never instantiates Store, migrates, or creates a missing database. Verifies bounded payload size, SHA256, canonical JSON, report internal consistency, receipt index UID/mode, existing UID binding, and every referenced terminal order/economic trade against their registry payloads. Oversized registry payloads refuse before loading. CLI also requires selected mode to match the stored receipt. Output is a summary rather than raw private evidence.

local_content_consistent=true means only that the observed stored representations agree in that read snapshot. Every result still denies provenance_verified/freshness_verified/account_reconciled/safe_to_replay/safe_to_clear_hold. A malicious writer can rewrite consistent content and recompute hashes; backup rollback/clones and receipt age are not detected as trusted provenance. Extra unrelated registry entries and account activity still require separate global coverage checks. No held state, accounting, audit entries or approval consumption is changed by inspection.

## SQLite transaction interruption and commit failure

Store.transaction now catches BaseException from transaction body/COMMIT (including interrupts), rolls back if SQLite still reports an active transaction, and retires the connection if rollback fails. Original failure is propagated. A commit which already took effect before an error is reported remains an ambiguous outcome: the helper does not claim rollback or retry. Recovery must inspect durable identities/state before deciding what happened.

Real SQLite tests exercise deferred foreign-key failure at COMMIT, interrupt rollback, connection reuse after successful rollback and connection retirement after injected rollback failure. Subprocesses exit via os._exit before/after COMMIT; reopening sees neither/both transaction writes and integrity_check=ok. This is process-exit acceptance for that small SQLite transaction on the sandbox filesystem, not power-loss/Windows acceptance or proof that all position/cash/risk/fill effects currently share a transaction. WAL/NORMAL settings are unchanged. No release/replay authority is added.

## Cancellation during fill/protection processing

Engine fill failure handling now includes task cancellation/interrupts, latches a local hold first, attempts a durable observation fault, and preserves pending callback/processing claims. Protective placement does the same before fallible diagnostic logging; interrupted placement is not rejection proof and never triggers a blind flatten. Cleanup persistence/logging failure cannot replace the original cancellation/error. Fault events use error type rather than raw exception payload in protection diagnostics.

Six tests cancel actual asyncio tasks after placement begins or after a fill has mutated position state and awaits protection, with normal/failed diagnostic logging/failed fault persistence. Journals/claims remain, no fill is falsely committed, and entries stay blocked. When durable fault storage fails the local hold is still effective in-process; existing unresolved journals block restart entries. Cancellation may leave accounting partly applied and exposure unprotected: this change contains that uncertainty, does not undo it or supply crash-atomic accounting/recovery approval. Independent recovery is still required.

### Adapter-level interrupted private operations

CCXT adapter create/cancel/order-query/terminal-evidence inspection now explicitly handles asyncio cancellation and process interrupts. The originally attached kill switch is held locally before best-effort durable observation fault, while the original interruption propagates. Pending creation identity fences remain unresolved; cache is not fabricated as rejected/canceled/filled. Cancel-all still propagates cancellation rather than continuing after interruption.

Ten fake-venue task tests cover creation after venue acceptance, cancellation after venue action, cancellation during final-order confirmation, ordinary order observation and evidence inspection, with normal or failed durable fault persistence. No unobserved fill is invented or automatically resubmitted. These tests establish local containment only. If durable fault storage fails, the local hold cannot by itself survive process death; creation's existing pending fence/engine cancellation journal are separate protections, not a complete durable journal for every direct adapter observation. Real venue behavior and independent recovery remain unverified.

## Venue order status/quantity consistency

CCXT closed/FILLED requires full submitted quantity. Explicit partial requires0<filled<quantity; NEW/REJECTED requires zero. Generic open with partial quantity normalizes to PARTIALLY_FILLED, while open with full quantity refuses. Canceled/expired orders may retain partial execution, and cached terminal status changes/reopening refuse pending independent investigation. These checks precede cache mutation. They are conservative local semantics, not real-venue acceptance; terminal orders not polled cannot discover later corrections, and genuine venue reclassification may require held recovery. No corrected economic adjustment or automatic release is invented.

## Scalar order-fee representability

Order observation fee objects require explicit finite nonnegative cost. Positive fees require the configured quote currency; positive base/third-asset/unknown currency and nonempty fees arrays refuse with an observation hold. Decreasing observed cumulative fee also refuses. This deliberately rejects redundant singleton arrays until their equivalence can be proved, rather than inventing conversions or silently losing fee assets. Missing fee objects remain unknown, and fill callbacks still charge modeled taker fees; storing a quote scalar is not actual economic fee application. Private terminal trades preserve actual commission assets separately, but integrating those with atomic applied accounting is unfinished.

### Fee correction watermark

Scalar cumulative fee observed at successful fill callback acceptance is retained in the adapter's process-local quantity/notional watermark set. A later same-positive-quantity changed fee refuses before cache mutation or direct emission; callback failure does not advance that fee watermark. This detects observed corrections, not actual fee accounting: emitted fees remain modeled, absent fee is not proven zero, terminal orders are not continuously polled, and process-local watermarks are not durable economic trade identities. Recovery must inspect private trades rather than fabricate a zero-quantity adjustment or clear a hold.

## Fill callback delivery contract

Positive adapter fills require a callable synchronous callback that returns None. Missing/noncallable handlers, returned coroutine/unexpected value and callback exceptions/interrupts hold entries and preserve delivery watermarks; initial immediate delivery failure leaves submission fence unresolved. A returned unstarted coroutine is closed without execution. The engine's enqueue_fill callback journals synchronously and returns None; this contract catches accidental async-def misconfiguration.

A successful None return is only a local callback contract, not authenticated durable evidence. Callback side effects may happen before failure or before an unexpected return, and the adapter cannot undo a callback or an already scheduled task. Retrying an uncertain callback can duplicate economic activity across distinct journal IDs. Existing local retry mechanics do not establish exactly-once delivery or accounting; independent trade-ID reconciliation and crash-atomic application remain required. No hold is released automatically.

### Reentrancy and callback mutation

Same-order recursive delivery is refused while its synchronous callback is in flight. Identity/strategy/side/type/quantity/fill/average/fee/status are captured before callback invocation and checked afterward before watermarks advance. Callback exit always clears the in-process guard. A changed observation faults/holds rather than acknowledging different state. This neither reverses earlier callback side effects nor detects all possible object mutation (e.g. mutate-and-restore); it does not serialize independent threads/processes or authenticate journal writes. Uncertain side effects still require independent economic reconciliation; exactly-once application is not claimed.

## Admission after awaited reference I/O

Entry authority (mode/risk envelope/original guard/kill state/ramp sizing/strategy sizing and pause) is checked before admission and again after market-reference I/O. Exchange object or market-rule replacement during that interval refuses before submission identity reservation. This does not establish atomic authorization with an external venue or other database writers, protect all mutable raw exchange metadata, or prevent post-check external changes. Reduce-only labels still do not prove venue-side quantity ownership/semantics. No global live readiness or recovery authority is inferred.

## Cached-terminal late-observation audits

After fill draining, the adapter rechecks up to10 oldest due cached terminal orders, at least30 seconds after the last observation/attempt. A cooperative2-second pass I/O budget limits waiting; skipped due orders remain for later passes. Corrections use the same conservative quantity/notional/fee/status checks, never fabricated fee adjustments or automatic resubmission. Transient failures retain prior data, latch a hold and rate-limit further attempts. Backward local audit time refuses. No successful later check releases the hold.

This narrows earlier unpolled-terminal limitations for orders still in the current process cache only. It runs when drain_pending runs, not on an independent wall-clock scheduler; restarted/unknown orders, complete history and actual economic trade identity still require separate reconciliation. Due-list enumeration/sorting uses the existing cache and is not a hard CPU/memory bound. Async deadlines depend on transport cancellation cooperation; actual exchange request-weight/latency and acceptance are unverified. No global reconciliation or durable exactly-once application is claimed.

Terminal audit permanent fetch errors, absent tracked results and interruption now latch the original guard's local hold (best-effort durable observation fault) before propagating. No OrderNotFound is interpreted as proof of an unchanged/canceled outcome. Attempts remain throttled after failures; cancellation is propagated, never reported as successful inspection. Durable fault-write failure still cannot establish crash-persistent containment; later success never releases the hold.

Explicit non-null cumulative order `cost` now must be a finite nonnegative numeric scalar exactly matching filled quantity × cumulative average. Contradictions hold before cache mutation/callback. There is deliberately no invented rounding tolerance: rounded venue summaries may conservatively refuse until independently reconciled trade evidence can resolve them. Absent/null cost stays unavailable and does not certify the modeled notional. This is observation consistency, not authoritative accounting or trade-ID deduplication.

Explicit non-null order `amount` and `remaining` must match cached order quantity and quantity minus cumulative filled respectively. Invalid numeric shape, nonfinite/negative values or contradictions refuse before cached observation mutation/fill emission. Canceled partials still retain the arithmetic unfilled remainder, not an assumption that canceling erased it; venues normalizing remaining differently require explicit supported reconciliation rather than silent adoption. Immediate submission inconsistencies retain the pending submission fence. Missing/null metadata remains unavailable, not independent proof. This does not supply durable economic deduplication or authoritative reconciliation.

## Durable shadow economic journal (not release authority)

`execution.economic_journal.journal_executions(store, reports)` stores validated canonical trade payload plus exact asset movement vector in the same row/transaction. Primary key is Binance/environment/private UID/symbol/trade ID, never callback UUID. Repeated identical economics are no-ops; changed trade economics/order attribution refuse the complete batch. Commission stays in its actual base/quote/third currency. A committed row and its movements cannot be split by a process exit; retry reads durable identity. Concurrent connections serialize with BEGIN IMMEDIATE and the unique key.

This library is intentionally not invoked by the live engine: evidence strings are locally forgeable, baseline/global history/external flows are unverified, and live positions/risk are not transactionally bound. It cannot establish authoritative balances or recovery, does not mutate holds, and returns false for live-ledger application/history completeness/release. Existing SQLite WAL/NORMAL, host permissions, backup rollback and clone risks remain. Tests cover process exit, not loss of host power. Do not substitute shadow movements for a verified balance or clear holds manually.

### Evidence retention integration

Both single-report and batch retention now journal the canonical exact-asset trade movements inside the evidence transaction, including UID bindings and audit. A conflicting journal identity refuses and rolls back all new evidence/audit writes. Audit failure after shadow insertion rolls it back. Explicit re-retention of legacy evidence can populate absent shadow rows; no unattended migration or authority upgrade occurs. The retention mode argument scopes reports without explicit mode, after existing mode-mismatch checks. This remains a locally scoped observation, not independent venue environment authentication. Existing CLI evidence-retention paths inherit this shadow write but still never apply live positions/risk or clear holds. Previous warnings that the journal is not invoked by the live engine remain true: only explicit evidence retention now invokes it, not normal engine fill application.

### Read-only journal replay

```powershell
python -m tradebot journal-replay --mode testnet --account-uid 12345
```

Use the actual configured private account UID, not the example. Rebuilds relative asset/commission totals from one read-only journal snapshot, revalidates canonical trade identity and saved movement vectors, refuses invalid/oversized state and emits a scope-bound deterministic digest. Limit10000 trades/16MiB stored payload+vectors. No migration, fill/position/risk mutation, opening-balance adoption or hold release. Empty scope is an empty projection, not proof of no trading. The digest certifies no provenance: consistent malicious rewrites/deletions, incomplete history, missing transfers and backup rollback remain outside this local check. Synthetic one-trade containers used internally validate row schema only and never claim complete order history.

### Cross-check evidence and shadow journal

```powershell
python -m tradebot journal-replay --mode testnet --account-uid 12345 --compare-evidence
```

Optional comparison checks UID-bound retained order payloads, indexed trades and journal under the same SQLite read snapshot. Missing/extra trades, changed order/row identity, altered indexed economics or side/client attribution refuse. Each evidence table is capped10000 rows/16MiB, expanded trade set capped10000. Older retained evidence without journal rows refuses until explicitly re-retained; no auto-repair occurs. A successful check means local representation consistency only, not complete venue history, authenticated opening balances, external-flow coverage or recovery permission. Empty histories can agree and still prove nothing about the account. Consistent deletion or coordinated rewriting of all representations remains undetected without independently trusted evidence. No holds are cleared.

## Normal engine local accounting boundary (continuation)

`Engine._apply_pending_fill` now owns one synchronous accounting transaction, using nested savepoints for Store helpers. Successful commit includes local position/risk-close writes, fill/audit and `fill_accounted:<callback-id>` receipt, and a revisioned `accounting_checkpoint_v1` for cash, realized PnL, fees, tax reserve, TDS and gross sales. Accounting failure rolls back SQLite and restores in-memory ledger/position identities and consumed plans. A different durable checkpoint refuses a stale cooperating engine writer. Restart restores checkpoint totals together with normally loaded positions; malformed checkpoint schema/nonfinite totals refuse. No checkpoint means the preexisting legacy startup path, not a verified baseline migration.

Do not confuse local callback accounting with economic deduplication: a differently identified duplicate callback is not yet prevented by venue trade identity. Normal callback fees remain modeled; actual-asset journal evidence is still separate.

Venue protection is outside the transaction. Pending callback/claim blockers remain until successful normal post-commit protection, then completion checks pending/processing/accounted payload agreement before removing pending/processing markers. An interruption during protection can therefore have a committed fill and an unresolved pending marker: the applied receipt is the local distinction, **not authority to replay or clear the hold**. No recovery consumer is supplied. Before-commit rollback instead retains pending input without an applied receipt.

Cash checkpoint restore is not full account/position integrity verification, all-risk-window rebuild, an authenticated baseline or global venue reconciliation. Arbitrary writers, database deletion/backup rollback, different callback IDs, external flows and actual fees remain open. Store savepoints are synchronous and must not span awaited network work. Process-exit tests establish local transaction behavior, not power-loss durability or external deployment acceptance. Full five-group completion and live readiness remain blocked.

### Position-bound checkpoint version2

The existing `accounting_checkpoint_v1` storage key now holds a version2 envelope with the persisted open-position economic/lifecycle set. Do not rename/delete the key to bypass validation. It includes sorted local row IDs, symbol, strategy, opened_at, qty, avg_entry, fees and realized_pnl, with row/payload agreement and numeric/budget checks. Restart reads this set and checkpoint in one SQLite transaction before adopting state; normal accounting validates it again before applying another fill. Missing/extra/reassigned/altered economic positions refuse. Moving protection fields/bar counters remain outside this economic snapshot so normal stop ratchets do not create false accounting conflicts.

An older unbound version1 checkpoint refuses instead of automatically blessing whatever positions happen to exist. No migration/release authority is provided. Absence of any checkpoint still uses legacy startup and is not a verified baseline. Comparing mutable local records cannot detect coordinated rewriting or whole-database rollback and does not establish venue ownership, completeness, current protection or authoritative starting balances. No pending/accounting fault is cleared by this check. Budget is10000 open rows/16MiB payload; real venue and Windows/power-loss acceptance remain external.

### Durable loss cooldown restrictions

Normal losing stop/stop-gap/flatten closes persist a bounded symbol→UTC expiry map (`loss_cooldowns_v1`) inside the accounting transaction. A failed later fill/checkpoint write rolls back both durable cooldown and in-memory changes. Engine startup restores active restrictions before trading; a longer existing restriction cannot be shortened by another cooldown write. Expiry is evaluated against the supplied engine clock, not inferred from process restarts. Invalid shape, noncanonical/missing timestamps, impossible intervals, over1000 symbols or recorded time after current engine time refuse rather than resetting cooldowns. Reads do not delete history; later writes retain active restrictions.

This does not reconstruct missing legacy restrictions, authenticate wall-clock/DB provenance or bind every risk window to accounting. Missing records retain legacy empty-state behavior, so malicious deletion/backup rollback is not solved. No new reset/release interface is introduced. Actual external reconciliation/recovery and full five-group acceptance remain incomplete.

### Pending-fill accounting stage visibility

`python -m tradebot pending-fills --mode paper` (or configured testnet/live mode) now shows `accounting_receipt_present` and `local_stage`, plus aggregate counts. `accounting_recorded_protection_unconfirmed` means a local matching applied receipt exists; `unaccounted_or_legacy_ambiguous` explicitly does not certify that economics were never applied. Both remain `safe_to_replay=false` and `safe_to_clear_hold=false`. Receipt absence must never become retry authority.

Receipts for pending callbacks are included in row/byte/per-record inspection budgets. A receipt lacking a processing claim, or disagreeing with pending payload, refuses the snapshot. Historical receipts for completed callbacks remain allowed. This read-only consistency check neither authenticates receipts nor cross-reconciles a full fill/position/venue history. No migration, write, automatic replay or hold release occurs.

### Exact accounted-fill row bindings

New normal accounting writes `accounted_fill_bindings` in the same transaction as fill/receipt/checkpoint: callback ID uniquely references a local fill row with callback payload and exact persisted record snapshot. Both `finish_accounted_fill` and `pending-fills` now require matching binding, callback and actual fill-row contents. Missing/reassigned/altered rows or bindings refuse; diagnostic output includes `bound_local_fill_id`, never an exchange trade ID. Referenced payloads are bounded before loading, with additional aggregate inspection budget. Completed bindings remain historical audit data; they do not authorize further economic application.

Older accounted receipts lacking a binding now require investigation rather than automatic adoption; no migration is supplied. Normal completion is still only the existing in-process path after protection, not a newly authorized recovery API. Raw DB/Python callers, coordinated snapshot rewrites, legacy unbound fill paths, different callback IDs and backup rollback remain outside this local consistency guarantee. No independent venue balance/history/fee/protection verification or authenticated hold-release permission is inferred.

### In-memory accounting admission

Before applying another normal fill, the engine checks both persisted checkpoint/position consistency and the current in-memory ledger. Cash/totals must be finite Decimals equal to checkpoint totals; local position identity/key and serialized qty/entry/fees/realized values must equal the checkpoint position set. Drift refuses before a new fill/checkpoint commit and preserves the unresolved callback/entry hold, rather than blessing the drift as new truth. Existing position serialization precision still limits comparison; stop/protection/bar-state changes remain excluded. Rollback restores the prior memory snapshot, not an independently reconstructed correction. Legacy states with no checkpoint remain unverified; this is not adversary-resistant memory/storage attestation, venue accounting or signed recovery.

### Local accounting entry admission

Normal `Engine._try_enter` now checks durable checkpoint equality, persisted position economics, in-memory checkpoint consistency and active cooldown equality before risk sizing, after awaited research and just before manager submission. Failure latches a local and best-effort durable observation fault before diagnostics; failed audit/verdict persistence does not permit submission. No SQLite lock spans research/network awaits.

This is local engine admission only: no checkpoint still means a legacy/unverified baseline; serialized precision, coordinated rewrites and arbitrary/direct adapter access remain outside the check. It cannot make local data authoritative, close the cross-process/post-check time-of-check race or authorize replay/hold release. Existing downstream checks and independent venue/recovery work remain necessary. No automatic repair, adoption or reset is added.

### Manager placement-time accounting recheck

Engine-built order managers now receive a one-time synchronous accounting admission binding. It must still be the original binding and return exactly True immediately before each entry adapter placement, after manager rate-limit/retry waits. Missing/replaced bound callbacks, exceptions or async/non-boolean acknowledgements refuse and hold through the original kill guard, with best-effort durable fault/audit. Task/system interruption is re-raised after containment. Reduce-only exits/protection do not use this entry hook.

Unbound standalone legacy managers keep their old checks and are not independently authorized by this feature. Direct adapters, arbitrary Python/private attribute mutation, adapter-internal awaits and cross-process changes after admission remain outside the guarantee. No network call is inside the accounting transaction and no new risk-increase/reset/recovery permission is introduced. Remaining all-project scope, authoritative venue ingestion and external acceptance remain unfinished.

### Restart-persistent execution windows

Minute/day accepted-order counts now include persisted submitted/recovered events; rejection-storm checks include persisted rejections. Manager entry attempts recheck quotas and rejection storm after their waits. An in-memory reset cannot erase retained trailing-minute history at midnight. Future/noncanonical latest event timestamps and unreadable window state refuse with an entry hold, rather than interpreting the problem as no orders. Existing process counters remain a conservative floor where applicable. Reduce-only paths do not acquire a new entry quota gate.

These are local event windows, not authenticated venue-complete history or atomic cross-process quota reservations. Network acceptance before event persistence, coordinated deletion/rewriting, direct adapters and concurrent check/submit races remain open. Duplicate recovery events may overcount conservatively. No new recovery/reset authorization or hold-clear behavior is introduced; malformed/rolled-back history needs independent investigation. Full backlog/external acceptance is not completed by this change.

### Atomic manager entry quota reservation

Before each non-reduce-only adapter placement attempt, the manager now reserves a minute/day slot using a SQLite BEGIN IMMEDIATE count-and-insert transaction. Concurrent cooperating managers cannot both reserve the last slot. Pending attempts are counted with retained accepted events and survive restart. Rejected, canceled or unknown attempts retain their reserved capacity until window expiry; this intentionally favors refusal over optimistic quota release. Reduce-only requests do not reserve new entry capacity.

Normal accepted/recovered order persistence/event and reservation reflection share one outer transaction. Reflection requires an accepted event with matching client_order_id and quota_reservation_id; accepted_event_id is unique so one event cannot replace multiple slots. If the transaction fails, its event/reflection roll back and the pending slot still counts. There is no manual/automatic recovery-release API. Historical reservations are retained; retention/independent integrity acceptance remains unfinished.

This closes the prior local manager count/check race, not quotas across direct adapters, arbitrary DB/Python writers or external venue actors. Actual venue weights/limits, complete order coverage, authenticated configuration/approvals and independent recovery remain unverified. No venue history or hold-release authority is inferred from quota rows, and the rest of the project backlog remains open.

### Quota link consistency

Active quota checks validate reflected reservations against actual linked accepted events (existence, accepted kind, exact client/reservation attribution and plausible canonical time). Missing/changed links refuse window counts and new reservations rather than treating reflected slots as free capacity. Unreflected slots with accepted-event links refuse too. Relevant link budget10000 and per-event payload64KiB; earlier-than-reservation event reflection refuses immediately. Manager's existing history-error containment holds entries if this validation fails.

No signature, full venue coverage or protection from coordinated DB/row deletion is established. Old out-of-window histories are not fully audited. This is not a recovery consumer or permission to delete rows/clear faults. Full Phase D, Time Machine, §20/E–I and external acceptance remain unfinished.

### Failure after observed acceptance

OrderManager now handles direct and recovered accepted-order persistence with `_persist_accepted_order`: local order row, accepted event and quota replacement commit together. Storage/instrumentation failure holds through the original guard before best-effort fault/audit and raises `SubmissionPersistenceError`, which is not an adapter transport retry condition. A local exception named TransientExchangeError cannot cause a blind resend. Task/system interrupts are propagated after containment. Acceptance transaction rollback retains the original pending quota reservation; submitted counters update only after successful persistence.

A venue order may still exist with no committed local acceptance record: do not retry/release manually. No independent reconciliation or recovery authority is established by the exception or local hold. Failed durable fault writes can leave process-local containment only, existing CCXT intents remain separately necessary, and backup/power-loss/direct adapter/complete history issues remain unresolved. No automatic hold clear is added.

### Manager interruption boundary

All `_place` task/system/unhandled failures now latch the original kill guard before best-effort observation-fault/audit writes and propagate the original error. Canceled rate waits, adapter placement, outcome lookup and retry backoff never invent absence or release reserved capacity. The conservative boundary also holds on cancellation before any adapter call; no claim that a call occurred is made. Diagnostics failure cannot replace cancellation or permit new entries. Quota reservations made before interruption remain until their ordinary windows expire; that expiration does not reconcile an unknown order or clear observation faults. Direct adapters and failures before manager placement still need their own boundaries. Durable-write failure can leave only a process-local hold; no independent recovery authority is added.

### Durable entry-plan context

`execution.entry_plans.retain_entry_plan` stores immutable canonical request/typed EntryPlan context before manager placement I/O when an entry plan is registered. It preserves exact plan Decimal strings, symbol/strategy/signal, stop/target/ATR/bar count and rounded request economics/type/TIF. Conflicting reuse of a client ID refuses rather than overwrite prior context. Manager's failure boundary holds if validation/storage fails. Normal exits and standalone requests without a supplied plan are unchanged.

`read_entry_plan(path, client_order_id)` is a bounded read-only library lookup: validates shape and local canonical digest, returns context with safe_to_replay=false/safe_to_clear_hold=false, and never reconstructs an executable plan into the engine. Per-context64KiB budget. This is not a new release CLI or automatic recovery workflow. An intent can exist without venue submission/acceptance; absent legacy plans must not be fabricated. Digest is unsigned; original caller truth, sizing/config provenance, coordinated DB edits/rollback, in-flight plan mutation and complete direct-adapter coverage remain unverified. No holds clear from retaining or reading a plan.

Entry-plan retention uses insert-first conflict no-op followed by immutable winner comparison in the same transaction. Matching cooperating writers can retain the same context; conflicting writers cannot overwrite it. Prior payload/digest lengths are checked before full retrieval in both writer and read-only reader. Oversized or invalid-length records refuse rather than load/replace them. SQLite/storage failure still requires containment and investigation; these bounds do not authenticate local rows or authorize recovery.

Before consuming a normally retained plan, the manager now compares its live contents and stored canonical payload against the submission-time process digest. Missing/changed rows or live plans fail closed with the original entry guard held. The binding is consumed once with the plan; engine accounting rollback restores both. Later partial fills use existing position handling. Legacy manually inserted plans without submission bindings are unchanged; no restart digest trust, automatic adoption or authenticated intent is established.

### Bound entry callback request check

A separate process-lifetime request digest survives first plan consumption. Before local fill accounting, bound entry callbacks must match retained request symbol/strategy/side and have finite positive quantity no larger than the original request. This applies to later partial callbacks too. Changed/missing retained rows refuse; original guard holds and pending callback evidence remains. Durable fault writes are best effort and may roll back with the outer accounting transaction. Individual quantity checks are not cumulative quantity/duplicate-execution proof. Restart bindings are not automatically reconstructed; legacy/manual/unbound paths remain outside this check. No recovery/adoption/hold-release authority is conferred.

### Cumulative local entry quantity

Process-bound entry checks now total exact quantities in prior accounted callback bindings for the order, validating every binding against its fill row, then include the new callback. A total above the retained request refuses before engine accounting mutation. Missing bindings (including legacy unbound fill rows), identity mismatches, corrupted snapshots and history budgets refuse. Engine's outer BEGIN IMMEDIATE keeps the check and normal accounting commit in the same serialized transaction. A standalone check is not a capacity reservation for a future transaction. Bounds are10000rows/64KiB per component/4MiB combined; Decimal accumulation uses420digits. This supersedes the earlier individual-only quantity limitation for process-bound engine entries, but does not deduplicate real venue executions or authorize replay. Restart adoption remains disabled; coordinated local history deletion/rewrites remain unauthenticated. Duplicate callbacks that fit below the requested quantity still require authoritative venue-ID reconciliation.

### Manager-wide request context

Every manager placement now retains an immutable order_request_intents row (including exits and entries without plans) before adapter I/O. It carries mode, identity, symbol/strategy/signal, side/reduce-only assertion, exact request qty/price/trigger and TIF. Per-row64KiB payload/64-byte digest checks precede loading prior rows. Same-client conflicting contexts refuse. Retention failure propagates through the manager's original-guard containment and prevents adapter I/O for exits as well as entries.

Process-bound callbacks check this context and shared cumulative locally accounted quantity before normal engine accounting, independently of position capacity. Thus an exit cannot account more than its request merely because a larger position exists. Same transaction serializes accounting checks and commits. Direct adapter/protective bypasses, legacy callbacks and restart adoption remain unbound. Local digests do not authenticate operator intent or actual venue executions; these checks cannot establish missing-history completeness or release/replay authority. Intent rows are not submission/acceptance proof. No automatic cleanup, hold clearance or restart adoption is provided.

### Engine protective-stop binding

New engine protective stops retain request context before adapter placement via the manager's shared binding method, using actual adapter mode. The separate protective submission fence and position binding remain intact. Retention failure prevents network placement and leaves uncertainty held. Subsequent normal accounting checks process-bound protective callbacks against the retained request and shared cumulative local quantity. This closes the new engine-protection bypass noted above; it does not bind legacy/restarted protective orders or arbitrary direct adapter calls and cannot establish real venue protection/recovery authority.

### Atomic local protective acknowledgement

Once the returned protective order validates, its order row, saved position stop-order link and engine submission acknowledgement commit together. Exceptions including cancellation restore the prior memory link; rollback retains the unresolved engine submission and pre-I/O context rather than leaving a partial local accepted state. No exchange call is inside the transaction. A failed/ambiguous commit can still leave venue acceptance or uncertain storage outcome: investigate independently, never infer absence from a restored memory link or blindly resubmit protection. No reconciliation/release authority is added.

### Protection-to-exit interruption boundary

Task/system interruption during protective cancellation or replacement exit submission now holds entries and preserves the original failure even when durable fault diagnostics fail. The cancellation marker remains; in-flight bookkeeping removal is not release permission. Clearing the saved stop link after confirmed cancellation is locally transactional and restores memory on persistence failure. A restored stop ID must be treated as unresolved historical context, not active venue protection: cancellation may already have happened. Independent reconciliation is still mandatory; do not infer venue absence/active protection or blindly retry from local links.
