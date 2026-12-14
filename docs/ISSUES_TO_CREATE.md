# Issues to create (drafts only)

Derived from [REMAINING_WORK.md](REMAINING_WORK.md) and [CHECKLIST.md](CHECKLIST.md).
No issues were created through GitHub. Labels below are proposals and may need creation.
Deduplicate against existing issues before filing; split larger epics into reviewed implementation tasks.
`good first issue` is reserved for small documentation tasks, not safety-critical changes.
Deferred items are not v0.1 scope: see [V0_1_CRITERIA.md](V0_1_CRITERIA.md).
Where source status statements disagree, investigate before closing an issue; no completed slice is reopened merely because an older checklist line is stale.

## 1. Reconcile stale checklist and release references
**Labels:** documentation, good first issue
**Source:** I; CHECKLIST status and release rows

Audit checklist statements against the current implementation and linked evidence; flag contradictions rather than invent completion. Replace obsolete PR references and record unresolved status disagreements for review.

## 2. Verify public documentation links and screenshot instructions
**Labels:** documentation, good first issue
**Source:** I; clean quick start

Check relative Markdown links and document screenshot generation prerequisites and paper/synthetic provenance. Acceptance: links resolve from GitHub and a fresh contributor can reproduce the PNG without keys.

## 3. Document a redacted external-evidence report template
**Labels:** documentation, good first issue
**Source:** Data acceptance; recurring evidence duties

Provide fields for commit, environment, commands, scope, timestamps, outcome and limitations. Include credential/account-data redaction guidance; do not treat an unsigned report as recovery authority.

## 4. Build authoritative account-wide reconciliation
**Labels:** safety, execution, v0.1-blocker
**Source:** D

Reconcile balances/cash, orders, executions and protective coverage with explicit UID/environment, freshness and pagination coverage. Missing or conflicting evidence must refuse verification; diagnostic agreement alone must not clear holds.

## 5. Ingest venue execution IDs and actual fee assets
**Labels:** safety, accounting, v0.1-blocker
**Source:** D

Bind economic fills to venue/environment/UID/symbol/trade IDs and actual commission currencies. Test missing, duplicate, late and corrected executions and cumulative-average rounding without fabricated trades.

## 6. Complete crash-atomic live accounting and safe replay
**Labels:** safety, accounting, v0.1-blocker
**Source:** D

Integrate economic identity with position/risk/fill transactions and durable replay checkpoints. Prove idempotence and memory reconstruction with crash/reopen/concurrent-worker injection; local callback IDs alone are insufficient.

## 7. Implement evidence-bound authenticated recovery
**Labels:** safety, recovery, v0.1-blocker
**Source:** D

Require action-bound one-use signatures, independent reconciliation evidence, scope and expiry for supported recovery actions. Test wrong environment, stale/missing evidence, replay and concurrent approval consumption; never add a generic hold-delete escape hatch.

## 8. Provision and validate the external operator trust bundle
**Labels:** security, external-validation
**Source:** D

Document and exercise offline signing, rotation/revocation and OS permissions outside the trading process. Acceptance requires host evidence, not a sandbox permission mock.

## 9. Quarantine legacy execution and incident history
**Labels:** safety, migration
**Source:** D

Define explicit handling of missing identities/checkpoints/audit/streaks without fabricated adoption. Test old databases, malformed rows and rollback; preserve unresolved recovery blockers.

## 10. Enforce mutation boundaries and SELL protection semantics
**Labels:** safety, execution
**Source:** D

Cover all adapters, sizing paths and healer actions with forbidden-action tests and actual quantity assertions. Validate venue-side protective SELL behavior independently and document remaining raw Python/SQL/credential privileges.

## 11. Finish independent watchdog venue verification
**Labels:** safety, operations
**Source:** §20; CHECKLIST Watchdog v2

Add independent account/protection reads and verify side, quantity and actual executions before eligible recovery. Keep automatic live/testnet restart blocked until independent post-heal evidence is complete.

## 12. Add bounded feed fallback and authoritative candle repair
**Labels:** operations, data
**Source:** §20

Exercise five feed failures in ten minutes, bounded REST fallback and L1. Repair mismatches only from authoritative candles, mark repaired windows, and test gaps and rate limits without fabricating bars.

## 13. Implement safe memory and database recovery playbooks
**Labels:** safety, operations
**Source:** §20

Add durable restart budgets, bounded lock handling and integrity/backup checks without overwriting active state. Split into independently reviewed memory and database subissues before implementation; require external restoration evidence.

## 14. Validate clock remediation and last-known-good config reload
**Labels:** safety, operations
**Source:** §20

Implement bounded clock-drift response and validated reload while preserving the immutable risk envelope. Separate platform remediation from verification; failed privileged commands or malformed reloads must never count as recovery.

## 15. Complete model rollback and NaN quarantine
**Labels:** research, operations
**Source:** §20

Quarantine bad features, roll back to a verified model registry entry and use rules fallback/flat escalation as specified. Cover corrupt models, stale metadata and repeated failures without automatic promotion.

