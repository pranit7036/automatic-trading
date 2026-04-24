# Universe Input Contract (Phase 1)

Version: `v1.0`
Phase: `Phase 1`
Status: `Draft for Sign-off`

## Source File
- Primary input: `Dhan - Nse Fno Lot Size.csv`

## Required Column
- `Symbol` (primary identifier for scanner processing)

## Observed Columns in Current File
- `All Companies`
- `Screener`
- `Symbol`
- `Lot Size (Apr 2026)`
- `Lot Size (May 2026)`
- `Lot Size (Jun 2026)`

## Symbol Rules
- Treat `Symbol` as canonical key.
- Trim spaces and normalize to uppercase in implementation.
- Blank symbols are invalid rows.
- Duplicate symbols must be deduplicated with deterministic policy (define in Phase 2 implementation doc).

## Inclusion Toggle Requirement
- Runtime config key: `include_indices` (boolean)
- Behavior:
  - `false`: include only stock symbols.
  - `true`: include stock symbols plus index symbols.

## Practical Classification Hint
Given current data shape, index candidates can be identified via `Screener` URL containing `/index/`.

## Out of Scope (Phase 1)
- Lot size columns in scanner pass/fail logic.
- Contract sizing and risk sizing use of lot sizes.

## Acceptance Requirement
Universe schema and inclusion toggle behavior must be signed off before Phase 2 starts.
