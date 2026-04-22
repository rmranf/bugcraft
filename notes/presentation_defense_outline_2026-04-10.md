# 발표 방어 정리: QA Crash Bug Reproduction with Ours-Lite

Date: 2026-04-10 KST

## 1. 아주 짧은 정의

### Crash Bug란?

- `crash bug`는 게임이나 소프트웨어가 비정상 종료되거나, 연결이 끊기거나, 더 이상 정상 진행할 수 없는 치명적 상태로 빠지는 버그다.
- Minecraft 맥락에서는:
  - 클라이언트 종료
  - `Connection Lost`
  - invalid packet, invalid move 등으로 정상 플레이가 끊기는 경우
  를 모두 crash-like failure로 본다.

### QA란?

- `QA(Quality Assurance)`는 소프트웨어 품질을 보장하기 위한 검증 활동 전반이다.
- 이 연구에서 QA는 특히:
  - 버그 리포트를 읽고
  - 실제 재현 절차를 만들고
  - 게임 안에서 그 절차를 실행하고
  - 성공/실패를 분석하는
  자동화된 재현 과정 전체를 뜻한다.

## 2. 발표에서 제일 먼저 말할 한 줄

### 우리 주제 한 줄

`우리는 Minecraft crash bug 재현용 LLM 에이전트에서, 겉보기엔 행동 루프처럼 보이던 실패의 대부분이 실제론 command-semantic loop임을 보였고, 이를 줄이기 위한 단계적 모델 튜닝 파이프라인을 제안한다.`

### 우리가 만든 것 한 줄

`Bug report를 재현 가능한 step과 실행 명령으로 바꾸고, 실패 로그를 다시 학습 데이터로 환원해 local LLM을 점진적으로 튜닝하는 QA 재현 파이프라인을 만들었다.`

### 왜 효과 있다고 보는가 한 줄

`실패를 단순 종료 코드가 아니라 근본 원인(command-semantic, contract, behavior)으로 재분류했기 때문에, 증상보다 원인에 맞는 튜닝을 할 수 있다.`

## 3. 왜 연구 가치가 있는가

### 문제 자체의 가치

- 게임 crash bug 재현은 여전히 수작업 의존도가 높다.
- 버그 리포트만 보고 실제로 재현 절차를 만드는 일은 시간도 많이 들고 사람 경험에 크게 의존한다.
- 특히 게임은 일반 소프트웨어와 다르게:
  - 화면 상태 해석
  - 인터랙션
  - 버전별 명령 차이
  - 실시간 환경 변화
  가 있어서 자동화가 더 어렵다.

### 기존 연구의 한계

- BugCraft는 Minecraft crash bug 재현을 end-to-end로 다루는 중요한 출발점이다.
- 하지만 실제 실행 단계에서는:
  - wrong command
  - loop
  - action contract mismatch
  같은 문제가 크게 남는다.
- 즉 "계획은 맞는데 실행에서 틀어지는 문제"가 크다.

### 우리가 발전시키는 지점

- 단순히 성공률만 보는 것이 아니라, 실패를 `근본 원인` 단위로 다시 분해했다.
- 그 결과, 기존에 behavior loop처럼 보이던 실패 대부분이 사실 command-semantic error에서 시작된다는 점을 확인했다.
- 그래서 튜닝 우선순위를:
  - behavior-first가 아니라
  - contract-first -> command-semantic-first -> behavior-last
  로 재설계했다.

## 4. 관련 연구와 우리가 발전시키는 부분

### 직접적인 기준 연구

1. `BugCraft: End-to-End Crash Bug Reproduction Using LLM Agents in Minecraft`
- Minecraft crash bug를 bug report부터 action execution까지 연결한 대표 기준 연구다.
- 우리가 출발한 기준선은 이 구조를 따른다.
- 우리가 발전시키는 부분은:
  - local model 정렬
  - failure root-cause 재분류
  - failure-driven tuning pipeline
  - command-semantic 특화 학습

