# Ours-Lite Qwen3.5 Full-82 Summary

Date: 2026-04-06 KST

## Run

- Session: `ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13`
- Run log: `experiments/results/run_logs/2026-04-06/ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13/summary.txt`
- State: `experiments/results/run_logs/2026-04-06/ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13/state.json`
- Model: `qwen3.5-9b-local`
- Entrypoint: `run_ours_lite.py`

## Headline

- Total bugs: `82`
- Success: `1`
- Failure: `81`
- Successful bug: `MC-277955`

## Failure Distribution

- `executor / logic / iteration_limit_exceeded`: `53`
- `executor / runtime / macro_bad_payload`: `8`
- `executor / parser / thought_action_parse_failed`: `8`
- `executor / parser / judgment_missing_classification`: `4`
- `executor / environment / invalid_window_handle`: `3`
- `executor / parser / reflection_parse_failed`: `3`
- `step_synth / parser / step_cluster_parse_failed`: `2`

## Interpretation

- `ours-lite + qwen3.5` now reaches action-stage reliably enough to finish the full 82-bug run.
- The dominant front is no longer session/foreground contamination.
- The dominant front is also no longer parser-first.
- The main front is now `behavior / loop`, represented by `iteration_limit_exceeded = 53`.

In short:

- Baseline qwen3.5 was still parser/contract-heavy.
- Ours-lite qwen3.5 pushes a much larger share of failures into behavior-stage execution.

## What This Means

This is a good sign.

It means the current ours-lite pipeline is better aligned with `qwen3.5-9b-local` than the BugCraft baseline pipeline. The model is not mostly dying at the interface layer anymore. It is now mostly getting far enough to fail inside actual decision-making / action-loop behavior.

## Practical Next Step

### Priority 1: Behavior Loop Tuning

Because `iteration_limit_exceeded` is now overwhelmingly dominant, the next main work should move from parser cleanup to behavior improvement.

Recommended order:

1. Extract the `53` loop cases into a tuning / analysis set.
2. Group them by loop subtype and screen-state confusion pattern.
3. Separate two tracks:
   - action validity cleanup
   - state interpretation / menu-vs-ingame behavior tuning
4. Keep parser fixes limited to cheap residual cleanup only.

### Priority 2: Residual Interface Cleanup

Still worth fixing, but now secondary:

- `macro_bad_payload` (`8`)
- `thought_action_parse_failed` (`8`)
- `judgment_missing_classification` (`4`)
- `reflection_parse_failed` (`3`)

These are no longer the main story. They are residuals.

## Recommended Handoff Sentence

`ours-lite + qwen3.5 completed the full 82-bug run with 1 success and 81 failures. The dominant front is now executor/logic/iteration_limit_exceeded (53), which means the pipeline is reaching behavior-stage execution and the next priority should be behavior-loop tuning rather than more infrastructure stabilization.`
