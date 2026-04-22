## qwen3.5 Contract-First QLoRA Complete

Date:
- 2026-04-07 KST

Training status:
- completed

Training setup:
- base model: `/home/suho/models/Qwen3.5-9B`
- device: `CUDA_VISIBLE_DEVICES=1`
- phase1 warmup dataset: `757` samples
- phase2 mixed dataset: `847` samples

Artifacts:
- phase1 adapter:
  - `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase1_warmup`
- phase1 final checkpoint:
  - `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase1_warmup/checkpoint-95`
- phase2 adapter:
  - `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase2_mixed`
- phase2 final checkpoint:
  - `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase2_mixed/checkpoint-106`

Final train loss:
- phase1: `0.4094`
- phase2: `0.4009`

Current recommendation:
- use `phase2` adapter as the main candidate
- keep `phase1` as ablation / baseline comparison

## Immediate Next Step

Do not jump straight to full bug reruns.

Use this order:
1. offline contract eval
2. online dev subset
3. dev 15 bug full
4. freeze evaluation setup
5. test 15 bug full
6. full rerun

## What To Measure First

Primary metrics:
- raw parse success
- post-validation valid output
- semantic accept

Interpretation:
- `raw parse success` should go up
- `post-validation valid` should go up
- `semantic accept` should stay flat or improve

Do not use success rate as the first pass/fail gate for this stage.

## Offline Contract Eval Output Shape

The aggregator expects one JSON object per sample with at least:
- `sample_id`
- `target_type`
- `raw_parse_success`
- `post_validation_valid`
- `semantic_accept`
- optional `regen_count`

## Aggregation Command

After generating prediction JSONL:

```bash
python experiments/tools/eval_contract_predictions.py \
  --predictions-path /path/to/contract_eval_predictions.jsonl \
  --output-path /path/to/contract_eval_metrics.json
```

## Gate For Moving To Phase 2 Evaluation

Move forward if:
- parse-family failures clearly decrease
- executable/valid contract output clearly increases
- semantic drift does not obviously worsen

If those three conditions are met:
- proceed to state-interpretation / loop tuning next

## Short Practical Summary

The contract-first adapter is now trained.
The next question is not "did overall success jump yet?"
The next question is:

"Does the model now produce executor-aligned outputs more reliably without hurting action meaning?"
