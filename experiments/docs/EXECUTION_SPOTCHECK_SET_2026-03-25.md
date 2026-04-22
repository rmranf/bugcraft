# Execution Spot-Check Set (2026-03-25)

This document defines the first execution-linked validation slice after the descriptor audit.

Goal:
- test whether descriptor quality correlates with downstream execution usefulness
- avoid running all 86 cases end-to-end
- focus on a balanced 9-case subset

## Selection Rule

Choose 3 cases from each descriptor label:
- `GOOD`
- `WEAK`
- `FAULTY`

These labels come from [`EXTRACTOR_DESCRIPTOR_AUDIT_2026-03-25.md`](./EXTRACTOR_DESCRIPTOR_AUDIT_2026-03-25.md).

## Selected Cases

### GOOD

- `MC-198414`
  - invalid spawnpoint angle -> die -> rejoin
  - good test of multi-step order-sensitive descriptor

- `MC-161882`
  - bee sting effect + inventory open
  - compact and clean inventory/effect trigger

- `MC-180257`
  - invalid `LodestonePos` command
  - direct command-heavy trigger with low ambiguity

### WEAK

- `MC-147152`
  - teleport to NaN dragon position
  - useful for testing whether missing explicit trigger state hurts execution

- `MC-268879`
  - wolf armor damage / item frame chain
  - useful for testing command-heavy literal action drift

- `MC-270475`
  - poisoned command history / chat reopen crash
  - useful for testing under-assertion of the actual trigger

### FAULTY

- `MC-272406`
  - schema robustness failure case
  - useful for checking whether contract fix improves downstream viability

- `MC-198725`
  - wrong UI-state contamination
  - useful for testing misleading descriptor side effects

- `MC-213788`
  - comment-driven drift away from original scenario
  - useful for testing whether alternative-trigger contamination hurts execution

## Recording Template

For each case, record:

- `bug_id`
- `descriptor_label`
- `full_execution_attempted` (`Y/N`)
- `execution_success` (`Y/N`)
- `crash_or_freeze_observed` (`Y/N`)
- `failure_stage`
  - step synthesis
  - environment setup
  - action execution
  - no crash reproduced
  - descriptor mismatch suspected
- `descriptor_helped` (`Y/N`)
- `short_note`

## Expected Analysis

The core comparison is:

- Do `GOOD` descriptors lead to higher execution usefulness than `WEAK` or `FAULTY` ones?
- Do `WEAK` descriptors fail mainly because they are under-informative?
- Do `FAULTY` descriptors fail mainly because they mislead setup or action choice?

## Immediate Next Step

Before running the 9-case set:

1. land the `MC-272406` robustness fix
2. rerun extractor eval
3. confirm `MC-272406` no longer collapses to empty output
