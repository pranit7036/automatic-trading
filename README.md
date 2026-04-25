# Automatic Trading System - Phase-Gated Build

This repository is currently initialized for **Phase 1 only**.
No scanner engine, ranking logic, or order execution code is implemented yet.

## Quick Start - Task Runner

All project tasks are managed through `run.py` (like `package.json` scripts in npm).

```bash
# See all available commands
python run.py help

# Run live scanner for a date (fetches Yahoo Finance data, applies R1+R2)
python run.py scan 2026-04-20

# Run scanner WITH parity comparison against expected
python run.py scan 2026-04-20 --expected inputs/scan_sources/2026-04-20_expected.csv

# Process a Chartink drilldown CSV (no live data fetch)
python run.py scan:from-source 2026-04-22 --actual inputs/scan_sources/2026-04-22_scan_source.csv

# Compare actual vs expected
python run.py scan:from-source 2026-04-23 --actual inputs/scan_sources/2026-04-23_scan_source.csv --expected inputs/scan_sources/2026-04-23_expected.csv

# List all scan dates with results
python run.py list:dates

# List available scan source files
python run.py list:sources

# Project status overview
python run.py status
```

## Current Active Phase
- Active: `Phase 1 - Requirement Capture and Rule Formalization`
- Status: `In Progress`
- Gate Policy: `Phase 2 work is blocked until Phase 1 sign-off is complete`

## Scripts

| Script | Purpose |
|--------|---------|
| `run.py` | **Task runner** - central CLI for all project operations |
| `scripts/run_scanner_for_date.py` | Live scanner: fetches OHLCV from Yahoo Finance, computes R1+R2 |
| `scripts/build_date_scan_from_source.py` | Processes pre-existing Chartink drilldown CSV exports |
| `tasks.json` | Task configuration (defines all available commands and their args) |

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

## Output Files Per Scan Date

When you run `python run.py scan <date>`, ALL of these files are created:

```
inputs/scan_sources/<date>_scan_source.csv          # Scan source (pipeline compat)
results/actual/<date>.csv                            # Symbols passing R1+R2
results/comparison/<date>_summary.csv                # Parity comparison stats
results/comparison/<date>_missing_in_actual.csv      # Expected but not in actual
results/comparison/<date>_extra_in_actual.csv        # In actual but not expected
results/comparison/<date>_actual_not_in_universe.csv  # Actual not in F&O universe
results/comparison/<date>_expected_not_in_universe.csv # Expected not in universe
results/comparison/<date>_scanner_detail.csv          # Detailed R1/R2 values per symbol
```

If `--expected` is provided, additionally:
```
results/expected/<date>.csv                          # Expected (benchmark) symbols
```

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
