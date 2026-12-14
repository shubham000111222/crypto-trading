# Completion checklist

The project still needs both implementation and external evidence. This file is the
one place that says what is left, in order, with the exact command, the pass criterion, and
what to send back. Work down it top to bottom; each phase produces a number the next phase
depends on.

*Status legend:* ✅ done · ▶ next · ⬜ not started · 🔒 blocked on something only you can do.

> **What "complete" means here.** Every component built, every external integration
> verified against the real thing, and an honest verdict on real recorded data. It does
> **not** mean "profitable": the acceptance gates are built to say no, and on synthetic
> data they already do. A project that reports its own failure is finished; one that
> manufactures a pass is not.

For the full Windows installation, implementation and validation procedure, see
[`WINDOWS_LOCAL_LIVE_READINESS.md`](WINDOWS_LOCAL_LIVE_READINESS.md).

For the consolidated item-by-item implementation and external-evidence backlog, see
[`REMAINING_WORK.md`](REMAINING_WORK.md). It does not mark unfinished work complete.

**Last updated:** 2026-11-02 · **Suite:** 2274 passed, 2 skipped on the working branch.
The previously reported archive (30 days × 5 symbols, 216,198 bars) was on the user's
machine; this workspace has no real-price archive.

### Pre-trade Time Machine (new requirement, phased)

See [TIMEMACHINE_PLAN.md](TIMEMACHINE_PLAN.md) for the complete acceptance register.

- [x] Phase 5 foundation: point-in-time closed 5m bars, full-precision hash/seed, immutable standardized OHLC returns and conservative next-open historical rule replay.
- [ ] Complete strategy-specific replay adapters (limit entry semantics are not implemented).
- [x] Standalone Phase 6 bootstrap core and fixed risk-reducing verdict function; not wired into trading.
- [x] Standalone fail-closed check orchestration, bounded input/replay caches, cooperative deadline checks and three-overrun path reduction with alert callback; no production latency certification.
- [x] Four-variant research comparison driver and retention arithmetic with explicit holdout exclusion, input/settings/capital consistency and unique run identities; production runner/provenance verification remains open.
- [ ] Finish real alert/risk/backtester integration, measured end-to-end latency acceptance and four-variant OOS validation with untouched holdout.
- [ ] Phase 8: durable checks, engine/backtester integration, Trades verdicts, plain-word tickets and daily-report skipped/sized-down list.
- [ ] Demonstrate OOS retention criteria and <=250 ms checks before enabling. The filter is currently disabled/unwired; no result is live evidence.

### Current §20–21 safety work (working branch, incomplete)

- [x] Serialize ordinary risk/decay strategy pause extensions with their audit; refuse malformed holds and recheck at normal order boundaries.
- [x] Apply persisted loss-streak size reductions to engine sizing and recheck the asserted multiplier at order boundaries; never automatically clear a reduction after a win.
- [x] Add action-bound, single-use offline-signed reductions of an enabled strategy size; this cannot authorize increases or release holds.
- [x] Serialize consecutive-loss updates and threshold actions across engines with a single SQLite transaction; corrupt streak records block normal entries.
- [x] Commit the normal persisted position closure and loss-streak controls in one SQLite transaction; refuse a repeated close of the same open row.
- [x] Inspect unresolved submission intents with bounded read-only `pending-submissions`; preserve WAL visibility and holds, report missing/mismatching retained identities without authorizing recovery.
- [x] Reject excessive/regressing CCXT cumulative fills before callbacks; compare against cached observations as well as delivered quantity so failed callbacks cannot be erased by a later regressing poll.
- [x] Reject unknown order status and nonfinite/negative/inconsistent execution totals at order-manager successful-response and timeout-recovery checks; overfills and missing positive averages cannot report success.
- [x] Apply intent consistency checks to successful adapter responses before order-manager persistence/success reporting; conflicting or absent results hold entries and do not authorize a resend.
- [x] Validate order-manager timeout lookup results against requested client ID, symbol, side/type, strategy/signal, boolean reduce-only, stop and rounded quantity/price; conflicts hold entries and cannot authorize a retry.
- [x] Refuse conflicting reuse of a cached CCXT client ID (symbol, side/type, rounded quantity/price, stop, strategy/signal and reduce-only assertion); preserve the original order and latch the observation hold.
- [x] Snapshot rounded CCXT request details in submission intent; acknowledgement compares pending and retained identity records and checks their client/venue digest before removing the pending marker. Not tamper-proof storage.
- [x] Reserve durable CCXT client identities before submission and retain unresolved-submission holds across restart; normal entries/resets block, and cached identity loss cannot cause same-ID resubmission through this path. Not authenticated recovery or trade replay.
- [x] Expose read-only execution recovery hold counts in dashboard snapshot/autonomy API and panel, including corrupt markers; empty counts never certify reconciliation or entry permission.
- [x] Query post-cancellation order state before reporting CCXT success; emit final observed partial fills and durably hold entries on failed/unconfirmed cancellation instead of inventing canceled status.
- [x] Persist the first invalid execution-observation hold with audit; ordinary entries and transactional resets block across restart, with a local fallback on storage failure. No authenticated release workflow yet.
- [x] Retain process-local order identity before initial response parsing; share atomic fill/fee validation with polling so malformed successful responses block entries without allowing cached-ID resubmission.
- [x] Parse polled cumulative fill fields before mutating cached order status; malformed observations latch a local entry hold and permanent polling errors surface rather than being silently skipped.
- [x] Derive incremental CCXT partial-fill notional from cumulative quantity/average; preserve both callback watermarks on failure and locally hold entries on invalid observations (not durable recovery).
- [x] Deliver immediate/initial partial CCXT order-response fills through the same callback as polled fills; prevent process-local resubmission of cached terminal client IDs.
- [x] Reject non-boolean reduce-only flags at the order-manager, paper-adapter and CCXT boundaries; a SELL label is still not verified exchange-side protection.
- [x] Journal received fill callbacks before queueing; pending records block normal entries and resets after interruption. Inspect them read-only with `tradebot pending-fills --mode paper` (or the configured mode).
- [ ] Add stable position/fill identities and durable fill ingestion/replay with verified venue reconciliation. The external fill and in-memory ledger are not atomic with SQLite; a crash before journaling can still lose a callback, local callback IDs are not venue trade IDs, and a pending record may represent a partially applied fill. Same-time position identity is ambiguous and earlier history is not independently reconstructed. There is no safe pending-fill release or replay workflow: do not manually remove holds.
- [ ] Build an authenticated, evidence-checked release workflow for latched strategy size reductions and other recovery holds; none exists yet. Do not manually clear a latch to bypass this limitation.
- [ ] Complete Phase D's general authenticated action-bound approvals and all mutation boundaries, then Phases E–I and their real evidence; live promotion and live/testnet reset remain blocked. Reduce-only assertions, direct database/venue access, alternate adapters and in-flight orders remain outside these protections.

