# Results — measured, reproducible, and mostly negative

The historical results farther below were run on **2026-11-03** from commit `8486021` (plus the dashboard veto
panel) in this repository, with the default config, on the **seeded synthetic market**.
Nothing here is a claim about real crypto markets: the synthetic feed has regime shifts and
correlated moves, which is enough to exercise the plumbing and nowhere near enough to
establish an edge.

Reproduce any row with the command in it. If a number here disagrees with a rerun, the
rerun is right and this file is stale — fix it rather than the other way round.

## Replay callback/holding deadline and numeric outcome checks

- Replay now checks cooperative deadline immediately after every strategy callback (including callbacks returning no signal), inside each holding-bar iteration and before returning completed evidence. A long callback cannot continue into another trigger/holding loop after already exceeding the budget. Blocking callbacks are still not preemptible.
- Each net replay R must be finite before contributing to counts/summary/cache; finite input prices with an extreme gap/tiny risk denominator can otherwise overflow derived R. Invalid outcomes propagate to ordinary SKIP/alert handling in the checker, never completed cached replay evidence.
- Three tests use injected clocks for slow no-signal callback and holding-loop timeout, plus an adversarial finite-price overflow case. Full suite **1485 passed, 2 skipped**, Ruff/mypy/diff clean. Deadline checks are not real end-to-end250ms timing certification, and structural/numeric tests do not establish OOS edge or limit-entry parity.

## Full computed side-by-side replay ticket

- Replay output now includes target/stop/time-exit proportions from completed trigger counts and actual lookback bounds. No completed triggers yields unknown/null probabilities, never invented zero odds. Trigger counts, insufficiency and conservative intrabar limitations are unchanged.
- Plain-word persisted tickets now show replay trigger count, probabilities, mean/median/p05 R and holding time beside simulation statistics, plus seed, selected path budget versus completed simulation paths, bootstrap/replay lookbacks and hashes, and checker elapsed time. Failed/unused simulation paths explicitly remain unavailable rather than claiming the configured path count completed.
- Three new tests cover completed-trigger probability arithmetic/no-trigger nulls, computed provenance/full replay rendering, and failed-check path-budget wording. Full suite **1482 passed, 2 skipped**, Ruff/mypy/diff clean. Tickets retain first-touch/model/no-profit-promise caveats; report detail is not OOS evidence, limit parity or latency certification.

## Malformed insufficient-replay and scalar input refusal

- Fixed verdict validation so insufficient replay permits genuinely absent expectancy (`null`), not a present NaN/Infinity/boolean/string expectancy. Invalid replay metrics cannot be excused as insufficient and turn a simulation result into PASS.
- Coin-flip setting must be an actual boolean; text false/numeric0/null are invalid settings, not implicit truthiness choices. Replay/simulation cost and simulation volatility-scale parameters reject boolean-as-number inputs. Ordinary numeric zero costs and valid boolean policy choices remain supported; thresholds unchanged.
- Eleven cases cover four invalid historical expectancy types, three malformed policy settings, three boolean simulation inputs and boolean replay cost refusal. Full suite **1479 passed, 2 skipped**, Ruff/mypy/diff clean. No recorded OOS evidence, execution parity or hard timing acceptance supplied; filter remains disabled.

## Entry-blocker visibility and study integrity

- Added KillSwitch.entry_blockers read-only diagnostic for process-local hold, kill file/level, incident-tracking failure, flapping, pending incident/fill/submission, observation fault and invalid ramp tracking. Failed reads propagate rather than implying safe/empty state. This does not change ordinary entry authority or release/reset anything; merely reading a kill file does not mutate kill state.
- Per-variant studies retain blocker reasons and disqualify held baseline/variant comparisons, including stress and existing comparison-integrity gate. A local hold cannot earn apparent edge by silently suppressing trades independently of the candidate filter.
- Dashboard snapshot and escaped text panel expose blocker availability/reasons. No-engine views explicitly say unavailable/not authorization; an empty list still requires ordinary risk approval. No controls or new release path added.
- Five new cases cover local/durable visibility without release, nonmutating kill-file reads, read failure propagation, held-study disqualification and read-only dashboard wording. Full suite **1468 passed, 2 skipped**, Ruff/mypy/diff clean. This is diagnostic/integrity coverage, not authenticated recovery, venue reconciliation or deployment readiness.

## Five-minute grid and timezone identity validation

- Prepared Time Machine history now rejects contiguous but off-grid5m timestamps, including microsecond offsets; labeling a sequence5m does not establish valid UTC bucket boundaries. Future rows are still excluded before validating values/grid, so future append invariance is retained.
- Input-hash timestamp encoding is canonical UTC. Equal instants expressed in UTC or an aware local timezone yield identical standardized returns, volatility and input hashes, rather than timezone-format-dependent provenance. Source candle timestamps are not rewritten in the database.
- Three new cases cover shifted-minute/microsecond rejection and UTC/India-offset equivalence. Full suite **1463 passed, 2 skipped**, Ruff/mypy/diff clean. Structural validity does not establish venue truth, intrabar fills, recorded OOS advantage or hard timing; filters remain disabled.

## Separate bootstrap/replay lookback windows

- Added `replay_days=60..180` through checker, simulated bridge, isolated/stressed/multi-window runners and CLI `--replay-days`. CLI requests enough pre-study history for the declared replay window. Invalid/bool lookbacks skip/refuse; default remains60.
- Bootstrap preparation remains last60 days with minimum30. Longer replay uses independently prepared contiguous history with minimum60 days, separate input hash and window/minimum-sensitive bounded cache keys. A requested120/180-day cap may contain fewer days if at least60 valid contiguous days are available; recorded dates/hash disclose actual coverage. Replay-only omits bootstrap simulation as before.
- Four cases verify a120-day replay receives120 days while bootstrap receives only60, replay cache reuse/invalidation is window-specific, bootstrap hash stays unchanged and invalid lookbacks alert/skip. Full suite **1460 passed, 2 skipped**, Ruff/mypy/diff clean. Longer preparation may exceed cooperative budget and skip; no cold180-day timing guarantee, OOS edge, limit parity or activation claimed.

## Strict engine candidate-result contract

- Simulated engine hook now requires canonical verdict/multiplier consistency: PASS=1, SIZE DOWN=0.5, SKIP=0. Missing/unknown/contradictory verdicts fail closed with audited SKIP/check_failed instead of relying only on numeric bounds.
- Failure/timeout flags must be actual booleans and cannot accompany positive size. Research results cannot assert filter_enabled=true (or malformed nonboolean enablement). Ordinary risk approval remains mandatory after valid reductions; no new live enablement path or imported analysis dependency in risk.
- Eleven new integration cases cover contradictory/missing/unknown verdicts, failure/timeout with positive size, malformed flags and attempted enablement. Existing valid/mock payloads now use canonical verdicts. Full suite **1456 passed, 2 skipped**, Ruff/mypy/diff clean. A consistent caller payload still is not authenticated research evidence; numerical validation/provenance/real OOS and latency acceptance remain separate gates.

## Research Python-source identity

- Studies now fingerprint exact local tradebot Python-source bytes and relative file names, include the digest in settings identity, and retain the file/hash manifest in evidence. Content/name changes invalidate identity regardless of modification timestamps or absolute checkout location.
- Source scans refuse symlinks, empty trees, over512 Python files, files over2MiB or total Python bytes over16MiB. After each engine run, source identity is rechecked; nominal/stressed studies must also have identical source snapshots. Multi-window unchanged-settings checks now bind Python source through settings hash. Source mismatch makes evidence incomplete and retention false.
- Four unit cases cover deterministic content/name identity, empty/oversized trees, symlink refusal and real package coverage. One injected mid-run source-change test verifies fail-closed propagation. Full suite **1445 passed, 2 skipped**; Ruff/mypy/diff clean.
- This is local reproducibility metadata, NOT authentication, dependency/interpreter identity, venue/OOS provenance or protection from privileged file swapping/in-memory monkeypatching. No final-holdout evidence or enablement is created. Runner revision advanced in settings hash.

## Atomic bounded research evidence publication

- Research CLI now streams strict JSON to a same-directory hidden temporary file, enforces64MiB byte limit, flushes/fsyncs file contents, then atomically publishes via no-clobber hard link. Serialization failures, NaNs, oversized output and racing destination creators cannot leave a partial destination or overwrite an existing report. No rename/overwrite fallback when filesystem hard links are unsupported.
- Normal/error cleanup removes scratch files; an actual process crash can leave hidden scratch files requiring operator inspection. File fsync is not a claim of power-loss directory durability, authenticated evidence or tamper protection. Destination-directory trust and Windows/filesystem hard-link support still require actual host verification; unsupported publication refuses.
- Six new unit cases cover success/no-overwrite, three encoding/size failures, a racing creator and unsupported filesystem; existing single/multi-window CLI integration covers publication. Full suite **1440 passed, 2 skipped**; Ruff/mypy/diff clean. This is evidence export safety, not OOS/latency/live certification.

## Strict recorded metrics values and timestamps

- Shared collector now refuses missing/invalid/naive timestamps instead of substituting wall-clock now; aware timestamps normalize to UTC. Backwards equity sequences and trades ending before opening are rejected.
- Missing trade P&L/R/fees and symbol/strategy identities no longer default to zero or string None. Numeric evidence and calculated exposure must be finite/representable; boolean/null values fail. Legitimate numeric zeros and empty datasets remain valid. No database records are rewritten or missing legacy evidence fabricated; rejected legacy rows require investigation.
- Thirteen new cases cover malformed/missing dates, NaN/Infinity/boolean equity data, missing trade values/identities and backwards chronology. Full suite **1434 passed, 2 skipped**, Ruff/mypy/diff clean. These checks validate local record structure, not venue truth or independently verified OOS provenance; all existing acceptance thresholds remain unchanged and Time Machine stays disabled.

## Complete bounded metrics evidence

- Shared backtest collector no longer silently calculates metrics from the last100,000 equity rows or closed trades. It fetches one extra row per table and raises EvidenceLimitError on overflow. Exact-limit inputs remain valid; caller-selected smaller bounds are validated. This affects metrics/backtest/walk-forward consumers as well as Time Machine, keeping promotion gates from using a truncated evidence tail.
- Display-only closed-trade/check record pages remain explicitly bounded/truncated; they are distinct from metrics input completeness. No thresholds are relaxed and no partial input is relabeled a complete study. Time Machine catches overflow as incomplete, disables retention and never enables the filter. Large studies require an explicit future streaming/pagination design, not a larger hidden cap.
- Nine unit cases cover exact-limit collection, equity/trade overflow, five invalid limits and empty input; one study failure-injection covers fail-closed propagation. Full suite **1421 passed, 2 skipped**; Ruff/mypy/diff clean. This is evidence-integrity hardening, not OOS/profit or latency certification.

## Time Machine nonzero executed-trade plumbing test

- Concrete study evidence now retains up to1,000 closed-trade records per variant (symbol/strategy, net P&L/R, fees, open/close timestamps and exit reason), with explicit trade_records_truncated disclosure. Metrics continue to use the collected trade set rather than just the displayed record page.
- Added an artificial1,800-minute two-symbol trend fixture that actually exercises the existing EMA strategy, ordinary risk engine, orders, fills, closed trades, fees and trade-P&L Monte Carlo. Baseline produces nonzero closed trades; all three filters reject the deliberately missing historical lookback and submit no orders. Invalid-check retention and project acceptance remain false.
- This fixture explicitly uses market entry/test-only settings and a disabled target-cost-ratio check solely to reach the plumbing under deterministic artificial prices. Repository defaults/risk configuration are unchanged. It is NOT strategy tuning, a recommendation to switch default limit entries to market, recorded OOS evidence, fill parity or a profitability result. The test verifies nonzero fees, bounded records, count consistency and in-window trade timestamps.
- Full suite **1411 passed, 2 skipped**, Ruff/mypy/diff clean. Recorded OOS benefit, full limit/expiry semantics and hard latency acceptance still unfulfilled; filter remains disabled.

## Time Machine existing project acceptance gates

- Concrete studies now compute ordinary project performance metrics and trade-P&L bootstrap drawdown per variant, separately from10,000-path candidate simulation. Initial capital/final marked equity are included explicitly in the metrics curve. No trades means unavailable Monte Carlo evidence (`null`), not a fabricated zero-drawdown pass.
- Reports include existing unchanged acceptance_gates: PF>1.3, Sharpe>1, DD<15%, >=200 trades, MCp95DD<20%, actual modeled2x-cost positive return and independently verified OOS provenance. Eligible same-input completed stressed runs supply their measured total return; missing/censored/invalid stress evidence cannot satisfy that gate. A separate comparison-integrity gate exposes unresolved/check-failure state.
- Acceptance results remain DISTINCT from filter-retention/research screens. OOS provenance always fails here; there is no automatic activation, relaxed threshold or assertion that research retention is deployment approval. Runner revision bumped in settings hash.
- New integration test verifies all expected zero-trade/provenance/MC/stress failures despite clean plumbing, with unchanged200-trade/PF1.3 thresholds. Full suite **1410 passed, 2 skipped**, Ruff/mypy/diff clean. No real OOS edge, live readiness or final-holdout evidence established.

## Time Machine current-volatility scaling

- Added fixed trailing24h estimator: sample standard deviation (ddof1) of the last288 closed5m close-log returns divided by the prepared history's sigma. Bootstrap OHLC is scaled by this ratio, preserving the joint sampled excursion model. No final-holdout fitting or future rows are used. Zero/nonfinite recent volatility refuses instead of inventing a scale.
- Explicit research option `volatility_scale=None`, exposed as CLI `--current-volatility`, propagates unchanged through engine bindings, nominal/stressed studies and multi-window runs. Existing explicit fixed-scale defaults remain unchanged; replay-only does not estimate an unused simulation scale. Settings hashes record which option was requested; checker audit records estimator revision,288 observations, window end, baseline/current sigma and computed ratio.
- Four new tests cover regime-sensitive scaling, exact future-append invariance, zero-vol refusal and checker provenance/argument forwarding. Full suite **1409 passed, 2 skipped**; Ruff/mypy/diff clean. This is a fixed reference estimator, not recorded-market calibration or OOS evidence; horizon selection, limit-entry parity, hard timing and live acceptance remain unfinished.

## Time Machine provider-inclusive cooperative deadline

- Engine bridge now supplies history lazily to the checker. The checker starts its clock before invoking the provider, catches provider errors inside the required alert/error boundary and tests the deadline immediately on provider return, before preparation/hash/replay/bootstrap.
- Slow reads therefore return SKIP with elapsed time including I/O; three consecutive provider overruns share the ordinary10,000-to5,000 path degradation/alert logic. Provider failures preserve candidate/seed/rule identity and alert delivery status in the engine audit rather than relying only on optional notifier handling.
- Two integration cases with injected clocks/providers verify300ms reads never call replay or simulation, three overruns degrade paths, and archive exceptions invoke the required callback and persist failure provenance. Full suite **1405 passed, 2 skipped**, Ruff/mypy/diff clean.
- This fixes deadline accounting, not hard preemption: blocking I/O, indicator computation and alert delivery cannot be interrupted at250ms. Bridge plan validation and engine audit/notifier handling remain outside the checker's timer. Real end-to-end latency acceptance remains unfulfilled; no production enablement.

## Time Machine terminal censoring and unresolved state

- Per-variant diagnostics now include terminal open positions (actual marks), pending entry count, venue/stored open order counts and durable pending-fill/submission flags. Any such unresolved state marks the variant terminal_censored and comparison-ineligible; no synthetic liquidation or fabricated final closed trade is applied.
- Nominal retention requires both baseline and filtered variant eligible. Actual2x modeled-cost stress survival additionally requires eligible stressed baseline and variant, preventing unrealized or unfinished execution from earning apparent stress profitability. `complete` still means all input bars were processed, not that all trade lifecycles completed; `comparison_eligible` distinguishes those facts explicitly.
- Two failure-injection tests verify an unresolved baseline blocks otherwise permissive comparison results, and marked open positions remain disclosed without incrementing closed-trade counts. Full suite **1403 passed, 2 skipped**; Ruff/mypy/diff clean. This conservative screen may reject legitimate boundary-open strategies; entry cutoff/liquidation policies require predeclaration and execution modeling, not after-the-fact tuning. Still no real OOS edge, venue parity or live enablement.

## Time Machine predeclared multi-window studies

- Added `backtest/timemachine_windows.py` and CLI `--windows-file` for 3–24 predeclared ordered, non-overlapping windows entirely before final holdout. Windows share frozen strategy/risk/settings and input containers; no refitting or best-window selection. Each window uses the concrete isolated engines and optional actual cost-stress rerun.
- Reports per-window evidence without inventing pooled drawdown across independently reset portfolios. Conservative `research_screen_passed` requires nominal retention and profitable modeled2x-cost survival in EVERY window. Missing stress evidence cannot pass; incomplete windows or changed settings fail closed. No automatic activation, provenance attestation or substitute promotion gate.
- CLI manifest is capped16KiB, refuses mixed single-window arguments, validates aware cutoffs before reading archive and retains bounded/no-overwrite evidence output. Eight new cases cover five invalid-window conditions, real three-window zero-trade engines, mocked all-window failure/settings checks and real manifest CLI execution. Full suite **1401 passed, 2 skipped**; Ruff/mypy/diff clean.
- All real-engine fixtures here are short plumbing windows without meaningful trades, NOT the required recorded OOS studies or approximately10% net edge. Cold starts, modeled books/fills, unsupported default limit entries and unverified venue costs/data remain limitations. All filters stay disabled and holdout_used remains false.

## Time Machine actual modeled-cost stress rerun

- Added optional `cost_stress=True` / research CLI `--cost-stress`: executes four additional fresh engines with doubled paper fees and adverse modeled market slippage via the existing stress_config implementation. Checker fee/slippage assumptions are doubled too; frozen strategy parameters are not refit. No post-hoc P&L subtraction or nominal ending-capital reuse.
- Nested evidence retains nominal/stressed results and distinct settings hashes with identical input hashes. `stress_survivors` requires nominal retention, completed stressed study, nonzero stressed trades, positive stressed ending profit and no invalid stressed checks. This is an additional research test, not all promotion gates; filter_enabled remains false. A failed/out-of-range stress model makes the study incomplete and cannot pass retention.
- Integration test observes eight fresh stores/engines and actual changes in paper/checker costs, source-config preservation, hash identity, disabled zero-trade survivors. Failure-injection covers the bounded slippage model; CLI test exercises stress JSON output/no overwrite. Full suite **1393 passed, 2 skipped**, Ruff/mypy/diff clean.
- These tests still use zero-trade plumbing fixtures, not real OOS evidence or cost calibration. Limit prices remain unchanged (no invented queue/expiry behavior); real venue costs and execution parity remain unverified. No profit, final-holdout benefit or deployment readiness claim.

## Time Machine study coverage and completion safety

- Research runner now requires aligned study boundaries and contiguous, valid OHLCV execution coverage for every configured symbol from start through the final close. Missing symbols, gaps/duplicates, NaNs and invalid prices refuse before building engines.
- Fixed the final-close boundary: prefiltered finite feeds now drain fully instead of stopping after the first symbol at the shared end timestamp. Every variant must emit AND process the expected base-candle count; incomplete runs and L3 lockdown return incomplete evidence with retention disabled. Two-symbol integration fixtures now assert all40 base bars are processed per variant.
- New failure-injection tests verify early exit cannot pass and missing-symbol/gap/NaN input never reaches Engine.build. Full suite **1391 passed, 2 skipped**; Ruff/mypy/diff passed. This is study integrity hardening, not real recorded-data OOS evidence, execution parity or enablement.

## Time Machine concrete four-engine runner and evidence CLI

- Added `backtest/timemachine_engine_study.py`, executing all four variants through actual Engine/ReplayFeed/PaperAdapter with fresh config, in-memory store, simulated clock, ledger and strategies each time. Temporary state/heartbeat/report paths isolate runs; no live mode. Inputs are frozen, cutoff-filtered and hashed internally, with unchanged config/cost assumptions across variants. Bindings now select by strategy AND timeframe to avoid applying a15m replay rule to a1h candidate.
- Computes closed-trade net R and marked equity comparisons, retains bounded candidate audit records in returned evidence, and suppresses retention when operational checker failures or incomplete check coverage occur. Explicit failure flags distinguish invalid checks from ordinary policy skips. No-filter has no hook; independent mode selection attaches only to the three filtered runs.
- Added `python -m tradebot.backtest.timemachine_cli`: parameterized bounded archive queries before study-end/holdout boundary, aware timestamp validation, explicit checker cost assumptions and no-overwrite JSON evidence output. No evidence file or run can enable trading. Provenance remains unverified.
- Six new cases test real four-engine state isolation, disabled zero-trade retention, future append hash invariance, holdout/live rejection before building engines, timeframe-specific binding precedence, and CLI evidence/no-overwrite/naive refusal (some cases exercise multiple assertions). Full suite **1389 passed, 2 skipped**, Ruff/mypy/diff clean.
- These integration windows are intentionally small plumbing fixtures with no meaningful trades: NOT OOS strategy evidence. Runs cold-start indicators at window start; books/fills are modeled by existing ReplayFeed/PaperAdapter, and engine-vs-checker costs are separate explicit assumptions. Default limit strategies remain unsupported by the filter, ML/stateful bindings remain refused, provider/checker budgets are not hard end-to-end timing guarantees. No venue provenance, limit queue/120-second expiry parity, real OOS advantage, production promotion or live readiness established.

