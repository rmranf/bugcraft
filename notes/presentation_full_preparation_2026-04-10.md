# 발표 통합 정리본: 구조, 데이터, 학습, 테스트, 질문 대응

Date: 2026-04-10 KST

## 1. 우리 연구를 한 줄로 말하면

`우리는 Minecraft crash bug reproduction에서 겉보기 loop 실패의 대부분이 실제로는 command-semantic loop임을 보였고, 이를 줄이기 위해 contract-first와 command-semantic-first라는 단계적 LLM 튜닝 파이프라인을 설계했다.`

## 2. 꼭 먼저 정의해야 하는 것

### Crash bug

- `crash bug`는 게임이나 프로그램이 비정상 종료되거나, 연결이 끊기거나, 더 이상 정상 진행이 불가능한 상태로 이어지는 버그다.
- Minecraft에서는:
  - 클라이언트 종료
  - `Connection Lost`
  - invalid packet / invalid move player packet
  - 재접속 불가 world state
  등을 포함해 crash-like failure로 본다.

### QA

- `QA(Quality Assurance)`는 소프트웨어 품질을 검증하는 활동이다.
- 이 연구에서 QA는:
  - bug report를 읽고
  - 재현 절차를 만들고
  - 게임에서 실행하고
  - 성공/실패를 분석하는
  자동화된 재현 루프 전체를 의미한다.

## 3. 왜 연구 가치가 있는가

### 문제의 가치

- 게임 bug 재현은 여전히 사람 경험에 크게 의존한다.
- 특히 Minecraft 같은 게임은:
  - 화면 상태 해석
  - 상호작용
  - 버전별 명령 차이
  - 월드/데이터팩/엔티티 상태
  때문에 일반 소프트웨어보다 자동화가 더 어렵다.

### 기존 연구의 한계

- BugCraft는 Minecraft crash bug reproduction을 end-to-end로 다룬 중요한 기준 연구다.
- 하지만 실제 실행 단계에서는:
  - wrong command
  - loop
  - action contract mismatch
  가 크게 남는다.

### 우리가 발전시키는 지점

- 단순 성공률만 보는 것이 아니라 실패를 root cause 단위로 재분석했다.
- 그 결과, behavior loop처럼 보이던 실패 다수가 사실 command-semantic loop임을 보였다.
- 따라서 학습 순서를:
  - behavior-first
  - 가 아니라
  - contract-first -> command-semantic-first -> behavior-last
  로 재설계했다.

## 4. 관련 연구와의 관계

### 기준 연구

1. `BugCraft: End-to-End Crash Bug Reproduction Using LLM Agents in Minecraft`
- bug report부터 action execution까지 연결한 기준선이다.
- 우리는 이 구조를 기반으로 local model alignment와 failure-driven tuning을 추가했다.

### 보조 축

2. `ToolACE`
- function/tool data의 품질과 검증이 중요함을 보여준다.
- 우리는 이를 Minecraft command correction 데이터 설계에 응용한다.

3. `XGrammar`
- structured generation과 constrained decoding이 agent output 안정화에 중요하다는 점을 뒷받침한다.

4. `SLOT`
- structured output accuracy가 agent reliability에 중요하다는 점을 보여준다.
- 우리는 1차 contract-first 학습에서 이 문제를 직접 다뤘다.

## 5. 연구 질문

### 메인 질문

`Minecraft crash bug reproduction에서 local LLM의 주된 실패 원인은 무엇이며, 그 원인에 맞는 단계적 튜닝이 실제 재현 성능을 개선하는가?`

### 세부 질문

1. 실패의 주 원인은 behavior인가, contract인가, command-semantic인가?
2. contract-first 학습은 parser/format 실패를 실제로 줄이는가?
3. command-semantic 학습은 invalid command와 family confusion을 줄이는가?
4. command-semantic을 줄인 뒤 남는 residual failure는 진짜 behavior 문제인가?

## 6. 시스템 구조

