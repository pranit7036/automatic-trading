## Plan: Phased Automatic Trading System Build

Build your system in strict phases that match your workflow: replicate scanner logic from Chartink screenshots, add a second-stage opportunity filter using your custom selection rules, then introduce direct auto-execution with small-capital risk controls and manual-review checkpoints before scaling.

**Steps**
1. Phase 1 - Requirement Capture and Rule Formalization (foundation)
1. Lock scanner rules from your provided Chartink screenshot as Rule Spec v1:
1. R1: Daily Volume > SMA(Daily Volume, 20) * 0.5
1. R2: Ratio = (MAX(Daily High, 4) - Daily Close) / MAX(Daily High, 4), with Ratio <= 0.03
1. R3: Ratio >= 0 (kept intentionally for exact Chartink parity)
1. Time/window assumptions confirmed: Daily Max window includes current day; scan timing is EOD.
1. Define the F&O universe input contract from existing file `Dhan - Nse Fno Lot Size.csv`: use `Symbol` as primary identifier; keep inclusion toggle configurable so symbols can include stocks-only or stocks+indices without code changes.
1. Lot size columns are out of scope for Phase 1 scanner logic (not required for scanning pass/fail).
1. Encode your time workflow explicitly: daily timeframe pre-selection on T-1 day, then execution triggers and stop-loss handling on 5m to 15m charts on trade day.
1. Output of this phase: signed-off rule spec for scanner + stage-2 filter prerequisites. This phase blocks all implementation work.
1. Phase-1 completion criteria: rule formulas finalized, universe schema finalized, EOD run schedule finalized, and parity test dataset prepared.

1. Phase 2 - Scanner Engine (subtask 1) (*depends on Phase 1*)
1. Implement scanner core that runs only on your provided F&O universe and evaluates the replicated Chartink logic locally.
1. Add deterministic scan scheduling for your day-trading process (end-of-day/pre-market run windows aligned with your daily-selection workflow).
1. Persist scanner outputs with timestamped rationale fields (which conditions passed/failed) so later ranking and audit are possible.
1. Add result exports for downstream stage-2 filtering (structured output table: symbol, trigger metrics, confidence components, scan timestamp).

1. Phase 2A - Immediate Implementation Sprint (execution handoff packet) (*depends on Phase 1, parallelizable where marked*)
1. Initialize project skeleton for scanner-only MVP (config, data ingestion, indicator engine, rule evaluator, output writer, tests).
1. Build universe loader from existing CSV using `Symbol` column only; add runtime toggle for include_indices = true/false.
1. Build EOD data ingestion adapter for NSE bhavcopy files and normalize to canonical daily OHLCV schema.
1. Implement rule engine for R1-R3 with deterministic numeric handling and null-safe checks for warmup periods.
1. Persist scan output per run with columns: trade_date, symbol, pass_flag, r1_value, r2_ratio, reason_codes, run_timestamp.
1. Create parity-test harness against fixed sample dates and symbols to compare with expected Chartink-style outcomes.
1. Add one command entrypoint for full scan run and one for parity validation.
1. Parallel path: logging/audit module and output schema tests can be built in parallel with rule engine work.


1. Phase 3 - Favorability/Urgency Selection Layer (subtask 2) (*depends on Phase 2*)
1. Convert your "favorable/urge to move" teaching into explicit scorecards (momentum, volatility expansion, volume behavior, structure quality, etc. as you define them).
1. Build a ranking and cutoff pipeline over scanner-selected symbols (top-N and threshold modes).
1. Add explainability output (why symbol ranked high/low) to support your discretionary validation and quick rule refinement.
1. Add iteration loop so your taught conditions can be tuned without rewriting core scanner logic.

1. Phase 4 - Trading System Core with Direct Automation (subtask 3) (*depends on Phase 3*)
1. Implement order-intent generation from final shortlisted symbols using your trade parameters (entry, stop-loss, quantity/risk sizing, exit logic).
1. Start with manual-confirm gate, then enable direct automation with small capital once paper/simulation checks pass.
1. Add mandatory risk engine before live orders: max daily loss, max open positions, per-trade risk cap, cooldown after consecutive losses, kill switch.
1. Implement order lifecycle tracking (submit/ack/reject/fill/modify/cancel) and position state reconciliation.
1. Add end-of-day controls: open-order cleanup, position checks, P&L snapshot, incident report generation.

1. Phase 5 - Hardening, Monitoring, and Go-Live Progression (*depends on Phase 4*)
1. Run dry-run simulation and then controlled small-capital live rollout with strict daily limits.
1. Add monitoring dashboards/logs for signals, decisions, orders, slippage, drawdown, and system health.
1. Define production SOPs: broker/session startup checklist, failure recovery, disconnect handling, and manual override procedures.
1. Move from small-capital direct automation to scaled deployment only after stability criteria are met.

**Relevant files**
- Workspace currently has no project files; phase 1 includes creating the initial project structure and baseline configuration files after stack decisions are finalized.

**Verification**
1. Rule parity validation: compare scanner outcomes against your Chartink expectations on a fixed sample date and symbol basket.
1. Stage-2 validation: verify ranked outputs match your manual "favorable" judgment on historical and recent sessions.
1. Execution safety validation: run order-flow tests for rejection, partial fill, disconnect, and kill-switch scenarios before live automation.
1. Capital-protection validation: confirm daily-loss and position-limit guards trigger correctly in simulation and first live week.
1. Rollout validation: require stable logs, reconciled P&L, and zero unresolved critical incidents before increasing capital.

**Decisions**
- Confirmed: you will provide scanner parameters via screenshots.
- Confirmed: primary process is day trading with daily-timeframe stock selection one day before execution; execution management on 5m to 15m timeframe.
- Confirmed: desired rollout style is direct automation with small initial capital, while keeping manual confirmation as first execution checkpoint.
- Locked for implementation: Phase-1 data path is NSE bhavcopy EOD first with broker migration later; first production broker target is Zerodha Kite.
- Included scope: scanner replication, second-stage ranking logic, execution system architecture, risk controls, phased go-live path.
- Excluded for now: multi-broker redundancy, advanced options-greeks strategy layer, and portfolio-level optimization beyond your immediate parameter set.

**Further Considerations**
1. Data and broker choice should be finalized before coding starts; recommendation is single-broker first to reduce moving parts.
2. Keep strategy logic versioned from day 1 so behavior changes can be traced against performance shifts.
3. Treat automation escalation as a gated process: simulation, tiny-capital live, then gradual scale-up with explicit pass/fail criteria.
