# Experiment Checklist

This checklist translates the current code state and literature review into a practical next-step plan.

이 체크리스트는 현재 코드 상태와 문헌 검토 결과를 실제 다음 작업 계획으로 옮긴 문서입니다.

## Phase 1. Live Extractor Validation

1단계. 실제 Extractor 검증

Goal:

- verify that CTSLite extraction works reliably with a live LLM backend

목표:

- 실제 LLM 백엔드에 연결된 상태에서 CTSLite 추출이 안정적으로 동작하는지 확인한다

Checklist:

- confirm remote vLLM endpoint is alive
- run `run_extractor_eval.py`
- compare actual extractor outputs against representative fixtures
- inspect field-level mismatches for:
  - `actions`
  - `ui_states`
  - `environment_states`
  - `order_sensitive`
  - `uncertainties`
- revise the extractor prompt only if the mismatches are systematic

체크리스트:

- 원격 vLLM endpoint가 살아 있는지 확인한다
- `run_extractor_eval.py`를 실행한다
- 실제 extractor 출력과 representative fixture를 비교한다
- 다음 필드에서 필드 단위 mismatch를 점검한다:
  - `actions`
  - `ui_states`
  - `environment_states`
  - `order_sensitive`
  - `uncertainties`
- mismatch가 반복적이고 체계적일 때만 extractor prompt를 수정한다

Success condition:

- stable JSON output
- useful CTSLite fields on representative bugs
- no major schema drift

성공 조건:

- JSON 출력이 안정적이다
- representative bug들에서 CTSLite 필드가 실제로 유용하다
- 큰 수준의 schema drift가 없다

## Phase 2. Probe Generation Sanity Check

2단계. Probe Generation 기본 점검

Goal:

- verify that extracted CTSLite fields map into plausible probes

목표:

- 추출된 CTSLite 필드들이 그럴듯한 probe로 잘 매핑되는지 확인한다

Checklist:

- run probe generation on representative CTSLite examples
- confirm max probe count stays within 3
- confirm at least one high-value probe is generated when `actions` or `order_sensitive` are present
- inspect whether probes cover distinct trigger families instead of repeating the same idea

체크리스트:

- representative CTSLite 예시에 대해 probe generation을 돌린다
- 최대 probe 수가 3을 넘지 않는지 확인한다
- `actions`나 `order_sensitive`가 있을 때 적어도 하나의 high-value probe가 생성되는지 확인한다
- probe들이 같은 아이디어를 반복하지 않고 서로 다른 trigger family를 커버하는지 점검한다

Success condition:

- probe lists are short, diverse, and aligned with extracted trigger families

성공 조건:

- probe 리스트가 짧고, 다양하며, 추출된 trigger family와 잘 맞아떨어진다

## Phase 3. Cheap Probe Execution Integration

3단계. Cheap Probe 실행 계층 연결

Goal:

- replace the current scaffold with a real short-run adapter

목표:

- 현재 scaffold 수준의 구현을 실제 short-run adapter로 교체한다

Checklist:

- define what minimal probe setup calls can be reused from existing macro/API code
- connect `probe_executor.py` to short bounded execution traces
- log:
  - `crash`
  - `no_crash`
  - `timeout`
  - `invalid_setup`
- verify the 60-second probe timeout is enforced

체크리스트:

- 기존 macro/API 코드에서 재사용 가능한 최소 probe setup 호출이 무엇인지 정의한다
- `probe_executor.py`를 짧고 제한된 실행 trace에 연결한다
- 다음 결과를 로그로 남긴다:
  - `crash`
  - `no_crash`
  - `timeout`
  - `invalid_setup`
- 60초 probe timeout이 실제로 강제되는지 확인한다

Success condition:

- at least a small subset of probes can be executed end-to-end in Minecraft

성공 조건:

- 적어도 일부 probe는 Minecraft 안에서 end-to-end로 실제 실행 가능해야 한다

## Phase 4. Conservative Pruning Pilot

4단계. 보수적 Pruning 파일럿

Goal:

- measure whether pruning reduces unnecessary full runs without dangerous false negatives

목표:

- pruning이 위험한 false negative 없이 불필요한 full run을 줄이는지 측정한다

Checklist:

- run a small pilot set with pruning enabled
- compare against baseline on the same bugs
- measure:
  - full execution invocation reduction
  - elapsed time reduction
  - success-rate change
  - false-negative pruning count
- inspect all skipped cases manually at first

체크리스트:

- pruning을 켠 상태로 작은 pilot set을 실행한다
- 같은 bug들에 대해 baseline과 비교한다
- 다음을 측정한다:
  - full execution invocation 감소량
  - elapsed time 감소량
  - success-rate 변화
  - false-negative pruning 개수
- 처음에는 skip된 케이스를 모두 수동으로 확인한다

Success condition:

- reduced full-run count
- low false-negative pruning
- no large collapse in end-to-end usefulness

성공 조건:

- full-run 횟수가 줄어든다
- false-negative pruning이 낮다
- end-to-end usefulness가 크게 무너지지 않는다

## Phase 5. 14B vs 7B Extractor Comparison

5단계. 14B 대 7B Extractor 비교

Goal:

- determine whether stronger extraction quality actually appears in practice

목표:

- 더 강한 모델이 실제로 extractor 품질 차이를 만드는지 판단한다

Checklist:

- run extractor eval with 14B
- run extractor eval with 7B
- compare:
  - JSON validity
  - field completeness
  - over-inference frequency
  - consistency across representative bugs

체크리스트:

- 14B로 extractor eval을 실행한다
- 7B로 extractor eval을 실행한다
- 다음을 비교한다:
  - JSON validity
  - field completeness
  - over-inference frequency
  - representative bug들 전반의 일관성

Success condition:

- clear quality difference or clear evidence that 7B is already sufficient

성공 조건:

- 품질 차이가 분명히 보이거나, 7B만으로도 충분하다는 명확한 근거가 나온다

## What Not To Do Yet

지금 아직 하지 말아야 할 것

- do not add belief update
- do not add hypothesis graphs
- do not add adaptive MCTS-style planning
- do not optimize probe policy before live extractor validation is stable
- do not overclaim pruning optimality from tiny pilot runs

- belief update를 추가하지 않는다
- hypothesis graph를 추가하지 않는다
- adaptive MCTS-style planning을 추가하지 않는다
- live extractor validation이 안정되기 전에는 probe policy를 최적화하지 않는다
- 작은 pilot 결과만으로 pruning optimality를 과하게 주장하지 않는다
