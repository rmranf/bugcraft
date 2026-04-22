# 발표 상세 정리: 구조, 데이터, 학습, 테스트, 실험 세부사항

Date: 2026-04-10 KST

## 1. 발표에서 먼저 보여줄 구조 설명

### 시스템 한 줄

`우리 시스템은 버그 리포트를 구조화된 재현 계획으로 바꾸고, 그 계획을 Minecraft 안에서 실행한 뒤, 실패 로그를 다시 학습 데이터로 환원하는 closed-loop QA 재현 시스템이다.`

### 파이프라인 전체 구조

| 단계 | 역할 | 실제 구현 대응 |
|---|---|---|
| Bug Report 입력 | 사용자 버그 설명, 환경, 재현 단서 수집 | bug report json / issue context |
| Post Processing | 핵심 단서 추출, trigger 정리, 실행 가능한 형태로 구조화 | `TriggerExtractor`, context loader, normalizer |
| Step Synthesizer | 버그 리포트를 step/cluster 형태의 재현 계획으로 변환 | `step_synth` |
| Action Model | 현재 화면과 step을 보고 다음 명령 생성 | `action_model` |
| Execution Agent | Minecraft에 키/마우스/명령을 실제로 넣음 | macro API, runner, executor |
| QA Analyzer | 성공/실패 로그 분석, 원인 분류 | per-bug json, audit, failure taxonomy |
| Feedback / Replanning | 실패를 다시 학습 데이터로 바꾸거나 재시도 기준으로 환원 | contract tuning, command-semantic tuning |

### 핵심 메시지

- 논리 아키텍처는 QA reproduction architecture와 같다.
- 구현은 완전히 독립 마이크로서비스가 아니라, 일부 모듈이 코드 레벨에서 결합되어 있다.
- 하지만 입력 -> 계획 -> 실행 -> 분석 -> 재학습이라는 큰 흐름은 동일하다.

## 2. 코드 기준 구조 설명

### 엔트리포인트

- `run_ours_lite.py`
  - 실제로는 `experiments.ours_lite.runner.main()`을 호출한다.

### 전체 실행 파이프라인

- `experiments/ours_lite/pipeline.py`
  - 전체 실험 실행의 메인 오케스트레이터
  - 여기서:
    - bug context 로드
    - trigger extraction
    - step synthesis
    - action execution
    - 로그 저장
    - 결과 json 생성
    를 연결한다.

### Step Synthesizer

- `step_synth/chains.py`
  - bug report, wiki/web context 등을 받아 step cluster를 만든다.
  - 내부적으로:
    - structured output parser
    - schema repair
    - node extraction
    - step cluster parsing
    를 수행한다.

### Action Model

- `action_model/chains.py`
  - 현재 화면 상태와 현재 step을 입력으로 받아 `thought + command_list`를 생성한다.
  - judgment / reflection도 여기서 생성한다.
  - action DSL contract는 이 파일에서 강하게 관리한다.

### Runtime / Executor

- `action_model/utils.py`
- `action_model/macro_api.py`
- `experiments/common/*`
  - foreground/session readiness
  - macro runtime safety
  - failure taxonomy
  - endpoint override
  - comparable runner
  같은 실행 안정화 계층이 여기 있다.

## 3. 모델이 어디에 어떻게 들어가는가

### 기본 구조

우리 시스템에는 LLM이 크게 두 위치에 들어간다.

1. `step_synth model`
- bug report -> step cluster 생성
- 현재는 보통 base model 사용

2. `action_model`
- 현재 화면 + 현재 step -> 실제 Minecraft action/command 생성
- 여기서 contract-first, command-semantic adapter를 붙여 실험함

### 왜 두 모델로 분리해서 보나

- `step_synth`는 계획 생성에 가깝다.
- `action_model`은 저수준 실행 명령 생성에 가깝다.
- 현재 실패 분석 결과, 가장 큰 병목은 후자다.
- 그래서 최근 튜닝은 `action_model` 쪽 정렬에 집중했다.

### 현재 핵심 포인트

- 1차 학습: `contract-first`
  - `thought_action`, `judgment`, `reflection` 형식 안정화
- 2차 학습: `command-semantic`
  - Minecraft 명령 의미/버전 호환 정렬

## 4. 데이터는 정확히 무엇을 쓰는가

### 평가용 버그 셋

- clean reproducible bug set: `82`
- split:
  - `train = 52`
  - `dev = 15`
  - `test = 15`

### 왜 82개를 쓰는가

- reproducible한 crash-bug subset만 남긴 clean set이기 때문이다.
- 발표에서 중요한 건 “아무 버그나 한 것이 아니라 재현 가능한 clean subset을 기준으로 했다”는 점이다.

### clean 82의 원래 종료 코드 분포

