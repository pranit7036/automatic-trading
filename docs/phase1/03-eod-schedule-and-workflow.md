# EOD Schedule and Workflow Assumptions

Version: `v1.1`
Phase: `Phase 1`
Status: `Draft for Sign-off`

## Trading Workflow (Locked)
- Selection timeframe: `Daily`
- Selection timing: `T-1 day` (after EOD data is available)
- Execution day management: `5m to 15m` charts

## Scanner Run Windows
- Primary run window (IST): `16:15 - 18:00`
- Optional refresh window (IST): `20:00 - 21:00` (if data corrections are published)

## Data Assumption
- Daily OHLCV source for Phase 1 parity setup: `NSE bhavcopy EOD`
- `MAX(Daily High, 4)` includes current day in the rolling window.

## Operational Notes
- EOD scanner output is treated as the candidate list for next-day execution planning.
- Intraday execution logic is intentionally deferred to later phases.

## Date-Based Testing Stage (Added)
- Trading intent is always modeled as `T-1` scan date for `T` trade date.
- Naming convention:
	- If scan is run on `2026-04-24` for trades on `2026-04-25`, the file name is `2026-04-24.csv`.
- Folder convention:
	- Expected (user backtest benchmark): `results/expected/<scan_date>.csv`
	- Actual (system scan output): `results/actual/<scan_date>.csv`
- Comparison mode:
	- For each scan date, compare `results/expected/<scan_date>.csv` vs `results/actual/<scan_date>.csv`.

## Phase Gate
These schedule assumptions must be accepted without ambiguity before scanner implementation begins in Phase 2.