### 보조적으로 연결되는 연구 축

2. `ToolACE: Winning the Points of LLM Function Calling`
- 고품질 tool/function-calling 학습 데이터가 중요하다는 점을 보여준다.
- 우리는 이 아이디어를 Minecraft command 학습으로 옮겨와서,
  - 잘못된 명령
  - 실패 메시지
  - 정답 명령
  을 짝지은 학습 데이터를 만든다.

3. `XGrammar: Flexible and Efficient Structured Generation Engine for Large Language Models`
- structured generation과 constrained decoding이 agent output 안정화에 중요하다는 점을 뒷받침한다.
- 우리는 1차 contract-first 학습에서 이 방향과 맞는 실험 설계를 사용했다.

4. `SLOT: Structuring the Output of Large Language Models`
- structured output의 schema accuracy가 agent reliability에 중요하다는 점을 보여준다.
- 우리는 1차 학습에서 thought/action/judgment/reflection 형식을 안정화하는 방식으로 이 문제를 직접 다뤘다.

## 5. 연구 질문

### 메인 질문

`Minecraft crash bug 재현에서 local LLM의 주된 실패 원인은 무엇이며, 그 원인에 맞는 단계적 튜닝이 실제 재현 성능을 개선하는가?`

### 세부 질문

1. 실패의 주 원인은 behavior인가, contract인가, command-semantic인가?
2. contract-first 학습은 parser/format 실패를 실제로 줄이는가?
3. command-semantic 학습은 invalid command와 command family confusion을 줄이는가?
4. command-semantic 문제가 줄어든 뒤에도 남는 residual failure는 진짜 behavior 문제인가?

## 6. 우리 파이프라인을 한 문장으로 설명하면

`버그 리포트를 구조화된 재현 계획으로 바꾸고, 이를 Minecraft 안에서 실행한 뒤, 실패 로그를 다시 학습 데이터로 바꿔 모델을 재튜닝하는 closed-loop QA reproduction pipeline이다.`

## 7. 실제 파이프라인 흐름

### 개념 흐름

1. `Bug Report` 입력
2. `Post Processor`가 핵심 정보와 재현 단서를 구조화
3. `Step Synthesizer`가 재현 step/cluster 생성
4. `Action Model`이 현재 화면과 step을 보고 명령 생성
5. `Execution Agent`가 Minecraft 안에서 실행
6. `QA Analyzer`가 로그/결과 분석
7. 실패를 다시 데이터로 환원해 다음 학습에 반영

### 핵심 포인트

- 논리 구조는 QA reproduction architecture와 같다.
- 다만 실제 구현에서는 일부 모듈이 분리 서비스가 아니라 더 결합된 코드 형태로 존재한다.

## 8. 데이터: 우리는 정확히 무엇을 쓰는가

### 평가용 버그 데이터

- 기준 버그 집합: reproducible clean subset `82 bugs`
- split:
  - train: `52`
  - dev: `15`
  - test: `15`

### clean 82에서 얻은 핵심 결과

- total: `82`
- success: `1`
- failure: `81`

초기 종료 코드 기준 분포:
- `iteration_limit_exceeded`: `53`
- `macro_bad_payload`: `8`
- `thought_action_parse_failed`: `8`
- `judgment_missing_classification`: `4`
- `invalid_window_handle`: `3`
- `reflection_parse_failed`: `3`
- `step_cluster_parse_failed`: `2`

### 그러나 중요한 재해석

재분류 후:
- `iteration_limit_exceeded`: `55`
- 그중 `command_semantic_loop`: `53`
- 순수 `behavior_loop`: `2`

즉:
- 겉보기 종료 코드는 loop이지만
- 근본 원인은 대부분 `명령을 틀리게 생성한 뒤 같은 family를 반복하는 현상`이다.

## 9. 학습 데이터: 무엇을 어떻게 학습시키는가

