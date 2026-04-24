# Automatic Trading System - Phase-Gated Build

This repository is currently initialized for **Phase 1 only**.
No scanner engine, ranking logic, or order execution code is implemented yet.

## Current Active Phase
- Active: `Phase 1 - Requirement Capture and Rule Formalization`
- Status: `In Progress`
- Gate Policy: `Phase 2 work is blocked until Phase 1 sign-off is complete`

## Phase 1 Deliverables
- Locked scanner rule specification (`Rule Spec v1`)
- F&O universe input contract using `Symbol` from the provided CSV
- EOD schedule and timeframe assumptions
- Date-based testing stage for T-1 scans (`expected` vs `actual`)
- Parity test dataset scaffold and validation checklist
- Formal sign-off checklist

## Date-Based Result Folders (Phase 1)
- `results/expected`: user-provided expected scan list by scan date (e.g., `2026-04-24.csv` for trades on 2026-04-25)
- `results/actual`: system-generated first-pass output by scan date (e.g., `2026-04-24.csv`, `2026-04-23.csv`)

## Corrected Date Test Flow
- For dated tests, stock picking must come from the dated scan-source input (for example, drilldown export) and then be universe-filtered.
- `data/parity/phase1_parity_dataset.csv` is only for formula validation and not for real dated scan output.

## No-Bypass Runner (Python)
- Script: `scripts/build_date_scan_from_source.py`
- In-project scan source folder: `inputs/scan_sources/`
- Language note: scanner-flow implementation can be in any language, but output contract under `results/expected`, `results/actual`, and `results/comparison` must remain consistent.
- Example commands:
	- Actual-only run (when expected is not available yet):
	  `python scripts/build_date_scan_from_source.py --actual-input-file inputs/scan_sources/2026-04-22_scan_source.csv --scan-date 2026-04-22 --project-root . --clear-stale-expected`
	- Actual + expected comparison run:
	  `python scripts/build_date_scan_from_source.py --actual-input-file inputs/scan_sources/2026-04-23_scan_source.csv --expected-input-file inputs/scan_sources/2026-04-23_expected.csv --scan-date 2026-04-23 --project-root .`

## Input Universe File
- `Dhan - Nse Fno Lot Size.csv`

## What Is Explicitly Out of Scope in Phase 1
- Scanner implementation code
- Stage-2 ranking/favorability implementation
- Broker integration and auto-order execution
- Risk engine runtime logic

## Next Step
Complete the sign-off checklist in `docs/phase1/05-signoff-checklist.md`.
Only after sign-off should Phase 2 implementation begin.
