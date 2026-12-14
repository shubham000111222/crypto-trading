# v0.1 definition of done — draft

**Status: proposed, not met.** v0.1 is a paper-first engineering milestone, not
permission to trade live or a profitability claim. Every item below must have a
reviewable evidence bundle tied to the exact commit/configuration/environment,
with commands, timestamps, scope, actual outcomes and known limitations. Mocked or
synthetic tests do not substitute for external acceptance.

Sources: [README blockers](../README.md), [remaining work](REMAINING_WORK.md),
[completion checklist](CHECKLIST.md), and [execution recovery](EXECUTION_RECOVERY.md).

## 1. Authoritative reconciliation

- [ ] Independently reconcile the complete declared account scope: cash and all
  asset/fee balances, open/terminal orders, venue-ID executions and protective orders.
  Bind venue, environment and account identity, bounded pagination, freshness and
  explicit coverage; missing coverage must refuse verification.
- [ ] Tests and a testnet evidence report demonstrate zero unexplained discrepancies
  across normal orders, partial fills, cancellation, fees and restart. Missing,
  duplicate, late/corrected, stale or wrong-account evidence must fail closed.
  Diagnostic agreement or a locally editable receipt cannot authorize recovery.

## 2. Crash-atomic accounting on the live/testnet execution path

- [ ] Economic execution identity, fill acceptance, position/risk state and durable
  accounting checkpoints commit atomically. Reprocessing the same venue execution
  produces exactly one economic effect; conflicting identities refuse.
- [ ] Failure-injection tests kill/reopen at each persistence boundary and demonstrate
  no double application, no partially committed economic state, exact reconstruction
  and held uncertainty when an outcome cannot be established. External protection
  calls stay outside SQLite transactions with durable unresolved-work records.
  Process-exit tests are not a claim of host power-loss durability.

## 3. Authenticated, evidence-bound recovery

- [ ] Each supported replay/release/reset action requires an action-bound, one-use
  approval with scope, environment/account identity, fresh independent evidence and
  expiry. The trust bundle is protected outside the trading process.
- [ ] Tests reject missing/stale/modified/wrong-scope evidence, invalid/revoked keys,
  expired signatures, replay and concurrent consumption. Host validation documents
  key permissions/rotation/revocation. Legacy or unsupported recovery refuses;
  deleting markers or trusting an unsigned self-report never satisfies this gate.

## 4. Seven-day testnet stability and kill-switch review

- [ ] After gates 1–3, complete **seven consecutive 24-hour days** on testnet with
  retained heartbeats, reconciliation, order/fill/protection and incident records.
  Include documented partial-fill, cancellation, restart and fault scenarios;
  an idle seven-day process is insufficient. A material fix restarts the window.
- [ ] Every kill transition is reviewed against predeclared causes and independent
  evidence. Acceptance requires **zero adjudicated false-positive kills** and zero
  unexplained incidents, with mandatory injected faults still triggering the correct
  safety response. Do not suppress a legitimate kill or relax thresholds to pass.

This milestone does **not** shorten the existing two-week testnet trial, real-price
paper trial, strategy validation or supervised live-readiness requirements. Those
remain mandatory before any live ramp; v0.1 alone grants no live authorization.

## 5. Reproducible, keyless quick start

- [ ] From a clean checkout on Python 3.11, `pip install -e ".[dev]"`,
  `python -m tradebot check`, `make lint` and `make test` succeed without exchange
  credentials. Record dependency versions, all skips and reasons; no unexplained
  skipped acceptance test counts as a pass. Validate PowerShell equivalents too.
- [ ] Start paper/synthetic at speed 1, confirm visible dashboard access and render
  `python -m tradebot dashboard-png --out docs/img/dashboard.png`. A new contributor
  can follow the README without hidden files, live switches or manual hold deletion.
  Document that dependency installation needs package-registry access and defaults
  use synthetic data; no startup output may imply real exchange certification.

## Feature freeze until all five gates are met

Defer expansion or enablement of **Time Machine**, the **NSE/Kite adapter**, and
**sentiment/news features**. Existing experimental code may remain, explicitly
labelled, without changing defaults or making acceptance claims. Also defer new
market-graph/allocator/lifecycle/self-funding capability beyond work strictly needed
for these safety criteria. Documentation, regression tests and blocker fixes remain
in scope. Revisit deferred scope only after evidence review; do not mark its roadmap
items complete merely because v0.1 is tagged.

Passing these criteria does not require a profitable strategy. Existing OOS,
cost-stress and promotion gates stay unchanged, and failed strategies must continue
to be reported as failures.
