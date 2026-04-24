# Rule Spec v1 (Locked)

Version: `v1.2`
Phase: `Phase 1`
Status: `Draft for Sign-off`

## Objective
Replicate the provided Chartink scanner logic with formula-level parity.

## Locked Rules

## Exact Source Expression (Chartink Parity)
- Query ref: `33489`
- Expression:
  - `( daily volume > daily sma ( daily volume , 20 ) * 0.5 and ( daily max ( 4 , daily high ) - daily close ) / daily max ( 4 , daily high ) <= 0.03 )`

### R1
- Formula: `Daily Volume > SMA(Daily Volume, 20) * 0.5`
- Interpretation:
  - `Daily Volume` is current-day daily volume.
  - `SMA(Daily Volume, 20)` is the 20-session simple moving average of daily volume.

### R2
- Formula:
  - `Ratio = (MAX(Daily High, 4) - Daily Close) / MAX(Daily High, 4)`
  - Condition: `Ratio <= 0.03`
- Interpretation:
  - `MAX(Daily High, 4)` includes the current day and prior 3 sessions.

## Evaluation Semantics
- Timeframe: `Daily`
- Run context: `EOD scan`
- Warmup requirements:
  - R1 requires at least 20 daily bars.
  - R2 requires at least 4 daily bars.
- Null handling:
  - If any required input is missing for a symbol/date, result is `FAIL` with reason code.
- Determinism:
  - Numeric computations should use deterministic rounding policy in implementation phase.

## Pass Logic
A symbol passes scanner selection only if:
- R1 = TRUE
- R2 = TRUE

## Change Control
Any change to formulas, windows, or operators creates a new version (`v1.1+`) and requires parity re-validation.