---

## Phase 0 — code that was still open

| | Item | Evidence |
| --- | --- | --- |
| ✅ | **Backfill tail misread as `STUCK`.** A window ending at a wall-clock instant (`21:52:05`) ends while the `21:52` bar is forming; that page moved no cursor, so the "exchange is repeating itself" guard fired on a perfect 30-day fetch. Completeness was then computed against `end`, failing by five seconds. | `expected` now excludes the bar that had not closed; a page of only unclosed rows means end-of-data, not `stuck`; three regression tests reproduce the real numbers (45 pages, 43,201 fetched, 43,199 kept, 2 unclosed) |
| ✅ | **`backfill-history`.** Filling six months is six chances to lose a page; it now chunks on month boundaries, writes each chunk as it arrives, and resumes from a state file. | `tradebot backfill-history --months 6`; a truncated chunk exits 4 and is retried, a complete one is skipped. Five tests. |
| ✅ | **`--feed archive`** — recorded candles replay through the real engine, so the whole validation suite runs on the tape instead of a simulation. | `docs/RESULTS.md` → *Replaying the archive* |

---

## Phase 1 — data depth ▶ **start here**

The gates need ≈200 closed trades before they mean anything. Your 30-day archive produced
single-digit trade counts on an equivalent tape, so the archive is the bottleneck.

- [ ] **1.1** Extend the archive to six months:

```powershell
python -m tradebot backfill-history --months 6 --page-limit 1000 --json > history.json
```

  Expect ~15 minutes per symbol-month. It is safe to interrupt: rerun the same command and
  it continues at the first chunk that is not complete.

- [ ] **1.2** Confirm what landed:

```powershell
python -m tradebot archive
```

  **Pass:** 5 symbols, approximately six calendar months of complete one-minute bars,
  and one `complete` line per chunk in `history.json`; verify the actual date range and gaps.

- [ ] **1.3** If a chunk says `incomplete` or exits 4:

```powershell
python -m tradebot backfill-history --months 6 --page-limit 1000 --retry-incomplete
```

  **Never** paper over a gap by widening `--days`: a hole in the archive is a hole in every
  indicator computed across it.

- [ ] **1.4** Send back: the `kept_total`, `gap_total` and `complete` fields from
  `history.json`, plus `python -m tradebot archive` output.

---

## Phase 2 — the verdict on real prices

Run on the archive, not on a simulation. `--feed archive` reads `data/archive` by default.

- [ ] **2.1** `python -m tradebot backtest --feed archive --days 180` *(10–20 min)*
- [ ] **2.2** `python -m tradebot walk-forward --feed archive --train-days 60 --test-days 30 --windows 4`
- [ ] **2.3** `python -m tradebot robustness --feed archive --days 180 --cost-multiplier 2`
- [ ] **2.4** `python -m tradebot signals --feed archive --days 180 --horizon 4`
- [ ] **2.5** `python -m tradebot sensitivity --feed archive --strategy S3_breakout --param donchian=10,20,30,40 --days 120`

**Pass** (§8 gates, all of them): OOS profit factor > 1.3 · Sharpe > 1.0 · max drawdown
< 15% · ≥ 200 closed trades · still profitable at 2× costs · Monte-Carlo p95 drawdown
< 20%. Promotion also needs a ~10% net-expectancy edge across ≥ 3 windows (§19.2).

**Expected outcome:** a fail, and that is information, not a defect. Read *which* gate
fails: `trade_count` means "not enough history" (go back to Phase 1); `out_of_sample_profit_factor`
or the 2× cost rerun means fees and turnover are eating the edge.

- [ ] **2.6** Send back all five outputs. Then either Phase 3 (a pass) or a code cycle:
  lower-turnover / maker-first entries, and Phase 2 again.

