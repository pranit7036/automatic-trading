# Parity Test Specification (Phase 1)

Version: `v1.1`
Phase: `Phase 1`
Status: `Draft for Sign-off`

## Purpose
Define a fixed, reproducible parity dataset and expected outcomes to verify that Phase 2 implementation matches Rule Spec v1 behavior.

## Dataset File
- `data/parity/phase1_parity_dataset.csv`

## Required Fields
- `trade_date`
- `symbol`
- `max_high_4`
- `close`
- `volume`
- `sma20_volume`
- `expected_r1`
- `expected_ratio`
- `expected_r2`
- `expected_pass`
- `notes`

## Expected Calculation
- `expected_r1 = volume > sma20_volume * 0.5`
- `expected_ratio = (max_high_4 - close) / max_high_4`
- `expected_r2 = expected_ratio <= 0.03`
- `expected_pass = expected_r1 AND expected_r2`

## Coverage Requirements
The parity dataset should include at minimum:
- Clear pass cases
- Fail due to R1 only
- Fail due to R2 only
- Boundary cases around ratio 0 and 0.03
- Warmup/invalid-data style records (marked with expected fail reason)

## Sign-off Condition
Phase 1 is not complete until dataset format and expected-outcome semantics are approved.
