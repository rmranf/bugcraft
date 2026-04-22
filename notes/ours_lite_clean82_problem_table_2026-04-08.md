# Ours-Lite Clean82 Problem Table

Date: 2026-04-08 KST

Source:

- [summary.txt](C:/bugcraft/bugcraft/experiments/results/run_logs/2026-04-06/ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13/summary.txt)
- [state.json](C:/bugcraft/bugcraft/experiments/results/run_logs/2026-04-06/ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13/state.json)
- [ours_lite_qwen35_full82_summary_2026-04-06.md](C:/bugcraft/bugcraft/notes/ours_lite_qwen35_full82_summary_2026-04-06.md)

## 1. Overall Summary

| Item | Value |
|---|---:|
| Run | `ours_lite_full_qwen35_clean82_live8_2026-04-06_00-46-13` |
| Model | `qwen3.5-9b-local` |
| Pipeline | `ours-lite` |
| Total bugs | `82` |
| Success | `1` |
| Failure | `81` |
| Successful bug | `MC-277955` |

## 2. Failure Distribution

| Failure front | Count | Meaning |
|---|---:|---|
| `executor / logic / iteration_limit_exceeded` | `53` | 행동 루프, 상태 오인, 같은 잘못된 행동 반복 |
| `executor / runtime / macro_bad_payload` | `8` | 명령어 문법/인자 형식이 실행기 계약과 안 맞음 |
| `executor / parser / thought_action_parse_failed` | `8` | 모델이 thought/action을 냈지만 parser가 안정적으로 못 읽음 |
| `executor / parser / judgment_missing_classification` | `4` | judgment 출력에 classification 누락 |
| `executor / environment / invalid_window_handle` | `3` | 실행 중 창 핸들 유효성 상실 |
| `executor / parser / reflection_parse_failed` | `3` | reflection 출력이 잘리거나 형식이 깨짐 |
| `step_synth / parser / step_cluster_parse_failed` | `2` | step_synth 구조화 출력 파싱 실패 |

## 3. Grouped View

| Group | Included fronts | Count |
|---|---|---:|
| `Behavior / loop` | `iteration_limit_exceeded` | `53` |
| `Command / contract / parser` | `macro_bad_payload`, `thought_action_parse_failed`, `judgment_missing_classification`, `reflection_parse_failed`, `step_cluster_parse_failed` | `25` |
| `Environment` | `invalid_window_handle` | `3` |

## 4. Interpretation

| Question | Answer |
|---|---|
| Main problem now? | `behavior loop`가 가장 큼 |
| Infra/session problem still dominant? | 아니오 |
| Parser/contract problem still 있나? | 예, 하지만 main front는 아님 |
| What changed compared to earlier baseline? | parser/contract front에서 많이 내려와 실제 행동 단계 실패가 주로 보이기 시작함 |

## 5. Practical Reading

| Observation | Interpretation |
|---|---|
| `iteration_limit_exceeded = 53` | 파이프라인이 행동 단계까지 충분히 모델을 끌고 가고 있음 |
| `macro_bad_payload + thought_action_parse_failed = 16` | 명령어/출력 계약 학습은 여전히 필요 |
| success `1` only | 실행은 되지만 아직 안정적 재현 수준은 아님 |

## 6. Next Priority

| Priority | Work |
|---|---|
| `1` | `behavior loop` 53건을 튜닝/분석셋으로 추출 |
| `2` | 남은 `command/contract` residual (`macro_bad_payload`, `thought_action_parse_failed`) 줄이기 |
| `3` | loop subtype별 state interpretation 튜닝 |

## 7. One-Line Summary

`ours-lite + qwen3.5 clean 82-run의 주된 실패는 더 이상 infra가 아니라 behavior loop(53건)이며, parser/contract 문제는 residual로 남아 있는 상태다.`