---

## Phase 3 — measure the spread the replay has to assume

A replay's depth is **modelled** from each bar close (the archive holds no order books), and
every archive result prints that caveat. Only a live session replaces the assumption with a
measurement.

- [ ] **3.1** Start the soak, machine awake, wired network:

```powershell
python -m tradebot run --feed ccxt --minutes 43200 --mlflow mlruns > soak.log 2>&1
```

- [ ] **3.2** Daily: `python -m tradebot status`, and the dashboard at `http://localhost:8000`.
- [ ] **3.3** After ≥ 30 live fills: `python -m tradebot slippage --days 30`
  → compare measured p95 with the modelled 1.5 bp half-spread.
- [ ] **3.4** `python -m tradebot metrics` → gates on the paper database, not a backtest.
- [ ] **3.5** `python -m tradebot learn --db data/state/tradebot_paper.db`
  → writes a veto card only if it earned one; prints "NEED_MORE_DATA" otherwise.
- [ ] **3.6** `python -m tradebot meta --days 30` → does a meta-label gate earn its place.
- [ ] **3.7** `python -m tradebot drill` → records time-to-flat.
- [ ] **3.8** Send back `slippage` and `metrics`.

---

## Phase 4 — integrations only your machine can verify

| | Item | Command | Pass |
| --- | --- | --- | --- |
| 🔒 | Telegram | configure `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` locally using `.env.example`, then run `python -m tradebot telegram` | prints reachable, message arrives |
| 🔒 | News overlay (optional) | `python -m tradebot news --url <rss>` | multiplier ≤ 1.0, never grows a position |
| 🔒 | MLflow (optional) | `mlflow server --port 5000` then `python -m tradebot experiments --read-server http://127.0.0.1:5000` | runs visible |
| 🔒 | NSE / Kite (optional) | `python -m tradebot venues --venue nse --notional 100000` with keys | session + cost model printed |
| 🔒 | Docker (optional) | `docker compose up` | dashboard on :8000 |

---

## Phase 5 — testnet, then the live ramp

Only after Phase 2 and Phase 3 pass. Live mode is refused unless every guard in
`risk/live_guards.py` holds, and the capital cap stays at 250 USDT.

- [ ] **5.1** Configure testnet keys and validate the testnet adapter. `live-check` is a live-mode check, not a testnet certification; it requires a confirmation argument when live mode is eventually assessed.
- [ ] **5.2** Two weeks on testnet; re-run `slippage`, re-train the ledger card on testnet trades.
- [ ] **5.3** Only after the safety gaps and preceding gates are resolved: `python -m tradebot live-check --mode live --confirm "250 LIVE" --with-adapter` (replace 250 with the configured capital cap).
- [ ] **5.4** First live week supervised: `status` twice a day, `drill` once, ramp enforced.
- [ ] **5.5** Promote only while `metrics` keeps passing; any failed gate drops back to paper.

---

## Phase 6 — self-healing and self-sustaining (build plan §20–21)

Tracked in detail in [`BUILD_PLAN_20_21.md`](BUILD_PLAN_20_21.md); this is the reading order.

- [x] **Health model** — every component reports liveness / readiness / correctness;
      `tradebot health`, `/api/health`, and the daily report all read the same snapshot.
- [x] **Restart budget** — three faults an hour, then the strategy is disabled and escalated.
- [x] **Heal playbook core** — six rows wired end to end (stale feed, API pressure + 60 s
      circuit breaker, stuck *exit* re-submitted at market, unprotected position gets its
      stop, disk purge, ledger/adapter reconciliation). Every action is verified; an
      unverified repair counts as a failure; three failures in ten minutes escalate once.
      MTTR per row is compared with the §20.6 target and printed by `tradebot health`.
- [ ] **Heal playbook, remaining rows** — candle repair, memory restart, clock resync,
      config keep-last-good, alert retry queue, exchange status polling, model rollback.
- [ ] **Watchdog v2** — restart budget, new-heartbeat verification, latching dead man's switch and alert routing exist. Live/testnet restart is blocked pending an independently
      verified venue preflight; automatic flattening is not available through the CLI.
      `tradebot watchdog --once`, `tradebot alerts --test`.
- [ ] **Watchdog venue safety verification** — audit stop quantity/side and verify actual
      executions before restarting; a submitted or partially covering stop is not proof that
      an entire position is protected or flat. The CLI currently has no venue client.
- [ ] **Watchdog v2, the part a host must do** — `ProcessSpawner` starts a child of the
      watchdog, so surviving a reboot needs systemd/Docker. Until then, supervision dies with
      its parent and says so.
