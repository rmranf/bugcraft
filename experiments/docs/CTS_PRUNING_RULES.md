# Lite Pruning Rules

This document defines the simple pruning policy for the Lite stage.

## Probe Outcome Scores

- `crash`: `+3`
- `no_crash`: `-2`
- `timeout`: `-1`
- `invalid_setup`: `-1`
- `skipped`: `0`

## Default Decision Rule

- If score >= threshold: run full execution
- If score < threshold: prune

Default threshold:
- `1`

## Edge Cases

- If probe generation failed: run full execution
- If no probes were generated: run full execution
- If all probes are `invalid_setup`: run full execution
- If all probes are `no_crash`: skip full execution
- If CTS extraction failed and returned an empty schema: fall back to baseline-like path

## Pseudocode

```text
if probe_generation_failed:
    run_full = True
elif no_probes:
    run_full = True
elif all_invalid_setup:
    run_full = True
elif all_no_crash:
    run_full = False
else:
    score = sum(outcome_scores)
    run_full = score >= threshold
```
