# qwen3.5 Current State And Tuning Handoff

기준 시점: 2026-04-04 KST

## 1. 한 줄 요약

현재 `qwen3.5-9b-local`은 BugCraft 파이프라인을 기술적으로 실행할 수는 있지만, 성공률은 매우 낮고 주된 실패는 아직 `parser/contract layer`와 `behavior loop`에 있습니다.  
우리 `ours-lite` 파이프라인은 더 좋은 신호가 있었지만, 최신 10-bug rerun은 현재 RDP 세션의 `foreground/session contamination`으로 무효에 가깝습니다.

## 2. 현재 실험 설정

- 모델: `qwen3.5-9b-local`
- endpoint: `http://203.234.62.35:8002/v1`
- API key: 없음
- 요청 조건:
  - `chat_template_kwargs.enable_thinking=false` 필요
  - `guided_json` 계열 미지원
- 관련 설정 파일:
  - [`.env`](/c:/bugcraft/bugcraft/.env)
  - [`config.yaml`](/c:/bugcraft/bugcraft/experiments/configs/config.yaml)

## 3. 지금까지 한 안정화 작업

핵심은 모델을 똑똑하게 만든 게 아니라, 실행기를 끝까지 관찰 가능하게 만든 것입니다.

- hard crash -> bug 단위 typed failure
- world deployment unique slot + staging copy
- launch -> window attach 안정화
- stale hwnd rebind
- macro runtime safety
- screenshot / foreground / input gate 분리
- failure taxonomy 확장
- full-run resume / timeout / retry 체계

현재 관련 핵심 파일:
- [runner.py](/c:/bugcraft/bugcraft/experiments/baseline/runner.py)
- [minecraft_runner.py](/c:/bugcraft/bugcraft/action_model/minecraft_runner.py)
- [utils.py](/c:/bugcraft/bugcraft/action_model/utils.py)
- [macro_api.py](/c:/bugcraft/bugcraft/action_model/macro_api.py)
- [failure_taxonomy.py](/c:/bugcraft/bugcraft/experiments/common/failure_taxonomy.py)

## 4. baseline qwen3.5 결과 요약

기준 파일:
- [summary_latest_non_session_preferred.csv](/c:/bugcraft/bugcraft/experiments/results/baseline/b0-h/qwen3.5-9b-local/summary_latest_non_session_preferred.csv)

현재 집계:
- 총 `86`
- 성공 `1`
- 다만 이 `1`개 성공은 재실행에서 재현되지 않아 안정적 성공으로 보긴 어렵습니다

주요 front 분포:

| front | count |
|---|---:|
| `executor/parser/thought_action_parse_failed` | 33 |
| `executor/logic/iteration_limit_exceeded` | 28 |
| `model/action_generation/contract_mismatch` | 7 |
| `executor/parser/reflection_parse_failed` | 6 |
| `session_readiness/environment/unapproved_comparable_environment` | 2 |
| `executor/environment/invalid_window_handle` | 2 |
| `executor/parser/judgment_missing_classification` | 2 |
| `step_synth/parser/step_cluster_parse_failed` | 2 |
| `executor/environment/window_not_foreground` | 1 |
| blank front row | 1 |

주요 loop subtype:

| loop subtype | count |
|---|---:|
| `loading_or_ingame_state_misread_loop` | 13 |
| `world_selection_confusion_loop` | 5 |
| `crosshair_as_menu_context_loop` | 5 |
| `unknown_command_retry_loop` | 3 |

contract mismatch subtype:

| subtype | count |
|---|---:|
| `command_non_string_argument` | 3 |
| `click_place_invalid_arity` | 3 |
| `press_missing_key_argument` | 1 |

## 5. baseline 결과 해석

핵심 해석은 이렇습니다.

- 지금 `0%`에 가까운 이유는 모델이 아무것도 못해서라기보다, 출력이 BugCraft 파이프라인 계약과 안정적으로 맞지 않아서 parser에서 많이 손실되기 때문입니다.
- parser를 통과한 경우에는 그 다음으로 `behavior loop`가 큽니다.

즉 현재 qwen3.5 baseline의 주된 실패 우선순위는:

1. `thought/action parser`
2. `reflection parser`
3. `DSL contract mismatch`
4. 그 다음 `behavior loop`

쉽게 말하면:

`실행은 되는데, 모델이 말하는 형식과 액션 문법이 우리 파이프라인과 잘 안 맞고, 그걸 넘기면 상태를 잘못 읽고 반복하는 상태`

## 6. 왜 이런 문제가 생기는가

원인은 크게 3개입니다.

1. 출력 형식 불안정
- JSON을 반쯤 내다 자르거나
- labeled text / array / json-like 형식을 섞음
- reflection을 끝까지 닫지 못하는 경우가 있음

2. BugCraft action DSL과 모델의 자연스러운 표현이 안 맞음
- 예: `click_place(13)` 대신 `press(13)` 같은 식으로 자기 식으로 바꾸려는 경향
- 즉 GUI target id와 keyboard key를 혼동함

3. Minecraft 화면 상태 해석이 어려움
- 로딩 중인지
- 메뉴인지
- 인게임인지
- 월드 선택 상태인지
를 자주 헷갈림

## 7. parser/contract 정리 이후의 변화

parser/contract cleanup 이후 대표 subset에서는 `front migration`이 실제로 보였습니다.

대표 run 예시:
- [baseline_full_qwen35_full86_parsercleanup_live2 summary](/c:/bugcraft/bugcraft/experiments/results/run_logs/_archived_contaminated/2026-04-04/baseline_full_qwen35_full86_parsercleanup_live2_2026-04-03_16-56-30/summary.txt)

