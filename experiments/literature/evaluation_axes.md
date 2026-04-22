# Evaluation Axes

This file defines the evaluation angles that are most defensible based on the downloaded paper set and the current ours-lite project scope.

이 문서는 다운로드한 논문 집합과 현재 ours-lite 프로젝트 범위를 기준으로, 가장 방어 가능하고 설득력 있는 평가 축을 정의한다.

## Primary Axes

주요 평가 축

### 1. End-to-end reproduction success rate

This remains the anchor metric because BugCraft is fundamentally an end-to-end reproduction benchmark.

이 지표는 BugCraft가 본질적으로 end-to-end reproduction benchmark이기 때문에 여전히 가장 중심이 되는 기준이다.

Use:

- baseline success rate
- ours-lite success rate
- relative drop or gain

사용 방식:

- baseline success rate
- ours-lite success rate
- 상대적인 감소 또는 향상

Interpretation:

- a small success-rate drop may be acceptable only if execution savings are meaningful and pruning remains safe
- a large success-rate drop is not acceptable for the Lite stage

해석:

- success-rate가 조금 떨어지는 것은 execution savings가 충분히 의미 있고 pruning이 안전할 때만 허용 가능하다
- success-rate가 크게 떨어지는 것은 Lite 단계에서 허용되기 어렵다

### 2. Full execution invocation reduction

This is the most direct Lite-specific metric.

이 지표는 Lite 방식에 가장 직접적으로 대응되는 핵심 지표다.

Use:

- average number of full runs per bug
- fraction of bugs forwarded to full execution
- reduction versus baseline

사용 방식:

- bug당 평균 full run 횟수
- full execution으로 전달된 bug 비율
- baseline 대비 감소량

Interpretation:

- this is the clearest measure of whether the trigger-filtering layer actually saves expensive runs

해석:

- trigger-filtering layer가 실제로 expensive run을 줄였는지를 가장 명확하게 보여주는 지표다

### 3. Elapsed time per issue

Prior work frequently reports time or practical efficiency.

선행연구에서도 시간과 실용적 효율성은 자주 보고되는 지표다.

Use:

- total elapsed time
- average elapsed time per bug
- median elapsed time

사용 방식:

- 전체 elapsed time
- bug당 평균 elapsed time
- median elapsed time

Interpretation:

- ours-lite should ideally reduce time by skipping clearly low-value full runs

해석:

- ours-lite는 명백히 low-value인 full run을 건너뛰어 시간을 줄이는 것이 이상적이다

### 4. Pruning safety

This is the critical new axis for our project.

이 지표는 우리 프로젝트에서 새롭게 가장 중요해지는 축이다.

Use:

- false-negative pruning count
- false-negative pruning rate
- number of bugs skipped by ours-lite that baseline would have reproduced

사용 방식:

- false-negative pruning 개수
- false-negative pruning 비율
- baseline은 재현했을 bug를 ours-lite가 skip한 횟수

Interpretation:

- this should be kept very low
- conservative pruning is preferable to aggressive pruning

해석:

- 이 값은 매우 낮게 유지되어야 한다
- aggressive pruning보다 conservative pruning이 바람직하다

## Secondary Axes

보조 평가 축

### 5. Extractor usefulness

Use:

- JSON validity rate
- field completeness on representative fixtures
- qualitative usefulness of extracted triggers

사용 방식:

- JSON validity rate
- representative fixture에서의 field completeness
- 추출된 trigger의 질적 유용성

Interpretation:

- extractor quality should be judged by operational value, not only schema validity

해석:

- extractor 품질은 단순한 schema validity만이 아니라 실제 operational value로 평가되어야 한다

### 6. Probe efficiency

Use:

- average number of probes used
- probe outcome distribution
- timeout and invalid_setup rates

사용 방식:

- 평균 probe 사용 개수
- probe 결과 분포
- timeout과 invalid_setup 비율

Interpretation:

- probes should be cheap, short, and informative

해석:

- probe는 싸고, 짧고, 정보량이 있어야 한다

### 7. Failure mode reduction

Use:

- loop frequency
- timeout frequency
- invalid setup frequency

사용 방식:

- loop 빈도
- timeout 빈도
- invalid setup 빈도

Interpretation:

- a key claim of ours-lite is that some long-horizon failures can be avoided before committing to a full run

해석:

- ours-lite의 핵심 주장은 일부 long-horizon failure를 full run 전에 미리 피할 수 있다는 점이다

## Recommended Pilot Evaluation Order

권장 파일럿 평가 순서

### Stage 1. Extractor-only

- JSON validity
- fixture alignment
- qualitative usefulness

1단계. Extractor-only

- JSON validity
- fixture alignment
- qualitative usefulness

### Stage 2. Extraction plus probe generation

- probe count
- field-to-probe coverage
- obvious prompt/schema mismatches

2단계. Extraction plus probe generation

- probe 개수
- field-to-probe coverage
- 분명한 prompt/schema mismatch

### Stage 3. End-to-end Lite pilot

- success rate
- full-run reduction
- elapsed time
- pruning safety

3단계. End-to-end Lite pilot

- success rate
- full-run reduction
- elapsed time
- pruning safety

## Metrics We Should Avoid Overclaiming Early

초기에 과하게 주장하면 안 되는 지표와 주장

- broad generalization across all game QA tasks
- strong causal claims about planning quality
- aggressive claims about minimal trigger identification
- claims about optimality of pruning

- 모든 game QA task 전반에 대한 광범위한 일반화
- planning quality에 대한 강한 인과 주장
- minimal trigger identification에 대한 공격적인 주장
- pruning optimality에 대한 주장

Those would require a more mature post-Lite system.

이런 주장들은 더 성숙한 post-Lite 시스템이 있어야 방어 가능하다.