### 논리 구조

| 단계 | 역할 |
|---|---|
| Bug Report | 원본 버그 설명 입력 |
| Post Processor | 핵심 정보 정리, trigger 추출, step 준비 |
| Step Synthesizer | bug report를 재현 가능한 step/cluster로 변환 |
| Action Model | 현재 화면과 step을 보고 다음 명령 생성 |
| Execution Agent | 실제 Minecraft 조작 및 명령 실행 |
| QA Analyzer | 로그/성공/실패 분석 |
| Feedback / Replanning | 실패를 데이터/다음 학습으로 환원 |

### 실제 코드 대응

| 역할 | 실제 코드 |
|---|---|
| 엔트리포인트 | [`run_ours_lite.py`](/c:/bugcraft/bugcraft/run_ours_lite.py) |
| 전체 오케스트레이션 | [`experiments/ours_lite/pipeline.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/pipeline.py) |
| bug report -> step | [`step_synth/chains.py`](/c:/bugcraft/bugcraft/step_synth/chains.py), [`step_synth/cli.py`](/c:/bugcraft/bugcraft/step_synth/cli.py) |
| action generation | [`action_model/chains.py`](/c:/bugcraft/bugcraft/action_model/chains.py) |
| trigger extraction | [`experiments/ours_lite/trigger_extractor.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/trigger_extractor.py) |
| normalization | [`experiments/ours_lite/normalizer.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/normalizer.py) |
| execution bridge | [`experiments/ours_lite/baseline_bridge.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/baseline_bridge.py) |
| schema/result objects | [`experiments/ours_lite/schemas.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/schemas.py) |

### 구조를 설명할 때 중요한 문장

`코드가 그림처럼 완전히 독립 모듈로 분리돼 있지는 않지만, 논리적으로는 bug report -> step synthesis -> action execution -> failure analysis -> retraining의 구조를 따른다.`

## 7. 버그 리포트는 어떻게 생겼는가

### 원본 형태

- 원본 입력은 Mojang JIRA 형식의 `issue.json`과 첨부파일 묶음이다.
- 예:
  - [`bug_reports/MC-147152/issue.json`](/c:/bugcraft/bugcraft/bug_reports/MC-147152/issue.json)

### 원본에서 많이 쓰는 필드

| 필드 | 의미 |
|---|---|
| `key` | bug id |
| `fields.summary` | 제목 |
| `fields.description` | 본문 설명, 재현 절차, 로그 |
| `fields.versions` | 보고된 버전 |
| `fields.labels` | 태그 |
| `fields.attachment` | 첨부파일 목록 |
| comments | 추가 설명 |

### 첨부파일 예시

- 스크린샷
- 동영상
- world zip
- datapack

즉:
`원본 입력은 텍스트만 있는 게 아니라, 재현에 필요한 world/영상/스크린샷까지 포함한 JIRA issue bundle이다.`

## 8. 후처리기(Post Processor)는 무슨 일을 하는가

후처리기는 원본 버그 리포트를 바로 실행하는 대신, 실행 가능한 중간 표현으로 바꾼다.

### 8-1. bug_report_text 생성

[`baseline_bridge.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/baseline_bridge.py)의 `load_raw_bug_context()`가:
- version
- title
- description
- comments
를 합쳐서 최종 `bug_report_text`를 만든다.

즉:
`모델이 읽는 텍스트 입력은 원본 JSON 전체가 아니라, 제목/본문/댓글을 합친 정리된 텍스트다.`

### 8-2. world/datapack 탐지

[`step_synth/cli.py`](/c:/bugcraft/bugcraft/step_synth/cli.py)의 `FileProcessor`가:
- 첨부 zip을 풀고
- `level.dat`가 있으면 world
- `pack.mcmeta`가 있으면 datapack
으로 판별한다.

즉:
`첨부파일에서 실험에 필요한 world와 datapack을 자동으로 찾는다.`

### 8-3. trigger candidate 추출