## Time Machine research ablation modes

- Checker and simulated engine bridge now explicitly select `simulation_only`, `replay_only` or `both` (default unchanged). Simulation-only does not call the replay rule; replay-only does not run bootstrap paths and reports path_count=0. Omitted evidence is omitted, not fabricated as a computed result. Unknown modes skip and alert.
- Simulation-only applies existing simulation thresholds without replay sign disagreement. Replay-only requires >=20 consistent completed triggers and applies the same predeclared mean/tail/time/coin-flip thresholds to observed replay outcomes/proportions. Insufficient replay alone skips (unlike combined mode where valid simulation can stand alone). This conservative research convention is explicit, not supplied real OOS evidence or live policy. The no-filter baseline uses no candidate hook.
- End-of-check deadline/error handling explicitly overwrites any partially calculated permissive result with SKIP/0. Replay-only overruns never trigger a meaningless bootstrap path reduction. No hard-preemption/timing guarantee.
- Ten new tests cover exact component call isolation for three modes, five insufficient/invalid/unsafe replay cases, unknown-mode alerts and a permissive computed result arriving after deadline. Full suite **1383 passed, 2 skipped**; Ruff, mypy and diff clean. Actual four independent engine runs and recorded OOS comparison remain pending.
- Existing entry timeout is 120 seconds, shorter than 5m OHLC: current data cannot resolve limit-fill-before-expiry or queue position. Default limit entries remain unsupported, never substituted with market fills. Finer event data/model validation is required for honest parity.

## Time Machine deterministic strategy replay bindings

- Added `analysis/strategy_replay.py`: constructs contexts from complete aligned strategy-timeframe candles aggregated from the supplied closed 5m prefix. Rejects gaps/duplicates/mixed symbols/timeframes, drops incomplete edge buckets, bounds indicator history to 1,500 candles and evaluates only at a newly closed strategy bar.
- Reuses the existing EMA/mean-reversion/breakout implementations and regime detector, with fresh rule instances and deep-copied settings. Config/regime/timeframe/horizon/adapter revision determine a logged replay version hash. ML/custom stateful classes are refused; a frozen binding can be supplied to TimeMachineEngineGate.
- Market EMA parity is tested against direct existing-strategy evaluation for identical entry, stop and target. Limit-emitting strategies are explicitly rejected instead of silently converted to market. Default strategies predominantly use limits, so their supported execution replay is still incomplete. This replays strategy opinions, not full portfolio/managed-exit behavior, order books or venue execution; the context uses flat/no-book state and fixed reference equity for these deterministic rules only.
- Nine new tests cover exact EMA plan parity, complete aggregation/no repeated partial-tail signal, config snapshot/version changes, prefix stability, limit refusal, four corrupt input cases, unsupported class/timeframe. Full suite **1373 passed, 2 skipped**, Ruff/mypy/diff clean. No real-data evidence or timing acceptance. Aggregation/indicator recomputation is a bounded reference implementation, not optimized for a 60-day replay in 250 ms; cooperative timeout still skips.

## Time Machine recorded archive provider

- Added `analysis/archive_history.py` callable provider for the research engine bridge. Queries only the selected symbol's closed 5m rows at the decision cutoff, with 30–180-day bounded windows (default 60) and an extra-row overflow guard. Preserves Decimal prices, duplicates and gaps for independent checker validation; never resamples, forward-fills, deduplicates or falls back to synthetic input.
- Archive queries now support bound parameters; the provider binds symbol/window/limit values and view creation escapes apostrophes in archive paths. Future/unclosed rows are excluded by the database query before conversion. Existing archive query callers remain compatible.
- Nine new cases cover exact precision, symbol/timeframe/cutoff isolation, future appends/invalid future values, SQL-like symbol strings, quoted paths, missing archives, naive timestamps, lookback bounds, preserved duplicates/gaps and real engine/checker short-history rejection without archive writes.
- Full suite **1364 passed, 2 skipped**, Ruff/mypy/diff clean. Tests use locally written fixture Parquet, not independently verified venue data. Reading archive data does not attest provenance/completeness; checker still rejects insufficient/stale/corrupt history. File reads/query time are not inside the checker's cooperative timing budget; no end-to-end 250 ms acceptance claimed. No default activation or strategy replay/limit-entry certification.

## Time Machine reporting integration

- Added bounded read-only persisted-check views and plain-word order tickets with actual simulation/replay statistics. Missing/nonfinite metrics say unavailable. No illustrative or AI-generated odds. Candidate identity, verdict/multiplier, modeled-first-touch caveat and no-profit-promise text appear with the computed ticket.
- Dashboard snapshot and escaped check panel beside Trades show newest checks and disclose truncation; a skipped candidate is not mislabeled an executed trade. Daily JSON/Markdown/HTML include a day-bounded check page (up to 1,000); skipped/down lists are included in text renderers, with Telegram capped to 20 and an explicit full-report pointer. Reports disclose the cap rather than claiming exhaustive history.
- Added exclusive `until` event query boundary so later-day activity cannot crowd earlier-day checks out of the report. Seven new tests cover tickets, missing/NaN numbers, bounded/read-only/history-window behavior, API/escaped UI and report integration.
- Full suite **1355 passed, 2 skipped**; Ruff/mypy/diff passed. The full dataset and strategies remain synthetic/test-only; no real OOS advantage, production alert delivery, <=250 ms timing or live enablement claimed. Current strategies predominantly emit limit orders; market-only bootstrap/replay must not silently substitute for limit execution.

## Time Machine simulated-engine bridge

- Added explicit `Engine.set_research_candidate_gate` injection restricted at attachment and execution to paper mode, SimClock and PaperAdapter. Candidate checks precede risk approval; SKIP returns before sizing and DOWN multiplies the ordinary risk context size multiplier. No risk package imports analysis, no default/CLI/live enablement, and existing kill/session gates remain authoritative.
- Added `analysis/engine_gate.py`: supplies actual candidate identity, reference mark, side, stop, target, recorded-history provider, explicit versioned strategy replay binding, costs and horizon to the real TimeMachine checker. Unsupported limit entries, future candidates, missing bindings and provider errors skip through the engine. No generic replacement strategy is invented.
- Results are persisted in the event audit as `timemachine_check`, including checker provenance and input/settings fields. Identity mismatch, invalid/out-of-bounds multiplier, malformed/oversized results and checker errors skip; audit failure latches a local entry hold. Optional notifier exceptions also hold entries. This is event persistence, not the pending Trades UI/daily report integration or verified external alert delivery.
- Recreated and extended `tests/integration/test_timemachine_engine.py`: **24 integration cases**, including real 10,000-path bootstrap through the bridge with 60 days of synthetic bars and ignored invalid future data. That test freezes the budget clock to test wiring, not performance. Full suite **1348 passed, 2 skipped**, Ruff and mypy clean. Original missing file contents were not recoverable; these are new tests.
- Actual strategy-specific replay bindings, recorded-data providers, four independent engine study runs, real OOS benefit and hard latency acceptance remain unfinished. The research hook is not attached by default, including in the running dashboard. Live remains blocked.

## Time Machine four-variant research comparison (working branch)

- Added a backtest study driver invoking no-filter, simulation-only, replay-only and combined runner callbacks independently. It requires identical declared window, input/settings hashes and starting capital, unique run IDs and finite trade/equity results. Declared study windows overlapping the final holdout are rejected before invoking a runner.
- Computes net expectancy, maximum equity drawdown and trade retention. A filtered variant meets retention arithmetic only if expectancy improves or drawdown falls, with at least 50% of baseline trades and nonzero trades. Empty baseline, unchanged results, mismatching inputs or failed runs cannot pass. Filter remains disabled regardless; provenance_verified is always false.
- Full suite **1324 passed, 2 skipped**; Ruff, mypy and diff checks passed. Nine new synthetic-result tests cover comparison boundaries, empty/unchanged cases, holdout rejection and six invalid-run conditions. An earlier full run exposed a cold-cache timing dependency in the mocked overrun test; injected test clocks now isolate control-flow assertions from performance, without weakening actual deadlines.
- This is a callback-driven comparison framework, not completed engine integration or real OOS evidence. A caller can misdeclare hashes/windows; unique run IDs do not prove fresh portfolio/store isolation. Production strategy replay adapters, decision-time backtester wiring, real recorded study data, final-holdout governance and measured end-to-end latency remain open. No advantage or live readiness is claimed; filter stays disabled.

## Time Machine bounded orchestration pass (working branch)

- Added standalone TimeMachine.check with bounded full-value point-in-time history/standardized-return and replay caches. Replay reuse requires the same callback, explicit immutable rule version, input hash and costs; callers must change the version when rule configuration changes. Mutable closure changes cannot be inferred. Future rows do not invalidate past-decision cache keys.
- Every input/check error and cooperative timeout returns SKIP with a required alert callback; delivery failure remains recorded and cannot permit a trade. Three consecutive overruns reduce subsequent checks from 10,000 to 5,000 paths and emit a degradation alert. No immediate same-trade retry consumes more budget. Elapsed time and next path count are reported.
- Full suite **1315 passed, 2 skipped**; Ruff, mypy and diff checks passed. Four new tests cover short-input alerts, three-overrun degradation, future-row cache stability/input mutation invalidation, and alert failure. Cache success/degradation tests use mocked cores, not latency certification.
- Deadlines are cooperative, not hard preemption: history hashing/preparation, a slow replay rule and alert delivery can exceed 250 ms before SKIP returns. End-to-end measured-budget acceptance remains open. Caches/overrun counters are process-local and the orchestrator is not designed for concurrent threads. No engine/backtester/real-alert integration or OOS retention study is supplied; filter remains disabled and live gates remain blocked.

## Time Machine standalone Monte Carlo/verdict core (working branch)

- Added deterministic 10,000-path (or explicitly 5,000-path) block bootstrap using 6–12-bar blocks of standardized joint OHLC returns with explicit volatility scaling. Simulated stops gap-fill at open; targets rest at target; entry/stop/time slippage and two-leg fees reduce net R. Unknown dual-touch ordering uses a fair random draw and is counted, never marked verified. Returns probabilities, net R statistics, expected holding time and input/seed/path provenance.
- Added standalone fixed-threshold PASS/SIZE DOWN/SKIP logic. Mandatory nonpositive-expectancy/tail/time-exit skips override disagreement; coin-flip skip defaults on and can only reduce risk. Invalid metrics return SKIP. The function does not authorize execution and the filter remains disabled.
- Full suite **1311 passed, 2 skipped**; Ruff, mypy and diff checks passed. Added 13 core tests including seed identity, costs, symmetric random walk, verdict boundaries and malformed metrics. A symmetric fixture caught an integer-array price truncation bug during development; prices now explicitly use float64.
- Core-only single-run timings on synthetic fixtures: 10,000 paths/48 bars **56.11 ms**; 10,000 paths/288 bars **257.58 ms**. The latter exceeds the 250 ms budget before replay/preparation overhead. No timing acceptance is claimed. Cache, adaptive paths/alerts, integrated failure-skip, OOS study, strategy adapters and Phase 8 reporting remain pending; no real OOS benefit or live readiness is claimed.

## Time Machine Phase 5 foundation (working branch)

- Added analysis/timemachine.py outside risk: closed 5m point-in-time history (60-day default, 30-day minimum), strict OHLCV/continuity validation, immutable standardized OHLC returns, full-precision input hash and deterministic trade seed. Future rows are excluded before value/hash processing.
- Added historical rule replay using closed-prefix views, 60–180 days of bars, next-open market fills, long/short stops/targets, fees/slippage, gap fills, conservative stop-first ambiguous bars, censored horizons and a 20-completed-trigger sufficiency label. Reports net mean/median/p05 R and expected holding minutes. No-trigger metrics are null.
- Full suite **1298 passed, 2 skipped**; Ruff, mypy and diff checks passed. Thirteen synthetic-fixture tests cover future exclusion, immutable inputs, invalid history, prefix bounds, costs, trigger sufficiency, long/short ambiguity, gap stops, censored horizons and no analysis/AI imports from risk.
- This is not the full requested feature: Monte Carlo, verdicts, 250 ms control, cross-check cache, four-variant OOS study, strategy replay adapters, alerts and Phase 8 persistence/dashboard/report integration remain unbuilt. No filter is enabled and no performance benefit or first-touch accuracy is claimed. README documents recent-data, shared-input, news/regime and intrabar limitations; detailed pending work is in TIMEMACHINE_PLAN.md. Live gates remain blocked.

## Latest submission inspection pass (working branch)

- Added `python -m tradebot pending-submissions --mode paper` (or the configured mode) for read-only SQLite/WAL inspection of unresolved intents. A single read transaction bounds rows, individual records and combined pending/identity payload bytes; validates local identifiers/digests; and reports whether retained identity text matches. Missing/mismatching identity is diagnostic, never recovery authority. No database is created when absent.
- Full suite **1285 passed, 2 skipped**; Ruff, mypy and diff checks passed. Seven tests cover WAL-visible records, missing identity, malformed digest, all size limits, absent database and CLI output with holds preserved.
- Request snapshots can contain local strategy/order identifiers: treat command output as sensitive operational diagnostics. A matching record or empty list does not establish exchange coverage, execution absence, safe replay or permission to reset. Authenticated recovery and phases D–I remain unfinished; live gates remain blocked. Dashboard server continues port 8000 in paper/synthetic/read-only/1×; user-facing Arena access remains unresolved.

## Latest pre-callback fill bounds pass (working branch)

- Initial/polled CCXT observations now reject filled quantity above submitted quantity before cache mutation or callbacks. Cumulative quantity must not regress below either previously observed or successfully delivered quantity, preserving observations when callback delivery failed. Zero-fill averages cannot be negative. The callback emitter independently checks excessive quantity.
- Full suite **1278 passed, 2 skipped**; Ruff, mypy and diff checks passed. Fake-exchange tests cover initial/polled overfills and a regressing poll after failed partial-fill delivery. Corrected the existing fee-test fixture to request its reported quantity rather than silently testing an overfill.
- An actual venue overfill is not ignored as safe: it latches the durable observation hold and requires independent investigation; no invented corrected fill is booked. This does not establish authoritative trade identities, persisted observation watermarks, authenticated recovery or safe handling of true venue corrections. D–I remain incomplete; live gates stay blocked. Dashboard server remains on port 8000, paper/synthetic/read-only/1×, predating these changes; Arena browser access remains unresolved.

## Latest execution-total response validation (working branch)

- Shared order-manager response/recovery consistency now requires an OrderStatus enum, finite Decimal quantity/fill/average/fee, positive submitted quantity, fill quantity within [0, submitted], nonnegative average/fee, positive average for nonzero fills, and finite positive optional order price. Invalid results follow the existing durable observation hold and conflict path without a resend.
- Full suite **1275 passed, 2 skipped**; Ruff, mypy and diff checks passed. Eleven malformed fake-adapter responses cover unknown status, boolean/negative/nonfinite/overfilled quantity, missing positive average, invalid fees and infinite price. Ordinary submissions and matching timeout recovery remain passing.
- Nonnegative fee policy is deliberately conservative: negative maker rebates need separately specified authoritative accounting before acceptance. This checks returned order totals, not pre-callback CCXT fill bounds, prior external execution or venue completeness. No independently verified reconciliation, authenticated hold release or replay is supplied; D–I remain incomplete and live gates blocked. Port 8000 server continues paper/synthetic/read-only/1× and predates this pass; Arena browser access remains unresolved.

## Latest successful-response consistency pass (working branch)

- Order-manager successful placement now uses the same intent consistency check as timeout recovery before persisting an order or counting it submitted. Conflicting/absent responses latch the durable observation fault, record a conflict, attempt L1 escalation and return without a resend. An already-executed external fill cannot be undone by this check.
- Full suite **1264 passed, 2 skipped**; Ruff, mypy and diff checks passed. Nine fake-adapter cases cover inconsistent returned identity/fields and absent response, verifying one submit, no successful-submission event/count, and blocked entries.
- This is local response consistency, not verified fills, authoritative venue/account identity or authenticated recovery. Adapter callbacks may already have occurred before the response check; fill ingestion/replay and independent reconciliation remain unfinished. Live gates stay blocked and D–I are incomplete. Dashboard server remains on port 8000, paper/synthetic/read-only/1×, predating this pass; Arena gateway/browser access remains unresolved.

## Latest timeout recovery consistency pass (working branch)

- The order manager now checks lookup results against submitted intent before recording recovery: client ID, symbol, side/type, strategy/signal, strict boolean reduce-only, stop, rounded quantity and price. A conflicting result latches the observation hold, records a recovery conflict, and follows unknown-outcome handling without assuming venue absence or retrying even in paper mode.
- Full suite **1255 passed, 2 skipped**; Ruff, mypy and diff checks passed. Eight conflicting-field timeout cases verify no second submit, no recovered event and blocked entries. Existing matching recovery tests still pass.
- Local consistency is not independently verified venue completeness, account identity or authenticated recovery. Stop/time-in-force venue semantics, raw process/database mutation and in-flight orders remain outside the proof. Phase D and phases E–I remain incomplete; live gates stay blocked. The server continues on port 8000 in paper/synthetic/read-only/1× mode, but the user's reported Arena gateway timeout/QUIC failure remains unresolved; local HTTP success is not browser-access evidence.

## Latest cached client-ID intent pass (working branch)

- CCXT cached-ID return now compares symbol, side/type, stop price, reduce-only assertion, strategy/signal identity and rounded quantity/price against the original tracked order. A conflict refuses, preserves the original order and latches the durable observation hold. Equivalent rounded requests retain the ordinary process-local idempotent return.
- Full suite **1247 passed, 2 skipped**; Ruff, mypy and diff checks passed. Nine conflicting-field cases and one rounded-equivalence case use fake exchanges; no real venue certification is claimed.
- This validates the normal adapter cache only, not mutable Python objects, raw venue/store access or order-manager unknown-outcome lookup matching. Restarted adapters still refuse previously reserved identities instead of returning a reconstructed order. Sizing assertions are not quantity proofs; time-in-force/reason are not compared here. Verified reconciliation, authenticated recovery and the remaining D–I work are unfinished. Live gates stay blocked; port 8000 dashboard continues paper/synthetic/read-only/1× and predates this pass.

## Latest submission snapshot consistency pass (working branch)

- CCXT pre-network intents now retain mode, symbol, side/type, rounded decimal quantity/price, stop reference, reduce-only assertion, strategy and signal identity. Acknowledgement requires matching retained and pending records, expected fields and the venue/client digest; missing/changed records cannot silently release the pending marker.
- Full suite **1237 passed, 2 skipped**; Ruff, mypy and diff checks passed. Tests cover missing identity, independently changed records, changed venue/client identity in both records, isolation from caller mutation, and rounded request values passed to the fake venue.
- These are consistency checks, not cryptographic attestation: a privileged writer can alter matching request snapshots in both records; float conversion on network calls can lose decimal precision. Caller strategy/reduce-only assertions still do not prove computed sizing or venue-side protection. Older snapshot-less intents are not migrated and cannot be acknowledged by this path. Independent venue reconstruction, authenticated recovery and full request/account identity binding remain unbuilt. Live gates remain blocked; dashboard remains paper/synthetic/read-only/1× on port 8000 and predates these edits.

## Latest durable submission fence pass (working branch)

- Normal CCXT submission now reserves a venue/client-ID hash and pending marker with audit before network I/O. The fence is retained permanently; an adapter without a cached order refuses reuse instead of resubmitting. A pending marker blocks ordinary entries and transactional resets across restart. Validated response delivery and its audit remove only the submission-stage marker, not the identity fence or other holds. Unresolved counts appear in recovery diagnostics.
- Full suite **1231 passed, 2 skipped**; Ruff, mypy and diff checks passed. Tests cover persistent pending/reset refusal, retained identity after acknowledgement, transaction audit rollback, adapter restart duplicate refusal and network-error containment.
- This is conservative containment, not recovery. Even definite venue rejections leave a hold; there is no authenticated replay/release workflow. Earlier submissions are not migrated. Fence scope depends on adapter name/database, not independently attested account identity. Successful response acknowledgement does not prove final fills or venue completeness; poll watermarks remain local and no request/quantity binding is supplied. Raw Store writes, direct venue calls, another database and in-flight orders bypass this boundary. Identity records grow without retention (deleting them would weaken deduplication). Live promotion/resets remain blocked; D–I remain incomplete.

## Latest execution-recovery visibility pass (working branch)

