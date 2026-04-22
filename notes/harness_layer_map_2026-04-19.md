# Harness Layer Map (2026-04-19)

목적:
- 지금까지 추가한 하네스 관련 파일을 지우지 않고 역할별로 고정한다.
- 메인 경로와 보조/ablation 경로를 분리해서 다음 실험이 안 꼬이게 한다.

## 결론

- `삭제하지 말 것`
- `메인 경로는 줄일 것`
- `역할이 끝난 계층은 동결할 것`

현재 권장 구조:

1. `Observability`
   - 파일:
     - `action_model/executor_harness_v1.py`
   - 역할:
     - logging
     - counters
     - screen signature
     - raw telemetry
   - 정책:
     - 유지
     - 새 규칙 추가 금지
     - 공통 계측층으로만 사용

2. `Runtime Control`
   - 파일:
     - `action_model/executor_harness_v2.py`
     - `action_model/policy_extension.py`
     - `action_model/parser_utils.py`
     - `action_model/chains.py`
     - `action_model/macro_api.py`
     - `action_model/action_model_agent.py`
   - 역할:
     - runtime state 판정
     - command canonicalizer
     - verifier / loop guard
     - menu grounding
     - deterministic menu controller
     - command misuse 차단
   - 정책:
     - 메인 executor 제어층
     - 앞으로 executor 성공률 개선은 여기에서만 진행

3. `Plan Hygiene`
   - 파일:
     - `experiments/ours_lite/s2r_harness_v1.py`
     - `experiments/ours_lite/pipeline.py`
     - `experiments/ours_lite/schemas.py`
   - 역할:
     - step schema validation
     - precondition check
     - environment spec completion
     - command sanity
     - lightweight repair
   - 정책:
     - 메인 planning-side hygiene 층
     - 규칙 확장은 최소화

4. `Optional Planner Coaching`
   - 파일:
     - `experiments/ours_lite/baseline_bridge.py`
     - `tests/test_planner_guidance_loop.py`
   - 역할:
     - planner guidance loop
     - step_synth 재생성 코치
   - 정책:
     - 삭제하지 않음
     - 기본 main eval 경로에서는 보조/ablation로만 사용
     - rescue / appendix 용도로 유지

## 메인 파이프라인

기본 경로:

`bug report -> step_synth -> S2R Harness v1 -> Executor Harness v2 -> execution`

보조 경로:

`bug report -> step_synth -> planner guidance loop -> S2R Harness v1 -> Executor Harness v2 -> execution`

주의:
- planner guidance loop는 기본 경로가 아니다.
- main eval에서는 가능하면 `off`
- hard case rescue / ablation에서만 `on`

## 지금 파일이 안 꼬이게 보는 법

### 메인으로 계속 볼 파일

- `action_model/executor_harness_v2.py`
- `action_model/policy_extension.py`
- `action_model/action_model_agent.py`
- `action_model/chains.py`
- `action_model/parser_utils.py`
- `action_model/macro_api.py`
- `experiments/ours_lite/s2r_harness_v1.py`
- `experiments/ours_lite/pipeline.py`

### 동결 상태로 둘 파일

- `action_model/executor_harness_v1.py`

설명:
- 이 파일은 더 키우지 않는다.
- telemetry/observability 용도만 유지한다.

### 보조 실험에서만 보는 파일

- `experiments/ours_lite/baseline_bridge.py`
- `tests/test_planner_guidance_loop.py`
- `experiments/tools/run_planner_semantic_probe.py`

설명:
- planner guidance 관련 로직은 메인 경로가 아니라 보조 루프다.

## 다음 executor 작업은 어디에 넣을지

새 executor 개선은 아래 4개만 다룬다:

1. `submenu deterministic control`
   - 주 파일:
     - `action_model/policy_extension.py`
     - `action_model/action_model_agent.py`

2. `output discipline / structured action`
   - 주 파일:
     - `action_model/chains.py`
     - `action_model/parser_utils.py`

3. `command taxonomy refinement`
   - 주 파일:
     - `action_model/executor_harness_v2.py`

4. `screen-specific micro recovery`
   - 주 파일:
     - `action_model/executor_harness_v2.py`
     - `action_model/policy_extension.py`

## 지금 하지 말 것

- `executor_harness_v1.py`에 새 규칙 추가
- planner guidance loop를 기본 파이프라인으로 승격
- 새 독립 하네스 계층 추가
- 같은 의미의 제어 로직을 여러 파일에 중복 삽입

## 실무 메모

- `forward` 같은 semantic label은 action primitive로 쓰지 않는다.
- physical key / actual command만 허용한다.
- menu-heavy state는 점점 `candidate narrowing` 쪽으로 가되, 새 독립 계층보다 `executor_harness_v2` 내부 capability로 넣는 게 맞다.

한 줄 정리:

`지우지 말고, v1은 관측층으로 동결, v2와 S2R v1만 메인 경로로, planner guidance loop는 보조 경로로 고정한다.`