| 종료 코드 | 건수 |
|---|---:|
| `iteration_limit_exceeded` | `53` |
| `macro_bad_payload` | `8` |
| `thought_action_parse_failed` | `8` |
| `judgment_missing_classification` | `4` |
| `invalid_window_handle` | `3` |
| `reflection_parse_failed` | `3` |
| `step_cluster_parse_failed` | `2` |

### 하지만 우리가 더 중요하게 보는 건 root cause

재분석 결과:

| 근본 원인 | 건수 |
|---|---:|
| `command_semantic_loop` | `53` |
| `parser_contract_error` | `13` |
| `command_payload_error` | `7` |
| `window_runtime_error` | `4` |
| `behavior_loop` | `2` |
| `success` | `2` |
| `step_synth_contract_error` | `2` |
| `connection_timeout` | `1` |

### 왜 이 재분석이 중요한가

- 겉보기 종료 코드는 loop다.
- 하지만 대부분은 순수 행동 문제라기보다
  - 잘못된 명령 생성
  - 같은 family 재시도
  - 실패 메시지를 보고도 전략 전환 못함
  으로 생긴 `command-semantic loop`다.

## 5. 1차 학습: Contract-First를 어떻게 했는가

### 목적

- parser가 읽을 수 있는 구조를 안정적으로 출력하게 만들기
- 즉:
  - `macro_bad_payload`
  - `thought_action_parse_failed`
  - `judgment_missing_classification`
  - `reflection_parse_failed`
  를 줄이기 위한 학습이다.

### 1차 데이터

| 항목 | 개수 |
|---|---:|
| positive examples | `747` |
| reviewed gold total | `15` |
| training-ready gold | `10` |
| canonical training set | `757` |
| mixed goldx10 set | `847` |

### 1차 학습 입력

학습 입력에는 이런 정보가 들어간다.
- bug context 요약
- 현재 step cluster
- 최근 trajectory 요약
- target type
  - `thought_action`
  - `judgment`
  - `reflection`
- action DSL 규칙

### 1차 학습 출력

정답 출력은 항상 exact structured target 하나다.

예시 1: thought_action
```json
{
  "thought": "Singleplayer 버튼을 눌러 다음 화면으로 이동한다.",
  "command_list": ["click_place(17)"]
}
```

예시 2: judgment
```json
{
  "reasoning": "The intended step was completed and the UI changed as expected.",
  "classification": "CORRECT"
}
```

예시 3: reflection
```json
{
  "reflection": "The command failed because the game reported an invalid argument.",
  "classification": "FAILURE"
}
```

### 1차에서 의도적으로 안 한 것

- command meaning rewrite
- semantic rewrite
- executor가 대신 정답 의미로 바꿔 실행하는 것

즉:
`형식은 학습시키되, 의미를 실행기가 대신 고쳐주진 않는다.`

## 6. 2차 학습: Command-Semantic을 어떻게 했는가

### 왜 2차 학습이 필요한가

1차 학습 후에도 이런 문제가 남았다.
- `/gamemode` family confusion
- `/give` 명령 버전 불일치
- `/tp`, `/summon`, `/setblock` 인자/문법 오류
- invalid command 이후 같은 family 반복

즉 형식은 맞아도 실제 Minecraft 명령 의미가 틀릴 수 있다.

### 2차 데이터

| 항목 | 개수 |
|---|---:|
| positive command examples | `452` |
| failure queue | `70` |
| gold draft | `70` |
| training-ready gold | `27` |
| canonical training set | `479` |
| mixed goldx10 set | `722` |

### 주요 command family 분포

| family | 개수 |
|---|---:|
| `gamemode` | `21` |
| `give` | `12` |
| `tp` | `7` |
| `summon` | `4` |
| `kill` | `2` |
| `setblock` | `1` |

### 2차 학습 입력

입력에는 다음이 들어간다.
- 현재 버그 문맥
- 최근 trajectory prefix
- 현재 상태 요약
- 모델이 방금 낸 잘못된 명령
- 게임이 돌려준 실패 메시지
- command family 정보

예시:
- 잘못된 명령: `/give @s bundle{...}`
- 실패 메시지: `Unknown or incomplete command`
- family: `give`
- 버전 정보 또는 관련 step 문맥

### 2차 학습 출력

출력은:
- 해당 상황에서 올바른 단일 command
- 또는 올바른 command_list

즉 2차 학습은:
`잘못된 Minecraft command를 실제로 맞는 command로 교정하는 능력`
을 학습시킨다.

## 7. 테스트 때 입력/출력은 정확히 무엇인가

### 온라인 실행 시 입력

모델은 다음 정보를 입력으로 받는다.