- Added a single-statement diagnostic count of pending fill callbacks, pending kill incidents and invalid execution-observation marker presence. The dashboard snapshot and `/api/autonomy` expose counts without marker payloads or private order identities; the panel uses text-only rendering. Corrupt marker payloads still count. Empty counts explicitly do not establish entry permission or verified reconciliation, and no release endpoint exists.
- Full suite **1226 passed, 2 skipped**; Ruff, mypy and diff checks passed. Integration cases cover mixed corrupt markers, private-payload exclusion, snapshot/API consistency, non-clearing reads and empty-but-unverified status.
- Dashboard restarted on port 8000 with this branch code, read-only paper/synthetic/1×. The recovery API returned HTTP 200. This view is only a subset of safety holds, not a complete health assessment, authenticated recovery, venue proof or execution authorization. Phase D and phases E–I remain incomplete; live gates remain blocked.

## Latest cancellation outcome pass (working branch)

- CCXT cancellation now follows its acknowledgement with an order query and refuses success while the observed order remains open. It emits any final observed fill through the normal callback before reporting success. Cancellation errors no longer invent a canceled status; errors and unconfirmed outcomes latch the durable observation hold (local fallback if storage fails).
- Five fake-exchange cases cover a final partial fill, missing-order/network cancel failures, an acknowledgement without a terminal query result, and callback failure followed by terminal-fill retry. Full suite **1224 passed, 2 skipped**; Ruff, mypy and diff checks passed.
- Follow-up queries are not proof of venue completeness or strong consistency. This conservative implementation may block entries after an eventually consistent cancellation or transient failure; no automatic hold release is supplied. Callback watermarks and cancellation tracking remain process-local. No venue test, restart-safe cancellation replay or independent recovery is claimed. Live promotion/resets remain blocked and D–I remain incomplete. Port 8000 dashboard remains read-only paper/synthetic/1× and predates these edits.

## Latest durable observation hold and calendar pass (working branch)

- Invalid CCXT observations now first latch a local entry hold, then persist a first-fault marker and audit event in one transaction. Ordinary kill-switch entry checks and reset transactions reject the marker even if its payload is corrupt. Repeated faults preserve the first marker without unbounded duplicate audit rows. No release API is provided. Failure of the audit transaction rolls back the durable write but retains the process-local hold; complete database failure cannot protect other processes or survive restart.
- Backfill month subtraction now uses calendar month arithmetic across arbitrary year boundaries; zero, negative and calendar-underflow ranges fail before fetching. Explicit start dates continue to override months. Tests cover 12/24 months, January year crossing and leap-day dates without generating large archives.
- Full suite **1219 passed, 2 skipped**; Ruff, mypy and diff checks passed. Added restart/reset/corrupt-marker, first-fault audit and persistence-failure tests. All exchange tests remain fake responses, not venue certification.
- Added REMAINING_WORK.md, a consolidated implementation, evidence and recurring-operations register. No claim that phases D–I or the project are complete. The dashboard remains paper/synthetic/read-only/1× on port 8000; its running process predates this pass. Live promotion and live/testnet resets remain blocked.

## Latest malformed initial-order response pass (working branch)

- A successful create-order call now installs a process-local tracking record before validating response totals. Initial and polled observations use the same parse-before-mutate validation; malformed fee values are also rejected. A malformed response latches the attached local entry hold, preserves the submitted order record, and does not emit fabricated fills. Reusing its cached client ID does not submit another order.
- Eight new fake-response cases cover absent response, booleans, unparseable totals, missing average, malformed fee structures and nonfinite fees; later valid polls can deliver the fill without clearing the hold. Full suite **1209 passed, 2 skipped**; Ruff, mypy and diff checks passed.
- This is process-local containment only: no restart-safe identity/watermark journal, durable invalid-observation hold, venue trade deduplication or authenticated recovery is claimed. An absent venue ID requires client-ID lookup whose venue semantics are unverified. Network exceptions during create-order remain a separate ambiguous-outcome risk. Fee validation is not authoritative fee accounting (emitted fees still use the taker model). Phases D–I remain incomplete and live promotion/resets remain blocked. Dashboard stays paper/synthetic/read-only/1× on port 8000 and predates this code change.

## Latest malformed fill polling pass (working branch)

- Polled cumulative quantity/average parsing and validation happen before cached order mutation. Boolean, unparseable, nonfinite and inconsistent totals latch the attached kill switch's local entry hold and raise. Permanent polling errors now surface instead of being silently skipped; transient fetch errors continue to allow other orders to be polled.
- Five new fake-exchange cases verify malformed terminal responses leave cached orders open and quantities unchanged, a later valid response still delivers the fill, and that delivery does not clear the hold. Full suite **1201 passed, 2 skipped**; Ruff, mypy and diff checks passed.
- This closes the polled-response parsing gap only. Initial create-order malformed response handling, durable invalid-observation holds, independently verified reconciliation, restart-safe watermarks, authoritative venue trade identities and recovery remain incomplete. No live safety gate was relaxed. The sandbox dashboard was restored on port 8000 in isolated read-only paper/synthetic mode at speed 1 after the environment restart.

## Latest cumulative partial-fill accounting pass (working branch)

- Incremental fill price now derives from the difference between current cumulative notional (`filled × average`) and successfully delivered notional, divided by new quantity. Both process-local watermarks advance only after callback success. Numeric string quantities/averages are accepted without Python repr quoting.
- Nonfinite or regressing quantities, missing/nonpositive averages, and nonpositive incremental notional fail rather than falling back to an unrelated market/limit price. These validation failures latch a process-local entry hold when a kill switch is attached. This hold is lost on restart, is not independently verified reconciliation, and does not resolve pending fills. Malformed parsing outside this validation is not covered by this hold.
- Full suite **1196 passed, 2 skipped**; Ruff, mypy and diff checks passed. Fake-exchange tests cover changing cumulative averages, callback failure/retry, numeric strings, and inconsistent observations. Rounded venue averages, unchanged-quantity corrections, individual trade identity, actual fees, restart-safe watermarks and venue coverage remain unverified. Live promotion/resets remain blocked; phases D–I are not complete.

## Latest execution boundary and immediate-fill pass (working branch)

- CCXT placement now emits immediately reported initial fills to the callback instead of silently marking them seen; failed callbacks leave observed deltas retryable. Cached terminal client IDs no longer cause a second local create-order call. Manager, paper and CCXT reject non-boolean `reduce_only` flags before treating a request as protective.
- Full suite **1187 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Tests use fake exchange responses, not venue validation. CCXT polls cumulative average price and models taker fees rather than retrieving authoritative individual trades; partial-fill incremental prices, costs and coverage are unverified. Its idempotency cache is process-local, not a venue-wide or restart-safe guarantee. External fills before callback persistence, raw/custom venue calls, falsely labelled SELL exits and in-flight orders remain outside protections. Live promotion and live/testnet resets remain blocked; dashboard process predates changes.

## Latest signed strategy reduction pass (working branch)

- An offline-signed, database/mode/strategy/current-state-bound, single-use action can now reduce the durable multiplier of an enabled strategy. The mutation, signature consumption and audit are atomic; expiry and trust are rechecked under lock. The existing offline signer and CLI support the action. No multiplier increase, hold release or live-readiness authorization is provided.
- Full suite **1166 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Key possession is not human identity, and actual submitted quantity is not proven by the multiplier assertion. Raw SQL, custom/direct venue calls, misconfigured processes and in-flight orders remain bypasses. Live promotion and live/testnet resets remain blocked; the dashboard process predates these changes.

## Latest pending-fill inspection and local failure hold (working branch)

- `tradebot pending-fills --mode paper` (or testnet/live) reads bounded pending callback records from a read-only SQLite/WAL snapshot; malformed records fail inspection. Results are explicitly unverified and unusable for reset. Journal or key safety-persistence failures latch an additional non-clearing process-local entry hold before attempting L1.
- Full suite **1152 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. The local hold does not survive process restart or protect other processes if the database is unavailable. Inspection is not replay, exchange evidence or permission to clear a hold; no safe release exists. Direct SQL, raw/custom venue calls and in-flight requests bypass these checks. Live promotion and live/testnet resets remain blocked. Dashboard process predates these changes.

## Latest fill callback journal pass (working branch)

- Engine callbacks are journaled before queueing, with full-precision diagnostic fields and an event in one transaction. An outstanding record blocks normal entry checks and kill-switch resets, including after restart. A successful fill record and pending removal commit together; failures retain the hold. CCXT polling no longer marks a delta seen before the callback succeeds, and retries an observed terminal-order delta after callback failure.
- Full suite **1142 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. This is a hold, **not automated replay or reconciliation**: a pending callback may have been partially applied, so no automatic or authenticated clearing workflow exists. Local UUIDs are not exchange trade IDs and do not deduplicate callbacks. Venue execution before the callback/journal, process-local CCXT polling state, direct SQL/adapters, in-flight orders and total database failure remain outside this boundary. The exchange, in-memory ledger and SQLite are not atomic; live promotion and live/testnet resets remain blocked. Dashboard process predates these edits.

## Latest atomic position-close pass (working branch)

- The engine now commits the persisted position closure, shared loss streak, threshold size reduction/pause and risk audit in one transaction. Missing, stale-opened-at or already-closed positions refuse a second risk transition; failed audits roll back the close. An error attempts L1 and locally disables the strategy.
- Full suite **1135 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. The exchange fill, in-memory ledger mutation, fill recording and SQLite close are not atomic. A crash before the transaction or total database failure can still lose the close/risk transition; symbol/strategy/opened-at is not a guaranteed unique trade identity. Generic Store close, raw SQL, alternate paths and venue calls remain outside this boundary. Venue reconciliation and replay remain unverified; live promotion and live/testnet resets remain blocked. Dashboard process predates this change.

## Latest concurrent loss-streak pass (working branch)

- Shared loss-streak updates, threshold size reductions, pause extensions and their action audits now commit together. Corrupt streak state blocks normal entries; an older or equal-time win cannot reset a newer streak, and a late loss is conservatively counted. Existing stored streaks are retained. Size reductions stay latched after a win.
- Full suite **1131 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. The ledger position close and risk callback are not atomic or uniquely deduplicated: a crash can miss a callback and a duplicate can overcount; old state and trade order are not verified. Raw database/exchange access, caller assertions and in-flight orders remain outside the protection. Dashboard process predates these edits. Earlier performance results predate these sizing changes; live promotion and live/testnet resets remain blocked.

## Latest strategy risk-boundary pass (working branch)

- Risk/decay pause extensions now serialize and preserve longer or malformed holds, with pause and audit in one transaction; normal manager and CCXT entry paths recheck them. Loss-streak size reductions now feed engine risk sizing, are monotonic and audited, and are rechecked as caller-supplied assertions at placement. A win no longer automatically removes the reduction. There is no authenticated release workflow yet.
- Full suite **1118 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Consecutive-loss counting itself is still process-local and non-atomic; direct SQL, custom/raw venue access, misrepresented strategy/multiplier, reduce-only assertions and in-flight orders can bypass these controls. This does not prove actual submitted quantity or venue-side safety; dashboard process predates these changes. Earlier performance results predate this sizing change.

## Latest modeled cost-stress rerun pass (working branch)

- Paper market fills can now model increased adverse slippage relative to the decision reference; the 2× stress configuration doubles fees and modeled adverse market slippage. Limit orders remain at their limit, zero modeled slippage is not invented, and old stop references can overstate stress. Walk-forward CLI runs a separate stressed sequence over the same configured windows/parameters and independently carried capital; robustness includes its rerun result in the cost gate. Backtests, walk-forward and robustness refuse live/testnet mode.
- Full suite **1095 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. This is a simulated stress, not proof of venue costs, identical input coverage or independent OOS provenance; those gates remain unverified and live promotion remains blocked. The CLI walk-forward still does not refit. Historical results must not be retroactively treated as results of this new model. Dashboard process predates these changes.

## Latest venue/local diagnostic comparison pass (working branch)

- `venue-observe --compare-local` now reads the existing mode-specific SQLite database in a read-only transaction, including committed WAL, and reports candidate differences between venue totals and local spot positions, and between observed and locally open orders. Missing, malformed or oversized local state fails rather than being treated as clean. This is diagnostic only; even matching observations explicitly remain unverified and unusable for reset.
- Full suite **1085 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Venue calls are mocked, not validated on a real exchange; source completeness, quote cash, pending fills, ownership, fees, protective orders and atomic cross-system state remain unverified. It does not alter orders, database records or holds; authenticated reset remains blocked. Dashboard process predates the change.

## Latest read-only venue observation pass (working branch)

- Added `tradebot venue-observe --mode testnet` (also supports explicit live mode) to query CCXT total/free/used balances and the no-symbol open-orders endpoint directly, rather than relying on the in-process order cache. It checks explicit endpoint capabilities, validates response shapes/amounts, bounds results and timeouts, and performs no order mutation. Results explicitly mark completeness, atomicity and reset usability false.
- Full suite **1076 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Tests use fakes only; no real exchange was contacted. Pagination, account coverage, venue semantics, independent ledger comparison and authenticated reset remain unverified/unbuilt. Output contains sensitive account data; the Windows procedure warns about its handling. The dashboard process predates the change.

## Latest promotion-preflight integrity pass (working branch)

- The live go/no-go gate now fails closed because current promotion evidence has no verified provenance and the actual 2× rerun is not integrated. A guard check no longer overwrites/refreshes the legacy `go_nogo` record; its result goes to `live_guard_latest`. Typed confirmation requires the exact amount and a standalone LIVE token. Feed/reconciliation caller assertions must be booleans, unverified clock inputs fail, reconciliation cannot be disabled via config, and the kill preflight includes KILL and durable holds.
- Full suite **1052 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. These checks do not create verified evidence or make caller assertions independent. The live gate intentionally cannot pass until the evidence pipeline is built; live/testnet resets remain blocked. Dashboard process predates this change.

## Latest fail-closed venue-preflight pass (working branch)

- Permission checks now accept only explicit boolean or 0/1 values for withdrawal and IP restriction fields; unknown, malformed and missing responses fail closed. A failed refresh replaces an earlier cached pass, and the guard requires an actual boolean result. Live/testnet engine reconciliation starts and stays unverified instead of treating process-local open orders or free balances as independent venue evidence. Paper reconciliation is unchanged.
- Full suite **1023 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Actual venue-wide balances/open-order reconciliation, verified post-heal evidence and authenticated live/testnet reset are still unbuilt. No real exchange was contacted; the dashboard process predates this change.

## Latest live sizing-cap placement recheck (working branch)

- Normal engine entries carry the risk-sizing multiplier into the order request. The order manager and CCXT adapter recheck the multiplier against the current live cap immediately before a non-reducing placement, refusing missing, invalid or stale assertions. A test reduces the cap between manager and adapter checks and verifies no venue call; protective sells remain available.
- Full suite **962 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. The assertion is not authenticated proof that the quantity was actually sized under that multiplier. Custom callers can lie, direct SQL and raw venue calls bypass checks, and a cap change after the last check cannot stop an in-flight order. The real venue is unverified; live approval increases and reset remain blocked. The dashboard process predates the change.

## Latest signed allocation-cap reduction pass (working branch)

- Added an offline Ed25519, database/mode/action/state/expiry-bound, single-use approval that can only reduce the persisted live allocation cap. Applying it atomically records the consumed request, level-4 autonomy row and event. Normal live ramp sizing takes the minimum of this cap, configured initial cap and 10%. The real CLI and offline signing tools are tested using temporary keys and an isolated database, without connecting to an exchange.
- Full suite **951 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. This does not authorize increased allocation, implement authenticated reset, verify a human identity or certify live readiness. It does not enforce venue-side exposure limits or retroactively resize in-flight/already-sized orders; raw SQL, direct exchange/custom adapters and alternative sizing paths remain outside the boundary. The dashboard process predates the change.

## Latest durable strategy fault-budget pass (working branch)

- The first three strategy faults now atomically persist a one-hour entry pause and autonomy/event records; the fourth within the window atomically latches the disable. Multiple processes share the same serialized budget, backward clock movement does not discard future-dated faults, and engine restarts restore the dashboard view. The order-manager and CCXT entry boundaries recheck the durable pause. Audit-write failures roll back the fault transaction and attempt L1.
- Full suite **933 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Older process-local fault budgets and historical disables are not reconstructed; raw SQL/exchange access, caller-misrepresented strategy names, in-flight orders and total database failure remain outside the boundary. Fault attempt records are retained; retention policy remains open.

## Latest durable strategy-disable pass (working branch)

- A repeated-fault strategy disable is now a durable latch committed together with an autonomy record and event. Engine restart restores it; order manager and CCXT entry paths reject that strategy, while protective exits remain possible. If persisting the disable fails, the engine attempts L1 and retains its in-process block.
- Full suite **928 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Fault budgets before a disable remain process-local; old disable events are not migrated; authenticated re-enable is not implemented. Direct SQL, misrepresented strategy identifiers, raw exchange access and in-flight orders bypass this boundary. A total database failure may prevent the fallback L1 transition.

## Latest critical flapping hold pass (working branch)

- Serialize hold deadline extensions in SQLite so concurrent observers cannot shorten the hold or replace malformed safety state. Normal kill-switch entry checks now refuse active or corrupt holds even if failure occurs after hold persistence but before the L1 transition. Tests cover concurrency, malformed/null values, an interrupted transition and the actual order-manager entry boundary.
- Full suite **924 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. This does not cancel in-flight orders, protect direct exchange/SQL access or make the hold and L1 transition a single transaction; complete authenticated recovery remains open.

## Latest signed-request reviewability pass (working branch)

- Tracking-fault acknowledgement requests now include the full signed kill-state snapshot, so the operator can review the actual state rather than only its hash. The verifier requires the snapshot and hash to match the current state. Earlier requests without the snapshot must be regenerated. The integration test exercises encrypted key creation, offline signing and the real CLI with a temporary test key.
- Full suite **912 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. The acknowledgement still cannot reconstruct an incident or clear the resulting unverified-history hold, and it cannot reset a live/testnet kill switch.

## Latest kill-switch mode binding pass (working branch)

- Kill-switch construction now requires an explicit mode; normal engine and CLI callers supply it. Order-manager and CCXT entry paths reject mismatched or replaced kill switches rather than trusting an unrelated paper-mode switch.
- Full suite **911 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Direct Store writes, deliberately incorrect mode selection, private-field mutation, raw exchange access and in-flight requests remain outside this boundary. Live/testnet reset is still blocked; signed authorization and independent recovery evidence remain unbuilt. The dashboard process must restart to load this change.

## Latest live/testnet reset fail-closed pass (working branch)

- Normal engine and CLI kill switches now capture their configured mode and refuse both manual and automatic live/testnet reset until authenticated authorization and independent recovery evidence exist. Paper mode retains its previous reset paths. A caller-provided operator name is not authorization.
- Full suite **907 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Tests cover L1–L3, both live/testnet modes and the real CLI.
- This is a deliberate operational restriction, **not** a completed authenticated reset flow. Direct Store writes, incorrectly constructed kill switches, private-field mutation, arbitrary process code and external venue actions bypass the restriction. Signed tracking-fault acknowledgement still does not permit a reset, and no real exchange was tested. The dashboard process must restart to load this change.

## Latest signed tracking-fault acknowledgement pass (working branch)

- Added a short-lived Ed25519-signed request bound to database identity, mode, key fingerprint and exact kill-state snapshot. The one-use consumption and audit event commit atomically. This one action acknowledges a tracking fault, preserves the kill level and creates an unverified-history hold; it neither fabricates an incident nor permits entries/reset. The public-key trust bundle must be separately provisioned and protected; private keys remain offline.
- Full suite **897 passed, 2 skipped**; Ruff (including tools), mypy and `git diff --check` passed. Tests use generated ephemeral keys and exercise CLI, replay, stale state, expiry, wrong/revoked keys, database binding, concurrency and audit rollback.
- This is not a general approval flow or operator identity proof: it proves possession of a configured key under documented OS trust assumptions. There is no authenticated workflow to reconcile/clear the resulting hold; allocation and reset authorization, independent venue proof and complete Phase D remain open. Exact DB clones share identity. See `docs/SIGNED_RECOVERY.md`. No actual user/operator key was provisioned or real venue tested; the dashboard process must restart to load this change.

## Latest immutable risk and runtime entry-boundary pass (working branch)

- Risk-limit models and the outer config binding are frozen; hard envelope constants are class constants, cannot be configured, and are revalidated when constructing risk and order managers. Risk entry and order-manager/CCXT placement paths refuse detected runtime risk, mode or adapter changes; the order manager rejects reduce-only buys.
- Full suite **887 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Tests cover configuration spoofing, private replacement, adapter/mode changes and direct-entry bypass attempts.
- This protects these normal Python execution paths, not against arbitrary code with process/database access, direct raw-exchange calls, in-flight requests or other adapters. Protective exits remain available, but venue reduce-only behavior remains unverified. Approval authentication and consumption remain unbuilt. The dashboard process must restart to load these changes.

## Latest kill-incident outbox pass (working branch)