### 1차 학습: Contract-First

목적:
- thought/action/judgment/reflection 형식 안정화
- parser-friendly output 생성

데이터:
- positive examples: `747`
- training-ready gold: `10`
- canonical training set: `757`
- mixed goldx10 set: `847`

타깃:
- `thought_action`
- `judgment`
- `reflection`

제외:
- `step_cluster`

### 2차 학습: Command-Semantic

목적:
- invalid command 감소
- command family confusion 감소
- command-semantic loop 감소

최신 데이터:
- positive command examples: `452`
- failure queue: `70`
- gold draft: `70`
- training-ready gold: `27`
- canonical training set: `479`
- mixed goldx10 set: `722`

주요 family:
- `gamemode`: `21`
- `give`: `12`
- `tp`: `7`
- `summon`: `4`
- `setblock`: `1`

## 10. 학습 시 입력/출력은 정확히 무엇인가

### 1차 contract-first 학습 입력

입력에는 다음이 들어간다.
- bug context 요약
- 현재 step cluster
- 최근 trajectory 요약
- annotation/table summary
- target type (`thought_action`, `judgment`, `reflection`)
- allowlisted DSL schema

### 1차 contract-first 학습 출력

정답 출력은 정확한 structured target 하나다.

예:
- `thought` + `command_list`
- `judgment classification`
- `reflection`

즉 학습 목표는:
`말을 예쁘게 하는 것`이 아니라
`실행기가 읽을 수 있는 정답 구조를 정확히 출력하게 하는 것`이다.

### 2차 command-semantic 학습 입력

입력에는 다음이 들어간다.
- 현재 상태 요약
- 직전에 모델이 낸 잘못된 명령 또는 실패 command family
- 게임이 돌려준 오류 메시지
  - 예: `Unknown or incomplete command`
  - 예: 잘못된 argument 오류
- bug/step 문맥
- 버전 및 command family 정보

### 2차 command-semantic 학습 출력

출력은:
- 그 상황에서 실제로 맞는 `gold command`
- 또는 command JSON/command_list

즉 2차 학습은:
`형식 교정`이 아니라
`Minecraft 명령 의미와 버전 호환을 맞게 학습시키는 것`이다.

## 11. 테스트 시 입력/출력은 정확히 무엇인가

### 테스트 시 입력

온라인 실행 시 모델 입력은 다음과 같다.
- bug report에서 만든 step/cluster
- 현재 Minecraft 스크린샷
- 화면 annotation/OCR/파싱 결과
- 최근 trajectory
- 현재 상태 요약

### 테스트 시 출력

모델 출력은 다음 중 하나다.
- `thought + command_list`
- `judgment`
- `reflection`

실행기는 이를 받아:
- 실제 키보드/마우스/명령 실행
- 결과 로그 저장
- 성공/실패 판정
으로 이어간다.

### 테스트 시 최종 산출물

- per-bug json
- action log
- failure taxonomy
- root-cause audit

## 12. 실험은 구체적으로 어떻게 도는가

### 평가 순서

1. `offline contract eval`
2. `online dev subset`
3. `dev 15 full`
4. `test 15 full`
5. `clean 82 rerun`

### 왜 이 순서인가

- 바로 full run으로 가면 원인 분리가 안 된다.
- 먼저:
  - 형식/계약
  - command-semantic
  - 그 다음 residual behavior
순으로 분리해서 봐야 한다.

## 13. 주요 평가 지표

### 1차 contract-first 지표

- raw parse success
- post-validation valid
- semantic accept
- macro_bad_payload count
- thought_action_parse_failed count
- judgment_missing_classification count
- reflection_parse_failed count

### 2차 command-semantic 지표

- invalid command rate
- command family별 failure count
- family confusion rate
- command-semantic loop rate
- loop-conditioned-on-command-error

### 최종 온라인 지표

