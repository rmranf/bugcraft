# qwen3.5 Contract Draft Review Decisions

기준 파일:
- `experiments/results/tuning/qwen35_ours_lite_clean82_2026-04-06/execution_contract_gold_draft_v1.jsonl`

검수 결론:
- 추가 승인: `0`
- 기존 학습 사용 유지: `11`
- 보류 유지 / 학습 제외 유지: `4`

## 최종 판정

### 학습 사용 유지
- 기존 `use_for_training=true`인 `11개`는 그대로 사용

### 보류 유지 / 학습 제외 유지
- `MC-166004`
- `MC-197197`
- `MC-269670`
- `MC-277929`

## 이유 요약

### MC-166004
- 반복 이동 루프 복제에 가까움
- gold action이라기보다 실패 패턴 재현 성격이 강함

### MC-197197
- `click_place(14)`가 진짜 입력 필드인지 확신 부족
- 짧고 예쁜 샘플이지만 target index 검증 전엔 위험

### MC-269670
- `press("escape", 1.0)` 자체는 문법상 맞지만
- 전제인 `pause menu` 상태 판정이 불확실

### MC-277929
- `escape/e` 반복은 recovery gold보다 loop 복제 성격이 강함
- 학습 시 나쁜 패턴을 강화할 위험이 있음

## 메타 필드 확인 결과

검수 메모에서 의심된 아래 오타는 현재 메인 draft 파일에서는 재현되지 않음:
- `macro_badpayload`
- `use_fo_r_training`

즉 현재 기준으로는 메인 학습 draft 파일에 즉시 수정이 필요한 키/라벨 오타는 확인되지 않았다.

## 바로 다음 단계

1. `execution_contract_gold_draft_v1.jsonl`에서 `use_for_training=true`인 `11개`만 사용
2. `execution_contract_positive_examples_v1.jsonl`의 `747개`와 합치기
3. contract-first 학습셋 v1 생성
4. LoRA/SFT 1차 실행

한 줄 결론:
- 지금은 억지로 4개를 살리지 말고, 깨끗한 `11개 + 747개`로 contract-first 학습을 시작하는 게 맞다.