- Kill-switch and watchdog escalations commit a generation-bound incident outbox alongside the kill transition. Incident creation, ramp accounting, audit and removal of the matching pending record commit together. Pending records block entry and reset; kill-switch initialization retries their recording without changing the kill level. An incident-write failure no longer interrupts engine kill/flatten or watchdog continuation.
- If the outbox write fails, escalation is retried without it and a durable incident-tracking fault blocks entry and reset. Full suite **871 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Tests cover restart recovery, multiple transitions, stale completion, outbox and incident write failures, entry/reset holds, and engine/watchdog paths.
- The fallback fault has no authenticated repair/clear workflow; it intentionally remains latched. Total database failure may prevent even fallback escalation, and direct store writes, `incident=False`, external adapters and in-flight venue requests are outside this boundary. This does not prove venue flattening or complete Phase D approvals. Dashboard process must restart to load this change.

## Latest critical-incident ramp accounting pass (working branch)

- L2, L3 and CRIT records written through `Store.add_incident` now atomically commit incident, audit events and ramp counter; watchdog and kill-switch paths use that method. A corrupt ramp records the incident and a durable invalid-tracking marker instead of preventing the already-issued escalation. Live ramp sizing remains blocked even if the ramp row alone is repaired. A present JSON null ramp is now treated as corrupt, not as an absent default.
- Regression coverage includes kill switch, watchdog, concurrent writers, corrupt state and injected audit failure. Full suite **862 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed.
- Kill escalation and its incident record are **separate transactions**. A crash or incident-write failure between them can leave tracking incomplete, and the propagated error can interrupt subsequent protective actions. Other unrecorded incidents and legacy records are not backfilled. The marker is not an authenticated recovery mechanism, and direct database writes can bypass it. The dashboard process must restart to load this change.

## Latest live-ramp allocation boundary pass (working branch)

- Live ramp advancement now records a refusal instead of raising allocation; direct ramp saves cannot increase stages or clear incidents, and concurrent incident increments commit with audit events. Legacy unverified stages are capped to the initial 10% live sizing multiplier (or a stricter configured initial cap). Risk-sizing multipliers outside 0–1 or non-finite are refused; status distinguishes recorded stage from effective multiplier.
- Full suite **855 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Tests include legacy stage, direct/stale writes, concurrent incidents, audit rollback and invalid multipliers.
- This deliberately blocks promotion above the initial live ramp, rather than claiming an unimplemented approval flow. Registration is not yet wired to every real incident, raw SQL and alternate execution/sizing paths can bypass these checks, and the existing approval records still cannot authorize execution. No real venue was tested. The dashboard process must restart to load this change.

## Latest software stop-ratchet boundary pass (working branch)

- Trailing-stop tightening now commits its state and audit event together before changing engine memory. Independent SQLite writers cannot lower this ratchet; stale position saves preserve tighter persisted base and trailing stops while retaining quantity/accounting updates and auditing refused widening.
- Regressions cover restart, stale writers, engine wiring, invalid values and audit-write rollback. Full rerun: **829 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. An earlier full run failed a backfill-history assertion when the wall-clock minute advanced during the run; the targeted rerun and subsequent full suite passed. The clock-sensitive backfill test remains to be fixed.
- This is a software/database ratchet, **not** proof that a venue-side stop was updated or exists; direct SQL, arbitrary in-memory changes and live order races remain outside this boundary. Approval identity, action-bound consumption and comprehensive mutation enforcement remain open. The dashboard process must restart to load this change.

## Latest live-adapter and remote-reset boundary pass (working branch)

- The CCXT adapter refuses direct exposure-increasing submissions without an attached kill switch or when entries are blocked, including a KILL file; it also rejects a buy falsely marked reduce-only. The engine supplies its persisted switch on normal CCXT construction. Dashboard remote resume is restricted to the exact reviewed L1 state, like Telegram.
- Direct adapter, corrupt/unavailable state, kill file, protective sell and reset-race regressions pass; full suite **819 passed, 2 skipped**, Ruff and mypy passed.
- This does not cover direct raw exchange calls or arbitrary injected/other adapters. A sell labelled reduce-only is not independent proof of venue behavior; CCXT spot submission does not guarantee reduce-only and in-flight requests cannot be recalled. Approval identity, action-bound consumption and comprehensive action enforcement remain unbuilt. No real venue was tested. Dashboard process still runs its previously loaded code until restarted.

## Latest manual reset-boundary pass (working branch)

- Telegram's L1-only reset now uses the exact reviewed kill-state generation, so a concurrent L2/L3 or replacement pause cannot be cleared by the stale request. Manual reset refuses a present KILL file, missing or corrupt L3 cooldown, and corrupt flapping holds; refusals are audited. Dashboard reset refusals return a conflict rather than a server error.
- Race, corrupt-state and control-path tests pass; the complete suite passed **809 tests, with 2 skipped**, plus Ruff, mypy and `git diff --check`.
- Reset caller names are not authenticated by the kill switch itself; direct store mutations bypass it. The KILL file and SQLite update cannot be atomically coordinated, and the running dashboard needs a restart to pick up changed code. This is not independent venue reconciliation or evidence that live operation is safe.

## Latest autonomy audit-foundation pass (working branch)

- Approval requests capture independent finite JSON snapshots and durable request events. Decision transitions and their audit events commit or roll back together; failed API decisions are recorded as refusals. Nonempty durable storage, clock ordering, expiration and a self-approval check are enforced on these record paths. Ledger rows and corresponding audit events are also transactional.
- Tests inject database audit failures and race independent SQLite connections; the complete suite passed **799 tests, with 2 skipped**. Ruff, mypy and `git diff --check` passed.
- These are **unverified records only**. Claimed identities are not authenticated, no action-bound approval consumer or global mutation enforcement is wired, and old approval decisions may lack the newly added events. No approved record authorizes a trade. Audit attempts at all direct store or adapter boundaries are not yet guaranteed.

## Latest L1 recovery-boundary pass (working branch)

- Automatic L1 resume is now restricted at the kill-switch method to an allowed pause cause and the exact evaluated persisted transition. Each new transition carries a unique event generation, so recovery from an old L1 cannot clear a newer identical L1 at the same timestamp. A KILL file blocks and escalates recovery, and refused calls are audited.
- Infrastructure recovery now tracks the pause identity throughout its sustained-health window and requires aggregate feed, order errors, reconciliation flag, disk and account limits to be healthy together. Both recovery paths recheck account limits before L0, preventing a stale-feed pause from hiding a concurrent weekly loss.
- Full suite: **786 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. Tests use simulated time and paper components.
- This is not an authentication boundary: direct state writes and manual reset authorization remain open. It is not the full post-heal gate: independent venue state, complete per-symbol freshness, clock verification and the daily-loss path's infrastructure checks are not proven. Live trading remains blocked.

## Latest order-boundary safety pass (working branch)

- The order manager rechecks the persisted kill switch immediately before each non-reduce-only submission, including after a rate-limit wait and before a retry. Denials are audited; paper exits remain possible at L1–L3.
- Failed order lookups and unproven production-adapter absence no longer trigger blind retries: the outcome is logged as unknown and new entries are paused. A found order is persisted and logged as recovered. Only the in-process paper simulator can currently establish absence for a retry.
- This is not a global adapter authorization boundary, cannot undo a request already in flight, and does not establish that an exchange enforces reduce-only semantics or that an unknown order is flat. Independent venue reconciliation, authenticated approvals and live verification remain open.
- Full suite: **771 passed, 2 skipped**; Ruff, mypy and `git diff --check` passed. The tests exercise simulated adapters, not a real venue.

## 2026-11-04 — system recheck (working branch)

- Automated suite after the repository audit: **758 passed, 2 skipped**; Ruff and mypy (88 source files) passed. See `REPO_AUDIT.md` for scope and limitations.
- A 120-minute synthetic parity smoke test matched, but had **zero decisions and zero
  fills**. It is only a transport smoke test, not meaningful trade parity evidence.
- Corrected Telegram engine wiring: P&L uses the ledger's actual unrealized method;
  report requests are scheduled and their completion/failure audited; remote resume cannot
  clear L2/L3; lockdown now sets L3; flatten pauses entries before scheduling. These are
  tested with a paper engine, not against the live Telegram service.
- Live preflight now rejects large negative clock drift and future/malformed go/no-go
  records. No live exchange execution was performed.
- Paper dashboard on port 8000 responds inside the workspace and exposes read-only
  component-health and partial-autonomy audit panels. The preview gateway was unreachable
  from the user's browser; remote alert transports were not configured.
- Major self-healing/self-sustaining components remain incomplete; see Phase 6 of
  `CHECKLIST.md`. Passing automated tests is not proof of operational or trading readiness.

## 2026-11-04 — synthetic backtest and walk-forward cash correction

Run on the working tree based on `2c40d51`, with the existing default strategies and risk
settings, paper execution, synthetic seed 7 and 1,000 USDT starting equity. The workspace
had no historical-price archive; these are simulated prices, not real-market evidence.

| Check | Result | Verdict |
| --- | --- | --- |
| 10-day backtest | equity 976.93 (−2.31%), 87 closed trades, win rate 35.6%, fees 23.28 USDT, PF 0.91, Sharpe −7.60, max DD −5.67%, MC p95 DD −7.09% | NOT PROMOTABLE: PF, Sharpe and trade count fail; this is not an out-of-sample PF |
| Four-day cost stress | nominal −0.34% (38 trades); full rerun at 2× costs −0.99% (37 trades); same-period equal-weight buy-and-hold +1.35% | FAIL: both the 2×-fee estimate and the 2×-cost rerun lose money |
| Three 1-day test windows | +2.13%, −1.00%, +0.72%; compounded +1.83%; 16 trades, PF 1.85, Sharpe −2.66, max DD −1.91%, MC p95 DD −1.91% | NOT PROMOTABLE: Sharpe and trade count fail; parameters were not refit and the sample is tiny |

The walk-forward engine restarts with fresh positions for each segment and synthetic feeds
are reseeded per window. These windows are not a continuous real-market out-of-sample test.
A genuine multi-window test on recorded market data is still required.

**Accounting correction:** while running this check, we found `run_segment` and the
backtest `--capital` override changed the starting-capital label and adapter cash, but not
the ledger's cash. Carried capital could therefore silently reset to the configured default
in subsequent windows. Both paths now set ledger cash as well, with regression tests. The
first walk-forward run from this session and all earlier walk-forward figures (including
those below) are **unreliable and superseded**; the corrected figures above are from a rerun.
The standard 10-day run used the default 1,000 USDT and did not use a capital override.

Commands (PowerShell):

```powershell
python -m tradebot backtest --mode paper --feed synthetic --days 10 --seed 7
python -m tradebot robustness --mode paper --feed synthetic --days 4 --seed 7 --cost-multiplier 2
python -m tradebot walk-forward --mode paper --feed synthetic --train-days 3 --test-days 1 --windows 3 --seed 7
```

## Headline

| Run | Result | Verdict |
| --- | --- | --- |
| `backtest --days 10` | 97 trades, win 38.1%, fees 27.69, equity 971.23 (−2.9%) | **NOT PROMOTABLE**: PF 0.91 (need ≥ 1.3), Sharpe −9.77 (≥ 1.0), DD −7.63% (≤ 15%), 97 trades (< 200), MC p95 DD −8.02% (≤ 20%) |

Two of five gates pass. The three that fail are the three that matter, and the reason is
cost: 27.69 USDT of fees on a 1,000 USDT account over ten simulated days is 2.8% of equity.

## The validation suite

| Check | Command | Result |
| --- | --- | --- |
| Walk-forward, 3 windows (**invalidated by the cash carry bug; see correction above**) | `walk-forward --train-days 3 --test-days 1 --windows 3 --seed 5` | Windows +0.43%, −2.04%, +0.21% → compound **−1.42%**, "inconsistent"; OOS PF 0.20, Sharpe −11.4, 19 trades → **NOT PROMOTABLE** |
| Parameter sensitivity | `sensitivity --strategy S1_ema_trend --param ema_fast=12,20,30 --days 3` | Best cell +2.39%, neighbour median +2.35%, plateau share 1.0 → "broad plateau" — and then the multiple-testing line kills it: best Sharpe 0.02 is no better than the 1.48 expected from 3 attempts |
| Parity against a recorded tape | `parity --minutes 1200` | **MATCH**: 22/22 decisions, 8/8 fills, 24,984 tape events |
| Robustness | `robustness --days 4` | Nominal **−1.29%** (PF 0.79, 27 trades); at 2× costs **−2.25%** (PF 0.68, 26 trades). Cost stress **FAILS**; attribution: net −10.12 after 7.76 fees (77% of gross), buy-and-hold −0.36% |
| Benchmark | inside `robustness` | Buy-and-hold −0.36% over the same bars; the strategy trailed it by **1.13 points** — fees and work for less return |
| Signal screen | `signals --days 1` | 44 signals in 8 families; kept BTC 0/44, ETH 1/44, SOL 3/44, BNB 0/44, XRP 3/44. The rest are dropped as thin or unstable |
| Complexity ladder, 4 rungs | inside `signals` | Baseline retained everywhere. Net expectancy per bar: BTC base −2.5 / ridge −2.3 / boost −0.6 / seq −7.2; SOL +5.6 / +0.2 / −2.7 / −5.4 — the window model is the worst of the four and trades 2–3× as often |
| Meta-labelling | `meta --days 1 --seed 1` | SOL AUC 0.485 (gate adds −0.0 bps), XRP AUC 0.531 (+3.1 bps) → **"do not use it"**, the gain does not cover 20 bps of cost |
| Slippage | `slippage --days 2` | Per symbol p95 up to **+36.2 bps** (SOL), +26.2 (XRP), +16.1 (ETH). Calibration mean error +18.95 bps (positive = the model is *pessimistic*), so the assumption is not optimistic |
| Research loop | `research --days 2 --budget 6 --stage 0.5 --stage 1.0 --seed 1` | 6 candidates → 3 kept → 3 run: best +1.87%, deflated Sharpe 1.41, probability 0.92 against a 0.95 bar → **NO** |
| Venue costs | `venues --venue nse` | Round trip on 100,000: crypto 200.00 (0.200%), NSE 83.04 (0.083%) → "cheapest: NSE by 116.96". NSE broker reports "implemented, no keys" |
| Experiment log round trip | `experiments --export DIR`, `experiments --read DIR` | 3 runs, 6 metrics, 3 params, 12 tags, 3 non-numeric values moved to tags; all 3 read back with their params and tags |

## The cost budget, measured

`risk.min_target_cost_ratio` refuses an entry whose target is nearer than N× the round-trip
cost (two taker fees plus expected slippage from the calibrated model). On the ten-day
backtest:

| N | Trades | Fees | Equity | PF | Sharpe | Gates |
| --- | --- | --- | --- | --- | --- | --- |
| 0 (off) | 97 | 27.69 | 971.23 | 0.91 | −9.77 | NOT PROMOTABLE |
| 4 (default) | 97 | 27.69 | 971.23 | 0.91 | −9.77 | NOT PROMOTABLE |
| 8 | 97 | 27.69 | 971.23 | 0.91 | −9.77 | NOT PROMOTABLE |
| 16 | 49 | 13.74 | 1,005.06 | 1.14 | −4.15 | NOT PROMOTABLE — PF, Sharpe, 49 trades |
| 32 | 38 | 9.98 | 962.40 | 0.58 | −6.32 | NOT PROMOTABLE |

The default is inert on this data on purpose: it is a floor for higher-cost venues, not a
knob to turn until the backtest looks good. Turning it anyway shows what the data does -
PF 1.14 at N=16, then 0.58 at N=32, on a strategy that loses money - which is noise on top
of a loss, not an edge.

### A correction, recorded rather than quietly fixed

The first version of this section reported **12 trades at PF 5.54 and Sharpe 6.37** for
N=16. That was wrong: the cost estimate used `SlippageModel.fallback_bps`, which is the
*worst single fill* on record (67 bps) rather than what a fill is expected to cost. Fed
that number, ratio 16 refused almost everything and the survivors looked excellent because
there were twelve of them. `SlippageModel.expected_bps()` - the sample-weighted mean of
observed fills - now supplies the expectation, the size cap keeps using the worst value,
and the two are tested separately so they cannot be confused again. The corrected table is
above; the number it replaced is in this paragraph so a reader can see what the mistake
looked like.

## Sentiment, end to end

`news --file` and `run --news-url http://127.0.0.1:8010/bad.xml --news-interval 10`
against a local feed of four negative headlines:

- 8 polls, 32 headlines parsed, 4 kept, 28 dropped as duplicates, 0 failures
- 7 entries halved to ×0.50 at an aggregate score of −0.38 (`sentiment_sizing` events)
- the multiplier floor is 0.5 and the ceiling is 1.0: good news never enlarges an order

## MLflow live tracking, end to end

A real tracking server was started in the sandbox and a real paper session streamed into
it - no mocks on either side:

```
mlflow server --backend-store-uri sqlite:////tmp/mlflowdb/mlflow.db \
              --default-artifact-root /tmp/mlflowart --host 127.0.0.1 --port 5055
python -m tradebot run --minutes 1 --mlflow-server http://127.0.0.1:5055 --mlflow-interval 15
python -m tradebot experiments --read-server http://127.0.0.1:5055
```

- **41 points** in one minute at a 15-second interval: equity, cash, realised and
  unrealised P&L, fees, trades closed, signals, vetoes, fills, kill level
- the run is `FINISHED` at the end (the tracker terminates it), with the final session
  snapshot logged after the loop stops: equity 1,002.53, 5 trades, 1,032 signals,
  1,027 vetoes, 12 fills, win rate 0.40, kill level 0
- `experiments --read-server` reads the same run back with its params (`mode=paper`,
  `feed=synthetic`) and tags (`kind=live_session`)
- **a dead server costs three seconds, not a session.** MLflow's HTTP client retries for
  minutes; before adding the TCP pre-check, `start()` against `http://127.0.0.1:1` blocked
  for **246 s** in the test suite. With the pre-check it fails in about a second, sets
  `disabled`, reports `cannot reach 127.0.0.1:1`, and the bot trades on
- 14 new tests (12 unit against a recording fake client, 2 integration against a real
  SQLite-backed store), including the optional-dependency path: a host without MLflow
  imports, keeps running, and says why tracking is off

## Learning from its own trades

`tradebot learn` reads the closed positions the engine wrote, labels each one by net R
(P&L divided by the risk that was on the table, fees included), and runs a purged,
walk-forward gate over them. It writes a card only if the gate beats *taking every trade*
by 10% in every window, with AUC above 0.55 and the 2x-cost rerun still positive.

**The bot's own paper ledger (a live session):**

```
tradebot learn
ledger: 92 closed trades, 2026-11-04 -> 2026-11-12
  win rate 47.8%, mean +0.24R, median -0.55R, total +21.9R, fees ate 25% of gross
purged walk-forward over the ledger, 2 windows (indicative only: below the sample floor)
  window              train test    AUC     all   gated      2x    lift
  11-08->11-09           43   23  0.258  -0.069  -0.925  -1.020 -1231%
  11-09->11-12           68   23  0.158  -0.094  -0.442  -0.548  -368%
verdict: NEED_MORE_DATA
```

An AUC of 0.16-0.26 is **worse than a coin flip** - the gate ranks winners below losers -
and its "gated" expectancy is far worse than simply taking every trade. On 43-68 training
rows a 13-feature logistic model fits noise and generalises backwards. This is the single
best argument for the 200-trade floor: had the floor been 50, this card would have been
written, installed and would have made a losing strategy lose faster.

**A persisted 20-day backtest (101 trades, stopped at the timeout):**

```
tradebot backtest --days 20 --persist /tmp/backtest.db
tradebot learn --db /tmp/backtest.db
  window              train test    AUC     all   gated      2x    lift
  01-07->01-09           49   25  0.480  -0.037  -0.027  -0.137   +28%
  01-09->01-11           74   26  0.429  -0.331  -0.363  -0.487   -10%
verdict: NEED_MORE_DATA   (101 trades, 200 required)
```

Note what the "+28%" window is worth: lift on a negative base, with AUC 0.48. Nothing.

**The machinery's positive path, on a constructed ledger** (300 trades, outcome planted
so that entry-time ATR predicts the result - a fixture, not a result):

| ledger | windows | AUC | gated R | 2x R | verdict |
| --- | --- | --- | --- | --- | --- |
| planted edge | 3 | 1.000 | +1.000 | +0.950 | **PROMOTABLE** -> card written |
| pure noise | 3 | 0.500 | -0.013 | -0.063 | **NO_EDGE**, no card |

A card written from the first was installed with `run --ledger-gate` and refused the
low-ATR setups in the engine's own decision path; the second writes nothing and says why.

**Every attempt is a trial.** `learn` writes a `ledger_gate` row into the `experiments`
table whatever the verdict says, so running it twenty times and keeping the best card would
show up in the log the multiple-testing report reads:

```
  2026-11-03T19:17:12  ledger_gate  ledger   ledger-20261103T191712  trades=92, win_rate=0.413, mean_r=0.0524
```

