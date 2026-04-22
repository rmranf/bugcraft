# Qwen3.5 2차 학습 우선순위 정리

## 한 줄 결론

현재 `ours-lite clean 82` 결과의 주된 실패는 순수 behavior 문제보다 `command-semantic loop`에 더 가깝다.  
따라서 2차 학습의 1순위는 `behavior tuning`이 아니라 `command-semantic tuning`이다.

## 왜 이렇게 보는가

겉으로 보이는 종료 코드는 `iteration_limit_exceeded`가 많다.

하지만 근본 원인으로 다시 나누면 해석이 달라진다.

| 구분 | 건수 | 뜻 |
|---|---:|---|
| `iteration_limit_exceeded` | `55` | 반복하다가 종료된 전체 수 |
| `command_semantic_loop` | `53` | 잘못된 명령을 반복해서 생긴 루프 |
| `behavior_loop` | `2` | 명령 오류 신호 없이 남은 순수 행동 루프 |

즉 현재는:

- 종료 방식: `iteration_limit_exceeded`
- 근본 원인: 대부분 `command-semantic loop`

로 보는 게 더 정확하다.

## 현재 해석

지금 문제는 단순히 JSON 형식이 깨지는 수준이 아니다.

주요 문제:

1. Minecraft 버전에 맞지 않는 명령 생성
2. 같은 command family를 틀리게 반복
3. 실패 메시지를 보고도 다른 family나 다른 의미의 명령으로 넘어가지 못함

예:

- `/gamemode creative`
- `/give ...`
- `/tp ...`
- `/summon ...`
- `/setblock ...`

이런 family에서 잘못된 명령이 반복되면서 loop가 생긴다.

## 2차 학습 목표

| 우선순위 | 목표 | 설명 |
|---|---|---|
| 1 | invalid command rate 감소 | 실제 게임에서 실패하는 명령 비율 줄이기 |
| 2 | family별 실패 감소 | `/gamemode`, `/give`, `/tp`, `/summon`, `/setblock` 중심 |
| 3 | command-semantic loop 감소 | 같은 잘못된 family를 반복하는 비율 줄이기 |
| 4 | version compatibility 개선 | 버전별로 맞는 명령을 더 잘 생성하게 만들기 |

## 현재 준비된 command-semantic 자산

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

지금 가장 큰 병목은 `학습 방향`이 아니라 `gold 부족`이다.

현재:

- positive 예시는 충분히 있음
- failure queue도 충분히 있음
- 하지만 바로 넣어도 안전한 gold는 `2개`뿐

즉 다음 핵심 작업은:

`failure queue 70개 중 우선순위 family부터 gold를 늘리는 것`

이다.

## gold 라벨링 우선순위

현재 failure queue family 분포:

| family | 건수 | 우선순위 |
|---|---:|---|
| `gamemode` | `21` | 최우선 |
| `give` | `12` | 최우선 |
| `tp` | `7` | 높음 |
| `summon` | `4` | 높음 |
| `kill` | `2` | 중간 |
| `<empty>` | `12` | 후순위 수동 검토 |
| 기타 | 소수 | 후순위 |

권장 gold 확장 순서:

1. `gamemode`
2. `give`
3. `tp`
4. `summon`
5. `setblock`

## 권장 학습 단계

### Phase 2A: command-semantic correction

- 목적: invalid command 자체 줄이기
- 데이터: canonical set + vetted failure fixes
- 출력: 정확한 단일 command 또는 command JSON

### Phase 2B: family-aware repair

- 목적: family별 실패 줄이기
- 데이터: family 태그 포함 correction set
- 대상 family:
  - `gamemode`
  - `give`
  - `tp`
  - `summon`
  - `setblock`

### Phase 2C: loop suppression

- 목적: invalid command 이후 같은 family 반복 억제
- 데이터: trajectory prefix + failed command + corrected next command

### Phase 3: behavior tuning

- command-semantic residual을 먼저 줄인 뒤 진행

## 지금 바로 해야 할 일

1. `command-semantic` 2차 학습 먼저 진행
2. 동시에 failure queue 70개 중 상위 family gold 라벨 늘리기
3. 이후 online subset에서 invalid command rate 재확인

## 발표/문서용 문장

`현재 clean 82 ours-lite 결과의 근본 실패 원인은 behavior general failure가 아니라 command-semantic loop로 판단되므로, 2차 학습은 invalid command 감소와 family별 의미·버전 호환 교정에 우선 집중하고, behavior tuning은 그 이후 residual failure에 대해 수행한다.`
