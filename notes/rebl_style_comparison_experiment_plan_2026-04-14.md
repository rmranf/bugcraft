# ReBL-Style 비교 실험 계획

## 목표

지금 단계에서는 런타임 구조를 `ReBL-style online replanning`으로 고정하고,  
`S2R 정보`와 `모델 학습 강도`가 실제 성능에 어떤 차이를 만드는지 비교한다.

핵심 질문:
- `S2R만 넣는 것`이 도움이 되는가?
- `기초 학습(contract-first)`만 해도 충분한가?
- `강한 학습(full tuning)`이 S2R 없이도 먹히는가?
- `S2R + 학습` 조합이 가장 좋은가?

## 고정할 것

아래는 모든 비교군에서 동일하게 유지한다.

- 런타임 구조: `ReBL-like online replanning`
- executor: Minecraft macro executor 동일
- stop policy: 동일
- 평가 세트: 동일
- max iteration / timeout budget: 동일
- 사용 버전/월드 배포 방식: 동일

즉 바꾸는 건 `입력 planning 정보(S2R)`와 `모델 튜닝 수준` 두 축뿐이다.

## 실험 축

### S2R 축

- `S2R 없음`
  - bug report 전체/일반 문맥 기반으로 step plan 또는 action 수행
- `S2R 있음`
  - 버그 리포트 안의 step-to-reproduce 정보를 더 직접적으로 구조화해 넣음

### 모델 학습 축

- `무학습`
  - base local model 그대로
- `기초 학습`
  - `contract-first` 정도의 기본 형식 안정화만 적용
- `강한 학습`
  - `contract-first + command-semantic + wiki/precondition 보강`까지 포함

## 권장 비교군

발표용으로는 아래 5개가 가장 설명하기 쉽다.

| ID | 조건 | 의미 |
|---|---|---|
| `A` | `무학습 + S2R` | S2R만 넣었을 때 baseline |
| `B` | `기초 학습만` | S2R 없이 형식 안정화만 했을 때 |
| `C` | `기초 학습 + S2R` | 가벼운 학습과 S2R 조합 |
| `D` | `강한 학습만` | 우리가 지금까지 빡세게 한 튜닝 효과만 보기 |
| `E` | `강한 학습 + S2R` | 최종 주력 후보 |

## 가장 중요한 해석 포인트

### 1. `A vs B`
- `S2R만 주는 것`과 `기초 학습만 하는 것` 중 어느 쪽이 더 큰 이득인지 비교

### 2. `B vs C`
- 기초 학습 상태에서 `S2R 추가`가 실제로 도움이 되는지 확인

### 3. `D vs E`
- 강한 학습을 해도 `S2R 추가`가 더 먹히는지 확인

### 4. `C vs E`
- `가벼운 학습 + S2R`와 `강한 학습 + S2R` 중 무엇이 더 좋은지 확인

즉 최종 질문은:

`제일 좋은 건 S2R 자체인지, 학습 자체인지, 아니면 둘의 조합인지`

## 평가 지표

### 1차 핵심 지표

- `success rate`
- `invalid command rate`
- `command family confusion`
- `completed command reissue`
  - 예: `/gamemode creative` 반복
- `iteration_limit_exceeded`
- `command-semantic loop rate`

### 보조 지표

- `thought_action_parse_failed`
- `contract_mismatch`
- `reflection_parse_failed`
- `world setup / precondition failure`

## 실행 순서

비용을 줄이기 위해 작은 세트부터 간다.

1. `dev subset 6개`
2. `dev 15`
3. `test 15`
4. 마지막에 `full 86/82 rerun`

## 발표용 한 줄

`우리는 ReBL-style online replanning을 고정한 상태에서, S2R 정보와 모델 학습 강도를 독립 축으로 두고 어떤 조합이 bug reproduction에 가장 효과적인지 비교한다.`

## 가장 추천하는 메시지

`이번 하계 컴퍼런스에서는 시스템 구조를 크게 바꾸기보다, 동일한 online replanning 틀 안에서 S2R과 모델 튜닝의 기여도를 분해해서 비교하는 것이 핵심이다.`