- [ ] **Autonomy ledger + approvals + forbidden-action tests** (§21.7): initial audit table and approval records exist on the working branch. Request snapshots, decision events and autonomy ledger events now have transactional audit coverage; approval decisions remain unverified, and historical decisions may lack those events. Integrate every decision path, extend authenticated, action-bound approvals beyond tracking-fault acknowledgement and risk-reducing allocation cap changes to actual allocation increases and reset authorization, and enforce/test actual mutation boundaries before treating this as complete. The refusal helpers alone do not enforce policy. Risk limits and the outer config binding are frozen; absolute safety-envelope values are no longer configurable, and risk entry, order-manager and CCXT entry paths check runtime risk/mode/adapter changes. Reduce-only buys are rejected at the order manager. This is not isolation from arbitrary Python/SQL, raw exchange access, or all other adapter paths. Normal live entries now carry their risk-sizing multiplier to the order manager and CCXT adapter, which recheck it against the current cap immediately before placement; this is a caller assertion, not proof of the computed quantity, and the cap may still change after the final check. A signed one-use operator action can now lower the durable live allocation cap used by normal sizing; it cannot raise or clear that cap, reset the kill switch or certify live readiness. See [signed recovery](SIGNED_RECOVERY.md). Live ramp advancement now refuses without an authenticated increase approval consumer, and legacy ramp stages cannot exceed the initial 10% live sizing cap (a stricter configured initial cap is honored). Direct ramp saves cannot raise stage or erase incidents; incident increments and audit events are atomic. Recorded L2/L3/CRIT incidents now atomically update the ramp counter and audit events; a corrupt ramp leaves a durable invalid marker and blocks live sizing. Kill-switch and watchdog escalation now persist a generation-bound incident outbox in the kill transaction; pending records block entry/reset and replay on kill-switch initialization. A failed outbox write retries escalation with a persistent tracking-fault hold, and incident-write failure no longer interrupts the caller's protective action. A signed, one-use offline acknowledgement can clear the fallback fault without lowering the kill level, but it replaces it with an unverified-incident hold that has no authenticated reconciliation/clearing workflow; database failure can still prevent even the fallback escalation, and direct store calls can bypass this mechanism. See [signed recovery](SIGNED_RECOVERY.md) for trust assumptions and the paper-only Windows workflow. Other unrecorded incidents, historical incident backfill, raw database changes and alternative sizing/execution paths remain outside these checks. Fault-disabled strategies are now latched in SQLite with an atomic autonomy row and event, survive restart, and are rejected at normal order-manager and CCXT entry paths while exits remain available. Fault attempts and their one-hour pauses now persist transactionally across restarts and concurrent engines; the fourth fault latches a disable. Historical disables and pre-existing in-memory fault budgets are not migrated, and there is no authenticated re-enable workflow; strategy names can be misrepresented by other callers and raw exchange/SQL access bypasses the boundary. The software trailing-stop ratchet is persisted transactionally with its audit event; stale `save_position` updates retain stronger persisted stops while preserving fill-accounting updates. This does not update or verify a venue stop, protect against direct SQL, or enforce every in-memory mutation. The kill-switch auto-resume boundary now restricts eligible causes and binds recovery to the evaluated transition; manual resets also reject a present KILL file, fail closed on invalid L3 cooldowns or corrupt flapping holds, and bind Telegram's L1 review to the reset transition. Critical flapping hold extensions are serialized and cannot shorten an existing deadline; entries also refuse a durable active or corrupt hold even before L1 is persisted. This does not stop orders already in flight or cover raw exchange paths. Kill-switch construction now requires an explicit mode, and order-manager/CCXT entries reject mismatched or replaced switches. Manual and automatic reset in normal live/testnet engine and CLI kill-switch instances now refuse entirely until authenticated reset and independent recovery evidence are implemented. Paper retains the existing reset path. The live guard now always fails the unverified promotion-evidence gate rather than trusting or refreshing an old self-reported go/no-go row; latest guard results are recorded separately. Confirmation, evidence types and durable kill holds are checked fail-closed; the live reconciliation requirement cannot be configured away. Live/testnet reconciliation now explicitly remains unverified rather than accepting process-local orders or free balances as independent venue evidence; a read-only `venue-observe` command now queries CCXT total balances and no-symbol open orders directly, and optionally compares observed holdings/open orders with a read-only local database snapshot. The comparison is diagnostic only: it does not verify cash, fills, venue completeness or atomicity, authorize reset, or certify a venue; actual verified venue-wide reconciliation is not yet built. Exchange permission parsing now rejects unknown or malformed values rather than interpreting them as safe. The complete independent post-heal checklist and authentication/authorization of manual reset remain open; a filesystem KILL file can appear after the check and direct store writes bypass this boundary. The order manager now re-checks the persisted kill level immediately before each non-reduce-only placement and refuses unknown-outcome retries, with boundary tests. The CCXT adapter now also fails closed for direct non-reducing submissions without an attached kill switch, checks persisted kill state and rejects a buy labelled reduce-only; dashboard remote resume is L1-only and bound to its reviewed state. This is not global enforcement: raw exchange calls, custom/injected and other adapters, in-flight requests, and independently proving sell reduce-only venue behavior remain unresolved.
- [x] **Flapping**: critical flapping holds L1, persists its deadline and recent health transitions across restart, and blocks automatic or manual L0 reset until the window settles.
- [ ] **Market graph** (§21.2) — persistent asset/strategy/source relationships, lead-lag,
      beta and contagion cuts; test against recorded data.
- [ ] **Allocator** (§21.3) — volatility/performance tilt and bounds; ship a non-equal
      allocator only if it beats equal weighting after costs in backtest.
