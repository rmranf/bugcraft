## qwen3.5 Phase2 Offline Contract Eval Summary

Date:
- 2026-04-07 KST

Adapter:
- `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase2_mixed`

Eval scope:
- canonical set
- `execution_contract_training_chat_v1.jsonl`

Important limitation:
- this is **not** a bug-held-out offline split
- so this result is useful as a contract-quality checkpoint
- but it is **not enough** to claim generalization by itself

## Main Metrics

- `sample_count`: `757`
- `raw_parse_success_rate`: `0.996037`
- `post_validation_valid_rate`: `0.994716`
- `semantic_accept_rate`: `0.739762`

## Per Target Type

- `judgment`
  - raw parse success: `1.0`
  - post-validation valid: `1.0`
  - semantic accept: `1.0`
- `reflection`
  - raw parse success: `1.0`
  - post-validation valid: `1.0`
  - semantic accept: `1.0`
- `thought_action`
  - raw parse success: `0.996016`
  - post-validation valid: `0.994688`
  - semantic accept: `0.73838`

## Interpretation

What this means:
- contract format tuning worked very well
- parser-family failures should go down substantially
- judgment/reflection contract is now essentially stable offline

What this does **not** mean:
- online success rate is now high
- behavior loop is solved
- semantic quality is fully solved

The remaining gap is mostly in `thought_action`.
In plain words:
- the model now says things in the right format
- but not every action is yet semantically good

## Decision

This is a **go** signal for online dev subset evaluation.

Reason:
- raw parse success is high enough
- post-validation valid output is high enough
- semantic accept is not perfect, but high enough to justify online checking

## Immediate Next Step

Run the contract-first online dev subset:
- `MC-153355`
- `MC-154668`
- `MC-178259`
- `MC-259240`
- `MC-161882`
- `MC-269644`

## What To Watch In The Online Subset

Good signs:
- `macro_bad_payload` decreases
- `thought_action_parse_failed` decreases
- `judgment_missing_classification` decreases
- `reflection_parse_failed` decreases
- failures migrate into `iteration_limit_exceeded` or other logic-stage fronts

Bad signs:
- parser failures vanish, but actions become clearly semantically worse
- loop sentinels regress into malformed actions
- contract gets cleaner but behavior becomes more chaotic

## Short Practical Summary

The adapter is ready for online checking.
Offline, the contract layer is now very strong.
The next question is whether this cleaner contract survives online execution without causing semantic drift.