[`trigger_extractor.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/trigger_extractor.py)는 버그 리포트에서 다음 후보를 구조화한다.
- `entities`
- `items`
- `ui_states`
- `environment_states`
- `actions`
- `order_sensitive`
- `notes`
- `uncertainties`

### 8-4. 정규화

[`normalizer.py`](/c:/bugcraft/bugcraft/experiments/ours_lite/normalizer.py)는:
- `inventory is open` -> `inventory_open`
- `right click on` -> `interact`
- `bees` -> `bee`
처럼 표현을 표준화한다.

### 8-5. step cluster 생성

`step_synth`는 bug report와 부가 문맥을 받아 step/cluster를 만든다.

즉 후처리 결과는 크게:
- `bug_report_text`
- `trigger candidates`
- `step clusters`
세 가지다.

## 9. 내부 중간 표현은 어떻게 생기는가

### BugContext

내부적으로는 [`BugContext`](/c:/bugcraft/bugcraft/experiments/ours_lite/schemas.py)로 정리된다.

핵심 필드:
- `bug_id`
- `title`
- `description`
- `version`
- `release_version`
- `bug_report_text`
- `comments`
- `attachments`
- `worlds`
- `datapacks`
- `steps`

즉:
`원본 JIRA JSON을, 실행 파이프라인이 바로 사용할 수 있는 객체로 바꾼다.`

## 10. 모델은 어디에 어떻게 들어가는가

### 두 위치

1. `step_synth model`
- bug report -> step cluster

2. `action_model`
- 현재 화면 + 현재 step -> 다음 action/command

### 왜 분리해 보는가

- `step_synth`는 계획 생성
- `action_model`은 실제 실행 명령 생성

현재 병목은 후자(action_model) 쪽이므로, 최근 학습은 주로 action_model 정렬에 집중했다.

## 11. 프롬프트는 무슨 역할을 하는가

발표에서 프롬프트 전문을 다 외울 필요는 없지만, 역할은 설명할 수 있어야 한다.

### step_synth prompt

- bug report를 재현 가능한 step/cluster로 바꾸는 역할
- structured output 파서를 통과할 수 있게 step cluster 형태를 유도한다.

### action_model prompt

- 현재 화면, 현재 step, trajectory를 보고 다음 행동 하나를 고르게 한다.
- 출력은 `thought + command_list` 구조를 따르게 만든다.

### contract prompt

- `click_place(index)`
- `press(key, duration)`
- `wait(seconds)`
- `command("/...")`
같은 action DSL 규칙을 명시한다.

즉:
`프롬프트는 모델에 무슨 정보를 넣고 어떤 출력 구조를 강제하는지 정의하는 계층이다.`

## 12. 데이터는 정확히 무엇을 쓰는가

### 평가용 bug set

- clean reproducible bug set: `82`
- split:
  - train: `52`
  - dev: `15`
  - test: `15`

### clean 82 최초 결과

| 종료 코드 | 개수 |
|---|---:|
| `iteration_limit_exceeded` | `53` |
| `macro_bad_payload` | `8` |
| `thought_action_parse_failed` | `8` |
| `judgment_missing_classification` | `4` |
| `invalid_window_handle` | `3` |
| `reflection_parse_failed` | `3` |
| `step_cluster_parse_failed` | `2` |

### 재분석 후 root cause

| root cause | 개수 |
|---|---:|
| `command_semantic_loop` | `53` |
| `parser_contract_error` | `13` |
| `command_payload_error` | `7` |
| `window_runtime_error` | `4` |
| `behavior_loop` | `2` |
| `success` | `2` |
| `step_synth_contract_error` | `2` |
| `connection_timeout` | `1` |

핵심 해석:
`겉보기에는 loop였지만, 실제로는 대부분 command-semantic failure에서 시작된 loop였다.`

## 13. 1차 학습: contract-first

### 목적

- parser가 읽을 수 있는 출력 구조를 안정화
- 즉:
  - `macro_bad_payload`
  - `thought_action_parse_failed`
  - `judgment_missing_classification`
  - `reflection_parse_failed`
를 줄이는 학습

### 데이터

| 항목 | 개수 |
|---|---:|
| positive examples | `747` |
| reviewed gold total | `15` |
| training-ready gold | `10` |
| canonical training set | `757` |
| mixed goldx10 set | `847` |

### 입력

- bug context 요약
- 현재 step cluster
- 최근 trajectory 요약
- target type (`thought_action`, `judgment`, `reflection`)
- action DSL schema

### 출력

정답 structured target 하나

예:
```json
{
  "thought": "We are at the main menu and should click Singleplayer.",
  "command_list": ["click_place(11)"]
}
```

즉:
`1차는 모델이 우리 시스템이 읽을 수 있는 구조대로 말하게 학습시키는 단계다.`

## 14. 2차 학습: command-semantic

### 왜 필요한가

1차 후에도 다음 문제가 남았다.
- `/gamemode` family confusion
- `/give` 명령 버전 불일치
- `/tp`, `/summon`, `/setblock` 인자 오류
- invalid command 이후 같은 family 반복

즉 형식은 맞아도 실제 Minecraft command meaning이 틀릴 수 있다.

### 데이터

| 항목 | 개수 |
|---|---:|
| positive command examples | `452` |
| failure queue | `70` |
| gold draft | `70` |
| training-ready gold | `27` |
| canonical training set | `479` |
| mixed goldx10 set | `722` |

### 주요 family

| family | 개수 |
|---|---:|
| `gamemode` | `21` |
| `give` | `12` |
| `tp` | `7` |
| `summon` | `4` |
| `setblock` | `1` |

### 입력

- 현재 bug/step 문맥
- 최근 trajectory prefix
- 현재 상태 요약
- 모델이 낸 잘못된 명령
- 게임이 돌려준 실패 메시지
- command family 정보

예:
- 잘못된 명령: `/give @s bundle{...}`
- 오류 메시지: `Unknown or incomplete command`
- family: `give`

### 출력

- 그 상황에서 실제로 맞는 `gold command`
- 또는 올바른 `command_list`

즉:
`2차는 형식 교정이 아니라, 실제 Minecraft 명령 의미와 버전 호환을 학습시키는 단계다.`

## 15. 정답값(gold)과 레이블(label)은 어디서 오는가

### 쉬운 정의

- `정답값(gold)` = 이 입력에서 모델이 내야 하는 정답 출력
- `label` = 그 정답값을 학습 데이터에 저장한 것

### 출처

1. `positive examples`
- 기존 실행 로그에서 잘 수행된 출력/명령을 정답으로 사용

2. `gold labels`
- 실패 로그를 보고 사람이 정답을 붙인 것
- command-semantic 단계에서는:
  - 실험 로그의 실패 상황
  - 오류 메시지
  - Minecraft Wiki / 버전 문법
를 참고해 정답 명령을 확정한다.

즉:
`로그는 문제 상황을 주고, wiki는 정답 기준을 준다.`

## 16. 학습은 실제로 어떻게 돌아가는가

### 방식

- base model: `Qwen3.5-9B`
- 방식: `LoRA / QLoRA`
- 즉 모델 전체를 새로 만드는 게 아니라, adapter만 학습한다.

### 핵심 설정

- max length: `2048`
- num_train_epochs: `1.0`
- learning_rate: `2e-4`
- per_device_train_batch_size: `1`
- gradient_accumulation_steps: `8`
- LoRA r: `16`
- LoRA alpha: `32`
- LoRA dropout: `0.05`

### target modules

- `q_proj`
- `k_proj`
- `v_proj`
- `o_proj`
- `up_proj`
- `down_proj`
- `gate_proj`

## 17. 테스트 때 입력/출력은 무엇인가

### 입력

- 현재 step/cluster
- 현재 Minecraft 화면
- annotation/OCR/GUI target parsing 결과
- 최근 trajectory

### 출력

- `thought + command_list`
- `judgment`
- `reflection`

### 실행기

실행기는 출력 command를 받아:
- 키보드 입력
- 마우스 클릭
- slash command
- wait
를 수행한다.

## 18. 결과는 어떻게 추출하고 저장하는가

### 1. raw action log

- 모델이 무슨 thought/action을 냈는지
- 게임이 어떤 오류 메시지를 돌려줬는지

### 2. per-bug json

예:
- success/failure
- failure_stage
- failure_code
- failure_message
- loop diagnostics
- endpoint manifest

### 3. summary.csv

전체 bug 결과를 한 줄씩 집계한다.

즉:
`원시 로그 -> per-bug result -> summary table` 순서로 결과가 정리된다.

## 19. 실험 순서

### offline

1. 학습 데이터 구축
2. QLoRA 학습
3. offline eval
   - raw parse success
   - post-validation valid
   - invalid command rate
   - family별 failure count

### online

1. online dev subset
2. dev 15 full
3. test 15 full
4. clean 82 rerun

## 20. 지금까지 실제로 얻은 핵심 결과

### 처음 해석

- `iteration_limit_exceeded`가 많아서 behavior loop가 main front처럼 보였다.

### 재해석

- root cause를 다시 보니 대부분 command-semantic loop였다.

즉:
- 행동이 단순히 멍청해서 루프 돈 게 아니라
- 명령을 틀리고
- 실패 메시지를 보고도 같은 family를 다시 시도한 것이다.

### 그래서 바뀐 결론

- behavior tuning을 먼저 하면 증상만 건드린다.
- command-semantic을 먼저 줄여야 residual behavior를 깨끗하게 볼 수 있다.

## 21. 지금 현재 실험 상태

- 1차 contract-first 학습 완료
- 2차 command-semantic 학습 완료
- 서버는 8002 단일 endpoint로 base + adapter를 같이 서빙 중
- 현재 남은 병목은 모델이 아니라:
  - 실험 PC -> 서버 8002 외부 TCP 경로
  또는
  - SSH 터널 우회

즉:
`지금은 모델 설계 문제가 아니라 네트워크 접근 경로가 마지막 병목이다.`

## 22. 예상 질문과 짧은 답

### “니가 만든 게 정확히 뭐냐?”

`버그 리포트 -> step synthesis -> Minecraft execution -> failure analysis -> retraining으로 이어지는 closed-loop QA reproduction pipeline과, 그 안에서 local model을 단계적으로 정렬하는 튜닝 프로토콜입니다.`

### “왜 behavior보다 command-semantic이 먼저냐?”

`clean 82를 재분석했을 때 iteration_limit_exceeded 55건 중 53건이 invalid command signal을 동반했기 때문입니다. 증상은 loop지만 원인은 대부분 command failure였습니다.`

### “데이터를 뭘 학습시키냐?”

`1차는 thought/action/judgment/reflection의 실행 계약을 학습시키고, 2차는 잘못된 Minecraft command와 오류 메시지, 정답 command를 짝지은 command-semantic correction 데이터를 학습시킵니다.`

### “테스트 때 입력과 출력은 뭐냐?”

`입력은 현재 step, 현재 화면, annotation/OCR, 최근 trajectory이고, 출력은 thought + command_list 또는 judgment/reflection입니다.`

### “기존 BugCraft랑 뭐가 다르냐?”

`BugCraft가 end-to-end 기준선을 제시했다면, 우리는 그 위에서 실패를 root cause 단위로 재분석하고 contract-first와 command-semantic-first라는 단계적 정렬 절차를 추가했습니다.`

## 23. 발표 마지막 문장

`우리의 핵심 기여는 단순 성공률 숫자가 아니라, Minecraft crash bug reproduction 실패를 원인 중심으로 재분석하고, 그 원인에 맞는 단계적 학습 루프를 설계한 것이다.`
