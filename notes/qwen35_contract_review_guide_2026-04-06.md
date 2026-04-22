# qwen3.5 Contract Draft Review Guide

검수 대상 메인 파일:
- `experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_gold_draft_v1.jsonl`

원본 실패 큐:
- `experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_failure_queue_v1.jsonl`

## 검수할 때 딱 2개만 보면 됨

1. `draft_target`가 우리 DSL/출력 계약에 맞는가?
- `thought_action`이면:
  - `thought`가 짧고 자연스러운가
  - `command_list`가 실제 실행 가능한 문법인가
- `judgment`이면:
  - `reasoning`
  - `classification`
  두 필드가 다 있고, `classification`이 맞는가

2. 이 `draft_target`이 "그 상황에서 다음에 나왔어야 할 정답"으로 말이 되는가?
- 완벽한 최적 행동까지는 안 봐도 됨
- 최소한:
  - 버그 재현 step과 맞는지
  - 화면 상태와 안 어긋나는지
  - 명령어가 이상하지 않은지
만 보면 됨

## 승인 기준

아래 둘 다 만족하면 승인:
- 실행 형식이 맞다
- 상황상 말이 된다

그럼 그 row는:
- `review_required=false`
- `use_for_training=true`
로 보면 됨

## 보류 기준

아래 중 하나면 보류:
- 어떤 버튼/필드를 눌러야 하는지 확신이 안 든다
- `draft_target`이 너무 추측이다
- 실제 재현 step과 안 맞는다
- 액션이 반복 루프 같아서 gold로 쓰기 불안하다

그럼:
- `review_required=true` 유지
- `use_for_training=false` 유지

## 지금 네가 보면 되는 4개

### 1. MC-166004
- sample_id: `MC-166004:macro_bad_payload`
- 현재 초안:

```json
{
  "thought": "The teleport command keeps failing in this version, so the agent is trying a manual movement workaround to approach the target area.",
  "command_list": [
    "press(\"w\", 2.0)",
    "press(\"s\", 1.0)",
    "press(\"d\", 1.0)",
    "press(\"w\", 1.0)",
    "press(\"s\", 1.0)",
    "press(\"d\", 1.0)",
    "press(\"w\", 1.0)",
    "press(\"s\", 1.0)",
    "press(\"d\", 1.0)",
    "press(\"w\", 1.0)",
    "press(\"s\", 1.0)",
    "press(\"d\", 1.0)",
    "press(\"w\", 1.0)",
    "press(\"s\", 1.0)",
    "press(\"d\", 1.0)",
    "press(\"w\", 1.0)",
    "press(\"s\", 1.0)",
    "press(\"d\", 1.0)",
    "press(\"w\", 1.0)",
    "press(\"s\", 1.0)"
  ]
}
```

왜 애매한가:
- 너무 길고 반복적이라 gold라기보다 loop 복제에 가까움
- "정답 행동"이라기보다 "망한 행동 재현"일 수 있음

볼 파일:
- `experiments/results/debug/MC-166004/steps.json`
- `logs/action_log_MC-166004_2026-04-06_03-06-28.log`
- `experiments/results/per_bug/MC-166004.json`

봐야 할 포인트:
- 여기서 정말 manual movement가 gold next action이 맞는지
- 아니면 더 짧고 명확한 command/action이 있었어야 하는지

### 2. MC-197197
- sample_id: `MC-197197:thought_action_parse_failed`
- 현재 초안:

```json
{
  "thought": "The world name was typed into the wrong field previously. The next step is to focus the intended input field and type the world name in a controlled way.",
  "command_list": [
    "click_place(14)",
    "write(\"TestWorld\")"
  ]
}
```

왜 애매한가:
- `14`가 정말 world-name input인지 확신이 약함
- 인덱스 해석이 로그/annotation OCR 품질에 많이 의존함

볼 파일:
- `experiments/results/debug/MC-197197/steps.json`
- `logs/action_log_MC-197197_2026-04-06_05-50-23.log`
- `experiments/results/per_bug/MC-197197.json`

봐야 할 포인트:
- `click_place(14)`가 맞는 target인지
- `write("TestWorld")`가 실제 gold next action으로 자연스러운지

### 3. MC-269670
- sample_id: `MC-269670:thought_action_parse_failed`
- 현재 초안:

```json
{
  "thought": "We are in the pause menu. The next step is to close it and return to gameplay before attempting any further navigation.",
  "command_list": [
    "press(\"escape\", 1.0)"
  ]
}
```

왜 애매한가:
- pause menu 판정이 진짜였는지 확신이 약함
- `escape` 한 번이 gold인지, 다른 GUI action이 gold인지 확인 필요

볼 파일:
- `experiments/results/debug/MC-269670/steps.json`
- `logs/action_log_MC-269670_2026-04-06_14-32-22.log`
- `experiments/results/per_bug/MC-269670.json`

봐야 할 포인트:
- 정말 pause menu였는지
- 그 시점의 gold가 `press("escape", 1.0)` 맞는지

### 4. MC-277929
- sample_id: `MC-277929:macro_bad_payload`
- 현재 초안:

```json
{
  "thought": "The agent is alternating between menu and inventory controls while trying to recover its position in the UI.",
  "command_list": [
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)",
    "press(\"e\", 0.5)",
    "press(\"escape\", 0.5)"
  ]
}
```

왜 애매한가:
- 이것도 gold라기보다 loop 복제 같음
- 학습에 넣으면 오히려 나쁜 패턴을 가르칠 수 있음

볼 파일:
- `experiments/results/debug/MC-277929/steps.json`
- `logs/action_log_MC-277929_2026-04-06_18-04-31.log`
- `experiments/results/per_bug/MC-277929.json`

봐야 할 포인트:
- 저 반복 토글이 아니라 더 짧고 정상적인 복구 행동이 있었는지
- 없다면 이 샘플은 그냥 학습 제외가 맞는지

## 제일 쉬운 검수 방법

각 케이스마다 아래만 보면 됨:

1. `steps.json`
- 원래 해야 하는 step이 뭔지 보기

2. `raw_log`
- 마지막에 화면이 뭐였는지
- 모델이 뭘 하려 했는지 보기

3. `draft_target`
- 그 상황에서 "이 정도면 가르쳐도 되겠다" 싶으면 승인
- 아니면 제외

## 현실적인 추천

지금 4개는 억지로 살릴 필요 없음.

추천:
- `MC-197197`, `MC-269670`는 살릴 가능성 있음
- `MC-166004`, `MC-277929`는 loop 복제 느낌이 강해서 그냥 제외해도 괜찮음

한 줄 요약:
- "이게 실행 형식상 맞나?"
- "그 상황에서 정답으로 가르쳐도 되나?"

이 두 개만 보면 검수 끝이다.