- [ ] **Strategy lifecycle** (§21.4) — nine states, gated transitions, decay disable and retirement.
- [ ] **Fund loop** (§21.5) — cost ledger, self-funding ratio, break-even, reserves and budgets.
- [ ] **Learn schedule** (§21.6) — drift, retrain, research and audit schedules without automatic promotion.
- [ ] **Operator-absent ladder** (§21.8) — 7 days warn, 14 days half size, 21 days L1.
- [ ] **Dashboard Health/Autonomy** (§21.11) — working branch has read-only health and
      partial-audit panels, but approval authorization, full audit coverage and go/no-go remain.
- [x] **Historical backfill duration** — calendar subtraction handles 12+ months; year/leap-day boundaries and invalid ranges have regression tests. This does not verify historical archive coverage.
- [ ] **Promotion evidence integration** — provenance is not verified by the current
      metrics pipeline. Walk-forward and robustness now run a separate modeled 2× fee/adverse-market-slippage replay and feed its result to their cost gate; input provenance, venue costs and identical input coverage remain unverified, and other metrics-only paths have no rerun. Promotion
      fails closed until both are supplied and independently validated.
- [ ] **Dashboard exposure** — controls default to disabled and require a password if
      enabled; read endpoints are unauthenticated and require a protected deployment.
- [ ] **Game day and MTTR evidence** (§20.6) — exercise every playbook row and measure targets.
- [ ] **Arena preview access** — port 8000 responds locally, but the preview gateway was
      inaccessible to the user; requires platform-side investigation.

## Phase 7 — housekeeping (monthly)

- [ ] `python -m tradebot experiments --export mlruns-export` — the multi-testing audit trail.
- [ ] `python -m tradebot archive --keep-days 90` — prune book partitions, keep candles.
- [ ] Back up `data/state/*.db` and `data/archive/` — both are gitignored, nothing else protects them.
- [ ] Record every durable number in `docs/RESULTS.md`; it is the project's memory.

---

## Decisions only you can make

These change results, so decide before Phase 5.

- [ ] Quote currency: USDT (default) · USDC · INR pairs
- [ ] Coin list: 5 today; fewer coins = fewer fees, less diversification
- [ ] Capital: 1,000 USDT paper default, 250 USDT live cap until a soak passes
- [ ] Hosting: this PC (no sleep, wired) or a small VPS before live
- [ ] Whether Telegram / LLM journaling are wanted at all (both are optional fallbacks)

---

## Results log

Fill this in as phases complete — it is what `docs/RESULTS.md` is built from.

| Date | Phase | Command | Result | Verdict |
| --- | --- | --- | --- | --- |
| 2026-11-03 | 1 | `backfill --days 30 --write` | 5 symbols, 216,198 bars, gaps 0, coverage 1.0 | complete (2 symbols mislabelled `STUCK` — fixed in Phase 0) |
|  |  |  |  |  |

- [x] Simulated-paper engine candidate hook and TimeMachine checker bridge, bounded multiplier before unchanged risk sizing, audited results and 24 integration cases.
- [ ] Supply verified strategy-specific replay rules and recorded-history providers; execute independent four-variant engine studies, validate OOS and latency before any enablement.

- [x] Persisted-check dashboard panel, computed plain-word tickets and day-bounded skipped/down daily reports with truncation disclosure; no fabricated metrics or enablement.

- [x] Bounded recorded Parquet history provider for the research engine gate; exact values, closed5m decision cutoff, no synthetic/gap fallback, parameterized queries and engine rejection test.

- [x] Versioned deterministic existing-strategy replay contexts and market EMA parity tests; complete closed-bar aggregation and explicit limit/stateful-class refusal.
- [ ] Complete default limit-order entry semantics and end-to-end replay parity; reference recomputation is not timing-certified.

- [x] Independent simulation-only/replay-only/combined checker execution modes and predeclared replay-only research policy; unused evidence not computed.

- [x] Concrete isolated four-engine Time Machine runner and archive-backed no-overwrite JSON research CLI; actual hashes, per-timeframe bindings, disabled zero-trade retention and bounded candidate evidence.
- [ ] Acquire verified data and execute meaningful recorded OOS comparisons; cold-start/modeled-fill plumbing tests are not evidence of an edge.

- [x] Research engine study refuses incomplete per-symbol candle coverage, corrupt execution input and early/L3 termination; drains all symbols at the final close.

- [x] Optional actual four-variant2x modeled-cost rerun (eight fresh engines), identical input hashes/frozen strategy settings and explicit stress-survivor research results; no post-hoc adjustment.

- [x] Predeclared3–24 non-overlapping multi-window research runner/manifest CLI, unchanged-settings enforcement and conservative all-window retention/stress screen. Recorded OOS evidence remains open.

- [x] Terminal open positions/orders/pending execution disclosure and conservative comparison-ineligibility for both baseline and filtered nominal/stressed studies; no invented liquidation fills.

- [x] Lazy history loading inside checker deadline/error/alert boundary; over-budget reads skip before cores and count toward adaptive path reduction. Cooperative only, not hard latency certification.

- [x] Fixed point-in-time trailing24h current/historical volatility ratio, optional research CLI propagation and logged estimator provenance; no final-holdout tuning.

- [x] Existing project metrics/MC/acceptance gates represented per research variant, unchanged thresholds, explicit stress evidence and always-unverified OOS provenance; separate from retention.

- [x] Nonzero synthetic study integration exercises actual strategy/risk/order/fill/closed-trade/fee/MC path; bounded closed-trade evidence records with truncation disclosure. Not recorded OOS evidence.