**A card expires.** `run --ledger-gate` loads it with `live_guards.go_nogo_max_age_days`
(default 14) and a card past that age is inert: it vetoes nothing, prints why on stderr, and
says the same in every verdict reason. A card is a statement about a regime, and a stale one
keeps refusing trades with confident-looking reasons long after the market that produced it
is gone - the failure mode is identical to a real one, which is why the age check is not a
formality.

**What this does not do:** it does not retrain a strategy, does not change position size
(the risk engine owns that), and cannot add a trade. The only thing a ledger card may do is
refuse an entry, which is the same veto-only contract as the meta-label gate.

## Replaying the archive, end to end

The archive was write-only for a while: `backfill` recorded Parquet, and no research
command could read it. That is now closed, and the failures found while closing it are
worth recording because each one produced a plausible-looking wrong answer.

| What was wrong | What it looked like | Fix |
| --- | --- | --- |
| Sim clock hard-coded to 2024-01-01 | a 2026 archive replayed 0 trades, gates FAIL `trade_count` | start on the archive's first bar, clip the window to its last |
| Replay emitted bars only | 54 signals, 24 orders, **0 fills**, 0 trades | model a top-of-book from each bar close; print that caveat |
| Demo fetcher priced from the absolute epoch minute | demo prices at `exp(598) ≈ 1e259` | a 30-day continuous cycle, so 2024 and 2031 look alike |
| A NaN stop reached `save_signal` | `decimal.InvalidOperation` killed the run | refuse the signal, log `signal_rejected`, keep the session |

Evidence from three days of the offline demo tape (43,200 1m bars per symbol, five
symbols, real pagination, invented prices):

```
feeds  book modelled ...  21591 bars, 21591 books, 54 signals, 24 orders, 24 fills, 8 closed
closed trades: 8 | win rate 1.000 | fees 3.00 | end equity 1020.58
FAIL  out_of_sample_profit_factor  PF 0.00 >= 1.3
PASS  sharpe                       sharpe 16.03 >= 1.0
PASS  max_drawdown                 max DD -1.11% <= 15%
FAIL  trade_count                  8 trades >= 200
verdict: NOT PROMOTABLE
```

A 100% win rate and a Sharpe of 16 on a demo tape are a property of the tape, not of the
strategies, which is exactly why the gates are not read from a synthetic run. The number
that matters is that the replay now moves real orders through the real engine: 24 orders,
24 fills, 8 closed trades with fees. `walk-forward`, `sensitivity`, `robustness` and
`signals` were also run on `--feed archive` and produced results rather than tracebacks
(`signals`: nothing survived the screen, baseline promoted - the honest answer for a
4-bar horizon against 10 bps a side).

## What is not measured here, and why

Live order placement, a WebSocket session, a real backfill, Telegram's API and FinBERT
weights all need network egress or credentials this sandbox does not have. A replay's
depth is modelled, not measured: every fill in the archive results above happened against
a book built from the bar close. MLflow live
tracking is *not* on this list any more: a tracking server runs locally, so it was verified
rather than deferred. Each is listed
with its next step in `ROADMAP.md` → "Not built". The live ccxt adapter's logic is covered
by 27 tests through a fake exchange, but no test here can prove what Binance will answer.

## Entry-blocker health visibility

Engine health output, human-readable health CLI and component Health API now carry read-only point-in-time entry-blocker reasons separately from component scores. A HEALTHY score is not entry authorization; local and durable holds remain authoritative. Failed blocker reads propagate instead of returning an empty/safe result. Existing health-check side effects are unchanged; the new diagnostic performs no release/reset. Two engine integration tests prove a healthy component score can coexist with a local hold and that durable observation faults remain latched. Full suite **1487 passed, 2 skipped**, Ruff/mypy/diff clean. Preflight/alert/promotion coverage and authenticated recovery remain unfinished; this is visibility, not verified venue reconciliation or deployment approval.

## Specific preflight blocker reasons

Live guard kill-switch preflight now names point-in-time blocker reasons, requires both the ordinary entry check and no observed blockers, and says only “this gate passed” rather than “entry permitted.” Startup inspection explicitly excludes other-process local holds and is not live authorization. No reset/recovery path or relaxed guard added. Two cases cover durable observation-fault refusal/preservation and empty-blocker wording. Initial full-suite run exposed a demo-backfill wall-clock boundary test failure (1488 passed, one failed); pinned that fixture's CLI endpoint to a closed historical midnight rather than moving current time. Production backfill unchanged. Revalidation: **1489 passed, 2 skipped**, Ruff/mypy/diff clean. Full alert/promotion coverage, venue acceptance and authenticated recovery remain open.

## Change-only entry-blocker audit and notifier

Health sampling now audits first-observed held state and changed blocker sets, and submits diagnostic messages to the configured notifier. Unchanged samples and initial empty state do not spam. Disappearing reasons are INFO observations with entry_authorized=false, not resume approval. Dedupe is process-local; restart reports an existing hold again. Audit persistence failure propagates before marking observed; notifier failure records only exception class (not potentially sensitive transport details), leaves holds intact and does not retry the same unchanged set itself. Transport-level retries/delivery remain the notifier's responsibility; this is neither durable exactly-once delivery nor independent external receipt evidence. Three integration tests cover changes/no-spam, transport failure/hold preservation and empty-state nonauthorization. Full suite **1492 passed, 2 skipped**, Ruff/mypy/diff clean. Promotion coverage, verified external alert delivery and authenticated recovery remain open.

## Half-open synthetic backfill boundaries

Synthetic page source now rounds start/end up to the bar grid: eligible candle opens follow [since, until), including unaligned historical endpoints. Previously flooring the end omitted the final eligible open, and flooring the start could return an earlier open. Shared grid alignment now uses integer microseconds rather than truncating fractional timestamps. Backfill still independently refuses unclosed candles; demo prices remain synthetic, never recorded market evidence. Four tests cover second/microsecond offsets, aligned exclusive end, and complete unaligned historical backfill. Full suite **1496 passed, 2 skipped**, Ruff/mypy/diff clean. Snapshot Git metadata restored only after verifying every tracked remote blob matches workspace contents; dev environment restored. No OOS or venue acceptance claim.

## Backfill exhaustion is not completeness

Removed the completion shortcut for empty/unclosed-only terminal pages. Completion now requires exact expected closed-bar count, no gaps, no stuck cursor and no fetch error. Missing leading/trailing/all/interior bars cannot become complete merely because the source is exhausted. A genuinely zero-closed-bar request may complete with no invented candles. Five new cases cover these conditions. Full suite **1501 passed, 2 skipped**, Ruff/mypy/diff clean. Count/gap checks remain structural, not authenticated venue provenance or OHLC correctness. Existing previously persisted complete resume records are not revalidated by this change; archive reinspection remains necessary. Snapshot Git metadata repaired only after verifying all remote tracked blobs; preview runtime restored.

## Backfill resume source binding

Resume records now bind schema version, source kind, resolved archive root, and demo seed or exchange/testnet settings before skipping any completed chunk. Mismatched, legacy unbound, corrupt and oversized (>4MiB) state refuses before creating a source fetcher or rewriting state. Existing files are preserved; a separate state/archive is needed for a different source, and legacy records require reinspection rather than silent blessing. Five cases exercise changed seed/source/root and legacy/corrupt refusal; ordinary same-source resume remains tested. Full suite **1506 passed, 2 skipped**, Ruff/mypy/diff clean. Identity is unauthenticated local metadata, not verification of actual archive bytes, venue provenance, config/runtime identity or concurrent-writer safety. Historical chunk contents still require independent reinspection; using a fresh state with a previously mixed archive cannot make it trustworthy.

## Exact-window resume identity (post-PR8 continuation)

On branch arena/48c34508-delhi-aqi, resume chunk keys now use exact ISO timestamps rather than dates alone. Skips additionally require actual boolean complete plus matching chunk bounds, symbol and timeframe. Short intraday completion cannot silently certify a longer same-day request. Legacy date-only entries are not reused and cause refetch, not deletion or automatic validation. Two tests cover intraday extension/exact repeat and mismatched stored bounds. Full suite **1508 passed, 2 skipped**, Ruff/mypy/diff clean. This remains local metadata integrity, not archive-byte validation or venue provenance; remaining work continues in REMAINING_WORK.md.

## Backfill candle structure and conflicting duplicates

Backfill validates every received page before accepting its rows: requested symbol/timeframe, aware grid-aligned timestamps, finite positive Decimal prices, OHLC ordering and finite nonnegative Decimal volume. Invalid pages record an error and cannot complete. Duplicate timestamps with different candle contents now record a conflict rather than silently choosing the first and declaring complete; identical overlaps remain deduplicated normally. Eleven new cases cover malformed identities/times/OHLCV and conflicting duplicates. Full suite **1519 passed, 2 skipped**, Ruff/mypy/diff clean. Earlier valid pages (or accepted prefix before a duplicate conflict) may remain as explicitly incomplete partial history, not a certified chunk. This does not authenticate venue data, revalidate already-skipped saved chunks or prevent concurrent archive writers. Snapshot metadata was restored only after comparing all remote tracked blobs; runtime restored.

## Atomic bounded resume metadata replacement

Backfill resume publication now serializes strict JSON (NaN refused), checks the4MiB byte cap before touching disk, writes a same-directory unique temporary file, flushes/fsyncs it, closes it and atomically replaces the destination. Failed serialization, fsync or replacement preserves prior destination bytes and cleans the temporary file on handled failure. Five tests cover replacement success and four failure modes. Full suite **1524 passed, 2 skipped**, Ruff/mypy108files/diff clean. This does not provide concurrent-writer exclusion, archive/metadata transactionality, directory fsync/power-loss durability or verified Windows/filesystem acceptance. Abrupt process death before cleanup may leave a hidden temporary file. Archive validation and venue provenance remain open.

## Parameterized archive filters

Candle symbol/timeframe and spread-stat symbol predicates now use bound query parameters rather than SQL interpolation. Empty strings are literal filters, not omitted predicates. Candle limit is an actual integer1..5000000, rejecting booleans, fractional/text values and oversized/unbounded requests before query execution. Nine tests cover quoted/SQL-like/empty filters and invalid limits. Full suite **1533 passed, 2 skipped**, Ruff/mypy/diff clean. The explicit Archive.query SQL interface remains trusted-code SQL, not a sandbox; per-query limits do not certify full-history coverage or bound all DuckDB file-scan resources. Venue/archive provenance and stale cache invalidation remain open.

## Fresh independent archive reader inputs

Removed read_candles process-wide path/settings-only cache, which hid archive appends/replacements and shared mutable result containers across callers. Each call now queries current files and constructs independent containers; strict limit validation runs at entry. Replaced cache-identity test with caller-mutation isolation and added append/replacement regression tests. Full suite **1535 passed, 2 skipped**, Ruff/mypy/diff clean. Fresh reads may increase repeated walk-forward I/O; no latency improvement claimed. Reads are not an atomic multisymbol snapshot under concurrent writes, and fresh input is not authenticated or complete OOS provenance. Any future cache requires explicit bounded immutable snapshot identity rather than path-only reuse.

## Position row identity: first execution-recovery increment

Position objects now bind to the existing SQLite row ID after save/load, without destructive schema migration. Updates refuse a different opening timestamp or a mismatched bound row ID. Previously persisted objects cannot be reinserted after close. Close operations honor bound IDs, preventing stale same-timestamp/symbol/strategy objects from closing a newer lifecycle. Three tests cover reload/reinsertion, reopened-symbol stale update and same-timestamp ABA close/update. Full suite **1538 passed, 2 skipped**, Ruff/mypy/diff clean. Compatibility: unbound manually constructed objects still use legacy symbol/strategy/open-time matching; symbol-only mutations, ledger identity propagation and authenticated cross-database/venue identities remain unfinished. SQLite row IDs are local identities, not globally unique venue IDs. This is not complete crash-safe fill replay or reconciliation.

## Identity-bound engine trailing stops

Engine trailing-stop persistence now supplies the saved position row ID and refuses missing local identity with a local entry hold. Store ratchets optionally validate strict positive integer expected identity inside the transaction before even returning a no-op result; mismatched replacement lifecycles cannot be mutated. Tightening audit records include the actual local row ID. Six cases cover replacement-lifecycle refusal with no state/audit mutation, matching-ID success and malformed IDs. Full suite **1544 passed, 2 skipped**, Ruff/mypy/diff clean. Legacy direct callers may omit identity for compatibility; not all mutation paths are identity-bound yet. This is local lifecycle integrity, not venue protection verification or complete fill recovery.

## Pre-fill bound lifecycle check

Before applying a fill to an existing in-memory position, engine now requires that its strict positive local row ID, symbol, strategy and opening time identify a persisted open lifecycle. Missing/stale identity or read error latches the local entry hold and propagates before ledger fill mutation. Unit test covers unbound/closed/replaced IDs; engine integration test proves stale SELL never reaches ledger.on_fill and leaves cash/quantity unchanged while blocking entries. Full suite **1545 passed, 2 skipped** before the additional integration case; then health integration module **38 passed** including that new case. Ruff/mypy clean. The check is not atomic across ledger/database, does not detect old orders targeting a newly loaded valid lifecycle, and does not complete durable fill replay. Existing pending-fill hold remains essential; no release added.

## Identity check before exit venue side effects

Engine exits now validate fraction as finite Decimal in(0,1] and require the expected persisted open position lifecycle before setting exit dedupe state, canceling protection or submitting SELL. Identity/read failure latches local entry hold. Exit audit includes local position ID. Six integration cases cover stale position refusal without cancellation/submission/state mutation and malformed fractions. Initial full run found a healer fixture injecting an unpersisted position; fixture now saves its lifecycle as the real path does, rather than weakening the guard. Revalidated full suite **1552 passed, 2 skipped**, Ruff/mypy clean. Prechecks are not atomic with venue execution, do not fence cross-process races, and do not yet bind every submitted order/late fill to the originating position. Recovery remains incomplete.

## Exit-order local lifecycle binding

Engine exit submission passes local position ID; order manager persists client-order-to-position binding before placement (including synchronous paper callbacks). Existing bindings refuse reuse rather than overwrite. SELL callbacks with a present malformed/mismatched binding, missing current position, or binding-read failure latch local entry hold before ledger mutation. Late-fill integration test verifies old lifecycle binding cannot reduce a valid replacement; binding retained for investigation. Full suite **1553 passed, 2 skipped**, then added reuse refusal and revalidated health/execution **138 passed**; Ruff/mypy clean. Legacy/unbound exits and protective orders remain compatible/unbound; local binding is not venue proof. Binding check/write is not atomic across concurrent managers and must be replaced with transactional one-use insertion; restart client-ID collision refuses rather than silently rebinds. No automatic replay/release or complete crash transaction supplied.

## Transactional insert-only exit bindings

Replaced exit binding check-then-overwrite with a store transaction checking matching open row identity/symbol/strategy and inserting the binding only if absent. Conflicting existing keys refuse including identical retries, preserving original evidence. Two tests cover two-connection concurrent claims (exactly one succeeds), repeated claim refusal, wrong-symbol refusal and closed lifecycle refusal without new records. Full suite **1555 passed, 2 skipped**, Ruff/mypy/diff clean. Transaction protects binding creation, not the subsequent network call or a lifecycle that closes after commit. Restart client-ID collisions refuse; durable global order sequencing, protective/legacy order coverage, fill replay and independent venue reconciliation remain open. No recovery release added.

## Durable exit-intent namespace and sequence

Order manager no longer resets exit intent numbering on construction. A transaction allocates a counter under a persisted random namespace before request creation; new exits get distinct client-ID inputs across restart/concurrent managers, while placement retries retain the same request ID. Invalid/corrupt/exhausted sequence refuses without resetting. Seven cases cover reopen continuity, two-store40-intent uniqueness and malformed states. Full suite **1562 passed, 2 skipped**, Ruff/mypy/diff clean. Sequence is local DB identity, not distributed uniqueness under copied/restored database branches; rollback/fork recovery still requires reconciliation. Allocated-but-unused gaps are intentional. Durable intent allocation is not exactly-once execution, duplicate economic-intent prevention, authenticated replay or late protective-fill coverage.

## Protective-order lifecycle binding

Nonpaper protection validates the saved position before any placement, latching local entry hold on stale/missing/read-failed identity. Each protective request now receives a durable namespaced intent tag and an insert-only position binding before adapter placement, enabling existing SELL callback checks to reject mismatched lifecycles. Two isolated engine tests prove binding exists during placement, separate requests get distinct identities, and stale protection never reaches venue. Full suite **1564 passed, 2 skipped**, Ruff/mypy/diff clean. Mock placement tests are not exchange acceptance. This does not reconcile/cancel prior protection when replacing it; repeated ensure calls can leave multiple outstanding stops, which remains a critical open quantity/cancellation problem. Bindings cover newly created protection, not legacy orders, and do not supply ambiguous-submission reconciliation or atomic fill replay. Live use remains unaccepted.

## Refuse stacked protection and unconfirmed cancel-then-sell

Repeated nonpaper protection with an existing stop ID now holds entries/refuses instead of placing another stop; automatic replacement remains unavailable. Ordinary exits require cancellation return exactly True before clearing/persisting stop identity or submitting SELL. After cancellation, recheck open lifecycle and same ledger object and recalculate quantity because cancellation may deliver final fills. Failures retain local hold and clear exit-dedupe state. Four new confirmation cases (false/null/numeric/text) prove no SELL and preserved stop reference; updated protection test proves second placement is refused. Full suite **1568 passed, 2 skipped**, Ruff/mypy/diff clean. No independent venue proof supplied; quantity reconciliation, durable cancellation recovery, startup detection of orphan stops, atomicity and authenticated release remain open. Local holds are process-local, pending-fill/adapter durable faults remain essential across restart.

## Durable protection-uncertainty hold

Refused replacement of existing protection and failed/unconfirmed cancellation/post-cancel ambiguity now persist the existing first-fault execution-observation marker after latching local hold. Ordinary kill-switch checks therefore refuse entries after a fresh switch construction rather than losing the restriction with process-local state. If marker persistence fails, local hold is already set and error propagates; no stop reference is silently cleared on unconfirmed cancellation. Extended four confirmation tests to prove durable marker/fresh-switch refusal; new injected persistence-failure case proves local hold remains. Full suite **1569 passed, 2 skipped**, Ruff/mypy/diff clean. Marker is coarse first-fault evidence, not complete cancellation history or recovery authority. A crash during cancellation before fault handling is still an unresolved durable-intent gap; authenticated reconciliation/release remains unfinished.

## Pre-call protective cancellation journal

Ordinary exit records a unique cancellation attempt (order/local position IDs) before invoking cancellation. Pending markers block ordinary entry checks, appear in blocker diagnostics/recovery counts, and participate in transactional reset refusal. Normal path acknowledges only its own attempt after exact cancellation confirmation, lifecycle/ledger checks, position persistence and remaining-quantity check. Exceptions/crash leave marker; unrelated attempts cannot be cleared by that acknowledgement. Restart/attempt-isolation test added. Full suite **1570 passed, 2 skipped**, Ruff/mypy/diff clean. Acknowledgement is an internal normal-path method, not authenticated recovery; privileged Python/SQL remains outside that boundary. Journal does not contain authoritative venue fill evidence or atomic network/accounting state. Crash after acknowledgement but before exit submission and authenticated orphan recovery remain open; pending fills/fault holds remain essential.

## Retain cancellation evidence through replacement exit submission

Cancellation attempt no longer acknowledges between confirmed cancellation and exit submission. It remains an entry blocker during submission and is acknowledged only when submission returns an order; None/rejection, exception or interruption retains the journal, and handled failures latch local hold/clear exit dedupe. Three engine cases assert journal exists inside cancellation and submit callbacks, rejected/exception paths retain holds, accepted-return path clears its own attempt, and confirmed removed stop is persisted. Full suite **1573 passed, 2 skipped**, Ruff/mypy/diff clean. Returned order is not completed fill or independent venue proof; open/rejected returned-order status validation and crash after acknowledgement but before durable fill/accounting remain unfinished. Mock test demonstrates ordering/refusal, not actual venue execution or authenticated recovery.

## Replacement exit acknowledgement validation

Cancel-to-exit handoff now requires an Order with matching symbol/strategy, SELL market type, actual reduce_only=True, accepted status, finite positive quantity no greater than requested, finite bounded fills, fully filled quantity for FILLED status, and matching persisted position binding before cancellation acknowledgement clears. Rejected/mismatched acknowledgement retains cancellation marker/local hold. Extended handoff test with rejected status and wrong symbol; accepted mock now creates a proper bound Order. Full suite **1575 passed, 2 skipped**, Ruff/mypy/diff clean. Validation scopes to cancellation handoff, not every adapter-return path. SUBMITTED/PARTIALLY_FILLED orders remain unresolved exposure, not fill completion or independent venue proof; order-status type/coercion, venue identities, late corrections and accounting recovery still need broader validation.

## Strict cancel-handoff status and quantity consistency

