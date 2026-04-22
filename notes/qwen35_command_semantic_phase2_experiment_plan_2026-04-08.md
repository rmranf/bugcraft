# Qwen3.5 Phase 2 실험 계획

## 결론

현재 `ours-lite clean 82` 결과를 보면, 2차 학습의 중심은 `behavior tuning`보다 `command-semantic tuning`에 두는 것이 맞다.

겉으로 보이는 종료 코드는 `iteration_limit_exceeded`가 크지만, 현재 재분석 기준으로는 그 내부 대부분이 잘못된 Minecraft 명령 반복에서 생긴 `command-semantic loop`로 해석된다.

## 왜 command-semantic이 먼저인가

현재 해석:

- `iteration_limit_exceeded`는 종료 방식이다.
- 실제 근본 원인은 다수 케이스에서 `invalid command -> 같은 family 재시도 -> loop`다.

즉 지금 behavior를 먼저 고치면, 원인보다 증상을 먼저 건드리게 된다.

## 현재 상태 요약

| 항목 | 값 |
|---|---:|
| clean run size | `82` |
| 성공 | `1` |
| `iteration_limit_exceeded` | `55` |
| 재분류된 `command_semantic_loop` | `53` |
| 재분류된 `behavior_loop` | `2` |

## 2차 학습의 목표

### 핵심 목표

1. invalid command rate 감소
2. family별 실패 감소
3. command-semantic loop 감소

### 설명

| 지표 | 뜻 |
|---|---|
| invalid command rate | 전체 command action 중 실제 게임에서 오류/실패하는 비율 |
| family-specific invalid rate | `/gamemode`, `/give`, `/tp`, `/summon`, `/setblock`별 실패율 |
| command-semantic loop rate | 잘못된 명령 family를 반복하다 종료되는 비율 |
| loop-conditioned-on-command-error | 첫 invalid command 이후 N턴 내 loop 진입률 |
| version-compatibility accuracy | 버전별 holdout에서 정답 command 생성률 |

## command-semantic 자산 현황

기준 폴더:
- [qwen35_command_semantic_2026-04-08](/c:/bugcraft/bugcraft/experiments/results/tuning/qwen35_command_semantic_2026-04-08)

| 항목 | 개수 |
|---|---:|
| positive command examples | `452` |
| failure queue | `70` |
| auto gold draft | `70` |
| training-ready gold | `2` |
| canonical training set | `454` |
| mixed goldx10 set | `472` |

## 지금 가장 큰 병목

지금은 `학습 방향`보다 `gold 부족`이 더 큰 병목이다.

즉:
- positive는 충분히 있음
- failure 사례도 충분히 있음
- 하지만 사람이 믿고 바로 학습에 넣을 수 있는 `gold`는 아직 적음

따라서 다음 핵심 병목은:

`failure queue를 얼마나 빨리 gold화하느냐`

이다.

## 라벨링 우선순위

현재 상위 family:

| family | 건수 | 우선순위 |
|---|---:|---|
| `gamemode` | `21` | 최우선 |
| `give` | `12` | 최우선 |
| `tp` | `7` | 높음 |
| `summon` | `4` | 높음 |
| `setblock` | `1` | 높음 |
| `<empty>` | `12` | 후순위 수동 검토 |

권장 gold 라벨링 순서:

1. `gamemode`
2. `give`
3. `tp`
4. `summon`
5. `setblock`

## 권장 단계

### Phase 2A: command-semantic correction

- 목적: obvious invalid command 줄이기
- 데이터: canonical set + vetted failure fixes
- 출력: 정확한 단일 command 또는 command JSON

### Phase 2B: family-aware repair

- 목적: family별 오류 감소
- 데이터: family 태그 포함 correction set
- 대상:
  - `/gamemode`
  - `/give`
  - `/tp`
  - `/summon`
  - `/setblock`

### Phase 2C: loop suppression

- 목적: invalid command 이후 같은 family 반복 억제
- 데이터: trajectory prefix + failed command + corrected next command

### Phase 3: behavior tuning

- command-semantic residual을 먼저 줄인 뒤 진행

## 평가 순서

1. offline command-semantic eval
2. online dev subset
3. dev full
4. residual loop 분석
5. 그다음 behavior tuning

## 문서/발표용 문장

`현재 clean 82 ours-lite 결과의 근본 실패 원인은 behavior general failure가 아니라 command-semantic loop로 판단되므로, 2차 학습은 invalid command 감소와 family별 의미·버전 호환 교정에 우선 집중하고, behavior tuning은 그 이후 residual failure에 대해 수행한다.`
