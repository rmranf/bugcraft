# qwen3.5 Contract-First Training Assets

## Summary

아이디어 검토 결과를 반영해, 1차 학습은 `contract-first`로 고정했다.

이번 phase에서 쓰는 target type:
- `thought_action`
- `judgment`
- `reflection`

이번 phase에서 제외:
- `step_clusters`

이유:
- 1차 목표는 행동 개선이 아니라 실행 계약 안정화다
- `step_clusters`는 count가 적고 heterogeneity가 커서 phase1 mixed contract set에서는 제외하는 편이 더 깔끔하다

## Source Assets

기존 자산:
- [execution_contract_positive_examples_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_positive_examples_v1.jsonl)
- [execution_contract_failure_queue_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_failure_queue_v1.jsonl)
- [execution_contract_gold_draft_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_gold_draft_v1.jsonl)

검수 결정:
- [qwen35_contract_review_decisions_2026-04-06.md](/c:/bugcraft/bugcraft/notes/qwen35_contract_review_decisions_2026-04-06.md)

## Final Phase1 Assets

검수 반영본:
- [execution_contract_gold_reviewed_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_gold_reviewed_v1.jsonl)

1차 학습용 gold:
- [execution_contract_gold_training_ready_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_gold_training_ready_v1.jsonl)

chat-style canonical 학습셋:
- [execution_contract_training_chat_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_training_chat_v1.jsonl)

gold 10x oversample mixed 학습셋:
- [execution_contract_training_chat_mixed_goldx10_v1.jsonl](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_training_chat_mixed_goldx10_v1.jsonl)

manifest:
- [execution_contract_training_manifest_v1.json](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_training_manifest_v1.json)

builder:
- [build_qwen35_contract_training_data.py](/c:/bugcraft/bugcraft/experiments/tools/build_qwen35_contract_training_data.py)

## Counts

- positive examples: `747`
- reviewed gold total: `15`
- training-ready gold: `10`

training-ready gold breakdown:
- `thought_action`: `6`
- `judgment`: `2`
- `reflection`: `2`

phase1 canonical training set:
- `757`

phase2 mixed goldx10 set:
- `847`

## Recommended Use

Phase 1:
- dataset: `execution_contract_training_chat_v1.jsonl`
- 목적: 기본 contract 형식 안정화

Phase 2:
- dataset: `execution_contract_training_chat_mixed_goldx10_v1.jsonl`
- 목적: repaired gold upweight로 failure boundary 교정

## Important Boundary

허용:
- SFT / LoRA
- schema-constrained decoding
- reject-and-regenerate
- whitespace / quote canonicalization
- syntax-only repair

금지:
- semantic rewrite
- executor가 모델 대신 action meaning을 바꿔 실행

한 줄 요약:
- 지금부터는 `behavior-first`가 아니라 `contract-first LoRA/SFT`를 먼저 돌리는 게 맞고, 그 바로 전 단계 자산은 이제 다 준비된 상태다.
