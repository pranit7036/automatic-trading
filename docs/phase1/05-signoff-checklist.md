# Phase 1 Sign-off Checklist

Phase: `Phase 1 - Requirement Capture and Rule Formalization`
Gate Policy: `All items below must be approved before Phase 2 work starts`

## A. Scanner Rule Lock
- [ ] R1 formula approved exactly as documented.
- [ ] R2 ratio definition and threshold approved exactly as documented.
- [ ] Rolling window semantics (includes current day) approved.

## B. Universe Contract Lock
- [ ] `Symbol` accepted as primary identifier.
- [ ] Inclusion toggle `include_indices` behavior approved.
- [ ] Index-vs-stock classification heuristic approved for current CSV.
- [ ] Lot size exclusion from scanner logic approved.

## C. Schedule and Workflow Lock
- [ ] EOD scan window assumptions approved.
- [ ] T-1 daily selection workflow approved.
- [ ] 5m to 15m execution-timeframe note approved as downstream dependency.

## D. Parity Validation Prerequisites
- [ ] Parity dataset schema approved.
- [ ] Expected output semantics approved.
- [ ] Fixed sample symbols/dates agreed.
- [ ] Acceptance criteria for pass/fail parity agreed.

## E. Sign-off Metadata
- Strategy Owner Name: ____________________
- Sign-off Date (IST): ____________________
- Rule Spec Version Signed: ____________________
- Notes: ____________________

## Sign-off Result
- [ ] Phase 1 Approved -> Phase 2 may begin
- [ ] Phase 1 Not Approved -> Phase 2 remains blocked