- [x] Shared metrics collection detects equity/trade record overflow rather than silently using a100k tail; incomplete Time Machine studies fail closed.

- [x] Shared metrics collector rejects missing/nonfinite values, naive/missing/backwards timestamps and absent trade identities; no fabricated wall-clock/zero evidence.

- [x] Atomic bounded research JSON publication: strict encoding, file fsync, same-directory no-clobber installation, race/no-partial-output tests; host filesystem/power-loss acceptance remains open.

- [x] Bounded local Python-source fingerprint/manifest in study settings identity, mid-run and nominal/stress consistency checks; not authenticated provenance or dependency coverage.

- [x] Engine result contract enforces canonical verdict/multiplier consistency, strict boolean failure flags and no research enablement claims; contradictions audited as SKIP.

- [x] Configurable60–180-day historical replay separate from last60-day bootstrap, bounded window-sensitive caches, hash provenance and research CLI propagation.

- [x] Time Machine5m grid validation rejects shifted/microsecond buckets; canonical UTC timestamp hashing preserves timezone-equivalent input identity.

- [x] Read-only entry-blocker reasons in dashboard/studies; held comparisons disqualified without clearing holds, resetting kill state or granting entry authority.

- [x] Invalid present replay expectancy skips even when sample is insufficient; strict boolean policy and nonboolean numerical cost/scale validation.

- [x] Full side-by-side computed replay ticket statistics and actual lookback/provenance, with null no-trigger probabilities and selected-vs-completed path disclosure.

- [x] Replay deadline checks after callbacks, within holding loops and at completion; nonfinite derived R refused before replay summaries/cache.

- [x] Health engine/CLI/component API expose point-in-time entry blockers independently of healthy component scores; no release authority.

- [x] Live preflight names blocker reasons and scopes passing result to that gate only; startup cannot observe another process local hold.

- [x] Change-only entry-blocker audit/notifier messages; delivery failure audited without releasing holds; no empty-state resume authorization. External delivery/retry acceptance remains open.

- [x] Synthetic backfill half-open start/end semantics and microsecond-precise shared grid alignment; unclosed-bar refusal unchanged.

- [x] Backfill completion requires exact closed-bar coverage and no gaps/error/stuck cursor; exhaustion alone cannot certify missing edges or empty history.

- [x] Resume state binds source/seed or exchange/testnet and archive root; legacy/mismatched/corrupt/oversized state refuses unchanged. Archive content authentication remains open.

- [x] Exact-timestamp resume keys and matching chunk metadata prevent intraday completion aliasing; old date keys refetch.

- [x] Validate backfill identity/grid/OHLCV and refuse conflicting duplicate completion; malformed pages fail incomplete.

- [x] Bounded strict-JSON atomic resume replacement with file fsync and failure-preservation tests; concurrency/power-loss/Windows acceptance remains open.

- [x] Bind archive candle/spread-stat filters as SQL parameters; enforce strict bounded candle query limit.

- [x] Remove stale path-only archive reader cache; fresh independent results observe appends/replacements and isolate caller mutations.

- [x] Bind saved/loaded Position objects to local SQLite row IDs; refuse stale update/reinsertion and bound same-timestamp ABA close. Legacy unbound and symbol-only mutations remain open.

- [x] Engine trailing-stop writes require saved position identity; transaction checks expected ID and audit includes actual ID. Legacy optional-ID direct callers remain.

- [x] Pre-fill check validates existing local position lifecycle before ledger mutation; stale/read-failed identity holds entries. Full-suite1545 plus subsequently added passing engine regression; atomicity/order-to-position binding remains open.

- [x] Exit lifecycle/fraction checks precede protection cancellation and SELL submission; stale/read-failed identity latches local hold. Late-fill binding/atomic recovery remains open.

- [x] Engine exit client identity persists originating position before placement; present mismatched late SELL bindings refuse ledger mutation. Legacy/protective coverage and concurrent atomic binding remain open.

- [x] Atomic insert-only exit binding with same-transaction open lifecycle check; concurrent two-store claim test proves one winner. Network/fill atomicity remains open.

- [x] Durable namespaced exit sequence replaces process-local counter; concurrent allocation/restart/corruption tests. Restored DB forks and economic-intent recovery remain open.

- [x] New protective stops get persisted lifecycle validation, durable intent IDs and pre-placement position bindings. Prior-protection reconciliation/quantity and legacy coverage remain open.

- [x] Refuse repeated protection until reconciled; exit SELL requires exact confirmed cancellation and post-cancel lifecycle/quantity recheck. Automated replacement and durable cancellation recovery remain open.

- [x] Protection replacement/cancellation uncertainty persists observation fault after local latch; fresh-switch and persistence-failure refusal tests. Pre-cancel crash journal remains open.

- [x] Journal protective cancellation before adapter call; unresolved attempts block entries/resets and surface in diagnostics after restart. Normal completion is attempt-scoped; authenticated recovery remains open.

- [x] Cancellation journal spans cancel-to-replacement-exit submission; None/error/interruption retains entry block. Returned-order/fill evidence acceptance remains open.

- [x] Validate replacement exit acknowledgement identity/type/side/reduce-only/quantities/status and persisted lifecycle binding before clearing cancellation handoff. Open order is not resolved exposure.

- [x] Cancel-handoff status must be enum and agree with filled quantity; returned quantity must match lot-rounded request, not silently undersize.