- success rate
- failure code distribution
- root cause distribution
- command-semantic loop 감소 여부
- residual behavior loop 비중

## 14. 우리가 실제로 관찰한 것

### 1차 학습 뒤

- 형식/계약 안정화는 확실히 좋아졌다.
- offline contract eval 기준으로 parse/validation은 매우 높게 올라갔다.
- 하지만 이것만으로는 실제 Minecraft 명령 의미까지 해결되진 않았다.

### 2차 학습이 필요한 이유

- 실제 실행 중 `/give`, `/gamemode` 같은 명령 family가 틀리면
  그 뒤 failure message를 보고도 같은 family를 반복한다.
- 그래서 겉보기엔 loop이지만, 실제론 command-semantic failure다.

## 15. 발표에서 공격받기 쉬운 질문과 짧은 답

### Q1. "이게 왜 연구인가? 그냥 모델 좀 튜닝한 거 아닌가?"

답:
`단순 튜닝이 아니라, end-to-end game bug reproduction에서 실패 원인을 behavior, contract, command-semantic으로 재정의하고, 그 원인에 맞는 단계적 학습 절차를 설계했다는 점이 연구 포인트입니다.`

### Q2. "니가 만든 게 정확히 뭐냐?"

답:
`버그 리포트 -> 재현 step -> Minecraft 실행 -> 실패 로그 -> 재학습 데이터 환원까지 이어지는 closed-loop QA reproduction pipeline과, 그 안에서 local model을 단계적으로 정렬하는 튜닝 프로토콜을 만들었습니다.`

### Q3. "기존 BugCraft랑 뭐가 다르냐?"

답:
`BugCraft가 end-to-end 재현 가능성을 처음 보인 기준선이라면, 우리는 그 위에서 local model failure를 근본 원인별로 재분류하고, contract-first와 command-semantic-first 학습으로 실행 가능성과 명령 정확도를 높이는 방향으로 발전시켰습니다.`

### Q4. "왜 behavior보다 command-semantic이 먼저냐?"

답:
`clean 82 결과를 재분석했을 때 iteration_limit_exceeded 55건 중 53건이 command error signal을 동반했기 때문입니다. 즉 증상은 loop지만 원인은 대부분 잘못된 명령입니다.`

### Q5. "데이터를 뭘 학습시키는지 구체적으로 말해봐"

답:
`1차는 thought/action/judgment/reflection의 실행 계약을 학습시키고, 2차는 invalid Minecraft command와 그 오류 메시지, 정답 command를 짝지은 command-semantic correction 데이터를 학습시킵니다.`

### Q6. "테스트 때 입력과 출력은 뭐냐?"

답:
`입력은 bug-derived step, 현재 스크린샷, annotation, 최근 trajectory이고, 출력은 thought + command_list 또는 judgment/reflection입니다. 이 출력이 Minecraft 실행으로 바로 연결됩니다.`

### Q7. "결과적으로 뭘 증명하려고 하냐?"

답:
`단순 성공률 상승만이 아니라, 실패가 parser/contract front에서 command-semantic front로, 다시 residual behavior front로 이동하는 과정을 통해, 어떤 층이 진짜 병목인지 보여주려는 것입니다.`

## 16. 발표용 추천 결론 문장

`우리는 Minecraft crash bug 재현에서 local LLM의 실패를 단순 loop로 보지 않고, command-semantic loop라는 더 구체적인 원인으로 재해석했다. 이에 따라 contract-first와 command-semantic-first라는 단계적 튜닝 전략을 설계했고, 이는 게임 QA 재현 에이전트의 신뢰도를 높이기 위한 실질적인 개선 방향을 제공한다.`

## 17. 발표 마지막에 딱 한 문장

`우리의 핵심 기여는 성공률 숫자 하나가 아니라, crash bug reproduction 실패를 원인 중심으로 분해하고 그 원인에 맞는 학습 루프를 만든 것이다.`
