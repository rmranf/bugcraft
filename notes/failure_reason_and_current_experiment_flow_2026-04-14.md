# 86개 실패원인 표 + 현재 실험 흐름 정리

기준:
- 전체 결과: [summary_latest_non_session_preferred.csv](C:/bugcraft/bugcraft/experiments/results/baseline/b0-h/qwen3.5-9b-local/summary_latest_non_session_preferred.csv)
- 기준 모델/세트: `baseline b0-h + qwen3.5-9b-local`
- 총 bug 수: `86`
- 성공: `1`

## 1. 86개 주요 실패 front 분포

| 실패 front | 개수 | 쉬운 설명 |
|---|---:|---|
| `executor/parser/thought_action_parse_failed` | `33` | 모델이 다음 행동을 냈지만 형식이 깨져 parser가 못 읽음 |
| `executor/logic/iteration_limit_exceeded` | `28` | 같은 유형의 행동/오판을 반복하다가 제한 횟수를 넘김 |
| `model/action_generation/contract_mismatch` | `7` | action DSL 규약과 맞지 않는 출력을 생성함 |
| `executor/parser/reflection_parse_failed` | `6` | reflection 출력 형식이 깨짐 |
| `session_readiness/environment/unapproved_comparable_environment` | `2` | 비교 가능한 실행 세션 조건 미충족 |
| `executor/environment/invalid_window_handle` | `2` | Minecraft 창 핸들이 깨지거나 프로세스가 먼저 종료됨 |
| `executor/parser/judgment_missing_classification` | `2` | judgment classification 값 누락 |
| `step_synth/parser/step_cluster_parse_failed` | `2` | step_synth 단계에서 plan/cluster 구조 파싱 실패 |
| `executor/environment/window_not_foreground` | `1` | 실행 시점에 Minecraft가 foreground 창으로 잡히지 않음 |
| `executor/runtime/macro_http_error` | `1` | macro API 호출 단계에서 runtime 오류 |
| `session_readiness/environment/conditional_comparable_environment` | `1` | 세션 조건이 비교 실험 기준에 미달 |
| `blank/unknown` | `1` | 명확한 front가 비어 있는 row |

## 2. 86개 주요 loop subtype

| loop subtype | 개수 | 쉬운 설명 |
|---|---:|---|
| `loading_or_ingame_state_misread_loop` | `13` | 로딩/인게임 상태를 혼동해서 같은 행동 반복 |
| `world_selection_confusion_loop` | `5` | 월드 선택/월드 생성 메뉴에서 길을 잃음 |
| `crosshair_as_menu_context_loop` | `5` | 인게임 crosshair 화면을 메뉴처럼 잘못 읽음 |
| `unknown_command_retry_loop` | `3` | 잘못된 명령을 반복해서 다시 시도 |
| `play_button_target_ambiguity` | `1` | Play 계열 버튼 타깃을 헷갈림 |
| `unknown_block_type_retry_loop` | `1` | 블록 타입 관련 오판을 반복 |
| `invalid_command_argument_loop` | `1` | 명령 인자 오류를 반복 |

## 3. 86개 기준 권한/선행조건 관련 판정

이 표는 `failure_code`와 `failure_message` 안의 명시적 신호를 기준으로 본 것입니다.

| 구분 | 개수 | 의미 |
|---|---:|---|
| 명시적 권한 실패 | `0` | `permission_denied`, `world_copy_permission_denied`, `network_blocked` 같은 failure code로 직접 찍힌 경우 |
| 권한/선행조건 의심 후보 | `1` | 최종 failure code는 다르지만 내부 메시지에 `Allow Cheats: OFF` 같은 신호가 섞인 경우 |
| 대표 의심 bug | `MC-250939` | 최종 failure code는 `thought_action_parse_failed`지만, 메시지 안에 `Allow Cheats: OFF` 문구가 포함됨 |

해석:
- `86개 결과표만 기준`으로 보면 권한 문제는 main front가 아니었다.
- 다만 최근 단건 분석에서는 `MC-153355`처럼 `Allow Cheats OFF`가 실제 원인인 케이스가 따로 확인됐다.
- 즉 과거 86개 집계에는 `숨은 precondition failure`가 일부 섞여 있었을 가능성은 있다.

## 4. 현재 실제 실험 흐름

현재 구현은 `멀티 플랜 5개 선택 구조`가 아니라, `단일 step plan + 실행 중 다음 행동 수정` 구조다.

| 단계 | 실제 하는 일 | 현재 코드 대응 |
|---|---|---|
| `1. Bug Report 입력` | `issue.json`, 첨부파일, 버전, 설명을 읽음 | `bug_reports/*/issue.json` |
| `2. 후처리` | 핵심 정보, world/datapack, trigger 후보를 정리 | `experiments/ours_lite/baseline_bridge.py`, `trigger_extractor.py`, `normalizer.py` |
| `3. Step Synthesis` | bug report를 재현 step cluster 1개 흐름으로 변환 | `step_synth/chains.py` |
| `4. Action Generation` | 현재 화면, OCR/annotation, 현재 cluster, recent trajectory를 보고 다음 행동 생성 | `action_model/action_model_agent.py`, `action_model/chains.py` |
| `5. Execution` | action DSL을 실제 Minecraft 입력으로 실행 | `action_model/utils.py`, `action_model/macro_api.py` |
| `6. Feedback 기반 수정` | reflection/judgment/runtime signal을 보고 같은 cluster에서 다음 행동을 다시 생성 | `action_model/action_model_agent.py` |
| `7. 종료 조건 판단` | 성공, iteration limit, 환경 오류, session 오류 등에 따라 종료 | `action_model/action_model_agent.py`, `failure_taxonomy.py` |
| `8. Final QA Summary` | bug 단위 최종 결과 1개 생성 | `per_bug/*.json`, `summary.csv`, 최종 human-readable 요약 |

## 5. 현재 실험 흐름도

```text
Bug Report
  -> Post Processing
  -> Step Synthesis (step cluster 1개 생성)
  -> Action Model
  -> Executor (Minecraft 입력)
  -> Feedback 확인
      -> 성공이면 종료
      -> 실패면 같은 cluster 안에서 다음 행동 다시 생성
      -> 반복 제한/환경 오류면 종료
  -> Final QA Summary 1개 생성
```

## 6. 지금 구조에서 중요한 점

| 항목 | 현재 상태 |
|---|---|
| 후보 계획 5개 생성 | `아직 아님` |
| best-1 계획 선택 | `아직 아님` |
| QA 보고서를 실행 중 그대로 다시 읽음 | `아님` |
| 실행 중 다음 행동 재생성 | `예` |
| 실행 후 사람에게 최종 요약 1개 전달 | `예` |
| 자동 재학습 | `현재 연구 범위 아님` |

## 7. 발표에서 한 줄로 말하면

`현재 우리 실험은 bug report를 step-level plan으로 바꾸고, Minecraft 실행 중에는 현재 화면과 최근 실패 신호를 바탕으로 다음 행동을 반복적으로 수정하며, 종료 후에는 bug 단위 최종 QA summary 1개만 사람에게 전달하는 구조입니다.`