- [x] Validate protective acknowledgement against request; ambiguous placement faults/propagates instead of blind flatten alongside unknown stop. Independent recovery and pre-placement journal remain open.

- [x] Engine protection submission intent spans adapter call through local order/position persistence; ambiguous/save-failed placement remains pending. Last full1585/2 plus subsequently passing save-failure integration case.

- [x] Ledger validates fill identities/aware timestamp/Side/positive finite Decimal price/quantity/nonnegative finite fee before mutation;30 adversarial BUY/SELL preservation cases.

- [x] Validate opening EntryPlan identity/stop-target/ATR/bar count before ledger cash mutation;13 malformed-plan preservation cases.

- [x] Bounded affected-position/totals rollback on ledger fill exceptions and nonfinite derived state; original position reference preserved. Not durable crash atomicity.

- [x] Verify pending callback identity/payload before ledger mutation; commit-time validation retained. Venue deduplication and transaction-wide crash safety remain open.

- [x] Transactional one-use local pending callback claim before engine ledger application; concurrent/restart replay refused. Venue-trade deduplication/claim retention/recovery remain open.

- [x] Engine/manager pending fill recording enforces matching claim at commit; fill/event and pending/processing cleanup atomic. Position/risk transaction still separate.

- [x] Unified fill exception boundary holds locally, retains callback/claim, audits best-effort and propagates failures; no silent ledger-error completion.

- [x] Read-only pending-fill inspector reports processing claim presence without replay authority; mismatched claim fails inspection and limits include claims.

- [x] Orphan processing claims block entries/resets, appear in recovery counts and cause explicit read-only inspection refusal; no automatic legacy cleanup.

- [x] Observed same-quantity cumulative notional changes fault rather than silently dropping correction; no fabricated adjustment fill. Venue trade history/re-poll coverage remains open.

- [x] Unknown/missing/nonstring observed venue order statuses refuse before cache mutation instead of defaulting to SUBMITTED.

- [x] Present venue order/client/symbol/side identity fields must match tracked order before cache mutation; missing optional fields remain unverified.

- [x] Creation response requires usable venue order ID before cache/acknowledgement; malformed IDs fault with submission intent retained.

- [x] CCXT request finite positive Decimal/enums/required prices and lot-rounded-positive quantity checked before submission reservation/network.

- [x] Validate positive finite float transport range before submission and after price/quantity rounding; overflow/underflow/zero-price tests.

- [x] Refuse off-grid protective trigger prices instead of implicit rounding; STOP_MARKET/STOP_LIMIT coverage. Engine quantized protection planning remains open.

- [x] Enforce valid finite min/max quantity and refuse out-of-bounds rounded venue requests without clamping. Market metadata provenance/dust handling remains open.

- [x] Load supplied venue maximum quantity and preserve explicit zero maker/taker fee metadata; reject invalid bounds/fees. Missing-field defaults remain unverified.

- [x] Publish market-rule reload only after all symbols validate; strict minimum metadata and bound ordering preserve previous snapshot on failure.

- [x] Respect declared CCXT decimal-place vs tick-size precision; refuse unsupported significant-digit/unknown modes. Absent-mode legacy compatibility remains unverified.

- [x] Engine protection ceiling-quantizes effective long stop, persists strengthening and refuses unrepresentable full quantity instead of partial coverage. Last full1730/2 plus health75 including new regression.

- [x] Limit/stop-limit minimum notional from rounded submitted values, including exact-boundary acceptance.
- [x] Conservative side-consistent stop-limit trigger/limit validation after tick rounding.
- [x] Exact lot-grid reduce-only quantity, including cached intent identity (no silent dust rounding).
- [ ] Venue-specific market/stop-market notional using trustworthy reference and filter semantics; explicit dust recovery.

- [x] Binance spot market/stop-market submission notional policy using fresh direct venue-average reference and explicit filter flags; unsupported windows/venues refuse.
- [x] Explicit conservative dust plans/journals and persistent execution hold; no silent writeoff/topup/partial coverage.
- [x] Private terminal-order economic-trade evidence with identity/base/quote/fee-currency checks and bounded completeness refusal; read-only CLI.
- [ ] Global authoritative reconciliation: all relevant orders, paginated trades/balances/external activity, economic-ID deduplication and crash-atomic accounting recovery.
- [ ] Automated reconciled dust execution and real testnet acceptance; future stop activation is not certified by submission preflight.

- [x] Immutable economic evidence registry: explicit scoped IDs, revalidation, restart/concurrent deduplication, conflict refusal and transactional batch+audit rollback.
- [ ] Connect economic IDs to crash-atomic accounting application; registry remains evidence-only, not replay authority.

- [x] Bind recovery account labels immutably to private SPOT UID, bracket evidence queries with stable UID, deduplicate aliases by UID and isolate legacy unbound evidence.
- [ ] Independently verify endpoint/environment provenance and live/testnet behavior; UID binding is not global account reconciliation or signed replay authority.

- [x] Paginate terminal-order trades from inclusive fromId=0 with strict cursor/row/page/whole-operation budgets; refuse incomplete histories and retain multi-page evidence atomically.

- [x] Read-only private Binance spot inventory with stable UID bracketing, repeated balance/open-order comparison and full fixed-trigger order quantities; no atomic/release claim.
- [ ] Compare inventory to durable local strategy ownership, cash and protection bindings plus complete history before authoritative reconciliation.