## 16. Complete post-heal gates and measured game-day reporting
**Labels:** safety, operations, external-validation
**Source:** §20; I

Verify feed, clock, venue and account conditions per symbol before eligible resume; include outage polling, flapping and escalation evidence. Exercise every playbook row and report measured feed <10s, worker <5s, restart/reconcile <60s targets, not guarantees.

## 17. Validate Windows and deployment process ownership
**Labels:** operations, external-validation
**Source:** §20; I

Exercise heartbeat generations, managed/unmanaged process detection, stop/restart, backup/restore and reboot supervision on Windows 11/PowerShell. Also record Docker health-window rollback and install/upgrade/migration results on supported hosts.

## 18. Persist point-in-time market graph and contagion cuts
**Labels:** research, deferred
**Source:** E

Persist graph/source provenance and compute correlation, beta and lead-lag without look-ahead. Add bounded risk-reducing cuts with stale/corrupt/concurrency tests and recorded-data validation.

## 19. Implement bounded allocator with authenticated increases
**Labels:** research, safety, deferred
**Source:** F

Evaluate inverse-volatility/shrunken performance weights versus equal weights after costs. Enforce 35% strategy cap, >=20% cash, <=10 percentage-point weekly changes, no L1+ rebalance, durable identity and authenticated increases.

## 20. Implement the durable nine-state strategy lifecycle
**Labels:** research, safety, deferred
**Source:** G

Add gated transitions, decay disable, review and 60-day retirement with late-data/concurrency coverage. Promotion/re-enable requires authentication and recorded evidence, not automated performance optimism.

## 21. Build funding cost ledger and conservative budget caps
**Labels:** accounting, deferred
**Source:** H

Track costs, attribution, self-funding ratio, break-even capital and reserves/profit waterfall. Unknown or negative balances cannot fund additional risk; test reconciliation and missing-cost behavior.

## 22. Schedule research jobs without automatic promotion
**Labels:** research, operations, deferred
**Source:** H

Persist idempotent drift/retrain/research/audit jobs and include evidence in weekly digests. Test restart and duplicate schedules; successful training must never implicitly promote a model.

## 23. Implement authenticated operator absence ladder
**Labels:** security, operations, deferred
**Source:** H

Persist authenticated check-ins and seven-day warning, fourteen-day half-size and twenty-one-day L1 transitions. Test restart, clock anomalies, duplicate check-ins and audit/delivery evidence.

## 24. Finish Health/Autonomy views and secure dashboard exposure
**Labels:** security, dashboard
**Source:** I

Complete approval authorization, audit/fault visibility, go/no-go and MTTR reporting. Verify authenticated HTTPS read access at the deployment boundary and actual Arena browser access; controls stay disabled by default.

## 25. Acquire and authenticate recorded market and cost data
**Labels:** data, external-validation
**Source:** Data acceptance; CHECKLIST Phase 1

Verify symbol/time coverage, timestamps, gaps, source/cost provenance and completed backfill chunks. Preserve evidence for archive revalidation; do not substitute synthetic data for missing external history.

## 26. Record OOS validation with unchanged promotion gates
**Labels:** research, external-validation
**Source:** Data acceptance; CHECKLIST Phase 2

Run at least three OOS windows with >=200 trades, PF >1.3, Sharpe >1, DD <15%, profitable actual 2x-cost rerun and MC p95 DD <20%. Evaluate ~10% net-expectancy edge without leakage; a failed strategy is a valid outcome.

## 27. Measure real-price paper costs and nontrivial replay parity
**Labels:** execution, external-validation
**Source:** Data acceptance; CHECKLIST Phase 3

Run the real-price paper trial, collect at least 30 fills for slippage calibration and measure drills and decision/fill parity. Keep modeled depth/cost assumptions explicit; zero-decision parity cannot satisfy acceptance.

## 28. Verify independent alert delivery and retry
**Labels:** operations, external-validation
**Source:** D; Data acceptance; CHECKLIST Phase 4

Exercise real Telegram and independent webhook delivery, failures and queued retries without exposing tokens. Retain delivery evidence; locally mocked transports do not certify external alerts.

## 29. Complete supervised testnet acceptance and false-kill review
**Labels:** safety, external-validation, v0.1-blocker
**Source:** Data acceptance; CHECKLIST Phase 5

Validate permissions, partial fills, cancellation, protection and reconciliation against testnet. Record seven consecutive days with zero adjudicated false-positive kills for v0.1; retain the existing two-week trial before any live-readiness assessment.

## 30. Finish Time Machine replay parity and latency acceptance
**Labels:** research, deferred
**Source:** Time Machine; CHECKLIST phased requirements

Implement supported limit-entry/managed-exit/ML parity and measure end-to-end <=250ms behavior including errors/overruns. Keep disabled until the declared four-variant recorded OOS study passes retention without holdout tuning.

## 31. Exercise recurring backup and evidence-retention duties
**Labels:** operations, external-validation
**Source:** Recurring duties; CHECKLIST Phase 7

Export experiment audit trails, prune archives under a declared retention policy and perform verified backup restoration. Record commands/results and preserve evidence needed for replay, provenance and incident investigation.
