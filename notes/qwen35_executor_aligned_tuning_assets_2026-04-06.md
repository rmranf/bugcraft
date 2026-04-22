# qwen3.5 Executor-Aligned Tuning Assets

## Summary

Built the first tuning handoff assets from the clean `ours-lite + qwen3.5-9b-local` 82-bug run.

Source run:
- [summary.txt](/c:/bugcraft/bugcraft/experiments/results/run_logs/2026-04-06/ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13/summary.txt)

Output directory:
- [qwen35_ours_lite_clean82_2026-04-06](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06)

## Assets

Bug-disjoint split:
- [bug_split.json](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/bug_split.json)
- [bug_split_summary.json](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/bug_split_summary.json)

Execution-contract datasets:
- [execution_contract_positive_examples_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_positive_examples_v1.jsonl)
- [execution_contract_failure_queue_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_failure_queue_v1.jsonl)

Builder script:
- [build_qwen35_tuning_assets.py](/c:/bugcraft/bugcraft/experiments/tools/build_qwen35_tuning_assets.py)

## Split

- `train`: 52 bugs
- `dev`: 15 bugs
- `test`: 15 bugs

The split is bug-disjoint and deterministic with `seed=42`.

Train distribution:
- `iteration_limit_exceeded`: 34
- `macro_bad_payload`: 5
- `thought_action_parse_failed`: 5
- `judgment_missing_classification`: 2
- `reflection_parse_failed`: 2
- `step_cluster_parse_failed`: 1
- `invalid_window_handle`: 2
- `success`: 1

## Dataset Meaning

`execution_contract_positive_examples_v1.jsonl`
- Positive step-level examples extracted from action logs
- Kept only steps where the runtime feedback marked the action as `CORRECT`
- These are useful as seed SFT positives for contract-first tuning
- Count: `747`

`execution_contract_failure_queue_v1.jsonl`
- Train-split failure cases from the execution-contract family
- Includes:
  - `macro_bad_payload`
  - `thought_action_parse_failed`
  - `judgment_missing_classification`
  - `reflection_parse_failed`
  - `step_cluster_parse_failed`
- Each row carries:
  - bug metadata
  - bug report text
  - step clusters
  - raw log tail
  - last observed thought/action block
  - source file paths
- This is a curation/repair queue, not final gold SFT yet
- Count: `15`

## Recommended Next Step

1. Freeze this split and do not reshuffle it.
2. Manually or semi-automatically label the `execution_contract_failure_queue_v1` rows into gold outputs.
3. Run a contract-first LoRA/SFT pass using:
   - positives from `execution_contract_positive_examples_v1`
   - repaired gold rows from `execution_contract_failure_queue_v1`
4. Re-evaluate on the fixed `dev` split before touching behavior-loop tuning.

## Important Boundary

Allowed:
- syntax/contract tuning
- schema completion
- field completion
- action DSL formatting stabilization

Not allowed:
- semantic rewrite during execution
- executor changing the action meaning for the model

Short version:
This asset pack is the right starting point for `executor-aligned contract-first tuning`, not behavior-loop tuning yet.