- [x] Read-only private inventory vs local lifecycle/order/protection/asset and latest cash-snapshot diagnostics; explicit unknown/mismatch results, no release authority.
- [ ] Crash-atomic current cash/fill/risk accounting and global history/provenance verification remain required before authoritative recovery.

- [x] Include private UID binding and unresolved durable recovery markers/fault in the same read-only comparison snapshot; unknown local order statuses refuse.

- [x] Exact economic base/quote/fee-currency cash-flow reconstruction with scoped dedup/conflict refusal; explicit baseline diagnostics and read-only retained-cashflows CLI.
- [ ] Verified opening baseline/complete account activity and transactional applied position/cash/risk state are still required for recovery authority.

- [x] Private active/terminal order discovery with explicit inclusive orderId pagination, stable UID and bounded refusal; read-only order-history CLI.
- [ ] Establish all-symbol/history retention coverage and collect each required order's authoritative trades/external activity before global reconciliation.

- [x] Bounded multi-symbol inventory/order/trade/asset-movement scan with whole-operation caps and repeated history/inventory drift refusal; no partial persistence/replay.
- [ ] Complete external-flow/baseline/account-market/retention coverage, atomic evidence retention/application and real exchange acceptance before global recovery authority.

- [x] Atomic bounded multi-order terminal-evidence retention with account/mode/conflict checks, audit rollback and concurrent/restart dedup; explicit scan opt-in only.
- [ ] Persist complete evidence-bound scan authority and crash-atomic position/cash/risk/fill application; terminal retention does not satisfy these.

- [x] Opt-in immutable full scan observation receipts committed atomically with terminal evidence/bindings/audits; canonical hash/dedup and consistency validation, no authority claim.
- [ ] Independent signed provenance/freshness/coverage approval and crash-atomic applied accounting still required; receipt hash is not a recovery approval.

- [x] Read-only bounded receipt hash/canonical/index/report/account-binding/order/trade consistency verifier and scan-receipt CLI; no provenance/freshness/recovery approval claim.

- [x] Store transaction rollback covers interrupts and COMMIT failures; rollback-failed connections retired, postcommit ambiguity propagated; actual subprocess before/after commit recovery tests.
- [ ] Apply complete position/cash/risk/fill state within crash-safe durable transaction; sandbox transaction tests do not establish global accounting or power-loss/Windows acceptance.

- [x] Engine task cancellation during fill/protection latches holds before fallible diagnostics and preserves original exception/unresolved journals; actual asyncio cancellation regression coverage.

- [x] Adapter private submit/cancel/final-query/poll/evidence cancellation holds original guard, retains unknown outcomes and propagates interruption even when fault persistence fails.

- [x] Require explicit cumulative fill quantity; absent/null observations cannot be acknowledged as zero-fill submission outcomes.

- [x] Enforce explicit partial/new/rejected quantity consistency and normalize generic CCXT open partials before cache mutation.

- [x] Require full quantity for venue closed/FILLED, preserve canceled/expired partial execution and refuse cached terminal status reopening/reclassification.

- [x] Refuse missing fee-object cost, positive nonquote/unknown currency, nonempty multi-fee arrays and decreasing cumulative scalar fee before cache mutation.

- [x] Callback-accepted fee observation watermark; same-quantity fee changes fault/hold without invented zero-quantity adjustment or watermark advancement.

- [x] Positive adapter fills require synchronous callable/None callback return; invalid delivery holds without watermark or submission-fence acknowledgement.

- [x] Refuse same-order re-entrant fill callback delivery and observed-order mutation before advancing delivery watermarks.

- [x] Recheck complete entry authority after awaited reference I/O; changed exchange client/market rules refuse before submission intent reservation.

- [x] Bounded oldest-first cached-terminal observation rechecks during drain, with interval/attempt throttling and uncertainty holds; detect observed late corrections.

- [x] Terminal audit permanent/missing-result failures latch original-guard hold before propagating; cancellation and backward-clock refusal regression tested. No automatic hold release.

- [x] Explicit cumulative quote cost must be finite/nonnegative and exactly match filled quantity × average before cache/callback acceptance; unavailable cost remains unknown.

- [x] Explicit order amount/remaining metadata must match cached quantity and quantity minus cumulative fills, including canceled partials and immediate submission responses.

- [x] Durable shadow economic journal with economic-ID deduplication, multiasset commission movements, atomic conflict rollback, concurrent connections and process-exit/reopen tests. Live fill/position/risk integration remains open.

- [x] Single/batch terminal evidence retention journals exact shadow trade movements in the same transaction as evidence, UID binding and audit; any conflict/audit failure rolls back all new state.

- [x] Bounded read-only journal-replay rebuilds relative asset movements from validated payloads, checks saved vectors and emits a scope-bound local digest; no live application/release.

- [x] Optional journal replay cross-check verifies retained order payloads/trade index and shadow journal identity sets/attribution within one bounded read-only snapshot.

- [x] Transactional normal-engine fill accounting, local callback applied receipt, exact cash/totals checkpoint restore, stale-checkpoint refusal, memory rollback and separate post-commit protection with pending hold. Venue-ID/actual-asset fee ingestion and authenticated recovery still open.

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
