# Date-Based Testing Stage

Version: `v1.3`
Phase: `Phase 1`
Status: `Implemented`

## Purpose
Add a repeatable first-pass test cycle for historical dates using the same T-1 scan logic used in live trading preparation.

## Rule
- If you trade on day `T`, scanner run is on day `T-1`.
- The scan output file name always uses the scan date only.
- Accuracy target for acceptance: `>= 80%` symbol-set match.

## What Parity Means
- Parity means symbol-set equality for the same scan date.
- For a given `<scan_date>`:
  - `results/expected/<scan_date>.csv` and `results/actual/<scan_date>.csv` should contain the same symbols after normalization.
- Parity report values:
  - `matched_count`: symbols present in both files.
  - `missing_in_actual`: expected symbols not present in actual.
  - `extra_in_actual`: actual symbols not present in expected.

## Folder Layout
- Input scan-source files:
  - `inputs/scan_sources/<scan_date>_scan_source.csv`
- Expected benchmark files:
  - `results/expected/<scan_date>.csv`
- Actual system output files:
  - `results/actual/<scan_date>.csv`
- Comparison reports:
  - `results/comparison/<scan_date>_summary.csv`
  - `results/comparison/<scan_date>_missing_in_actual.csv`
  - `results/comparison/<scan_date>_extra_in_actual.csv`

## Current Implemented Samples
- Expected benchmark for scan date 24-Apr-2026:
  - `results/expected/2026-04-24.csv`
- Actual output for scan date 24-Apr-2026:
  - `results/actual/2026-04-24.csv`
- Actual output for yesterday scan date 23-Apr-2026:
  - `results/actual/2026-04-23.csv`
- Expected benchmark for yesterday scan date 23-Apr-2026:
  - `results/expected/2026-04-23.csv`
- Comparison report for 24-Apr-2026:
  - `results/comparison/2026-04-24_summary.csv`
- Comparison report for 23-Apr-2026:
  - `results/comparison/2026-04-23_summary.csv`

## Notes
- Dated stock picking now uses scan-source import flow (for example: Chartink drilldown export) and universe filtering.
- The small file `data/parity/phase1_parity_dataset.csv` is only for formula checks and must not be used for dated stock picking.
- Runner script is Python-based and does not require PowerShell policy bypass: `scripts/build_date_scan_from_source.py`.
- Implementation language is flexible (Python/PowerShell/other) as long as the same output files, schema, and accuracy checks are produced.
- The script fails fast if no rows match the requested scan date, preventing silent wrong outputs.
- Script behavior is now split clearly:
  - `--actual-input-file` is required.
  - `--expected-input-file` is optional.
  - If expected is not provided, summary writes `comparison_status = pending_expected` and does not report false parity.
  - `--clear-stale-expected` removes old `results/expected/<scan_date>.csv` to avoid accidental reuse.
- In Phase 2+, this same stage should switch from scan-source import to direct bhavcopy-based computation.