Replacement exit acknowledgement now requires actual OrderStatus enum (not an equal plain string), quantity equal to the expected lot-rounded request, zero fills for SUBMITTED, strict partial quantity for PARTIALLY_FILLED and full quantity for FILLED. Six added adversarial handoff cases exercise text status, zero/full partials, filled submitted, empty filled and silently undersized exit. All retain cancellation evidence/hold. Full suite **1581 passed, 2 skipped**, Ruff/mypy/diff clean. These checks scope to the cancel-to-exit handoff, not every placement path, and do not authenticate actual venue fills or prove resolved exposure. Remaining durable accounting/reconciliation/recovery tasks are unchanged.

## Protective acknowledgement validation and ambiguity refusal

New protective placement must return matching client/symbol/strategy, SELL STOP_MARKET, actual reduce_only, SUBMITTED enum status, exact finite requested quantity/stop and zero finite fills before recording stop ID. Invalid/missing/exceptional placement now latches local/durable observation fault and propagates rather than blindly submitting another SELL while an unknown stop may exist. Four cases cover wrong client, rejected status, wrong quantity and placement exception; none claims protection or calls blind flatten. Full suite **1585 passed, 2 skipped**, Ruff/mypy/diff clean. Deliberately refusing uncertain flatten does not make exposure safe: positions may remain unprotected until independently reconciled/operator-managed. Immediate/partial protective fills are conservatively refused as unverified; authoritative callback/reconciliation support and durable pre-protection submission journal remain open. Not live-ready.

## Engine-stage protective submission journal

Protection now reserves an engine:protective-stop submission intent after lifecycle binding and before adapter placement, retaining requested local identity/quantity/stop. Existing adapter venue-response fencing remains separate. Engine intent acknowledges only after validated acknowledgement, persisted order and position stop reference. Exceptions, malformed response or local persistence failure retain pending intent and fault/entry holds. Tests assert pending state inside placement, success completion and ambiguity retention; added save-failure injection after full run. Full suite **1585 passed, 2 skipped**, then health integration **68 passed** including new save-failure case; Ruff/mypy clean. This closes an engine response-to-local-save visibility gap, not venue proof or an atomic multi-table/network transaction. Prefix is a logical engine stage, not an exchange name. Authenticated reconciliation/recovery and authoritative fill accounting remain open.

## Ledger fill structural boundary

Ledger.on_fill validates actual Side enum, nonempty order/symbol/strategy, aware timestamp, finite positive Decimal price/quantity and finite nonnegative Decimal fee before BUY/SELL mutation. Thirty adversarial cases cover both sides and assert full ledger equality after refusal (cash, positions and accounting aggregates unchanged). Initial test run found duplicate keyword in two fixtures; corrected fixture merging and reran full suite: **1616 passed, 2 skipped**, Ruff/mypy clean. Negative fees/rebates are unsupported and explicitly refused rather than guessed. This is input validation, not finite derived-arithmetic guarantees, idempotent venue fill identity or a durable multi-state fill transaction. Engine unresolved-fill hold remains necessary.

## Opening-plan validation before ledger mutation

New-position BUY fills require EntryPlan identity matching the fill, finite positive Decimal stop/target with stop<target, finite nonnegative Decimal ATR, and actual nonnegative integer bars_held. Validation precedes cash/fees/position mutation. Thirteen cases prove malformed/mismatched plans preserve full ledger equality. Full suite **1629 passed, 2 skipped**, Ruff/mypy/diff clean. Fill price is not forced between stop/target because genuine gap/slippage fills may cross intended levels and still require accurate accounting; strategy/risk admission is separate. Existing-position adds retain original plan state. Input checks do not supply derived arithmetic exception atomicity, deduplicated venue fills or durable replay.

## Exception-safe in-memory fill application

Ledger fill application snapshots only affected position, five changed financial totals and closed-trade list length. On handled exceptions it restores totals, removes appended closes and restores original position fields/object identity; no whole-history copy required. Derived Decimal position/accounting fields must remain finite even when Decimal overflow trapping is disabled. Three tests inject errors after BUY/SELL mutations (including full close removal) and nontrapping overflow on a new BUY, proving state equality and preserved original position reference. Full suite **1632 passed, 2 skipped**, Ruff/mypy/diff clean. This is synchronous in-memory exception rollback, not thread safety, process-kill durability, venue-fill deduplication or atomic SQLite/ledger/risk persistence. External adapter execution cannot be undone; unresolved-fill recovery is still required.

## Pending callback payload check before accounting

Engine now verifies pending callback ID and stored payload match the fill before order persistence/ledger fill mutation. Missing/altered/corrupt record or read failure latches local entry hold and propagates. Final add_fill transactional check remains in place; early check cannot substitute for commit-time verification. Three engine cases prove no ledger mutation on missing/changed/corrupt pending records. Full suite **1635 passed, 2 skipped**, Ruff/mypy/diff clean. Local callback journal identity is not authoritative unique venue-trade identity; separate callbacks for the same venue fill can still duplicate economic application. Check-to-use concurrency, persisted position/risk/fill atomicity and crash recovery remain open. Measurement/stats before this boundary are nonfinancial diagnostics, not exactly-once accounting.

## One-use pending callback claims

Engine replaces pre-mutation read-only check with transactional payload verification plus insert-only fill_processing claim. A duplicate worker/retry cannot enter ledger application for the same pending callback ID. Claim remains after failure/crash (no automatic retry); pending callback continues blocking entries until authenticated recovery is built. Two-store concurrent claim test proves one winner, reopened DB refuses replay, and changed payload cannot consume the valid callback claim. Full suite **1637 passed, 2 skipped**, Ruff/mypy/diff clean. Claims remain retained even after successful recording; retention/compaction policy is unfinished. This deduplicates a local callback ID only, not identical economic fills assigned different callback IDs. Raw Store.add_fill legacy path is not required to claim; engine path is. Transaction-wide fill/position/risk accounting and authenticated recovery remain open.

## Commit-time callback claim enforcement and cleanup

OrderManager recording with pending ID now requests claim-required Store.add_fill mode. Same fill transaction validates pending payload and matching processing claim, inserts fill/event and deletes pending/processing markers together. Missing/changed claim refuses without removing evidence; consumed callback cannot re-claim or record again. Two tests prove successful cleanup/replay refusal and tampered-claim preservation. Full suite **1639 passed, 2 skipped**, Ruff/mypy/diff clean. Earlier retained successful processing claims are not automatically migrated/removed. Explicit legacy raw Store.add_fill calls may still omit require_claim for compatibility; this mode is not authenticated recovery. Position/risk persistence still precedes this transaction, so full cross-state crash atomicity and authoritative venue deduplication remain open.

## Unified fail-closed fill failure boundary

Engine fill application wrapper now latches local entry hold on every handled application exception, retains unresolved callback/claim, best-effort audits failure type and rethrows the original error. Ledger ValueError no longer silently returns as if dispatch completed. Audit-write failure is suppressed only after local hold is latched; no automatic retry/replay added. Three injected ledger ValueError/ArithmeticError/OSError cases verify pending/processing retention, no recorded fill and structured failure audit. Existing ledger-error test updated to require propagated failure. Full suite **1642 passed, 2 skipped**, Ruff/mypy/diff clean. No global rollback of already committed position/risk side effects is attempted; pending evidence indicates uncertain partial state and requires reconciliation. Process-kill/durable atomicity and authoritative venue trade identities remain open.

## Read-only pending callback claim visibility

Pending-fill inspector now includes processing_claimed and safe_to_replay=false per callback, joining claim state in the same read transaction. Claim bytes differing from journal bytes refuse inspection rather than representing a valid processing state. Snapshot count/byte caps include both pending and processing records. Regression covers unclaimed/claimed distinction, no mutation and mismatch refusal. Full suite **1643 passed, 2 skipped**, Ruff/mypy/diff clean. Claimed does not prove how much accounting committed; unclaimed does not authorize replay. Orphan historical processing markers without pending rows count against bounds but are not enumerated by this pending-only view. No recovery/clear authority or venue reconciliation added.

## Orphan callback processing claims fail closed

Pending-fill entry check now includes processing markers even without matching pending callbacks; transactional reset guard includes them and recovery status exposes processing_fill_claims. Read-only inspector refuses orphan claims explicitly instead of returning a clean zero-pending snapshot. Two cases cover read-only refusal/count visibility and reopened-store entry blocking. Full suite **1645 passed, 2 skipped**, Ruff/mypy/diff clean. Older successful processing claims retained before cleanup implementation are intentionally not assumed safe: they may now block and require independent inspection. No deletion/migration/release path added; ordinary newly completed claimed fills remove both markers transactionally. Orphan presence indicates uncertainty, not proof of a particular missed/doubled execution.

## Refuse same-quantity cumulative notional corrections

CCXT cumulative observation parsing and fill emission now refuse changed/invalid cumulative notional at an already-delivered positive quantity rather than silently ignoring delta=0. No zero-quantity adjustment or invented correction fill is emitted; first-fault observation hold requires reconciliation. Four emission cases cover higher/lower/NaN/zero average with unchanged quantity and unchanged callback watermarks. Full suite **1649 passed, 2 skipped**, Ruff/mypy clean. Exact Decimal notional comparison is deliberately conservative and may hold on venue rounding corrections; authoritative paginated trade identity/fees and correction accounting remain unfinished. Terminal orders not re-polled cannot discover later venue corrections; this detects observed corrections, not complete history coverage.

## Unknown venue status refusal

CCXT status conversion no longer maps missing/unknown/nonstring statuses to SUBMITTED. Status is parsed within observation validation before cached order mutation; invalid response latches observation fault through the existing fail-closed handler. Seven cases cover null/empty/unknown/boolean/numeric/object/list statuses, asserting unchanged cached order and blocked entries. Full suite **1656 passed, 2 skipped**, Ruff/mypy/diff clean. Supported status names retain existing mapping; this does not prove status/quantity consistency for every venue or authenticate order/trade identities. Venue-specific semantics and independent reconciliation remain unaccepted.

## Observed order identity cross-checks

CCXT observation validation checks dictionary shape and present nonnull clientOrderId/symbol/side against tracked request, plus nonboolean string/integer exchange ID against existing venue order ID. Mismatch refuses before cached status/quantity/fee mutation and latches observation fault. Seven regression cases cover wrong/malformed venue IDs and wrong client/symbol/side. Full suite **1663 passed, 2 skipped**, Ruff/mypy/diff clean. Optional absent/null fields remain tolerated because venue schemas vary; this is a consistency check, not authenticated complete identity provenance. Creation-stage venue identity is still initialized from the response, and missing-field/venue-specific acceptance plus authoritative trade history/reconciliation remain open.

## Creation-stage venue order identity validation

CCXT create response must contain nonblank string or nonnegative integer venue ID before caching an order. Null/blank/boolean/container/negative/fractional IDs refuse with observation fault and retained submission intent after the single network call; malformed identities are not stringified into usable cached orders. Eight new cases cover these inputs. Existing null-create fixture updated for earlier identity refusal/no-cache behavior. Full suite **1671 passed, 2 skipped**, Ruff/mypy/diff clean. A syntactically usable ID is not independently authenticated or sufficient for recovery; missing response now explicitly requires client-identity reconciliation instead of cached pseudo-order reuse. Venue trades/fees/pagination and atomic fill accounting remain open.

## Venue request numeric boundary

CCXT placement validates actual Side/OrderType, finite positive Decimal quantity and optional prices, required limit/stop prices, and positive lot-rounded quantity before reserving submission identity/network calls. Includes reduce-only path; these labels do not bypass numerical validation. Eleven adversarial requests cover negative/zero/NaN/boolean/sub-lot quantity and malformed/missing price/stop values; no create call or submission marker emitted. Existing missing-limit-price wording preserved. Full suite **1682 passed, 2 skipped**, Ruff/mypy clean. Venue precision/min-notional/protective quantity semantics and float conversion range require further validation; this is not independently verified sell authority or fill reconciliation.

## Finite positive CCXT float transport range

Request Decimal quantity/price/stop must convert to finite positive floats before rounding/submission reservation; rounded quantity/price are checked again so zero tick-rounded limit prices cannot reach the exchange. Seven cases cover positive finite Decimal overflow/underflow and positive sub-tick BUY price rounding to zero, with no create call or pending submission. Full suite **1689 passed, 2 skipped**, Ruff/mypy/diff clean. This guards range, not lossless float precision or exchange-specific serialization/grid acceptance. Protective stop price quantization, actual min-notional and venue-side quantity constraints remain unfinished; no live acceptance claimed.

## No implicit protective trigger rounding

CCXT requests with stop_price must match positive finite venue tick size exactly; off-grid triggers refuse before submission reservation/network rather than silently weaken/alter stop behavior. Four cases cover STOP_MARKET/STOP_LIMIT and two off-grid values with no create call/pending submission. Full suite **1693 passed, 2 skipped**, Ruff/mypy/diff clean. Engine stop planning does not yet choose venue-valid quantized protection, so such plans may conservatively fail/hold instead of place. This is explicit refusal, not complete protective execution acceptance; stop-limit price relationship, minimum order rules, venue serialization precision and reconciliation remain open.

## Explicit venue quantity bound enforcement

CCXT placement validates min/max quantity as finite positive Decimal with ordered bounds and refuses lot-rounded requests outside them, before submission reservation/network. No silent clamping/splitting; callers must handle unsupported exit dust explicitly. Seven cases cover below-min/above-max and malformed/inverted bounds; no exchange order or pending submission created. Full suite **1700 passed, 2 skipped**, Ruff/mypy/diff clean. Bounds originate in current market-rule loader (including defaults) and are not independently verified venue metadata. Maximum amount loading, minimum notional, stop-grid planning and verified dust/protection handling remain unfinished. Quantity bounds do not prove balance ownership or safe reduce-only semantics.

## Load venue maximum and preserve zero fees

Market-rule loading now reads amount.max when supplied and validates finite positive nonboolean value. Missing maximum retains the explicit legacy1000000 fallback, not a verified venue bound. Maker/taker fee metadata preserves explicit zero; missing values use configured Decimal fallback, with finite nonnegative <1 validation and booleans refused. Eight cases cover loaded maximum enforcement/zero fees plus malformed maximum and fee metadata. Full suite **1708 passed, 2 skipped**, Ruff/mypy/diff clean. Negative maker rebates remain unsupported rather than inferred; market fee rates are not actual per-trade fees/currencies. Metadata reload is not yet atomic across symbols, minimum metadata and CCXT precision modes still need validation, and no venue provenance/live acceptance is claimed.

## All-or-nothing market-rule publication

Market rules build a complete candidate dictionary and replace published rules only after every configured symbol validates; later-symbol failures no longer expose mixed old/new snapshots. Minimum quantity/notional metadata now parses explicit values rather than truthiness defaults, rejecting boolean/nonfinite/negative values (quantity must be positive) and inverted quantity bounds. Missing minimums retain documented fallbacks; explicit zero minimum notional remains valid. Seven cases cover later-symbol atomic preservation and malformed minimums. Full suite **1715 passed, 2 skipped**, Ruff/mypy/diff clean. Preserving old rules on reload failure does not establish their freshness; no automatic reload scheduler/entry-health latch or metadata authenticity added. CCXT precision modes and minimum-notional admission remain unfinished.

## Mode-aware CCXT precision parsing

Declared CCXT DECIMAL_PLACES(2) and TICK_SIZE(4) are now interpreted distinctly; integer tick sizes are no longer mistaken for decimal counts. Decimal counts support0..18; malformed/missing/nonfinite precision under declared mode, significant-digit mode and unknown modes refuse rather than invent a fixed step. Fifteen cases exercise correct integer/fractional interpretation and invalid modes/values. Full suite **1730 passed, 2 skipped**, Ruff/mypy/diff clean. Absent precisionMode retains legacy heuristic/default compatibility, explicitly not verified venue precision; significant-digit venues are unsupported. Shared feed precision helper is unchanged. Metadata authenticity/freshness, minimum-notional admission and authoritative execution recovery remain open.

## Venue-grid protective planning without partial coverage

Engine nonpaper protection chooses ceiling-tick of effective long stop (including trailing), never rounds protection downward, and persists the stronger stop before placement. Full position quantity must be lot-grid representable and within venue quantity bounds; otherwise fault/hold instead of silently leaving dust unprotected. Existing protection test now verifies ceiling-grid trigger and persisted strengthened stop. Full suite **1730 passed, 2 skipped**, followed by health integration **75 passed** including added off-grid full-quantity refusal case; Ruff/mypy clean. Raised stop may trigger immediately if market already crossed; no claim of venue placement/fill acceptance. Local stronger-stop write and placement remain separate durable steps; minimum notional, concurrent stop changes, replacement reconciliation and authoritative execution recovery remain open.

## Limit notional, stop-limit consistency and exact reduce-only quantity

Limit/stop-limit admission validates finite nonnegative minimum notional and computes notional from submitted lot-rounded quantity and tick-rounded limit price; below-minimum refuses before intent reservation/network, equality accepted. Supported stop-limit policy requires SELL limit<=trigger and BUY limit>=trigger (equality allowed), checked after rounding. This conservative policy does not implement every venue trigger convention. Reduce-only quantities must already match the lot grid; cached reduce-only identity comparisons also require exact quantity, never hide dust through rounding. Existing protective sizing/L3 tests now use representable quantities and retain their original assertions. Sixteen added cases cover refusal, no submission markers/network, correct rounded notional, valid boundary/relations and cached exact-quantity identity. Full suite **1747 passed, 2 skipped, 2 warnings**; Ruff/mypy clean.

Market and stop-market notional are deliberately not inferred from stop trigger or stale last price: trigger is not execution price. Venue-specific market filters, authenticated fresh reference/average-price rules, dust reconciliation and execution acceptance remain open. This block does not certify live readiness. Reduce-only refusal may leave exposure needing explicit operator/recovery handling; it is not a liquidation guarantee.

## Binance market filters, retained dust plans and private order evidence

Implemented submission-time Binance spot market/stop-market MIN_NOTIONAL/NOTIONAL policy with explicit applicability, matching averaging window, bounded fresh direct avgPrice reference, inclusive min/max and MARKET_LOT_SIZE when supplied. Unsupported/stale/unknown policy refuses before submission reservation; reference retained in submission snapshot. Reduce-only admission failures persist conservative dust plans and execution fault, with exact residual quantities and no writeoff/topup/autoexecution. Engine full-protection quantity failures also retain a plan. Private terminal-order evidence queries order/trades/order, validates economic IDs, cumulative base/quote, fee currency and stable terminal identity; caps refuse. Added read-only order-evidence CLI and adapter audited inspection. See EXECUTION_RECOVERY.md for supported policy and explicit boundaries.

Full suite **1779 passed, 2 skipped, 2 warnings**; Ruff/mypy111 clean; CLI help smoke passed. Offline tests cover market boundaries/reference/malformed metadata, distinct market lot filter, dust conservation/durable hold and incomplete/conflicting private trade evidence. No real venue access or crash-recovery acceptance was performed. Global authoritative reconciliation and atomic recovery application remain unfinished; no holds are automatically cleared and no economic trades are replayed by evidence collection.

## Immutable economic evidence retention

Added separate recovery order/trade tables and a strict transactional evidence registry keyed by venue/mode/explicit nonsecret account scope/symbol/economic ID. Revalidates complete bounded terminal order/trade reports, canonicalizes equivalent decimals and trade order, refuses conflicting economic IDs or immutable order history, and commits batch+audit together. Adapter inspection now requires an account scope and retains through registry; conflicts fault/hold. No fill/position/risk/submission/hold-clear mutation. Nineteen tests cover restart, concurrent connections, conflicting fees/assets/time, cross-order reuse with earlier-insert rollback, audit rollback, namespacing, canonical idempotence, malformed authority/totals and adapter fault latching. Full **1798 passed, 2 skipped, 2 warnings**, Ruff/mypy112 clean. Local account label is not authenticated identity; this evidence deduplication is not accounting deduplication/replay authority or process-kill/power-loss acceptance.

## Bind recovery evidence to private Binance account UID

Private terminal-order collection now brackets order/trade reads with private SPOT account UID reads and refuses missing/invalid/switched identity. Registry requires private UID/source, immutably binds operator aliases transactionally, and keys economic evidence by internal UID namespace so aliases cannot bypass dedup/conflicts. Legacy label-only rows remain untouched and untrusted. Twelve cases cover missing/malformed/type/switched account, duplicate aliases, conflict rollback, restart label reuse, source validation and legacy isolation. Full **1810 passed, 2 skipped, 2 warnings**, Ruff/mypy112 clean. This trusts configured CCXT transport and raw endpoint identity, not signed external attestation; global accounting coverage, actual replay, environment attestation and real testnet acceptance remain open.

## Bounded paginated terminal-order execution history