1. bug report에서 나온 현재 step/cluster
2. 현재 Minecraft 화면 스크린샷
3. annotation/OCR/parsed GUI target
4. 최근 trajectory
5. 이전 thought/action/reflection 기록

### 온라인 실행 시 출력

모델 출력은 다음 중 하나다.
- `thought + command_list`
- `judgment`
- `reflection`

### 실행기 입력/출력

실행기는 모델 출력 command를 받아:
- 키 입력
- 마우스 클릭
- slash command 입력
- 대기
를 수행한다.

그 결과로:
- action log
- per-bug json
- failure code
- root cause audit
가 남는다.

## 8. 실험은 실제로 어떤 순서로 도는가

### 오프라인

1. 학습 데이터 구축
2. LoRA / QLoRA 학습
3. offline eval
   - raw parse success
   - post-validation valid
   - invalid command rate
   - family별 failure count

### 온라인

1. online dev subset
2. dev 15 full
3. test 15 full
4. clean 82 rerun

### 왜 이렇게 나누는가

- offline은 형식/명령 의미 스모크 체크
- online은 실제 Minecraft에서 동작하는지 보는 단계
- 둘을 섞어 말하면 안 된다.

## 9. 지금까지 실제로 얻은 핵심 결과

### clean 82에서 처음 본 것

- 겉보기엔 `iteration_limit_exceeded`가 가장 컸다.
- 그래서 처음엔 behavior loop가 main front처럼 보였다.

### root cause를 다시 봤더니

- 대부분은 command-semantic loop였다.
- 즉:
  - 행동이 멍청해서 루프 도는 게 아니라
  - 명령을 틀리고
  - 실패 메시지를 보고도 같은 family를 다시 시도한 것이다.

### 이게 왜 중요한가

- behavior tuning을 먼저 하면 증상만 건드린다.
- command-semantic을 먼저 줄여야 residual behavior를 깨끗하게 볼 수 있다.

## 10. 실험 설계의 핵심 주장

### 주장 1

`종료 코드만 보면 안 되고, root cause를 따로 봐야 한다.`

### 주장 2

`contract 문제와 command-semantic 문제를 먼저 줄인 뒤에야, 진짜 behavior failure를 해석할 수 있다.`

### 주장 3

`따라서 튜닝 순서는 behavior-first가 아니라 contract-first -> command-semantic-first -> behavior-last가 맞다.`

## 11. 발표에서 꼭 말해야 하는 실험 세부사항

### 학습 세부사항

- base model: `Qwen3.5-9B`
- 1차: contract-first QLoRA
- 2차: command-semantic QLoRA
- oversampling:
  - reviewed / vetted gold를 `10x`
- split:
  - clean 82 bug-disjoint split

### 테스트 세부사항

- step/base model과 action/adapter model을 분리 가능
- step_synth는 base model
- action_model은 adapter model
- online 평가는 실제 Minecraft 실행까지 포함

### 평가 지표

1. contract 계열
- raw parse success
- post-validation valid

2. command-semantic 계열
- invalid command rate
- family별 failure count
- family confusion rate

3. end-to-end 계열
- success rate
- failure distribution
- command-semantic loop 감소 여부

## 12. 예상 질문별 방어 포인트

### "그냥 프롬프트 잘 짜는 거 아니냐?"

아니다.
- 우리는 failure를 root cause 단위로 재분류했고
- 그에 맞는 학습 데이터셋과 단계적 QLoRA 설계를 제안했다.

### "왜 이게 behavior가 아니라 command-semantic이냐?"

- clean 82 결과를 재분석했을 때,
- `iteration_limit_exceeded 55` 중 `53`이 invalid command 신호를 동반했다.
- 즉 루프의 실질 원인은 command failure였다.

### "무슨 정보를 학습하냐?"

- 1차는 실행 구조/형식
- 2차는 명령 의미, family 구분, 버전 호환, 오류 메시지 기반 교정

### "테스트 때 모델 입력이 뭐냐?"

- 현재 step
- 현재 화면
- annotation/OCR
- 최근 trajectory

### "출력은 뭐냐?"

- thought + command_list
- judgment
- reflection

### "기존 연구 대비 뭐가 새롭냐?"

- BugCraft는 end-to-end crash reproduction의 기준선을 제시했다.
- 우리는 그 위에서 실패를 더 세밀하게 재분류하고,
  local model을 단계적으로 정렬하는 학습 루프를 추가했다.

## 13. 발표 마지막 정리 문장

`우리는 Minecraft crash bug reproduction의 실패를 단순 loop로 보지 않고, command-semantic loop라는 더 구체적 병목으로 재해석했다. 이 분석을 바탕으로 contract-first와 command-semantic-first라는 단계적 학습 전략을 설계했고, 이는 게임 QA 재현 에이전트의 실질적인 개선 방향을 제시한다.`
