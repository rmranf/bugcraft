## qwen3.5 Contract-First Eval Plan

Date:
- 2026-04-07 KST

Primary adapter:
- `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase2_mixed`

Reference adapter:
- `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase1_warmup`

Goal of this stage:
- do **not** judge overall success rate first
- first judge whether the adapter improves executor-aligned contract output

In plain words:
- we first check whether the model now speaks our action/judgment/reflection format more reliably
- only after that do we interpret online bug-running results

## 1. Evaluation Order

Use this exact order:
1. offline contract eval
2. online dev subset
3. dev 15 bug full
4. freeze setup
5. test 15 bug full
6. clean 82 full rerun

## 2. Offline Contract Eval

### Primary metrics

These three are the first pass/fail gate:
- `raw_parse_success`
- `post_validation_valid`
- `semantic_accept`

### What counts as a good result

Good:
- `raw_parse_success` clearly increases
- `post_validation_valid` clearly increases
- `semantic_accept` stays flat or improves

Bad:
- format metrics go up but `semantic_accept` clearly drops
- only post-validation improves, but raw first-pass quality does not move

Interpretation:
- if parse validity improves without semantic drift, the adapter is working as intended
- if validity improves but semantic meaning gets worse, the adapter is overfitting to format only

## 3. Online Dev Subset

### Why a subset first

We should not jump straight into full dev 15.
First we want a fast online check that covers:
- contract-heavy failures
- one or two semantic/loop sentinels

### Recommended online dev subset

Use these 6 bugs first:
- `MC-153355`
  - previous front: `executor/parser/reflection_parse_failed`
- `MC-154668`
  - previous front: `executor/runtime/macro_bad_payload`
- `MC-178259`
  - previous front: `executor/parser/thought_action_parse_failed`
- `MC-259240`
  - previous front: `executor/parser/judgment_missing_classification`
- `MC-161882`
  - previous front: `executor/logic/iteration_limit_exceeded`
  - loop subtype: `loading_or_ingame_state_misread_loop`
- `MC-269644`
  - previous front: `executor/logic/iteration_limit_exceeded`
  - loop subtype: `unknown_command_retry_loop`

### Why these 6

This subset gives us:
- reflection contract sentinel
- action payload sentinel
- thought/action parse sentinel
- judgment sentinel
- two loop/semantic sentinels

It is the smallest useful online check before dev 15.

## 4. Full Dev 15

Dev 15 bug list:
- `MC-153355`
- `MC-154668`
- `MC-161882`
- `MC-178259`
- `MC-195544`
- `MC-198414`
- `MC-241774`
- `MC-250919`
- `MC-250939`
- `MC-259240`
- `MC-261620`
- `MC-268172`
- `MC-268882`
- `MC-269644`
- `MC-272406`

Current dev 15 reference fronts from pre-tuning run:
- `iteration_limit_exceeded`: 7
- `macro_bad_payload`: 2
- `thought_action_parse_failed`: 2
- `reflection_parse_failed`: 1
- `judgment_missing_classification`: 1
- `invalid_window_handle`: 1
- `step_cluster_parse_failed`: 1

## 5. Decision Gates

### Gate A: offline -> online dev subset

Move to online subset if:
- `raw_parse_success` improves
- `post_validation_valid` improves
- `semantic_accept` is not materially worse

### Gate B: online dev subset -> dev 15 full

Move to dev 15 if:
- contract-family failures on the 6-bug subset clearly decrease
- no obvious semantic drift appears in the loop sentinels

Good migration examples:
- `macro_bad_payload` -> `iteration_limit_exceeded`
- `thought_action_parse_failed` -> `iteration_limit_exceeded`
- `judgment_missing_classification` -> clean executable run or logic failure

Bad migration examples:
- parser failures disappear but actions become obviously wrong
- loop sentinels become more chaotic or regress into malformed commands

### Gate C: dev 15 full -> test 15 full

Move to test if:
- parse/payload/classification family shrinks on dev 15
- online behavior does not obviously collapse
- dominant failure distribution shifts away from parser/contract toward behavior/logic

### Gate D: test 15 -> clean 82 rerun

Move to full rerun if:
- dev result is stable
- test result is non-regressive
- no new severe failure family dominates

## 6. Interpretation Rules

### What is a success for this stage

At this stage, success is not only:
- more reproduced bugs

It also includes:
- fewer malformed executable outputs
- fewer parser-family failures
- fewer payload failures
- cleaner migration into behavior-level failures

### What counts as meaningful progress

Meaningful progress:
- `macro_bad_payload`, `thought_action_parse_failed`, `judgment_missing_classification`, `reflection_parse_failed` go down
- `iteration_limit_exceeded` stays similar or becomes a larger share

Why:
- that means the model is getting past the interface layer and failing later, inside actual behavior

## 7. Server Deliverables We Need

For offline eval, ask the server side to return:
- prediction JSONL
- aggregate metrics JSON
- if possible, raw outputs for a small manual sample

Important fields per sample:
- `sample_id`
- `target_type`
- `raw_parse_success`
- `post_validation_valid`
- `semantic_accept`
- optional `regen_count`

## 8. Short Practical Summary

Use `phase2` as the main adapter.
First prove that contract output got better offline.
Then run the 6-bug dev subset.
Then run dev 15.
Only after that should we decide whether to spend test/full rerun budget.