Replaced single-page history refusal with documented Binance orderId/fromId pagination starting explicitly at zero. Up to10000 trades/11 pages including empty completion page, strictly advancing IDs, size/cursor checks and60-second overall deadline; per-request10-second bounds retained. Terminal base/quote totals and UID/order bracketing remain mandatory. Registry accepts matching multi-page reports atomically. Nine cases cover1000/1001/10000 completion boundaries,10001 refusal, repeated/reversed/oversized/lost later pages and >1000 registry idempotence. Full **1819 passed, 2 skipped, 2 warnings**, Ruff/mypy112 clean. Source contract checked in Binance official GitHub REST API documentation. Coverage is still one terminal order, not global account history or crash-atomic applied accounting; no release/replay authority added.

## Private Binance account inventory

Added bounded private account/openOrders/openOrders/account collection and read-only venue-inventory CLI. Preserves free/locked/total balances and order side/type/status/original/executed/remaining quantity/limit/fixed trigger; canonicalizes order/decimal spelling; stable UID required. Duplicate/malformed/status-inconsistent/trailing/capped inputs refuse; changed balances/orders are explicit nonstable flags. Always denies atomic snapshot/reconciliation/hold-clear authority. Twenty cases cover valid stop details, balance/order/UID changes, canonicalization, invalid inputs and failed later reads. Full **1839 passed, 2 skipped, 2 warnings**, Ruff/mypy113 clean; CLI help smoke passed. No live venue acceptance, protection coverage comparison or historical/global accounting reconciliation claimed.

## Compare private inventory with durable local protection

Added bounded read-only SQLite snapshot comparison and venue-inventory --compare-local integration. Checks local/venue open order identities/amounts, persisted position row lifecycle bindings, unique stop ownership, SELL fixed-stop kind, full remaining quantity and effective trailing trigger. Flags unknown/missing/reused/stale stops/orders, inventory changes, base quantity differences and latest-snapshot quote cash differences/unknown cash. No replay/release authority even when observations match. Twenty cases cover valid read-only snapshot, side/size/price/symbol/type/ID differences, missing/stale bindings, duplicate ownership, balances/unknown cash, missing DB (not created) and trailing stop parity. Full **1859 passed, 2 skipped, 2 warnings**, Ruff/mypy114 clean. Global history/account provenance, cash crash atomicity and actual venue protection acceptance remain unfinished.

## Account/recovery-aware local comparison

Local protection snapshot now includes bounded same-mode private UID bindings, explicit missing/other-account issues, pending fill/processing/submission/cancellation/kill-incident/dust counts and observation fault. Unknown local order statuses refuse. No marker is cleared/adopted and no account scope is auto-bound. Twelve regressions cover all six marker classes, fault preservation, missing/other UID/mode, multiaccount ambiguity and unknown status. Full **1871 passed, 2 skipped, 2 warnings**, Ruff/mypy114 clean. Still diagnostic only: not complete health/release authority, historical/global reconciliation or crash-atomic accounting.

## Asset-denominated economic cash-flow reconstruction

Added bounded exact base/quote/actual-commission-asset movement reconstruction from validated private terminal evidence, consistent UID/mode, canonical repeated-order dedup and cross-order economic ID conflict refusal. Explicit baseline helper flags missing assets, negative projection and unexplained movements without inventing opening holdings. Read-only retained-cashflows CLI reads one UID-bound registry snapshot, checks both order and trade index representations and refuses missing/orphan/conflicting evidence. Adapter audit reports now carry selected mode. Twenty-five tests cover fee currencies/buy/sell/roundtrip, duplicate/corrected/reassigned evidence, account/mode mismatch, baselines/negative/unknown/external deltas and retained snapshot integrity/no-create/no-accounting mutation. Full **1896 passed, 2 skipped, 2 warnings**, Ruff/mypy115 clean. Reconstruction is not global history completeness, authentic baseline or crash-atomic application; no replay/release authority added.

## Bounded private order-history discovery

Added Binance spot private allOrders discovery and order-history CLI using inclusive explicit orderId cursor, strict increasing IDs, row/page/whole-operation bounds and stable UID bracketing. Retains active and terminal order identities/status/side/cumulative quantities/timestamps without merging historical reused client IDs. Invalid/unavailable/negative historical totals, mismatched symbols, cursor errors, status inconsistencies or failed pages refuse partial success. Nineteen cases cover0/1/1000/1001/10000 rows, explicit resume,10001 exhaustion, malformed history/account changes/client reuse and transport refusal. Full **1915 passed, 2 skipped, 2 warnings**, Ruff/mypy116 clean. This discovers one symbol's available retained order history, not global account completeness, per-order trade retention or crash-atomic application.

## Bounded multi-symbol evidence orchestration

Added reconciliation-scan CLI and sequential private inventory/discovery/terminal-trade/movement orchestration with repeated history and closing inventory validation, consistent UID and exact discovery/execution identity/totals. Active orders remain explicit; empty terminal coverage has unknown movements. Whole-scan180-second budget plus10 symbols/1000 orders/100 terminal orders/5000 trades caps; failed or changing symbols refuse entire report without retention/replay. Optional local comparison uses closing inventory. Twenty orchestration cases cover one/two symbols, account/side/total/history/inventory changes, limits, active orders, invalid scopes and second-symbol failure. Full **1935 passed, 2 skipped, 2 warnings**, Ruff/mypy117 clean. Still no global account-history/external-flow coverage, automatic persistence, crash-atomic application or recovery authority.

## Atomic terminal-evidence batch retention

Refactored shared registry insertion into a transaction-owned private helper, retaining existing single-order semantics. Added bounded same-account batch retention with one transaction for account aliases/order/trade inserts and all audits; explicit report-mode contradictions refuse. reconciliation-scan supports opt-in --retain-terminal-evidence with required nonsecret --account-scope; default remains read-only, empty evidence refuses. Ten cases cover restart dedup, malformed later reports, conflicting cross-order identity, UID/mode mismatch, final audit rollback, empty/oversized batch, concurrent stores and preservation of existing evidence/holds after failure. Full **1945 passed, 2 skipped, 2 warnings**, Ruff/mypy117 clean. Only terminal evidence is retained atomically, not applied accounting or completed scan authority. No process-kill/power-loss acceptance or hold release claimed.

## Immutable scan observation receipts

Added bounded canonical-JSON/SHA256 scan receipts committed with terminal evidence/account aliases/audits in one transaction. Validates UID/mode/stable inventory breakdown, start-zero endpoint discovery declarations, terminal identity/coverage/counts, active list and reconstructed asset movements; all global/replay authority flags remain denied. Explicit reconciliation-scan --retain-scan-receipt opt-in; default stays read-only, terminal-only option retained. Fourteen cases cover restart/content dedup, immutable changed observations, malformed authority/count/history/inventory/cursor/movement inputs, final-audit rollback and corrupted receipt-index refusal/hold preservation. Full **1959 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Hashes preserve observations, not authenticated provenance/freshness or global authority. Crash-atomic fill/accounting application and independent recovery approval remain unfinished.

## Read-only scan receipt integrity verification

Added inspect_scan_receipt and scan-receipt CLI: bounded read-only single SQLite snapshot, canonical hash/index/report revalidation, private UID binding and exact referenced order/trade cross-index integrity. No Store migration, missing-file creation, raw private payload output or hold/accounting mutation; selected CLI mode must match receipt. Eleven cases cover success with existing hold preserved, changed hash/index, deleted binding/order/trade, nonexistent DB and malformed digest. Full **1970 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. This verifies local content consistency only, explicitly not provenance, freshness, global reconciliation or recovery authority.

## Harden SQLite transaction completion/failure boundary

Store.transaction now includes COMMIT inside BaseException handling, rolls back active transactions on body/commit/interrupt failure, and closes a connection if rollback fails without masking original failure. Errors observed after successful commit remain explicit ambiguous outcomes, never automatically retried. Eight tests cover ValueError/KeyboardInterrupt/SystemExit rollback+reuse, real deferred-constraint COMMIT failure, rollback failure retirement, postcommit ambiguity and actual subprocess abrupt exits before/after COMMIT with reopened integrity_check. Full **1978 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Small-transaction sandbox process-exit behavior is not global crash-atomic accounting, power-loss durability or Windows acceptance.

## Preserve safety state on engine task cancellation

Engine fill failure boundary includes BaseException, local hold before best-effort durable observation fault and diagnostics. Protection failure boundary similarly includes cancellation and holds before logging; diagnostic failure cannot mask original error or skip safety latching. Original cancellation propagates, pending journals/claims/intents remain, and no blind flatten is attempted. Six actual asyncio task-cancellation cases cover placement/fill-at-protection and failed logging/fault persistence. Full **1984 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Containment only: partly applied accounting/unprotected exposure can remain and still requires independent crash-safe recovery.

## Adapter private-call interruption containment

Added explicit cancellation/interrupt handling for CCXT create/cancel/get_order/terminal inspection. Original guard held first, best-effort durable observation fault cannot mask original interruption; unresolved creation fences and conservative cache retained. Ten task-cancellation cases cover fake venue acceptance/cancel action, canceled post-cancel final query, order polling and evidence query with failed fault storage variants. Full **1994 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. No exchange acceptance, durable journal for every direct observation, automatic retry/release or crash-atomic applied accounting claimed.

## Explicit cumulative quantity evidence

CCXT observation parsing refuses missing/null or unsupported-type filled totals instead of defaulting unavailable evidence to zero. Existing cache remains unchanged; initial malformed response retains usable venue identity plus unresolved submission fence and observation fault without invented fill callback. Four regressions cover missing/null initial and polled observations. Full **1998 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. This does not solve status/quantity consistency, cumulative-average rounding, authoritative fee/trade application or global recovery.

## Explicit status quantity constraints

CCXT partial status requires0<filled<quantity; NEW/REJECTED must have zero fills; generic open with full quantity refuses and open with genuine partial quantity normalizes to PARTIALLY_FILLED. Checks precede cache mutation/fill delivery. Six regressions cover contradictions and valid generic partial. Legacy status mapping fixture now uses a separate unfilled rejected order instead of reclassifying an already filled order. Full **2004 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. FILLED full-quantity consistency and broader terminal transition/cumulative-average/fee reconciliation remain unfinished; no global execution acceptance claimed.

## FILLED completeness and terminal status immutability

CCXT closed/FILLED observations must report exactly full submitted quantity; terminal cached orders cannot silently reopen or change terminal classification. Contradictions fault/hold before cache mutation. Canceled/expired partial execution remains representable. Legacy callback/notional fixtures now use canceled partial terminals instead of impossible underfilled closed states; immediate-fill cases cover exact closed fill, canceled partial and open partial. Seven added cases cover closed zero/partial refusal, canceled/expired partial acceptance, terminal reopening/reclassification refusal and valid immediate full fill. Full **2011 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Conservative status policy may require manual reconciliation for genuine venue corrections; unpolled terminal changes remain undiscoverable, cumulative-average/fee authority and crash-atomic accounting remain unfinished.

## Refuse unrepresentable fee observations

CCXT scalar fee parsing now requires explicit numeric cost when fee object supplied; positive cost must identify configured quote currency, and cumulative fee decreases refuse. Nonempty fees arrays refuse pending private trade reconciliation instead of silently discarding assets. Validation precedes cache mutation. Seven cases cover missing/null cost, missing/base/third currency, positive quote fee plus correction refusal and fees-array refusal. Full **2018 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. This deliberately refuses even potentially redundant singleton fees arrays rather than assuming equivalence. Missing fee remains unknown/modelled, callback fees still use configured taker model, and actual quote/base/third-asset commission application remains unfinished.

## Delivered-fill fee correction detection

Adapter records observed scalar cumulative fee alongside quantity/notional only after callback acceptance. Same-positive-quantity changed fee refuses both observation parsing and direct fill emission without advancing delivered watermarks. Failed callback leaves fee watermark unseen/retryable. Three cases cover post-callback fee increase before cache mutation, direct cached correction and callback failure/retry. Full **2021 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Fees emitted remain modeled, absent fee remains unknown scalar state, watermarks remain process-local and unpolled terminal corrections cannot be discovered; no economic fee adjustment or recovery release is invented.

## Require synchronous fill callback acceptance

Positive adapter fills require a callable synchronous callback returning None; missing/noncallable, async coroutine result, unexpected result or callback failure holds original guard and best-effort durable observation fault before propagating failure. Unstarted returned coroutines are closed without running. Quantity/notional/fee watermarks advance only after valid callback return; initial malformed delivery retains submission fence. Six cases cover callback shape/failure and immediate no-handler placement. Full **2027 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Return shape is not authenticated journaling proof; callbacks may partly act then fail, retries can duplicate economic events, and actual durable exactly-once accounting remains unfinished.

## Re-entrant fill delivery containment

Added per-order synchronous in-flight guard so callback recursion cannot invoke the same order callback twice before acceptance. Delivery captures monetary/identity/status fields and refuses callback mutation before watermark acknowledgement. Guards clear on every callback exit; errors hold entries without advancing quantity/notional/fee observations. Five cases cover recursion and fee/quantity/symbol/status mutation. Full **2032 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. This is a synchronous process-local guard, not cross-thread/process serialization, durable callback proof or reversal of callback side effects; crash-safe economic application remains unfinished.

## Recheck entry admission after reference I/O

Factored full synchronous entry-authority checks into a shared helper used before admission and immediately after awaited market-reference I/O. Revalidates mode/risk/guard identity, kill state, live ramp and strategy size/pause status; changed exchange client or market rules refuse before durable submission reservation/network. Eight cases mutate mode/risk/guard/ramp/strategy size/disable/rules/client during reference call and assert no venue order/pending submission. Full **2040 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. This closes one in-process await gap, not cross-thread/process TOCTOU or independent venue authorization. Mutable raw exchange filters/credential endpoint provenance and post-check external state changes remain unverified.

## Scheduled cached-terminal observation audits

Fill draining now audits cached terminal orders oldest-first, at most10 due orders/pass, minimum30-second interval per order and cooperative2-second I/O budget/pass. Successful terminal observations update audit times; failures rate-limit attempts, preserve cache and hold entries. Backward audit clock refuses. Same-quantity late fee/notional/status corrections now reach existing validation even after delivered terminal fills. Three cases cover late fee correction/no duplicate callback,12-order interval/batch fairness and transient failure holding/rate-limit. Full **2043 passed, 2 skipped, 2 warnings**, Ruff/mypy118 clean. Only process-cached orders are covered, polling runs with drain events, not a wall-clock-independent service; restart/unknown orders still need private history reconciliation. Budgets are cooperative and do not bound cache enumeration/sorting or cancellation-resistant transport; real rate-limit/latency acceptance remains unverified.

## Terminal audit failure containment

Permanent lookup errors (including OrderNotFound), missing tracked results and all task interruption exits now hold through the original guard before propagation. Previously permanent fetch errors could escape without latching an observation fault. Five cases verify missing/permanent/canceled/lost-result errors preserve cached terminal economics, persist a fault and throttle later attempts, plus backward-clock refusal before private I/O. Full **2048 passed, 2 skipped, 2 warnings** in120.53s; Ruff and mypy118 clean. No successful retry releases holds; cached audits remain process-local/drain-driven, not complete reconciliation.

## Explicit cumulative quote-cost consistency

Observation parsing now validates non-null cost type, finiteness/nonnegativity and exact equality to filled×average before cached mutation or callback. Thirteen cases cover contradictory/negative/nonfinite/boolean/structured values, zero-fill/zero-cost contradictions, matching string/Decimal/float values and unavailable cost. Full **2061 passed, 2 skipped, 2 warnings**,122.66s; Ruff/mypy118 clean. Strict equality deliberately holds rounded-but-inconsistent venue summaries rather than choosing an economic source; private trade reconciliation is still needed. Missing/null cost is not proof of authoritative quote notional.

## Explicit amount and remaining-quantity consistency

Non-null amount/remaining must be numeric, finite, nonnegative and exactly equal cached quantity/quantity minus observed fills respectively. Fourteen cases exercise malformed/contradictory metadata, accepted open/canceled partials and immediate submission mismatch preserving the durable intent fence. Full **2075 passed, 2 skipped, 2 warnings**,121.26s; Ruff/mypy118 clean. These fields are optional observation consistency checks, not authenticated identity, independent execution quantity proof or recovery authority. Venue-specific canceled-remaining conventions differing from CCXT arithmetic conservatively refuse.

## Durable economic journal foundation

Added `economic_journal` and `journal_executions`: bounded terminal evidence canonicalization, environment/UID/symbol/trade-ID identity, side/order/client attribution, actual asset-denominated movements/commissions and one SQLite transaction per batch. Identical retries do not duplicate economic rows; conflicting prior trade economics roll back the whole batch. Ten tests cover reopen/idempotence, equivalent decimals, base/quote/third-asset fees, batch rollback, two concurrent connections, account/environment isolation and actual subprocess exits during insert/after commit followed by retry. Full **2085 passed, 2 skipped, 2 warnings**,123.42s; Ruff/mypy119 clean.

This is an explicitly shadow journal library, not live engine accounting. It has no authenticated baseline/history completeness/transfer coverage, strategy-position allocation, risk-state application, replay command or hold-release authority. Locally supplied reports remain forgeable. Process-exit tests are not power-loss/backup-rollback/Windows acceptance; existing WAL/NORMAL behavior remains. Subsequent work must bind trusted acquisition, positions/risk and verified recovery to a single coherent transaction boundary rather than treating this table as completion.

## Atomic evidence-to-shadow-journal integration

Single/batch retention now inserts canonical shadow trade movements under its existing SQLite transaction, sharing the evidence/account binding/audit commit. Journal conflicts roll back new evidence/bindings/audit; later batch audit failures roll back journal inserts too. Explicit re-retention can populate missing shadow rows for old retained evidence without duplicating prior evidence audit. Six tests cover both paths, idempotence, cross-store conflict rollback, post-journal audit failure and legacy re-retention. Full **2091 passed, 2 skipped, 2 warnings**,124.95s; Ruff/mypy119 clean. Supplied retention mode (already checked against explicit report mode) scopes older reports lacking mode; it is local configuration, not independent environment attestation. No automatic legacy migration, live ledger/position/risk application or hold release is supplied.

## Read-only durable journal replay

Added `journal-replay --account-uid`: read-only SQLite snapshot bounded to10000 rows/16MiB payload+movement bytes. Revalidates every canonical trade/row identity, reconstructs actual-asset movements and compares saved vectors, aggregates commission assets and emits deterministic scope-bound digest. Missing databases are not created. Eight tests cover reopen/digest/assets/scope isolation, changed vectors/identity/JSON/side/fees/extra payload and missing DB. Full **2099 passed, 2 skipped, 2 warnings**,128.71s; Ruff/mypy119 clean. Rebuilt totals remain relative movements, not balances; no coverage, provenance, position/risk application or release authority. Empty scope yields empty projection, never reconciliation. Consistent malicious rewriting/deletion is not detected by an unsigned digest.

## Retained evidence and journal cross-check

`journal-replay --compare-evidence` validates retained order keys and canonical trades, trade-index payload/order attribution, exact trade-set equality with the shadow journal and journal-side/client attribution in the same read-only transaction. Each retained table bounded10000 rows/16MiB, expanded trade set capped10000. Eight cases cover valid comparison and missing journal/order/index, extra journal row, changed client attribution, index payload and order key. Full **2107 passed, 2 skipped, 2 warnings**,129.68s; Ruff/mypy119 clean. Empty sets can agree; matching locally mutable representations are not signatures or venue coverage. No automatic repair/replay into live positions/risk or hold-release authority.

## Normal engine accounting transaction and checkpoint

Moved synchronous local fill accounting under an outer SQLite transaction. Nested Store helpers participate through savepoints, so position saves/closes, close/loss-streak controls, fill/audit writes, local applied receipt and revisioned cash/realized/fees/tax/TDS/sales checkpoint commit together. Raised errors restore the in-memory ledger (including original position object identity), consumed entry plans, manager stats/pending state and cooldown/exit maps. Checkpoint comparison refuses a stale engine writer; restart restores cash/totals even with open positions. Checkpoints without this version remain legacy state, not automatically verified baselines.

Protection happens after commit, outside SQLite write lock. Pending callback and claim remain until normal post-accounting protection completes; interruption retains them plus an accounted receipt, and holds entries. No automatic replay/release. Updated cancellation tests now assert the fill is committed before protection cancellation, rather than expecting the old unpersisted-fill gap. Pre-commit accounting errors now roll back the claim while leaving pending callback and observation hold.

Nine new cases cover nested commit/rollback/savepoint isolation, buy failure at fill/checkpoint persistence, successful pre-protection commit/no write lock and duplicate callback-ID refusal, restart cash/fees/open position restoration and stale writer, sell close rollback restoring original position/cash, and actual process death before accounting commit/during protection. Full **2116 passed, 2 skipped, 2 warnings**,126.16s; Ruff/mypy119 clean.

Limits: local callback IDs are not venue trade IDs; new callback IDs can still duplicate economics. Fees remain modeled in normal callbacks. No authenticated history/baseline, full asset ledger or signed recovery. No independent integrity/coverage proof of checkpoint/positions, no complete legacy migration, and no atomicity with venue side effects. Auxiliary state (all cooldown/risk windows, strategy/adapter state and historical closed-trade memory) is not fully rebuilt by the checkpoint. Checkpoint comparison covers cooperating normal engine writers, not arbitrary DB/Python/other mutation paths. Snapshotting cost is not hard latency certified. Existing WAL/NORMAL subprocess recovery is not power-loss/Windows/backup-rollback acceptance. None of the other four audited work groups is thereby complete.