예시 front 이동:
- `MC-147152`: `executor/logic/iteration_limit_exceeded`
- `MC-149792`: `executor/logic/iteration_limit_exceeded`
- `MC-154668`: `executor/logic/iteration_limit_exceeded`

의미:

`parser/contract residue를 줄이면, 실제 행동 실패가 더 앞으로 드러난다`

## 8. ours-lite 상태

ours-lite는 같은 모델에 대해 baseline보다 더 잘 맞는 신호가 있었습니다.

근거 run:
- [ours_lite_full_full86_live5 summary](/c:/bugcraft/bugcraft/experiments/results/run_logs/2026-03-31/ours_lite_full_full86_live5_2026-03-31_18-14-58/summary.txt)

대표 예:
- `MC-153355`: `executor/logic/iteration_limit_exceeded`
- `MC-154668`: `executor/logic/iteration_limit_exceeded`
- `MC-156389`: `executor/logic/iteration_limit_exceeded`
- `MC-160102`: `executor/environment/invalid_window_handle`

즉 한 줄로:

`같은 qwen3.5라도 우리 파이프라인은 baseline보다 parser residue를 더 줄이고 action stage까지 더 잘 내려가는 신호가 있었다`

## 9. 그런데 latest ours-lite 10-bug rerun은 왜 무효인가

최신 ours-lite 10-bug rerun은 성능 비교용으로 쓰면 안 됩니다.

현재 per-bug 결과:
- [MC-147152.json](/c:/bugcraft/bugcraft/experiments/results/per_bug/MC-147152.json)
- [MC-153355.json](/c:/bugcraft/bugcraft/experiments/results/per_bug/MC-153355.json)
- [MC-160102.json](/c:/bugcraft/bugcraft/experiments/results/per_bug/MC-160102.json)

최신 패턴:
- 10/10 모두 `executor/environment/window_not_foreground`
- 대부분 subtype `no_foreground_window`

쉽게 말하면:

- 마크는 뜸
- 창도 찾음
- 그런데 screenshot 직전에 Windows가 `foreground window = None`을 돌려줌

즉 이건 모델/파이프라인 성능 문제가 아니라:

`현재 RDP 세션이 활성 앞창을 제대로 제공하지 못하는 환경 오염`

## 10. foreground/session 오염에 대해 어디까지 했나

safe-line 안에서 할 수 있는 foreground/session stabilization은 해봤습니다.

관련 파일:
- [utils.py](/c:/bugcraft/bugcraft/action_model/utils.py)
- [foreground_bootstrap.py](/c:/bugcraft/bugcraft/experiments/common/foreground_bootstrap.py)
- [test_window_foreground_gate.py](/c:/bugcraft/bugcraft/tests/test_window_foreground_gate.py)

추가한 것:
- screenshot 직전 hard gate
- `no_foreground_window / different_foreground_window / minimized_target_window / hidden_target_window / zero_sized_target_window` 구분
- target/foreground hwnd, pid, title, class provenance 기록
- `console_window_v1`
- `runner_host_window_v1`
- `helper_window_v1`
bootstrap 시험

최신 단건 확인:
- [action_log_MC-153355_2026-04-04_16-49-38.log](/c:/bugcraft/bugcraft/logs/action_log_MC-153355_2026-04-04_16-49-38.log)

결론:

`helper window까지 띄워도 foreground가 끝까지 None이라, 이건 더 이상 코드 문제가 아니라 현재 세션 문제다`

## 11. 지금 이 세션에서 하지 말아야 할 것

- current RDP 세션에서 ours-lite full/subset을 계속 돌리는 것
- 이 결과를 baseline과 capability 비교에 쓰는 것
- semantic action rewrite
  - 예: `press(13)` -> `click_place(13)`

이건 비교 실험을 오염시킵니다.

## 12. 지금 가장 맞는 결론

현재 상태를 아주 짧게 정리하면:

1. baseline qwen3.5:
   - action stage까지 간다
   - 하지만 parser/contract residue와 behavior loop 때문에 성공률이 매우 낮다
2. ours-lite:
   - earlier run에서는 더 좋은 신호가 있었다
   - 하지만 current RDP session에서는 foreground contamination 때문에 공정 비교가 안 된다
3. 따라서:
   - 지금 가장 의미 있는 다음 작업은 `LLM tuning 준비`다

## 13. LLM 튜닝으로 가야 하는 이유

이제 인프라/attach/startup 문제는 대부분 앞단에서 많이 걷혔습니다.  
남은 큰 실패는 모델이 BugCraft 스타일에 충분히 맞지 않는 쪽입니다.

현재 남은 큰 실패:
- `thought_action_parse_failed`
- `reflection_parse_failed`
- `contract_mismatch`
- `behavior loop`

즉 지금은:

`시스템이 못 돌아서가 아니라, 모델이 BugCraft의 출력 형식/DSL/상태 해석에 덜 맞아서 실패하는 비중이 크다`

## 14. 바로 다음 추천 작업

1. `failure dataset` 추출
- parser fail 사례
- reflection fail 사례
- contract mismatch 사례
- behavior loop 사례

2. 튜닝 목표 분리
- 형식 튜닝
- action DSL 튜닝
- state interpretation 튜닝

3. 작은 LoRA/SFT부터 시작
- 1차: parser / DSL alignment
- 2차: behavior loop reduction

## 15. 최종 한 줄

현재 qwen3.5는 BugCraft 파이프라인을 실행할 수는 있지만 성공률은 낮고, 주된 이유는 parser/contract residue와 behavior loop입니다. ours-lite는 더 좋은 신호가 있었지만, 현재 RDP 세션에선 foreground contamination 때문에 공정 비교가 불가능하므로, 이제는 추가 런보다 LLM 튜닝용 실패 데이터셋 정리가 가장 합리적인 다음 단계입니다.