## Position-bound accounting checkpoints

Checkpoint envelope advances to version2 at the existing `accounting_checkpoint_v1` storage key. Each normal fill commit binds exact sorted open-position row IDs, symbol/strategy/open timestamp, quantity, entry average, fees and realized PnL. Restart reads checkpoint/positions in one SQLite transaction; subsequent fill accounting checks both the checkpoint revision and current position economics before mutation. Position column/payload disagreement, invalid finite/sign monetary bounds or oversized state refuses. Snapshot budget10000 open positions/16MiB payload. Moving stops/trailing/protection IDs/bar counters deliberately do not invalidate economic checkpoints.

Nine new cases cover deleted/extra positions, row-only/payload-only/coordinated quantity changes, changed lifecycle row ID, fees, allowed stop/protection updates and successful close to empty position snapshot, plus refusal of older unbound checkpoints. Full **2125 passed, 2 skipped, 2 warnings**,126.02s; Ruff/mypy119 clean. No authentication, venue ownership/history/baseline proof, coordinated DB+checkpoint rewrite defense or full legacy migration is implied. Previous version1 checkpoint is not silently upgraded: startup refuses until independently reviewed recovery exists. Databases with no checkpoint retain the preexisting legacy path and are not thereby verified. Full authenticated recovery remains unfinished.

## Durable stop-loss cooldowns

Post-stop/stop-gap/flatten loss cooldowns now persist in `loss_cooldowns_v1` with the owning normal fill accounting transaction and restore into engine risk inputs on startup. Writes merge existing active restrictions and cannot shorten a longer cooldown; expired records are filtered by explicit current market time without read-side deletion. Strict envelope/version/canonical UTC timestamp/interval/symbol checks and1000-symbol cap refuse malformed state, future record time or backward clock. Eleven new tests cover reopen/expiry, extend-only, seven invalid states, outer transaction rollback and actual engine stop/close/restart restoration; the failed sell checkpoint test additionally asserts durable/in-memory cooldown rollback. Full **2136 passed, 2 skipped, 2 warnings**,128.03s; Ruff/mypy119 clean. Missing old records cannot reconstruct legacy loss cooldowns; deletion/coordinated mutable DB rewriting, global risk-window state, clock provenance and authenticated release remain open. No holds cleared.

## Pending callback accounting-stage diagnostics

`pending-fills` now includes matching pending-accounted receipts in its bounded SQLite snapshot and validates receipt/processing/pending agreement. Reports receipt presence, local stage, accounting-recorded count and unaccounted-or-legacy count. Receipts without processing claims, different/null/oversized receipt payloads refuse. Completed historical receipts do not become orphan pending holds. Six tests cover pending protection after local accounting, normal completion, four receipt faults, and absent-receipt ambiguity. Full **2142 passed, 2 skipped, 2 warnings**,125.53s; Ruff/mypy119 clean. Receipt matching is local consistency only: no verification against venue/trade-ID/complete fill/position history, no authentication and no safe automatic replay or hold clear. Missing receipts can still represent legacy partially applied economics.

## Exact local accounted-fill record bindings

New retained-pending fill accounting atomically inserts unique callback-ID→fill-row binding with exact callback and fill-record snapshots. Normal completion and pending inspection validate that exact row, including payload and columns; read-only diagnostics expose bound_local_fill_id. Missing binding/row, changed callback/row ID/payload/quantity and oversized binding refuse without clearing pending/claim. Inspection includes relevant binding+fill payload aggregate budget4MiB plus64KiB per binding component/fill payload. Eight tests cover seven corruption cases through both inspection and completion, and outer rollback leaving no fill/binding/receipt. Full **2150 passed, 2 skipped, 2 warnings**,125.09s; Ruff/mypy119 clean. Local references and snapshots are mutable, unsigned consistency data; coordinated rewriting/backup rollback, authoritative venue identity/fees and verified recovery remain open. Older accounted receipts without bindings refuse, with no automatic migration or hold release.

## In-memory checkpoint drift admission

Normal accounting now validates in-memory cash/realized/fees/tax/TDS/sales against exact checkpoint Decimal totals and compares position lifecycle identities/economics at existing persisted serialization precision. Nonfinite amounts, invalid local row IDs, missing/miskeyed positions and changed serialized economics refuse before fill application/checkpoint replacement. Existing stop/protection field exclusions remain, and the existing ratchet integration test continues passing. Nine new cases exercise cash/fees/nonfinite cash, quantity/entry/position fee changes, row ID, missing position and wrong dictionary key; all preserve pending input, old checkpoint and prior fill count while holding entries. Full **2159 passed, 2 skipped, 2 warnings**,126.80s; Ruff/mypy119 clean. Failure does not silently repair corrupted memory; it requires recovery. Legacy no-checkpoint baselines, sub-serialization precision divergence, coordinated checkpoint/DB/memory rewriting, authoritative venue IDs/fees and verified recovery remain open.

## Pre-entry accounting consistency admission

Moved local consistency admission ahead of normal engine entry risk sizing and submission, with rechecks after awaited research and immediately before manager submission. Validates durable/current checkpoint agreement, persisted economics, memory totals/serialized positions and active durable-vs-memory cooldowns under a synchronous transaction. Uncertainty latches local/best-effort durable observation fault before best-effort veto/audit. Six tests cover memory/position/checkpoint/cooldown drift, drift introduced during awaited research, and failed fault/verdict diagnostics. Full **2165 passed, 2 skipped, 2 warnings**,127.02s; Ruff/mypy119 clean. This closes a local engine pre-fill admission gap, not authority across all adapter/manager/direct paths or cross-process changes after the check. Missing legacy checkpoints remain unverified, and venue baseline/history/economic dedup/authenticated recovery remain open.

## Manager-bound accounting admission after waits

Engine.build binds accounting entry admission once into its manager. Manager invokes it after rate-limit/retry gaps immediately before each non-reduce-only adapter placement. Binding replacement, exceptions, coroutine/non-True result latch original guard hold/best-effort observation fault; coroutine is closed and BaseException interruptions propagate after hold. Reduce-only requests bypass this entry-only hook. Six new cases cover drift introduced by manager rate-limit wait, explicit false/integer/error/async/replaced hook refusal and one-time binding. Full **2171 passed, 2 skipped, 2 warnings**,128.45s; Ruff/mypy119 clean. Standalone legacy managers without an installed hook retain existing behavior and do not prove independent accounting admission; arbitrary Python/direct adapter paths and venue-side/cross-process/in-flight state changes remain open. No verified reconciliation or hold release is inferred.

## Durable execution risk windows

Manager orders/minute and orders/day now use persisted order_submitted/order_recovered events; minute count conservatively retains any larger process counter. Rejection storms use persisted order_rejected history plus any larger process counter. Indexed latest-event checks refuse future/noncanonical latest timestamps; indexed range counts preserve trailing minute across midnight. Manager checks rejection/quota state before entry attempts, not just during earlier risk sizing. History read failure latches local/best-effort durable observation hold, never zero counts. Seven new cases cover reopen/expiry/midnight/recovered orders, future history for all three event kinds, reconstructed rejection storm before adapter placement, midnight window reset not erasing quota and unreadable history. Full **2178 passed, 2 skipped, 2 warnings**,129.51s; Ruff/mypy119 clean.

Scope limits: this counts retained local events, not independent venue history. A crash between network acceptance and event persistence can still omit an order; pre-submission atomic quota reservation and global adapter coverage are unfinished. Duplicate recovery events count conservatively; deleted/rewritten history is unauthenticated. Latest timestamp validation is not exhaustive historical row validation. Concurrent quota check/submit remains a TOCTOU race, no lock spans venue calls, and actual exchange rate limits/latency remain unverified. All five audited work groups remain incomplete overall.

## Atomic manager entry quota reservations

Added durable entry_quota_reservations. BEGIN IMMEDIATE serializes retained-event/window count plus minute/day slot reservation before manager entry adapter I/O. Pending reservations survive process restart and count until their time windows expire; rejected/unknown attempts conservatively retain capacity. Accepted/recovered order persistence, event and reservation reflection now share one transaction, with unique accepted-event ID and matching client/reservation payload required. Reflected slots are replaced by accepted event counts, avoiding double counting; failed acceptance transaction leaves the original reservation.

Five cases cover last-slot concurrency across two SQLite connections/reopen, accepted-event replacement, acceptance transaction rollback, unmatched event refusal and uncertain slot expiration/backward-clock refusal. Full **2183 passed, 2 skipped, 2 warnings**,128.95s; Ruff/mypy119 clean. Existing engine/manager tests also pass with reservations enabled. This serializes cooperating manager entry capacity only, not universal venue quotas or economic application. Direct adapters, arbitrary storage mutation, independent processes not using this table, raw approval/config authority and actual venue rate-limit semantics remain open. No reservation release/reset/recovery API is supplied; unused/rejected attempts may conservatively consume the configured allowance. All-project completion is not claimed.

## Quota acceptance link integrity

Active reflected entry reservations now cross-check accepted event existence/type, payload client/reservation attribution and event time relative to reservation/current clock. Pending slots cannot carry an accepted-event link. Active link validation caps10000 relevant reservations and64KiB per event payload. Reflection itself refuses an event predating its reservation. Seven cases cover deleted/wrong-kind/changed-payload/earlier-time events, contradictory pending/reflected links and pre-reservation acceptance refusal. Full **2190 passed, 2 skipped, 2 warnings**,125.43s; Ruff/mypy119 clean. Refusal prevents damaged links silently restoring quota capacity, but coordinated edits/deletions of both representations, old out-of-window history, arbitrary DB access, direct adapters and actual venue coverage remain unverified. No recovery/release or full project completion is claimed.

## Accepted-order persistence containment

Factored direct/recovered accepted-order persistence into one transaction helper. Any failure latches the original guard local hold and best-effort durable observation fault/audit before raising SubmissionPersistenceError; BaseException task/system interruptions propagate after hold. A TransientExchangeError originating in local persistence/instrumentation cannot enter the placement retry handler after observed acceptance. Submitted stats/window advance only after successful local persistence. Unreflected quota reservation remains when acceptance transaction rolls back.

Eight cases inject order-row, event, quota-reflection and transient-shaped instrumentation failures for direct and timeout-recovered acceptance. Each proves one adapter submission, no partial local accepted order/event/reflection, retained quota capacity and entry hold. Initial test run revealed a missing required price=None in the new fixture; fixed, targeted130 passed, then full **2198 passed, 2 skipped, 2 warnings**,125.13s; Ruff/mypy119 clean. This is uncertainty containment, not atomicity with venue acceptance, guaranteed durable containment under storage loss, independently verified outcomes or authorized recovery. Full Phase D and the wider backlog remain open.

## Manager interruption uncertainty containment

Added an outer placement failure boundary: task/system interruption and otherwise unhandled exceptions latch the original kill guard before best-effort durable observation fault/audit, then propagate the original exception. Reservations already made are not removed; interruption does not imply venue absence or resubmission permission. Eight cases cancel during rate-token wait, placement, outcome lookup and retry backoff, both with working and failing diagnostics. They assert original cancellation message, no extra submission, no invented acceptance and unchanged unreflected reservation count. Full **2206 passed, 2 skipped, 2 warnings**,126.29s; Ruff/mypy119 clean. Conservative cancellation during a pre-submit wait holds too. This remains local/best-effort durable containment, not guaranteed storage durability, independent venue reconciliation or authenticated recovery.

## Durable entry-plan context before submission

Added entry_plan_intents and execution.entry_plans retention/read-only library. Manager requests with registered plans persist exact Decimal plan stop/target/ATR, identity/signal and rounded order quantity/price/type/TIF context before quota reservation/adapter I/O. Typed long-entry identity, finite/positive amounts, stop/target ordering and bar count validate before writes. Immutable same-client context retries deduplicate; changed contents refuse. Bounded64KiB canonical payload plus SHA256 is local consistency metadata only; reader uses read-only SQLite and does not migrate/adopt/replay. No plan argument retains existing standalone behavior.

Twelve tests cover reopen/exact precision/no replay authority, three immutable plan corrections, five invalid plan/request cases, digest corruption, manager pre-I/O visibility from a separate reader and persistence failure preventing adapter call. Full **2218 passed, 2 skipped, 2 warnings**,129.27s; Ruff/mypy120 clean. Plans supplied to normal engine entries now survive for investigation; this is not authenticated original intent, complete sizing/config provenance, trusted baseline, automatic pending-fill recovery or migration of legacy missing plans. Raw direct adapter paths remain outside coverage. Retained context does not prove an order was submitted/accepted and has no hold-release authority.

## Concurrent and bounded entry-plan retention

Retention now inserts with client-ID conflict no-op before comparing the winning row. Cooperating SQLite writers serialize without a deferred read-to-write upgrade race: identical contexts share one digest/row, conflicting contexts refuse without overwrite. Both retention and read-only retrieval inspect payload/digest byte lengths before retrieving full stored values (64KiB payload,64-byte digest). Four new tests cover two-connection same/conflicting context writers and oversized payload/digest refusal; retention SQL tracing verifies no full-row SELECT occurs for oversized records and the original row remains unchanged. Full **2222 passed, 2 skipped, 2 warnings**,129.87s; Ruff/mypy120 clean. This provides local consistency and bounded retrieval, not authenticated intent, coordinated-edit detection, latency certification, automatic adoption or venue recovery.

## Bind live fill plan to retained submission context

Manager remembers the digest returned at submission and checks live plan contents plus bounded stored context before first plan consumption. Changed/missing memory or stored context refuses and latches the original entry guard before best-effort durable observation fault. Successful consumption removes the process binding; later partial fills retain existing position behavior. Engine accounting rollback restores the binding with manager plan/pending/stats state. Five cases cover unchanged consumption (including second lookup), memory mutation/removal and stored digest change/deletion. Full **2227 passed, 2 skipped, 2 warnings**,128.17s; Ruff/mypy120 clean. The binding is process-local and unsigned; restart adoption/recovery remains disabled, manual legacy plans without a retained binding retain prior behavior, and post-consumption position/protection integrity remains separate work. No venue reconciliation or hold release is authorized.

## Entry callback request consistency

Manager retains a separate process-lifetime request digest after plan consumption. Engine accounting checks each bound callback against the bounded canonical retained request before claiming or mutating accounting: symbol/strategy/side must match and quantity must be finite, positive and no larger than the original request. Missing/changed retained context refuses. Original guard holds before best-effort durable observation fault; nested transaction rollback can undo that diagnostic write, but not the local hold. The pending fill remains unresolved. Seven unit cases cover matching partial-sized observations, identity/side/quantity conflicts and missing/changed rows; four integration cases prove accounting/checkpoint/plan/pending preservation. Full **2238 passed, 2 skipped, 2 warnings**,129.88s; Ruff/mypy120 clean.

This is individual-callback consistency only: it does not total multiple callbacks, deduplicate venue executions, establish actual commissions, or authenticate provenance. Process request bindings are not restored after restart; legacy/manual/unbound callbacks retain prior behavior and need independent recovery. Digests remain in memory for the manager lifetime with no new cleanup/release API. No holds cleared or venue recovery enabled.

## Cumulative local entry quantity guard

Bound entry request checks now sum prior exact callback quantities from accounted_fill_bindings joined to indexed fills.order_id, validating every callback-to-record binding. Positive finite quantities and matching order/symbol/strategy/side are required. Unbound legacy fill rows for that order, altered snapshots and oversized history refuse instead of being omitted. Bounds:10000rows,64KiB per component,4MiB combined callback/record/fill payload;420-digit Decimal accumulation avoids ordinary context rounding. Engine invokes this check under its outer BEGIN IMMEDIATE accounting transaction before claims/ledger changes, so cooperating engine checks and commits serialize. Standalone helper calls are only preflight and do not reserve quantity across later independent writes.

Six tests cover exact request boundary and one-unit-over at nine decimals after reopen, missing binding, changed record, oversized callback, unbound legacy history, and actual engine partial accounting followed by cumulative overfill refusal with cash/position/checkpoint unchanged and pending callback retained. Full **2244 passed, 2 skipped, 2 warnings**,129.48s; Ruff/mypy120 clean. This is local cumulative quantity consistency, not venue execution deduplication, authenticated completeness or safe replay. Distinct duplicate callbacks below the quantity cap remain possible; coordinated deletion/rewrites and unbound/direct paths remain outside the guarantee.

## Manager-wide request retention and cumulative fill constraints

Added order_request_intents and request_intents module. All manager attempts, including reduce-only exits and planless entries, retain validated mode/identity/side/quantity/price/trigger/TIF context before adapter I/O. Insert-first conflict no-op serializes immutable same-client retention; bounded prior retrieval rejects conflicting/missing/corrupt/oversized rows. Stop requests require a trigger and limit requests require price. Process-lifetime digests bind callbacks even after entry-plan consumption. Normal engine accounting validates identity and cumulative exact callback quantities against the request inside its existing transaction. Shared cumulative_fills module retains prior binding/history bounds and checks for both entry/exit use.

Fifteen tests cover exact cumulative exit boundary after reopen, callback identity/side/quantity conflicts, immutable request changes, missing/oversized/changed storage, two-connection conflicting writer race, real manager exit pre-I/O retention and partial-accounting overrun rejection, plus entry/exit persistence failure preventing adapter I/O. Exit integration confirms the overrun is blocked even though available position quantity is sufficient. Full **2259 passed, 2 skipped, 2 warnings**,129.38s; Ruff/mypy122 clean.

Scope remains cooperating manager/normal engine in this process. Direct adapters/protective paths that bypass the manager, legacy callbacks and restart adoption remain outside the guarantee. Request digests are local consistency metadata, not authenticated intent or venue identities; no actual execution deduplication/commission ingestion or release workflow is added. Intent retention does not prove placement. Storage failure also blocks exits, conservatively leaving uncertainty for operator recovery rather than allowing an unrecorded request. Process digest maps persist for manager lifetime without a new retention policy. The overall D–I/TimeMachine/external acceptance backlog remains unfinished.

## Protective-stop request binding

Engine protective-stop placement now uses the same request-binding method as manager requests before calling the adapter. Binding uses actual adapter mode and retains the existing engine protective submission fence and position identity binding. Retention errors hold the original manager guard before best-effort diagnostics; the engine's existing failure boundary preserves uncertainty and pending submission. Thus callbacks from new protective requests use request identity/quantity and shared cumulative callback checks in normal accounting, not position capacity alone.

Four integration cases verify pre-I/O persisted testnet/qty/trigger context alongside the pending fence, retention failure prevents adapter I/O and keeps unresolved intent, excessive callback quantity refuses, and missing retained context refuses. Full **2263 passed, 2 skipped, 2 warnings**,127.82s; Ruff/mypy122 clean. No venue acceptance or restart recovery is established: raw adapters, preexisting protective orders and legacy/restarted unbound callbacks remain outside process bindings. An intent row does not prove submission or active protection; no hold cleared.

## Atomic local protective acknowledgement

Following validated protective acknowledgement, the order row, persisted position stop-order link and engine submission acknowledgement now share one local transaction. A failure restores the prior in-memory stop-order link and rolls back all three writes; pre-submission request context, position binding and pending submission remain available for investigation. Existing outer failure handling holds before best-effort diagnostics. No venue call is performed under this new transaction.

Six injection tests fail after the order write, position write or acknowledgement write, with OSError and CancelledError. Each asserts exactly one adapter call, no partial accepted row or saved/memory stop link, no committed observed-submission event, retained request/pending intent and entry hold. Full **2269 passed, 2 skipped, 2 warnings**,127.94s; Ruff/mypy122 clean. This is local transaction atomicity, not atomic exchange/SQLite commit or power-loss proof. Ambiguous database COMMIT/storage outcomes remain recovery-required; memory restoration does not establish venue absence or authorize protective resubmission.

## Protection-to-exit interruption containment

Protective cancellation and replacement exit boundaries now handle BaseException, including task cancellation, with local entry hold and best-effort durable fault while preserving the original exception. In-flight bookkeeping is cleared but the durable cancellation marker is retained. Post-cancel stop-link persistence now uses an explicit transaction and restores the prior memory link if its write fails. A restored link is unresolved historical context, not evidence of active venue protection.

Five new cases cancel during venue cancellation or replacement exit submission with working/failing diagnostics, and inject a failure after the post-cancel position write. They assert original cancellation, no extra submission, matching stored/memory stop links, durable cancellation retention and held entries. Existing fault-persistence test now expects the original unconfirmed-cancel error rather than the diagnostic write error. Full **2274 passed, 2 skipped, 2 warnings**,129.48s; Ruff/mypy122 clean. No venue-state inference, automatic replay/resubmission or hold release is authorized. Real exchange cancellation/protection semantics and authenticated recovery remain open.
